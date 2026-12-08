"""Fixed-input contribution adapter. CLI is offline; no retrieval or DB writes.

Availability metadata is checked for consistency, not independently certified.
Historical cohort/vintage review and production-report equivalence remain gates.
"""
import argparse
from copy import deepcopy
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'semiconductor_agent_design'))
from app.forecast.price_forecast import _compute_price_features, forecast_from_inputs, select_price_history
from role_prompts import BOUNDARY
from evidence_time import publication_bounds, publication_before_cutoff

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

from independent_reasoning import (Analysis, ROLES, analyst_prompt, company_attribution_review,
                                   limitation_issues, price_window, price_history_issues, price_claim_denied, PRICE_TREND_RULES,
                                   counter_condition_issues, COUNTER_CONDITION_RULES, price_threshold_issues, PRICE_THRESHOLD_RULES,
                                   economy_support_issues, price_only_forecast_issues, MARKET_FORWARD_RULES)
from financial_claims import financial_facts, FINANCIAL_SCOPE_RULES
from benchmarks import arima

PROTOCOL = ROOT / 'benchmarks/contribution_protocol_v2.json'
HORIZONS = (1, 7, 30)
FINAL_POLICY = 'maps_final_response_v1'
KST = timezone(timedelta(hours=9))
SOURCE_FIELDS = {'id', 'role', 'kind', 'origin', 'parents', 'payload', 'available_at',
                 'precision', 'source_ref', 'version_ref', 'availability_basis'}
TIME_FIELDS = {'publication_timezone', 'available_until'}
KINDS = {'news', 'disclosure', 'economy', 'technology', 'price', 'derived', 'event_outcome', 'engine_signal'}
FINAL_RULES = (BOUNDARY + '제공 기준일의 직전 종가 대비 1·7·30달력일 후 방향을 판단한다. '
    '목표일이 휴장일이면 이후 첫 거래일 종가다. UP은 상승, NON_UP은 비상승, ABSTAIN은 판단 유보다. '
    'observation에는 확인된 관측과 ID, hypothesis에는 조건부 전망, counter_condition에는 반대 조건, '
    'limitations에는 실제 확인하지 못한 항목을 구체적인 문장으로 쓴다. null, /, 없음은 금지한다. '
    '자료 부재와 분석 미검증을 구분한다. 근거 부재를 횡보로 해석하지 않는다. '
    'price_windows의 날짜·관측 건수·날짜 간격을 사용하고 향후 전망 기간을 과거 관측 기간으로 쓰지 않는다. '
    'price_features의 기간 단위는 price_feature_units를 따른다. '
    '독립 분석은 검증되지 않은 가설이다. 단순 다수결 대신 원문·시점·중복·기간을 확인한다. '
    'source_ids는 실제 사용한 원자료 ID, selected_hypotheses는 채택한 role:d7 같은 ID다. '
    '독립 분석이 없거나 직접 추론하면 selected_hypotheses를 비운다. JSON만 반환한다.')
