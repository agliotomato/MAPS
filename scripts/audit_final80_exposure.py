"""Inspect prior request date fields without emitting price values or forecasts."""
import argparse
from collections import defaultdict
from datetime import date, timedelta
import json
from pathlib import Path

from benchmarks import final80 as f
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.prepare_final80 import file_ref


def histories(request):
    for message in request.get('messages', []):
        try:
            payload = json.loads(message.get('content', ''))
        except (ValueError, TypeError):
            continue
        if not isinstance(payload, dict):
            continue
        for history in payload.get('price_history', []):
            dates = defaultdict(set)
            for row in history.get('rows', []):
                code = str(row.get('AssetCode', '')).zfill(6)
                day = str(row.get('Date', ''))[:10]
                if code in ('005930', '000660') and len(day) == 10 and 'Close' in row:
                    date.fromisoformat(day)
                    dates[code].add(day)
            for code, days in dates.items():
                yield dict(company_code=code, dates=sorted(days), source_id=history.get('source_id'),
                           context_as_of=payload.get('context', {}).get('as_of'), role=payload.get('role'))


def audit(output):
    readiness_path = ROOT/'outputs/final80_preparation_20261022_v2/readiness.json'
    readiness = read(readiness_path)
    candidates = readiness['calendar_session_candidates']
    proof = []
    inspected = []
    failures = []
    roots = [ROOT/'benchmarks/runs', ROOT/'outputs', ROOT.parent/'All_Agent/benchmarks/runs']
    for root in roots:
        for path in sorted(root.rglob('api_*_request.json')):
            try:
                request = read(path)
                found = list(histories(request))
            except (ValueError, OSError, UnicodeError, AttributeError) as exc:
                failures.append(dict(path=str(path), error=type(exc).__name__))
                continue
            inspected.append(file_ref(path))
            for history in found:
                overlap = sorted(set(history['dates']) & set(candidates))
                if not overlap:
                    continue
                journal_path = path.parent/'api_journal.json'
                receipt = None
                if journal_path.exists():
                    ident = int(path.stem.split('_')[1])
                    item = next((x for x in read(journal_path) if x.get('id') == ident), {})
                    receipt = {k:item.get(k) for k in ('id','model','status','http_status','started_at','finished_at')}
                proof.append(dict(request=file_ref(path), journal=file_ref(journal_path) if journal_path.exists() else None,
                    receipt=receipt, **history, candidate_dates=overlap,
                    evidence='Explicit Close-bearing price_history rows in archived outbound request; values suppressed'))
    delivered = [p for p in proof if p['receipt'] and p['receipt']['status']=='success' and p['receipt']['http_status']==200]
    exposed = sorted({d for p in delivered for d in p['candidate_dates']})
    by_code = {code:sorted({d for p in delivered if p['company_code']==code for d in p['candidate_dates']})
               for code in ('005930','000660')}
    provisional = readiness['provisional_dates']
    overlap_by_horizon = {}
    # Match candidate targets by calendar dates only; no closes/return labels are computed.
    holidays = {r['calnd_dd'] for r in read(Path(readiness['official_holiday_source']['path']))['block1']}
    for horizon in (1,7,30):
        count = 0
        for d in provisional:
            target = date.fromisoformat(d)+timedelta(days=horizon)
            while target.weekday()>=5 or target.isoformat() in holidays:
                target += timedelta(days=1)
            if any(target.isoformat() in p['dates'] for p in delivered if p['company_code']=='005930'):
                count += 1
        overlap_by_horizon[str(horizon)] = dict(samsung_target_dates_in_prior_requests=count,denominator=40,
            target_calendar='Preserved official holiday calendar; issuer-session confirmation still pending')
    try:
        f.select_dates(candidates, exposed, read(ROOT/'benchmarks/final80_protocol_v1.json'))
        selection_error = None
    except ValueError as exc:
        selection_error = str(exc)
    result = dict(status='blocked_current_protocol_no_unexposed_candidate_dates', reviewer_kind='ai',
        completed_checks=['prior_cases','source_exposure','outcome_exposure'],
        scope='Actual request price_history rows plus earlier case metadata; sufficient blocking evidence, not exhaustive all-source certification',
        sources=[file_ref(readiness_path),file_ref(ROOT/'benchmarks/final80_protocol_v1.json')]+[p['request'] for p in delivered]+[p['journal'] for p in delivered],
        scanned_request_files=len(inspected), parse_failures=failures,
        explicit_history_requests=len(proof), confirmed_successful_history_requests=len(delivered),
        prior_case_identity_matches=0, prior_source_dates_by_company=by_code,
        excluded_paired_dates=exposed, candidate_dates=len(candidates), remaining_eligible_dates=len(set(candidates)-set(exposed)),
        provisional_dates_affected=len(set(provisional)&set(exposed)), required_dates=40,
        target_overlap=overlap_by_horizon, selection_error=selection_error,
        decision='Do not freeze this period as a previously unexposed evaluation under the adopted exclusion rule. Preserve provisional dates; no silent substitution.',
        distinction='Source prices were used in earlier October development requests. This is not proof of training contamination, tuning against these exact case labels, or forecast leakage in a yet-unrun evaluation.',
        incidental_exposure=file_ref(ROOT/'outputs/final80_preparation_20261022_v2/source_discovery.json'),
        price_values_emitted=False, target_returns_computed=False, new_gold_files_opened=0,
        new_model_api_calls=0, new_model_cost_usd='0', human_reviews=0,
        evidence=proof)
    output.mkdir(parents=True,exist_ok=False)
    save(output/'exposure_review.json', result)
    save(output/'scanned_files.json', inspected)
    save(output/'code_reference.json',file_ref(Path(__file__)))
    print(json.dumps({k:result[k] for k in ('status','scanned_request_files','confirmed_successful_history_requests',
        'candidate_dates','remaining_eligible_dates','provisional_dates_affected','target_overlap','selection_error')},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    audit(parser.parse_args().output)
