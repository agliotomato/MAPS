"""Offline 1/7/30 calendar-day golds from separately reviewed raw KRW closes.

No fetching, provider substitution, imputation or model calls. Review declarations
are checked for consistency, not authenticated. See docs/PRICE_LABELS_20261017.md.
"""
import argparse
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re

VERSION = 'maps_price_labels_v1'
HORIZONS = ('1', '7', '30')
KST = timezone(timedelta(hours=9))
IDENTITY = {'id', 'company_code', 'as_of', 'input_sha256'}
PROVENANCE = {'status', 'source_ref', 'version_ref'}
SHARE_ACTIONS = {'split', 'reverse_split', 'bonus_issue', 'stock_dividend'}


def sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def fields(value, required, optional=()):
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - required - set(optional):
        raise ValueError(f'Expected fields {sorted(required)}; optional {sorted(optional)}')


def day(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('Expected YYYY-MM-DD session date')
    return date.fromisoformat(value)


def positive(value):
    # Decimal parses source text; Fraction keeps even recurring share ratios exact.
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValueError('Price/share count must be decimal text or an integer, never a float')
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError('Invalid decimal price/share count') from exc
    if not number.is_finite() or number <= 0:
        raise ValueError('Price/share count must be positive and finite')
    return Fraction(number)


def exact(value):
    return dict(numerator=str(value.numerator), denominator=str(value.denominator))


def reviewed(value):
    if value.get('status') != 'verified' or any(
            not isinstance(value.get(k), str) or not value[k].strip() for k in ('source_ref', 'version_ref')):
        raise ValueError('Missing, disputed or unverified source/version; review required')


def covered(value, start, end):
    reviewed(value)
    if not day(value['coverage_start']) <= day(start) <= day(end) <= day(value['coverage_end']):
        raise ValueError('Review/calendar coverage does not cover the required interval')


def validate_manifest(manifest):
    fields(manifest, {'conditions', 'cases'})
    conditions, cases = manifest['conditions'], manifest['cases']
    if (not isinstance(conditions, list) or not conditions
            or any(not isinstance(c, str) or not c.strip() for c in conditions)
            or len(set(conditions)) != len(conditions) or not isinstance(cases, list) or not cases):
        raise ValueError('Freeze nonempty cases and unique conditions before labeling')
    ids, identities = set(), set()
    for case in cases:
        fields(case, IDENTITY)
        if not isinstance(case['id'], str) or not case['id'].strip() or case['id'] in ids:
            raise ValueError('Empty or duplicate manifest case ID')
        if case['company_code'] not in ('005930', '000660'):
            raise ValueError('Company outside the agreed universe')
        cutoff = datetime.fromisoformat(case['as_of'])
        if cutoff.utcoffset() is None:
            raise ValueError('Timezone-aware cutoff required')
        local = cutoff.astimezone(KST)
        identity = case['company_code'], local.isoformat()
        if (local.hour, local.minute, local.second, local.microsecond) != (9, 0, 0, 0) or identity in identities:
            raise ValueError('Require unique company/cutoff at 09:00 KST')
        if not isinstance(case['input_sha256'], str) or not re.fullmatch('[0-9a-f]{64}', case['input_sha256']):
            raise ValueError('Expected frozen model packet SHA-256')
        ids.add(case['id'])
        identities.add(identity)


def prepare(source):
    fields(source, {'currency', 'price_basis', 'calendar', 'closes', 'actions', 'trading_status'})
    if source['currency'] != 'KRW' or source['price_basis'] != 'raw_close':
        raise ValueError('Only raw, unadjusted KRW closes; adjusted/total-return series forbidden')
    calendar = source['calendar']
    fields(calendar, PROVENANCE | {'coverage_start', 'coverage_end', 'sessions'})
    covered(calendar, calendar['coverage_start'], calendar['coverage_end'])
    sessions = calendar['sessions']
    if (not isinstance(sessions, list) or not sessions or any(not isinstance(s, str) for s in sessions)
            or sessions != sorted(set(sessions))):
        raise ValueError('Calendar requires sorted, unique scheduled sessions')
    for s in sessions:
        covered(calendar, s, s)
    for name in ('actions', 'trading_status'):
        review = source[name]
        fields(review, PROVENANCE | {'coverage_start', 'coverage_end', 'events'})
        covered(review, review['coverage_start'], review['coverage_end'])
        if not isinstance(review['events'], list):
            raise ValueError('Explicit reviewed event list required, including an empty list')
        ids = set()
        for event in review['events']:
            required = {'id', 'effective_session', 'type'} if name == 'actions' else {
                'id', 'start_session', 'resumption_session'}
            fields(event, PROVENANCE | required, {'new_shares', 'old_shares'} if name == 'actions' else ())
            reviewed(event)
            if not isinstance(event['id'], str) or not event['id'].strip() or event['id'] in ids:
                raise ValueError('Empty or duplicate event ID')
            ids.add(event['id'])
            event_start = event.get('effective_session', event.get('start_session'))
            event_end = event.get('resumption_session', event_start)
            covered(review, event_start, event_end)
            if event_start not in sessions or event_end not in sessions:
                raise ValueError('Event effective/start/resumption date must be a declared session')
            if name == 'trading_status' and event_start >= event_end:
                raise ValueError('Suspension must end at a later documented resumption session')
    suspensions = sorted(source['trading_status']['events'], key=lambda e: e['start_session'])
    if any(a['resumption_session'] > b['start_session'] for a, b in zip(suspensions, suspensions[1:])):
        raise ValueError('Overlapping suspension records')
    suspended = {s: e['id'] for e in suspensions for s in sessions
                 if e['start_session'] <= s < e['resumption_session']}
    rows = {}
    if not isinstance(source['closes'], list):
        raise ValueError('Expected explicit close records')
    for row in source['closes']:
        fields(row, PROVENANCE | {'session', 'close'})
        s = row['session']
        if s not in sessions or s in rows or s in suspended:
            raise ValueError('Duplicate, nonsession or suspended-session close record')
        rows[s] = row
    return sessions, suspended, rows


def case_labels(case, source):
    sessions, suspended, rows = prepare(source)
    analysis = datetime.fromisoformat(case['as_of']).astimezone(KST).date().isoformat()
    if analysis not in sessions:
        raise ValueError('Analysis date must be a scheduled KRX session')
    prior = [s for s in sessions if s < analysis]
    base = next((s for s in reversed(prior) if s not in suspended), None)
    if base is None:
        raise ValueError('Calendar lacks a nonsuspended prior base session')

    def close(s):
        if s not in rows:
            raise ValueError(f'Missing close at {s}; no fill or provider substitution')
        reviewed(rows[s])
        return positive(rows[s]['close'])

    base_close = close(base)
    result = dict(case, label_status='ready', base_session=base, base_close_raw=deepcopy(rows[base]),
        base_skipped_sessions=[dict(session=s, suspension_id=suspended[s]) for s in prior if s > base],
        targets={})
    for h in HORIZONS:
        nominal = (day(analysis) + timedelta(days=int(h))).isoformat()
        scheduled = next((s for s in sessions if s >= nominal), None)
        endpoint = next((s for s in sessions if s >= nominal and s not in suspended), None)
        if scheduled is None or endpoint is None:
            raise ValueError(f'Calendar/resumption coverage cannot establish {h}-day endpoint')
        for name in ('calendar', 'actions', 'trading_status'):
            covered(source[name], base, endpoint)
        target_close = close(endpoint)
        factor, applied, cash = Fraction(1), [], []
        for event in source['actions']['events']:
            if not base < event['effective_session'] <= endpoint:
                continue  # Base close already reflects same-session actions.
            kind = event['type']
            if kind == 'cash_dividend':
                if {'new_shares', 'old_shares'} & event.keys():
                    raise ValueError('Cash dividends cannot supply share-adjustment factors')
                cash.append(event['id'])
                continue
            if kind not in SHARE_ACTIONS:
                raise ValueError(f'Unsupported/ambiguous corporate action {event["id"]}: {kind}')
            if not {'new_shares', 'old_shares'} <= event.keys():
                raise ValueError(f'Missing verified share ratio for {event["id"]}')
            ratio = positive(event['new_shares']) / positive(event['old_shares'])
            if (kind == 'reverse_split' and ratio >= 1) or (kind != 'reverse_split' and ratio <= 1):
                raise ValueError('Share ratio contradicts corporate-action type')
            factor *= ratio
            applied.append(event['id'])
        adjusted_base = base_close / factor
        result['targets'][h] = dict(nominal_date=nominal, scheduled_session=scheduled, session=endpoint,
            calendar_delay_days=(day(scheduled) - day(nominal)).days,
            suspension_delay_days=(day(endpoint) - day(scheduled)).days,
            skipped_sessions=[dict(session=s, suspension_id=suspended[s])
                              for s in sessions if scheduled <= s < endpoint],
            close_raw=deepcopy(rows[endpoint]), share_factor_new_per_old=exact(factor),
            adjusted_base_close=exact(adjusted_base), adjusted_target_close=exact(target_close),
            price_return=exact(target_close / adjusted_base - 1),
            applied_action_ids=applied, excluded_cash_dividend_ids=cash,
            gold='UP' if target_close > adjusted_base else 'NON_UP')
    return result


def generate_labels(manifest, reference):
    """Keep every frozen ID; any preparation error blocks the whole label artifact."""
    validate_manifest(manifest)
    fields(reference, {'version', 'data_kind', 'companies'})
    if (reference['version'] != 'maps_price_reference_v1'
            or reference['data_kind'] not in ('synthetic', 'official_krx')
            or not isinstance(reference['companies'], dict)
            or set(reference['companies']) - {'005930', '000660'}):
        raise ValueError('Unsupported price reference contract')
    cases, errors = [], []
    case_ids = [c['id'] for c in manifest['cases']]
    for case in manifest['cases']:
        try:
            if case['company_code'] not in reference['companies']:
                raise ValueError('Missing company price reference')
            item = case_labels(case, reference['companies'][case['company_code']])
        except (ValueError, TypeError, KeyError) as exc:
            issue = dict(case_id=case['id'], error=f'{type(exc).__name__}: {exc}')
            errors.append(issue)
            item = dict(case, label_status='blocked', targets={}, errors=[issue['error']])
        item['price_label_audit'] = dict(version=VERSION, cohort_case_ids=case_ids,
            reference_sha256=sha(reference), case_sha256=sha(item))
        cases.append(item)
    return dict(version=VERSION, status='blocked' if errors else 'ready', conditions=deepcopy(manifest['conditions']),
        cases=cases, errors=errors, manifest=deepcopy(manifest), reference=deepcopy(reference),
        manifest_sha256=sha(manifest), reference_sha256=sha(reference),
        final_evaluation_eligible=False, provenance_authenticated=False)


def validate_cases(cases):
    """Direct score_run callers cannot drop blocked cases or alter generated golds silently."""
    if not any(isinstance(c, dict) and 'price_label_audit' in c for c in cases):
        return  # Preserve legacy hand-written diagnostic labels.
    if any(not isinstance(c, dict) or not isinstance(c.get('id'), str) for c in cases):
        raise ValueError('Generated reference cases require string IDs')
    ids = sorted(c['id'] for c in cases)
    reference_hash = cases[0].get('price_label_audit', {}).get('reference_sha256')
    for case in cases:
        audit = case.get('price_label_audit', {})
        if (case.get('label_status') != 'ready' or audit.get('version') != VERSION
                or not isinstance(audit.get('cohort_case_ids'), list)
                or any(not isinstance(i, str) for i in audit['cohort_case_ids'])
                or sorted(audit['cohort_case_ids']) != ids or audit.get('reference_sha256') != reference_hash
                or audit.get('case_sha256') != sha({k: v for k, v in case.items() if k != 'price_label_audit'})):
            raise ValueError('Generated price labels blocked, modified, mixed or cohort incomplete')


def validate_artifact(labels):
    if labels.get('version') != VERSION or labels.get('status') != 'ready' or labels.get('errors'):
        raise ValueError('Price label artifact is blocked or has an unsupported version')
    expected = generate_labels(labels['manifest'], labels['reference'])
    if labels != expected:
        raise ValueError('Price label artifact differs from recomputed frozen reference')
    validate_cases(labels['cases'])


def read_json(path):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError(f'Duplicate JSON key: {k}')
            result[k] = v
        return result

    def invalid(value):
        raise ValueError(f'Nonfinite JSON constant: {value}')
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique, parse_constant=invalid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    labels = generate_labels(read_json(args.manifest), read_json(args.reference))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(labels, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write('\n')
    print(json.dumps(dict(status=labels['status'], cases=len(labels['cases']),
                         blocked_cases=len(labels['errors']), output=str(args.output))))
    return int(labels['status'] != 'ready')


if __name__ == '__main__':
    raise SystemExit(main())