FINAL_RULES += FINANCIAL_SCOPE_RULES + PRICE_TREND_RULES + COUNTER_CONDITION_RULES + PRICE_THRESHOLD_RULES + (' 타사 실적은 대상 회사 실적이 아니다. 실적 문장의 회사명을 명시한다. '
    '타사 근거의 hypothesis에는 원자료 회사·대상 회사와 조건부 전달 경로를 모두 적는다. '
    'excluded_hypotheses에 있는 분석은 최종 판단 근거로 채택하지 않는다.')


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError('Timestamp must be explicit, not inferred')
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError('Timezone required')
    return dt


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_packet(packet, *, development=False):
    """Reject inconsistent/unbounded inputs; never elevate declarations to certification."""
    if set(packet) != {'id', 'company_code', 'as_of', 'evidence', 'limitations'}:
        raise ValueError('Unexpected packet fields; gold and audit findings belong outside inputs')
    if not packet['id'] or packet['company_code'] not in ('005930', '000660', '042700'):
        raise ValueError('Unknown case/target')
    cutoff = timestamp(packet['as_of'])
    if cutoff.astimezone(KST).time().isoformat() != '09:00:00':
        raise ValueError('This protocol requires 09:00 KST')
    if (not isinstance(packet['limitations'], list) or not all(isinstance(x, str) for x in packet['limitations'])
            or not set(packet['limitations']) <= {'SYNTHETIC_ONLY', 'VINTAGE_UNVERIFIED',
                'HUMAN_REVIEW_PENDING', 'CALENDAR_UNVERIFIED', 'NOT_EVALUATION_ELIGIBLE',
                'PRICE_AVAILABILITY_UNVERIFIED', 'PRICE_ADJUSTMENT_UNVERIFIED'}):
        raise ValueError('Use neutral limitation codes; factual summaries need source lineage')
    reconstruction = development and {'NOT_EVALUATION_ELIGIBLE', 'VINTAGE_UNVERIFIED',
        'PRICE_AVAILABILITY_UNVERIFIED', 'PRICE_ADJUSTMENT_UNVERIFIED'} <= set(packet['limitations'])
    sources = packet['evidence']
    if not isinstance(sources, list) or not sources:
        raise ValueError('Missing evidence')
    by_id, availability, starts = {}, {}, {}
    for s in sources:
        if (set(s) not in (SOURCE_FIELDS, SOURCE_FIELDS | TIME_FIELDS) or not isinstance(s['id'], str) or not s['id']
                or s['id'] in by_id or s['role'] not in ROLES or s['kind'] not in KINDS):
            raise ValueError('Invalid/duplicate source')
        if any(not isinstance(s[k], str) or not s[k].strip()
               for k in ('origin', 'source_ref', 'version_ref', 'availability_basis')):
            raise ValueError('Missing availability/version/origin record')
        if not isinstance(s['parents'], list) or not all(isinstance(x, str) for x in s['parents']):
            raise ValueError('Invalid lineage')
        if len(set(s['parents'])) != len(s['parents']):
            raise ValueError('Duplicate lineage edge')
        if s['kind'] in ('derived', 'engine_signal', 'event_outcome') and not s['parents']:
            raise ValueError('Derived evidence needs complete parent lineage')
        unknown_price_time = reconstruction and s['kind'] == 'price' and s['available_at'] is None and s['precision'] == 'unknown'
        extended = TIME_FIELDS <= set(s)
        if unknown_price_time:
            if extended:
                raise ValueError('Unknown price time cannot carry a publication interval')
            start = end = None  # Never infer receipt time from the trade date.
        else:
            if (s['precision'] not in ('date', 'minute', 'timestamp')
                    or (s['precision'] == 'minute' and not extended)):
                raise ValueError('Unknown publication precision or missing interval metadata')
            if extended and (not isinstance(s['publication_timezone'], str) or not s['publication_timezone']):
                raise ValueError('Explicit IANA publication timezone required')
            timestamp(s['available_at'])  # Packet starts are offset timestamps, even for dates.
            start, end = publication_bounds(s['available_at'], s['precision'], s.get('publication_timezone'))
            if extended:
                if end is None:
                    if s['available_until'] is not None:
                        raise ValueError('Exact timestamp must not carry an interval end')
                else:
                    actual_end, _ = publication_bounds(s['available_until'], 'timestamp', s['publication_timezone'])
                    if actual_end.astimezone(timezone.utc) != end.astimezone(timezone.utc):
                        raise ValueError('Publication interval end differs from precision/timezone')
            if not publication_before_cutoff(start, end, cutoff):
                raise ValueError('Evidence is not strictly available before cutoff')
            start = start.astimezone(timezone.utc)
            end = end.astimezone(timezone.utc) if end else None
        if s['kind'] == 'event_outcome':
            for key in ('window_end_available_at', 'computed_at'):
                if timestamp(s['payload'][key]) >= cutoff or timestamp(s['payload'][key]) > start:
                    raise ValueError('Outcome window/computation crosses cutoff')
            if timestamp(s['payload']['window_end_available_at']) > timestamp(s['payload']['computed_at']):
                raise ValueError('Outcome computation predates its window')
        by_id[s['id']] = s
        starts[s['id']] = start
        availability[s['id']] = end if end is not None else start
    done, visiting = set(), set()

    def visit(source_id):
        if source_id not in by_id or source_id in visiting:
            raise ValueError('Missing parent or cyclic lineage')
        if source_id in done:
            return
        visiting.add(source_id)
        for parent in by_id[source_id]['parents']:
            if parent not in by_id:
                raise ValueError('Missing parent')
            if availability[parent] is None or starts[source_id] is None or availability[parent] > starts[source_id]:
                raise ValueError('Derived source predates its parent')
            child = by_id[source_id]
            if child['kind'] == 'event_outcome' and availability[parent] > timestamp(child['payload']['computed_at']):
                raise ValueError('Outcome computation predates its parent')
            visit(parent)
        visiting.remove(source_id)
        done.add(source_id)

    for source_id in by_id:
        visit(source_id)
    prices = [s for s in sources if s['kind'] == 'price']
    if len(prices) != 1 or prices[0]['role'] != 'market' or prices[0]['parents']:
        raise ValueError('Exactly one original market price series required')
    p = prices[0]['payload']
    if set(p) != {'company_code', 'rows', 'adjustment', 'calendar_ref', 'expected_sessions', 'corporate_action_review'}:
        raise ValueError('Missing price audit fields')
    if p['company_code'] != packet['company_code'] or any(not p[k] for k in ('adjustment', 'calendar_ref', 'corporate_action_review')):
        raise ValueError('Price target or provenance missing')
    dates = []
    for row in p['rows']:
        if set(row) != {'trade_date', 'close', 'volume', 'available_at'}:
            raise ValueError('Unexpected price fields')
        trade_day = date.fromisoformat(row['trade_date'])
        unknown_row_time = reconstruction and prices[0]['available_at'] is None and row['available_at'] is None
        row_available = None if unknown_row_time else timestamp(row['available_at'])
        close_time = datetime.combine(trade_day, datetime.min.time(), KST) + timedelta(hours=15, minutes=30)
        if (trade_day >= cutoff.astimezone(KST).date()
                or (not unknown_row_time and (row_available < close_time or row_available >= cutoff
                    or row_available > timestamp(prices[0]['available_at'])))
                or not finite(row['close']) or row['close'] <= 0
                or not finite(row['volume']) or row['volume'] < 0):
            raise ValueError('Invalid or future price row')
        dates.append(row['trade_date'])
    if not dates or dates != sorted(set(dates)) or dates != p['expected_sessions']:
        raise ValueError('Unsorted/duplicate/missing price sessions')
    signals = [s for s in sources if s['kind'] == 'engine_signal']
    components = []
    for s in signals:
        component, values = s['payload']['component'], s['payload']['values']
        expected = {'events': ('news', 'event_bias', 1), 'tech': ('semiconductor', 'tech_bias', 1),
                    'market': ('economy', 'macro_bias', .15)}
        if component not in expected or not isinstance(values, dict):
            raise ValueError('Unknown engine signal')
        role, key, bound = expected[component]
        if s['role'] != role or not finite(values.get(key)) or abs(values[key]) > bound:
            raise ValueError('Invalid engine signal value')
        components.append(component)
    if len(set(components)) != len(components):
        raise ValueError('Duplicate engine components')
    json.dumps(packet, allow_nan=False)  # Reject nonfinite values anywhere before a callback.
    return by_id


def without_news(packet):
    """Remove news, aliases by origin/exact payload, and all transitive derivatives."""
    result = deepcopy(packet)
    sources = result['evidence']
    removed = {s['id'] for s in sources if s['kind'] == 'news'}
    while True:
        origins = {s['origin'] for s in sources if s['id'] in removed}
        payloads = {sha(s['payload']) for s in sources if s['id'] in removed}
        expanded = removed | {s['id'] for s in sources if s['origin'] in origins
                             or sha(s['payload']) in payloads or set(s['parents']) & removed}
        if expanded == removed:
            break
        removed = expanded
    result['evidence'] = [s for s in sources if s['id'] not in removed]
    # No excluded titles, snippets or IDs are handed back to the model.
    return result, sorted(removed)


