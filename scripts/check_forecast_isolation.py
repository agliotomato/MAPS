"""Replay legacy sign failures without relabelling; rerun one Samsung case once."""
import argparse
import asyncio
import json
from pathlib import Path

from benchmarks import contribution as c
from benchmarks.request_runner import PRICING_4O, reservation
from domain_reasoning import prepare as domain_prepare, field_payload, validate_forecast, FORECAST_POLICY
from scripts.check_direction_fix import execute
from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import INPUT, CONDITIONS, ref
from scripts.run_retrospective_evaluation import CODE, GOLD, check_ref, ledger_opening

OLD = ROOT/'benchmarks/runs/retrospective_full40_live_20261019_v2'
CASE = 'MAPS-V2-20251202-005930'


def replay_failures():
    rows = []
    for result in read(OLD/'predictions.json'):
        if not result['failure']:
            continue
        call = result['calls'][-1]
        if call['phase'] != 'final':
            raise ValueError('Expected preserved final-stage failures')
        payload = json.loads(call['request']['messages'][1]['content'])
        raw = c.decode_json(call['response']['content'])
        periods = {}
        for h in (1, 7, 30):
            row = dict(raw[f'd{h}'])
            multiple = row['scale_multiple']
            scale = payload['context']['magnitude_reference'][str(h)]['std_return_pct']
            row['expected_return_pct'] = None if multiple is None else round(scale * multiple, 4)
            # Do not derive a new label from old conflicting numbers: keep the
            # original model direction, rejecting the same ambiguous rows.
            try:
                accepted = validate_forecast(row, payload, h).model_dump()
                periods[str(h)] = dict(status='retained', row=accepted)
            except (ValueError, TypeError, OverflowError) as exc:
                periods[str(h)] = dict(status='rejected', original=row, error=str(exc))
        rows.append(dict(case_id=result['case_id'], condition=result['condition'], periods=periods))
    return dict(scope='offline validation diagnostic only; no rewritten original predictions or scores',
        api_calls=0, cost_usd='0', original_direction_and_multiplier_preserved=True,
        workflows=len(rows), total_periods=3*len(rows),
        retained_periods=sum(p['status']=='retained' for r in rows for p in r['periods'].values()),
        rejected_periods=sum(p['status']=='rejected' for r in rows for p in r['periods'].values()), cases=rows)


def prepare(output, previous_ledger):
    manifest = read(INPUT)
    case = next(r for r in manifest['cases'] if r['id'] == CASE)
    packet = read(check_ref(case['packet']))
    check_ref(case['calendar'])
    c.validate_packet(packet, development=True)
    sources, excluded = c.domain_sources(packet)
    context, items, blocked = domain_prepare(sources, f"005930 기준일: {packet['as_of'][:10]}, 1/7/30달력일")
    roles = {role:field_payload(context, items, blocked, role) for role in c.ROLES}
    hashes = {role:c.sha(value) for role,value in roles.items()}
    if (c.sha(packet) != case['input_sha256'] or c.sha(sources) != case['effective_source_sha256']
            or hashes != case['role_input_sha256'] or excluded != case['excluded_derived_sources']):
        raise ValueError('Data transfer differs from frozen input')
    replay = replay_failures()
    if (replay['workflows'], replay['retained_periods'], replay['rejected_periods']) != (11,16,17):
        raise ValueError('Legacy replay differs from the recorded failure audit')
    opening = ledger_opening(previous_ledger)
    bound = 11 * reservation(3000, PRICING_4O)
    code = list(dict.fromkeys([*CODE, 'scripts/check_forecast_isolation.py', 'scripts/check_direction_fix.py']))
    plan = dict(version='samsung_sign_isolation_v1', forecast_policy=FORECAST_POLICY, execution_enabled=True,
        case_id=CASE, scope='one exposed retrospective diagnostic; no specialization superiority claim',
        untouched_holdout=False, strict_point_in_time_eligible=False, human_reviews=0,
        cases=dict(company_date_packets=1, eligible_packets=1), max_requests=11,
        generation=dict(model_snapshot=PRICING_4O['model'], temperature=0, seed=20260929, retries=0,
            initial_token_limit=3000, final_token_limit=3000, monetary_budget=str(opening+bound)),
        opening_accounted_usd=str(opening), previous_ledger=ref(previous_ledger), pricing=PRICING_4O,
        technical_run_bound_usd=str(bound), packet=case['packet'], gold=ref(GOLD), input_manifest=ref(INPUT),
        comparison_baseline=[ref(OLD/name) for name in ('plan.json','predictions.json','scores.json','analysis.json')],
        code=[ref(ROOT/p) for p in code], execution_order=CONDITIONS, expected_workflows=3, expected_calls=11,
        selection='First chronological Samsung case with both B and C sign failures; chosen by failure audit, not prediction score',
        fresh_analyses=True, reuse_prior_model_responses=False, generation_before_scoring=True,
        acceptance='Fresh A/B/C, four fields in B/C, frozen data parity, sign derived from signed scalar; local errors isolated. No required direction or accuracy.')
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    save(output/'failure_replay.json', replay)
    save(output/'input_audit.json', dict(packet_sha256=c.sha(packet), effective_source_sha256=c.sha(sources),
        original_payload_hashes_match=True, role_input_sha256=hashes, roles=roles,
        excluded_derived_ids=excluded, exclusions=blocked, historical_vintages_verified=False))
    print(c.canonical(dict(prepared=CASE, calls=11, replay_retained=16, replay_rejected=17, output=str(output))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--previous-ledger', type=Path, default=OLD/'summary.json')
    args = parser.parse_args()
    asyncio.run(execute(args.output)) if args.execute else prepare(args.output, args.previous_ledger)