def history(packet, horizon):
    rows = next(s['payload']['rows'] for s in packet['evidence'] if s['kind'] == 'price')
    return select_price_history(rows, timestamp(packet['as_of']).astimezone(KST), max(90, horizon * 4))


def model_packet(packet, role=None):
    value = deepcopy(packet)
    if role:
        value['evidence'] = [s for s in value['evidence'] if s['role'] == role]
    value['financial_facts'] = financial_facts(value['evidence'])
    value['price_features'] = ({str(h): _compute_price_features(history(packet, h)) for h in HORIZONS}
                               if any(s['kind'] == 'price' for s in value['evidence']) else {})
    value['price_windows'] = [w for s in value['evidence'] if (w := price_window(s))]
    value['forward_support_by_horizon'] = {f'd{h}': dict(
        issues=price_only_forecast_issues(value['evidence']), policy=MARKET_FORWARD_RULES)
        for h in HORIZONS}
    if role == 'economy':
        value['economic_support_by_horizon'] = {f'd{h}': dict(issues=economy_support_issues(
            packet['company_code'], value['evidence'], h, packet['as_of'])) for h in HORIZONS}
    if value['price_features']:
        value['price_feature_units'] = ('return_7d/20d/60d use 7/20/60 observed row intervals, not calendar days. '
            'An unavailable return window is null, not an observed flat return. The price engine requires '
            'observed 7/20 returns and renormalizes its existing momentum weights over available returns. '
            'Other rolling features use up to the stated number of rows. Features for horizon h first restrict '
            'history to max(90, h*4) calendar days before as_of, extending to the latest 61 eligible prior '
            'observations when needed and available. Fewer observations stay missing, never filled. '
            'price_windows describes the full delivered rows; 60 observed intervals can span more calendar days. '
            'Horizon keys 1/7/30 are future calendar days.')
    return value


class FinalRow(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    direction: Literal['UP', 'NON_UP', 'ABSTAIN']
    source_ids: list[str]
    selected_hypotheses: list[str]
    observation: str = Field(min_length=1)
    hypothesis: str = Field(min_length=1)
    counter_condition: str = Field(min_length=1)
    limitations: str = Field(min_length=1)


class FinalReport(BaseModel):
    model_config = ConfigDict(extra='forbid')
    predictions: dict[Literal['1', '7', '30'], FinalRow]

    @classmethod
    def model_json_schema(cls, **kwargs):
        schema = super().model_json_schema(**kwargs)
        schema['properties']['predictions'] = dict(type='object',
            properties={str(h): {'$ref': '#/$defs/FinalRow'} for h in HORIZONS},
            required=[str(h) for h in HORIZONS], additionalProperties=False)
        return schema


def validate_analysis(raw, source_ids):
    value = Analysis.model_validate(decode_json(raw), strict=True).model_dump()
    for row in value.values():
        ids = ([row['primary_evidence_id']] if row['primary_evidence_id'] else []) + row['supporting_evidence_ids']
        if not set(ids) <= source_ids or any(not row[k].strip() for k in ('mechanism', 'counter_condition', 'missing')):
            raise ValueError('Invalid analysis evidence/text')
        if row['primary_evidence_id'] is None and (ids or row['direction'] != '판단 유보'):
            raise ValueError('Missing primary evidence requires abstention')
    return value


def validate_final(raw, source_ids, notes):
    report = FinalReport.model_validate(decode_final(raw), strict=True).model_dump()
    if set(report['predictions']) != {str(h) for h in HORIZONS}:
        raise ValueError('Missing horizon')
    for horizon, row in report['predictions'].items():
        validate_final_row(horizon, row, source_ids, notes)
    return report


def decode_json(raw):
    """No JSON repair, duplicate-key overwrite or nonfinite constants."""
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError('Duplicate JSON key: ' + key)
            value[key] = item
        return value

    def reject_constant(value):
        raise ValueError('Nonfinite JSON constant: ' + value)

    if not isinstance(raw, str):
        raise ValueError('Expected JSON text')
    return json.loads(raw, object_pairs_hook=unique, parse_constant=reject_constant)


def decode_final(raw):
    report = decode_json(raw)
    if (not isinstance(report, dict) or set(report) != {'predictions'}
            or not isinstance(report['predictions'], dict)
            or not set(report['predictions']) <= {str(h) for h in HORIZONS}):
        raise ValueError('Expected only predictions with 1/7/30 horizon keys')
    return report


def validate_final_row(horizon, row, source_ids, notes):
    candidates = {f"{n['role']}:{h}": row for n in notes for h, row in n['analysis'].items()}
    ids, selected = row['source_ids'], row['selected_hypotheses']
    if (len(set(ids)) != len(ids) or not set(ids) <= source_ids
            or len(set(selected)) != len(selected)
            or any(limitation_issues(row[k]) for k in ('observation', 'hypothesis', 'counter_condition', 'limitations'))
            or (row['direction'] != 'ABSTAIN' and not ids)):
        raise ValueError('Invalid final evidence/text')
    for key in selected:
        note = candidates.get(key)
        if (note is None or not key.endswith(f':d{horizon}') or not note['primary_evidence_id']
                or note['primary_evidence_id'] not in ids):
            raise ValueError('Unbound selected hypothesis')
        direction = {'Bullish': 'UP', 'Neutral': 'NON_UP', 'Bearish': 'NON_UP'}.get(note['direction'])
        if direction != row['direction']:
            raise ValueError('Selected hypothesis direction differs from final')


def final_schema(source_ids, notes, excluded=()):
    """Offer actual per-horizon hypothesis IDs instead of unconstrained examples."""
    schema = FinalReport.model_json_schema()
    directions = {'Bullish':'UP', 'Neutral':'NON_UP', 'Bearish':'NON_UP'}
    for h in HORIZONS:
        variants = []
        for direction in ('UP', 'NON_UP', 'ABSTAIN'):
            row = deepcopy(schema['$defs']['FinalRow'])
            row['properties']['direction']['enum'] = [direction]
            row['properties']['source_ids']['items'] = dict(type='string', enum=sorted(source_ids))
            if direction != 'ABSTAIN':
                row['properties']['source_ids']['minItems'] = 1
            eligible = [f"{n['role']}:d{h}" for n in notes
                        if f"{n['role']}:d{h}" not in excluded and n['analysis'][f'd{h}']['primary_evidence_id'] and
                        directions.get(n['analysis'][f'd{h}']['direction']) == direction]
            selected = row['properties']['selected_hypotheses']
            if eligible:
                selected['items'] = dict(type='string', enum=eligible)
            else:
                selected['maxItems'] = 0
            variants.append(row)
        schema['properties']['predictions']['properties'][str(h)] = dict(anyOf=variants)
    return schema


def analysis_attribution_checks(packet, notes):
    # Keep the persisted review key; also check the shared limits and price window.
    checks = {}
    for note in notes:
        for horizon, row in note['analysis'].items():
            if row['direction'] == '판단 유보':
                continue
            ids = {row['primary_evidence_id'], *row['supporting_evidence_ids']}
            refs = [s for s in packet['evidence'] if s['id'] in ids]
            check = company_attribution_review(packet['company_code'],
                [s for s in packet['evidence'] if s['id'] in ids], row['mechanism'])
            check['issues'].extend(limitation_issues(row['missing']))
            check['issues'].extend(price_only_forecast_issues(refs))
            check['issues'].extend(counter_condition_issues(row['direction'], row['mechanism'], row['counter_condition']))
            if note['role'] == 'economy':
                check['issues'].extend(economy_support_issues(packet['company_code'],
                    [s for s in packet['evidence'] if s['id'] in ids], int(horizon[1:]), packet.get('as_of')))
            if note['role'] == 'market':
                check['issues'].extend(price_threshold_issues(row['mechanism'], row['counter_condition'], row['missing']))
            if note['role'] == 'market' and row['direction'] == 'Neutral' and price_claim_denied(row['mechanism']):
                check['issues'].append('uncertainty_is_not_neutral')
            for source in packet['evidence']:
                if source['id'] == row['primary_evidence_id']:
                    check['issues'].extend(price_history_issues(row['mechanism'], source))
            if check['issues']:
                check['status'] = 'needs_review'
            checks[f"{note['role']}:{horizon}"] = check
    return checks


def final_attribution_checks(report, packet, notes):
    analyses = analysis_attribution_checks(packet, notes)
    checks = {}
    for horizon, row in report['predictions'].items():
        check = company_attribution_review(packet['company_code'],
            [s for s in packet['evidence'] if s['id'] in row['source_ids']], row['hypothesis'], row['observation'])
        check['issues'].extend(limitation_issues(row['limitations']))
        check['issues'].extend(counter_condition_issues(row['direction'], row['hypothesis'], row['counter_condition']))
        check['issues'].extend(price_threshold_issues(row['hypothesis'], row['counter_condition'], row['limitations']))
        selected_sources = [s for s in packet['evidence'] if s['id'] in row['source_ids']]
        if row['direction'] != 'ABSTAIN':
            check['issues'].extend(price_only_forecast_issues(selected_sources))
        documents = [s for s in selected_sources if s['kind'] != 'price']
        if any(key.startswith('economy:') for key in row['selected_hypotheses']) or (
                documents and all(s.get('role') == 'economy' for s in documents)):
            check['issues'].extend(economy_support_issues(packet['company_code'], selected_sources,
                int(horizon), packet.get('as_of')))
        for source in packet['evidence']:
            if source['id'] in row['source_ids']:
                check['issues'].extend(price_history_issues(row['observation'], source))
                check['issues'].extend(price_history_issues(row['hypothesis'], source))
        for selected in row['selected_hypotheses']:
            check['issues'].extend(f"{selected}:{issue}" for issue in analyses.get(selected, {}).get('issues', []))
        if check['issues']:
            check['status'] = 'needs_review'
        checks[horizon] = check
    return checks


def bind_final(raw, source_ids, notes, packet=None):
    """Compile citations already implied by selected hypotheses, preserving prose.

    Raw provider bytes remain in raw_final. This resolves redundant references;
    it does not verify the hypothesis's facts, target relevance or reasoning.
    """
    outcome = normalize_final(raw, source_ids, notes, packet)
    if outcome['final_validation']['failed_horizons']:
        raise ValueError('; '.join(issue for issues in outcome['final_validation']['errors'].values() for issue in issues))
    return outcome['final'], outcome['binding_adjustments']


def bind_final_row(horizon, row, source_ids, notes):
    """Only deduplicate citations and add primary IDs explicitly selected by the model."""
    candidates = {f"{n['role']}:{h}":row for n in notes for h,row in n['analysis'].items()}
    before = dict(source_ids=list(row['source_ids']), selected_hypotheses=list(row['selected_hypotheses']))
    row['source_ids'] = list(dict.fromkeys(row['source_ids']))
    row['selected_hypotheses'] = list(dict.fromkeys(row['selected_hypotheses']))
    for key in row['selected_hypotheses']:
        note = candidates.get(key)
        direction = None if note is None else {'Bullish':'UP','Neutral':'NON_UP','Bearish':'NON_UP'}.get(note['direction'])
        if (note is None or not key.endswith(f':d{horizon}') or direction != row['direction']
                or note['primary_evidence_id'] not in source_ids):
            raise ValueError('Cannot bind unknown, wrong-horizon or contradictory hypothesis')
        if note['primary_evidence_id'] not in row['source_ids']:
            row['source_ids'].append(note['primary_evidence_id'])
    after = dict(source_ids=row['source_ids'], selected_hypotheses=row['selected_hypotheses'])
    return [dict(horizon=horizon, before=before, after=after)] if before != after else []


def final_validation(predictions, errors):
    failed = [h for h, row in predictions.items() if row['reason'] not in ('valid', 'abstained')]
    return dict(policy_version=FINAL_POLICY,
                status='failed' if len(failed) == len(HORIZONS) else 'partial_failure' if failed else 'complete',
                failed_horizons=failed, errors=errors)


def normalize_final(raw, source_ids, notes, packet=None):
    """Isolate row failures only after the entire final JSON envelope has been decoded."""
    predictions, errors, accepted, checks, adjustments = {}, {}, {}, {}, []
    try:
        value = decode_final(raw)
    except (ValueError, TypeError) as exc:
        predictions = invalid('malformed_report')
        errors = {str(h): [str(exc)[:2000]] for h in HORIZONS}
    else:
        for h in map(str, HORIZONS):
            if h not in value['predictions']:
                predictions[h] = dict(prediction='INVALID', reason='malformed_report')
                errors[h] = ['Missing horizon']
                continue
            try:
                row = FinalRow.model_validate(value['predictions'][h], strict=True).model_dump()
            except ValidationError as exc:
                predictions[h] = dict(prediction='INVALID', reason='malformed_report')
                errors[h] = [f"{'.'.join(map(str, e['loc']))}:{e['type']}" for e in exc.errors()]
                continue
            try:
                adjustments.extend(bind_final_row(h, row, source_ids, notes))
                validate_final_row(h, row, source_ids, notes)
                if packet is not None:
                    checks[h] = final_attribution_checks({'predictions': {h: row}}, packet, notes)[h]
                    if checks[h]['issues']:
                        raise ValueError('company_attribution: ' + ', '.join(checks[h]['issues']))
            except ValueError as exc:
                predictions[h] = dict(prediction='INVALID', reason='validation_failed')
                errors[h] = [str(exc)[:2000]]
                continue
            accepted[h] = row
            predictions[h] = dict(prediction='INVALID' if row['direction'] == 'ABSTAIN' else row['direction'],
                                  reason='abstained' if row['direction'] == 'ABSTAIN' else 'valid')
    return dict(final={'predictions': accepted}, predictions=predictions,
                final_validation=final_validation(predictions, errors),
                final_attribution_checks=checks, binding_adjustments=adjustments)


def invalid(reason):
    return {str(h): {'prediction': 'INVALID', 'reason': reason} for h in HORIZONS}


def deterministic(packet, condition):
    predictions, forecasts = {}, {}
    for h in HORIZONS:
        predictions[str(h)], forecast = deterministic_row(packet, condition, h)
        if forecast is not None:
            forecasts[str(h)] = forecast
    return predictions, forecasts


def deterministic_row(packet, condition, h):
    rows = history(packet, h)
    expected, forecast = None, None
    if condition == 'hold_price':
        expected, direction = 0.0, 'NON_UP'
    elif condition == 'always_up':
        direction = 'UP'
    elif condition == 'momentum_20':
        if len(rows) < 21:
            raise ValueError('Insufficient history for 20-session momentum')
        direction = 'UP' if rows[-1]['close'] > rows[-21]['close'] else 'NON_UP'
    elif condition in ('engine_price_only', 'engine_full'):
        signals = {s['payload']['component']: s['payload']['values']
                   for s in packet['evidence'] if s['kind'] == 'engine_signal'}
        if condition == 'engine_price_only':
            signals = dict(events={'event_bias': 0.0}, tech={'tech_bias': 0.0}, market={'macro_bias': 0.0})
        if set(signals) != {'events', 'tech', 'market'}:
            raise ValueError('Full engine requires frozen event/tech/macro inputs')
        f = forecast_from_inputs(packet['company_code'], h, timestamp(packet['as_of']), rows,
                                 signals['events'], signals['tech'], signals['market'])
        if f is None:
            raise ValueError('Insufficient engine history')
        forecast = asdict(f)
        expected = f.expected_return
        direction = 'UP' if expected > 0 else 'NON_UP'
    else:
        raise ValueError('Unsupported row baseline; ARIMA requires one shared fit and an explicit calendar')
    return dict(prediction=direction, reason='valid', expected_return=expected), forecast


def validate_deterministic_row(row, condition):
    expected = row.get('expected_return')
    if row.get('prediction') not in ('UP', 'NON_UP') or row.get('reason') != 'valid':
        raise ValueError('Invalid computed direction')
    if expected is None:
        if condition not in ('always_up', 'momentum_20'):
            raise ValueError('Missing numerical forecast')
    elif not finite(expected) or row['prediction'] != ('UP' if expected > 0 else 'NON_UP'):
        raise ValueError('Nonfinite or inconsistent numerical forecast')


def domain_sources(packet):
    """Map an already validated historical packet to the production receipt contract.

    Legacy engine forecasts/derived outcomes are excluded from domain observations.
    Source identities and availability records remain attached to every mapped item.
    """
    from evidence_contract import text_source
    from independent_reasoning import PREFIXES
    sources = []
    excluded = []
    for item in packet['evidence']:
        if item['kind'] in ('engine_signal', 'derived', 'event_outcome'):
            excluded.append(item['id'])
            continue
        payload = item['payload']
        if item['kind'] == 'price':
            body = canonical([dict(Date=r['trade_date'], Close=r['close'], Volume=r['volume'],
                                   AssetCode=packet['company_code']) for r in payload['rows']])
        else:
            body = payload if isinstance(payload, str) else payload.get('text', canonical(payload))
        sources.append(text_source(PREFIXES[item['role']] + item['id'], body,
            kind='price' if item['kind'] == 'price' else 'document', metadata=dict(
                published_at=item['available_at'], source_ref=item['source_ref'],
                version_ref=item['version_ref'], original_id=item['id'],
                availability_basis=item['availability_basis'], precision=item['precision'])))
        if item['kind'] == 'price':
            import pandas as pd
            from market_agent.market_agent import MarketFeatureBuilder
            from integration_tools import market_indicator_sources
            sources[-1]['metadata']['citation_policy'] = 'observed_return_endpoints_v1'
            features = MarketFeatureBuilder().add_price_features(pd.DataFrame(json.loads(body)))
            sources.extend(market_indicator_sources(features, computation_scope='supplied historical price window only',
                provenance=dict(parent_source_id=sources[-1]['id'], input_sha256=sha(payload),
                    source_ref=item['source_ref'], version_ref=item['version_ref'],
                    available_at=item['available_at'], availability_basis=item['availability_basis'],
                    missing_inputs='Investor flows are absent; four flow indicators remain null. EMA warmup uses only supplied rows.')))
    return sources, excluded


async def run_domain_condition(packet, condition, generate, *, development=False, mock=False, generation=None,
                               prior_records=None):
    """New original-plan path; the frozen v2/ACL18 adapter below is preserved.

    Uses the exact production prompts, field contract, compression and integrator.
    A bounded generate transport must persist requests and enforce cost/retry limits.
    This function does not release gold labels or certify historical input eligibility.
    """
    from domain_reasoning import run_pipeline, VERSION, FORECAST_POLICY
    validate_packet(packet, development=development)
    sources, excluded = domain_sources(packet)
    task = f"{packet['company_code']} 기준일: {timestamp(packet['as_of']).astimezone(KST).date().isoformat()}, 1/7/30달력일"
    settings = generation or json.loads(PROTOCOL.with_name('contribution_protocol_v3.json').read_text(encoding='utf-8'))['generation']
    calls = []
    analyses = []
    async def ask(phase, system, payload, response_type):
        request = dict(model=settings['model_snapshot'], temperature=settings['temperature'], seed=settings['seed'],
            max_tokens=settings.get('final_token_limit' if phase.startswith('final') else 'initial_token_limit', 3000),
            messages=[dict(role='system', content=system), dict(role='user', content=canonical(payload))],
            response_format=dict(type='json_schema', json_schema=dict(name=phase, strict=True,
                                schema=response_type.model_json_schema())))
        call = dict(phase=phase, request=request, request_sha256=sha(request))
        calls.append(call)
        response = generate(deepcopy(request))
        call['response'] = response
        if (response.get('finish_reason') != 'stop' or response.get('refusal')
                or not isinstance(response.get('content'), str)):
            raise ValueError('Incomplete domain evaluation response')
        value = decode_json(response['content'])
        return value if phase.startswith('final') else response_type.model_validate(value).model_dump()
    result = dict(contract_version=VERSION, case_id=packet['id'], condition=condition,
                  original_input_sha256=sha(packet), effective_source_sha256=sha(sources),
                  excluded_derived_ids=excluded, calls=calls, analyses=analyses, predictive_evaluation=False,
                  execution='mock' if mock else 'injected_transport', historical_eligibility='not_certified')
    try:
        # Frozen evaluation plans must explicitly budget the optional extra call.
        repair_attempts = settings.get('semantic_repair_attempts', 0)
        if type(repair_attempts) is not int or repair_attempts not in (0, 1):
            raise ValueError('Semantic explanation repair allows only zero or one attempt')
        report = await run_pipeline(sources, task, ask, condition=condition, semantic_repair=repair_attempts == 1,
                                    forecast_policy=settings.get('forecast_policy', FORECAST_POLICY),
                                    prior_records=prior_records, emit=analyses.append)
        predictions = {}
        for h in HORIZONS:
            row = getattr(report.forecasts, f'd{h}')
            predictions[str(h)] = (dict(prediction='INVALID', reason='validation_failed') if row is None else
                dict(prediction='INVALID' if row.direction == 'ABSTAIN' else row.direction,
                     reason='abstained' if row.direction == 'ABSTAIN' else 'valid',
                     expected_return_pct=row.expected_return_pct))
        result.update(report=report.model_dump(), predictions=predictions,
                      failure='ValidationError' if len(report.forecast_errors) == len(HORIZONS) else None,
                      final_validation=final_validation(predictions, report.forecast_errors))
        if report.forecast_errors:
            result['failure_detail'] = canonical(report.forecast_errors)
    except Exception as exc:
        result.update(failure=type(exc).__name__, failure_detail=str(exc)[:1000], predictions=invalid('generation_or_validation_failed'))
    return result


def run_condition(packet, condition, generate, *, mock=False, development=False, final_token_limit=None, calendar=None):
    """generate(request) returns content, finish_reason and usage/cost receipts.

    The injected real transport must enforce its own HTTP call and monetary caps.
    No retry, retrieval, implicit resume or reuse is performed by this adapter.
    """
    validate_packet(packet, development=development)
    protocol_bytes = PROTOCOL.read_bytes()
    protocol = json.loads(protocol_bytes)
    if condition not in {c['id'] for c in protocol['conditions']}:
        raise ValueError('Unknown condition')
    settings = protocol['generation']
    if protocol.get('final_response_policy', {}).get('version') != FINAL_POLICY:
        raise ValueError('Unsupported final-response policy version')
    if type(settings['retries']) is not int or settings['retries'] != 0:
        raise ValueError('Frozen evaluation allows zero retries; change requires a new evaluation policy')
    if final_token_limit is not None and final_token_limit <= 0:
        raise ValueError('Positive final token cap required')
    started = time.perf_counter()
    effective, removed = without_news(packet) if condition == 'specialist_without_news_data' else (deepcopy(packet), [])
    full = model_packet(effective)
    result = dict(case_id=packet['id'], condition=condition, original_input_sha256=sha(packet),
                  effective_input_sha256=sha(full), removed_source_ids=removed, analyses=[], calls=[],
                  protocol_sha256=hashlib.sha256(protocol_bytes).hexdigest(),
                  retry_policy=dict(max_retries=0, attempts_per_phase=1, selection='first_attempt_only',
                                    transport_retries_verified=False),
                  raw_final=None, final=None, failure=None, predictions=invalid('not_run'))

    def ask(phase, system, payload, schema, tokens):
        request = dict(model=settings['model_snapshot'], temperature=settings['temperature'], seed=settings['seed'],
            max_tokens=tokens, messages=[{'role': 'system', 'content': system},
                                         {'role': 'user', 'content': canonical(payload)}],
            response_format={'type': 'json_schema', 'json_schema': {'name': phase, 'strict': True, 'schema': schema}})
        call = dict(phase=phase, attempt=1, request=request, request_sha256=sha(request), payload_sha256=sha(payload), state='started')
        result['calls'].append(call)
        start = time.perf_counter()
        try:
            response = generate(deepcopy(request))
            call['response'] = deepcopy(response)
            if phase == 'final' and isinstance(response, dict):
                result['raw_final'] = response.get('content')
            if (not isinstance(response, dict) or response.get('finish_reason') != 'stop'
                    or response.get('refusal') or not isinstance(response.get('content'), str)
                    or not response['content'].strip()):
                raise ValueError('Incomplete, refused or malformed transport response')
            call['state'] = 'success'
            return response['content']
        except Exception as exc:
            call.update(state='failed', error_type=type(exc).__name__)
            raise
        finally:
            call['elapsed_seconds'] = time.perf_counter() - start

    failure_reason = 'generation_failed'
    try:
        if not condition.startswith(('single_', 'generic_', 'specialist_')):
            if condition == 'arima':
                result['arima_audit'] = {}
                failure_reason = 'validation_failed'
                context = arima.prepare(packet, calendar, protocol.get('arima_policy'), result['arima_audit'])
                result['effective_input_sha256'] = result['arima_audit']['effective_input_sha256']
                failure_reason = 'generation_failed'
                fitted = arima.fit(context, result['arima_audit'])
            result['predictions'], result['forecasts'], errors = {}, {}, {}
            for h in map(str, HORIZONS):
                try:
                    if condition == 'arima':
                        endpoint = arima.target(context, int(h))
                        row, forecast = arima.forecast_row(fitted, endpoint)
                    else:
                        row, forecast = deterministic_row(packet, condition, int(h))
                except Exception as exc:
                    reason = 'validation_failed' if condition == 'arima' and isinstance(exc, ValueError) else 'generation_failed'
                    result['predictions'][h] = dict(prediction='INVALID', reason=reason)
                    errors[h] = [f'{type(exc).__name__}: {str(exc)[:2000]}']
                    continue
                try:
                    validate_deterministic_row(row, condition)
                except ValueError as exc:
                    result['predictions'][h] = dict(prediction='INVALID', reason='validation_failed')
                    errors[h] = [str(exc)]
                    continue
                result['predictions'][h] = row
                if forecast is not None:
                    result['forecasts'][h] = forecast
            result['final_validation'] = final_validation(result['predictions'], errors)
        else:
            roles = [] if condition == 'single_llm' else [r for r in ROLES
                        if not (condition == 'specialist_without_news_role' and r == 'news')]
            for role in roles:
                part = model_packet(effective, role)
                failure_reason = 'generation_failed'
                raw = ask('analysis_' + role, analyst_prompt('generic' if condition == 'generic_panel' else role),
                          part, Analysis.model_json_schema(), settings['initial_token_limit'])
                failure_reason = 'malformed_report'
                try:
                    # Decode/schema errors and source/semantic rejection have distinct final reasons.
                    Analysis.model_validate(decode_json(raw), strict=True)
                    failure_reason = 'validation_failed'
                    analysis = validate_analysis(raw, {s['id'] for s in part['evidence']})
                except (ValueError, TypeError) as exc:
                    result['calls'][-1]['validation'] = dict(status='failed', reason=failure_reason,
                                                            error_type=type(exc).__name__)
                    raise
                result['calls'][-1]['validation'] = dict(status='complete')
                result['analyses'].append(dict(role=role, input_sha256=sha(part), analysis=analysis))
            result['analysis_attribution_checks'] = analysis_attribution_checks(effective, result['analyses'])
            excluded = {key: check['issues'] for key, check in result['analysis_attribution_checks'].items() if check['issues']}
            candidates = {f"{n['role']}:{h}":dict(primary_evidence_id=row['primary_evidence_id'], direction=row['direction'])
                          for n in result['analyses'] for h,row in n['analysis'].items() if f"{n['role']}:{h}" not in excluded}
            payload = dict(packet=full, independent_analyses=result['analyses'], hypothesis_ids=candidates,
                           excluded_hypotheses=excluded)
            rules = FINAL_RULES + ' hypothesis_ids에 실재하는 기간별 ID만 채택하고 그 primary_evidence_id를 source_ids에도 넣는다. '
            failure_reason = 'generation_failed'
            raw = ask('final', rules, payload, final_schema({s['id'] for s in full['evidence']}, result['analyses'], excluded), final_token_limit or settings['final_token_limit'])
            failure_reason = 'validation_failed'
            result.update(normalize_final(raw, {s['id'] for s in full['evidence']}, result['analyses'], effective))
            result['calls'][-1]['validation'] = deepcopy(result['final_validation'])
    except Exception as exc:
        result['failure'] = type(exc).__name__
        result['failure_detail'] = str(exc)[:2000]
        result['predictions'] = invalid(failure_reason)
        result['final_validation'] = final_validation(result['predictions'], {
            str(h): [f'{type(exc).__name__}: {str(exc)[:2000]}'] for h in HORIZONS})
    if result['final_validation']['status'] == 'failed' and result['failure'] is None:
        result['failure'] = 'FinalValidationFailed'
        result['failure_detail'] = canonical(result['final_validation']['errors'])[:2000]
    result['wall_seconds'] = time.perf_counter() - started
    response_of = lambda call: call['response'] if isinstance(call.get('response'), dict) else {}
    def transport_of(call):
        transport = response_of(call).get('transport', {})
        return transport if isinstance(transport, dict) and transport.get('policy_version') == 'maps_request_runner_v1' else {}

    blocked = [call for call in result['calls'] if transport_of(call).get('attempted') is False]
    reused = [call for call in result['calls'] if response_of(call).get('reused')]
    new_calls = [call for call in result['calls'] if call not in blocked and call not in reused]
    live_calls = [call for call in new_calls if not mock and transport_of(call).get('mode') != 'mock_http']
    simulated = [call for call in new_calls if transport_of(call).get('mode') == 'mock_http']
    result['retry_policy']['transport_retries_verified'] = bool(new_calls) and all(
        transport_of(call).get('retries_verified') is True
        and transport_of(call).get('sdk_max_retries') == 0 and transport_of(call).get('http_retries') == 0
        for call in result['calls'])
    result['api_duration_sum_seconds'] = sum(call['elapsed_seconds'] for call in live_calls)
    result['callback_duration_sum_seconds'] = sum(c['elapsed_seconds'] for c in result['calls'])
    receipts = [response_of(call) for call in live_calls]
    result['accounting'] = dict(generator='mock' if mock else 'injected_transport',
        callback_attempts=len(result['calls']), model_calls=len(live_calls), reused_calls=len(reused),
        blocked_requests=len(blocked), simulated_http_attempts=len(simulated),
        usage_complete=all(r.get('usage') is not None and r.get('transport', {}).get('cost_status') != 'unknown_reserved'
                           for r in receipts) if not mock else False,
        usage_receipts=[r.get('usage') for r in receipts],
        cost_usd=0 if mock or not receipts else (sum(r['cost_usd'] for r in receipts)
                  if all(r.get('cost_usd') is not None for r in receipts) else None),
        unknown_usage_calls=0 if mock else sum(r.get('usage') is None or r.get('transport', {}).get('cost_status') == 'unknown_reserved'
                                              for r in receipts))
    return result


def run_comparison(packet, generate, *, mock=False, development=False, conditions=None, calendar=None):
    validate_packet(packet, development=development)
    protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
    allowed = [c['id'] for c in protocol['conditions']]
    order = list(conditions) if conditions is not None else protocol['diagnostic_condition_ids']
    if not order or len(set(order)) != len(order) or not set(order) <= set(allowed):
        raise ValueError('Invalid condition selection')
    random.Random(f"{protocol['generation']['seed']}:{packet['id']}").shuffle(order)
    start = time.perf_counter()
    results = [run_condition(packet, name, generate, mock=mock, development=development, calendar=calendar) for name in order]
    by_id = {r['condition']: r for r in results}
    deltas = {}
    for pair in protocol['evaluation']['paired_deltas']:
        a, b = pair.split('-')
        if a not in by_id or b not in by_id:
            continue
        deltas[pair] = {str(h): dict(left=by_id[a]['predictions'][str(h)]['prediction'],
                                    right=by_id[b]['predictions'][str(h)]['prediction'],
                                    correctness_transition=None) for h in HORIZONS}
    return dict(case_id=packet['id'], validation_scope=('development_reconstruction_unknown_price_availability'
                if development else 'structural_only_not_historical_certification'),
                execution='mock' if mock else 'injected_transport', predictive_evaluation=False,
                protocol_sha256=hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
                concurrency=1, execution_order=order, wall_seconds=time.perf_counter()-start,
                results=results, paired_directions=deltas)


def mock_generate(request):
    """Positive plumbing control, not market predictions or model responses."""
    payload = json.loads(request['messages'][1]['content'])
    if request['response_format']['json_schema']['name'] == 'final':
        evidence = payload['packet']['evidence']
        prices = next(s['id'] for s in evidence if s['kind'] == 'price')
        # Always reserve judgment; a successful report need not invent a forecast.
        value = {'predictions': {str(h): dict(direction='ABSTAIN', source_ids=[prices], selected_hypotheses=[],
            observation='MOCK: 가격 입력 확인', hypothesis='MOCK: 추론 미실행',
            counter_condition='MOCK: 검사 전용', limitations='실제 모델 응답 아님') for h in HORIZONS}}
    else:
        value = {f'd{h}': dict(primary_evidence_id=None, supporting_evidence_ids=[], direction='판단 유보',
            mechanism='MOCK: 입력 분배 검사', counter_condition='MOCK: 검사 전용', missing='실제 모델 추론은 실행하지 않았다.') for h in HORIZONS}
    return dict(content=canonical(value), finish_reason='stop', usage=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--conditions', nargs='+', help='Explicit condition IDs; default is the legacy diagnostic suite')
    parser.add_argument('--calendar', type=Path, help='Pre-cutoff maps_calendar_v1 JSON; required for arima')
    args = parser.parse_args()
    packet = json.loads(args.input.read_text(encoding='utf-8'))
    calendar = json.loads(args.calendar.read_text(encoding='utf-8')) if args.calendar else None
    validate_packet(packet)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'input.json').write_text(canonical(packet), encoding='utf-8')
    if calendar is not None:
        (args.output / 'calendar.json').write_text(canonical(calendar), encoding='utf-8')
    result = run_comparison(packet, mock_generate, mock=True, conditions=args.conditions, calendar=calendar)
    # Ready for the standalone common scorer; no gold labels are read during prediction.
    (args.output / 'predictions.json').write_text(json.dumps(result['results'], ensure_ascii=False, indent=2,
                                                          allow_nan=False), encoding='utf-8')
    result['code_sha256'] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in
        [Path(__file__), ROOT/'benchmarks/arima.py', ROOT/'independent_reasoning.py', ROOT/'role_prompts.py',
         ROOT/'semiconductor_agent_design/app/forecast/price_forecast.py']}
    (args.output / 'results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    failures = sum(r['failure'] is not None for r in result['results'])
    partial_failures = sum(r['final_validation']['status'] == 'partial_failure' for r in result['results'])
    print(canonical(dict(conditions=len(result['results']), mock_callbacks=sum(len(r['calls']) for r in result['results']),
                         failures=failures, partial_failures=partial_failures, model_calls=0, cost_usd=0, predictive_evaluation=False)))
    if failures or partial_failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
