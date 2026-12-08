"""Audit preserved failures and run the preselected Samsung case once through A/B/C."""
import argparse
import asyncio
from decimal import Decimal
from pathlib import Path

from benchmarks import contribution as c, price_labels, score_forecasts
from benchmarks.request_runner import RequestRunner, PRICING_4O, reservation
from domain_reasoning import prepare as prepare_domain, field_payload, validate_analysis
from scripts.diagnose_direction_collapse import load_key
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.release_retrospective_gold import INPUT, CONDITIONS, ref
from scripts.run_retrospective_evaluation import check_ref, ledger_opening, GOLD

CASE = 'MAPS-V2-20251103-005930'
OLD = ROOT/'benchmarks/runs/retrospective_full40_live_20261019_v1'
CODE = ['domain_reasoning.py', 'role_prompts.py', 'financial_claims.py', 'independent_reasoning.py',
        'integration_tools.py', 'market_agent/market_agent.py', 'benchmarks/contribution.py',
        'benchmarks/request_runner.py', 'scripts/check_direction_fix.py', 'tests/test_domain_reasoning.py']


def audit_failures(manifest):
    cases = {v['id']:v for v in manifest['cases']}
    rows = []
    for result in read(OLD/'predictions.json'):
        if not result['failure']:
            continue
        packet = read(check_ref(cases[result['case_id']]['packet']))
        sources, _ = c.domain_sources(packet)
        task = f"{packet['company_code']} 기준일: {packet['as_of'][:10]}, 1/7/30달력일"
        _, items, _ = prepare_domain(sources, task)
        call = result['calls'][-1]
        role = call['phase'].removeprefix('analysis_')
        value = c.decode_json(call['response']['content'])
        withheld, error = [], None
        try:
            revised = validate_analysis(value, items, role, sources, task, withheld=withheld).model_dump()
        except ValueError as exc:
            error, revised = str(exc), None
        rows.append(dict(case_id=result['case_id'], condition=result['condition'], role=role,
            original_failure=result.get('failure_detail'), original=value, accepted=revised,
            withheld_findings=withheld, remaining_error=error))
    return dict(scope='offline replay of 21 stopped analysis responses; no new predictions or restored workflow scores',
                responses=len(rows), accepted_without_quarantine=sum(not r['withheld_findings'] and not r['remaining_error'] for r in rows),
                responses_with_quarantine=sum(bool(r['withheld_findings']) for r in rows),
                quarantined_findings=sum(len(r['withheld_findings']) for r in rows),
                remaining_errors=sum(r['remaining_error'] is not None for r in rows), cases=rows)


def prepare(output, previous_ledger):
    manifest = read(INPUT)
    case = next(r for r in manifest['cases'] if r['id'] == CASE)
    packet = read(check_ref(case['packet']))
    check_ref(case['calendar'])
    c.validate_packet(packet, development=True)
    sources, excluded = c.domain_sources(packet)
    context, items, blocked = prepare_domain(sources, f"005930 기준일: {packet['as_of'][:10]}, 1/7/30달력일")
    role_hashes = {role:c.sha(field_payload(context, items, blocked, role)) for role in c.ROLES}
    if c.sha(packet) != case['input_sha256'] or c.sha(sources) != case['effective_source_sha256'] or role_hashes != case['role_input_sha256']:
        raise ValueError('Samsung data transfer differs from frozen input')
    prior = previous_ledger.resolve()
    opening = Decimal(read(prior)['accounted_usd'])
    cap = opening + 11 * reservation(3000, PRICING_4O)
    plan = dict(version='samsung_direction_fix_v1', execution_enabled=True, case_id=CASE,
        scope='one exposed development case; retrospective reconstruction, not a new performance benchmark',
        untouched_holdout=False, human_reviews=0, strict_point_in_time_eligible=False,
        cases=dict(company_date_packets=1, eligible_packets=1), max_requests=11,
        generation=dict(model_snapshot=PRICING_4O['model'], temperature=0, seed=20260929, retries=0,
            initial_token_limit=3000, final_token_limit=3000, monetary_budget=str(cap)),
        opening_accounted_usd=str(opening), previous_ledger=ref(prior), packet=case['packet'], gold=ref(GOLD),
        execution_order=CONDITIONS, fresh_analyses=True, reuse_prior_model_responses=False,
        selection='First chronological Samsung case, selected in synthetic control plan before responses',
        code=[ref(ROOT/p) for p in CODE], expected_workflows=3, expected_calls=11,
        acceptance='Complete all three workflows, four fields in B/C, exact frozen input delivery, local sign/null/evidence checks. No required direction or score.')
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    save(output/'failure_replay.json', audit_failures(manifest))
    save(output/'input_audit.json', dict(packet_sha256=c.sha(packet), effective_source_sha256=c.sha(sources),
        original_payload_hashes_match=True, role_input_sha256=role_hashes,
        roles={role:field_payload(context, items, blocked, role) for role in c.ROLES},
        excluded_derived_ids=excluded, exclusions=blocked, historical_vintages_verified=False))
    print(c.canonical(dict(prepared=CASE, calls=11, output=str(output))))


async def execute(output):
    plan = read(output/'plan.json')
    for record in plan['code']:
        check_ref(record)
    for record in plan.get('comparison_baseline', []):
        check_ref(record)
    if ledger_opening(check_ref(plan['previous_ledger'])) != Decimal(plan['opening_accounted_usd']):
        raise ValueError('Opening ledger differs from frozen plan')
    packet = read(check_ref(plan['packet']))
    check_ref(plan['gold'])  # Byte hash only; outcomes are read after generation is frozen.
    load_key()
    runner = RequestRunner(output/'transport', max_requests=plan['max_requests'], max_cost_usd=plan['generation']['monetary_budget'],
        opening_accounted_usd=plan['opening_accounted_usd'], protocol_path=output/'plan.json', timeout_seconds=90)
    results = []
    try:
        for condition in plan['execution_order']:
            result = await c.run_domain_condition(packet, condition, runner, development=True, generation=plan['generation'])
            result['execution'] = 'retrospective_samsung_development_live'
            save(output/'results'/f'{condition}.json', result)
            results.append(result)
            print(c.canonical(dict(condition=condition, failure=result['failure'], predictions=result['predictions'])), flush=True)
        save(output/'predictions.json', results)
        save(output/'generation_complete.json', dict(predictions=ref(output/'predictions.json'),
            plan_sha256=sha_file(output/'plan.json'), gold_read=False, workflows=len(results)))
    finally:
        runner.close()
        save(output/'summary.json', dict(**runner.snapshot(), workflows=len(results),
            failures=sum(r['failure'] is not None for r in results),
            partial_failures=sum(r.get('final_validation', {}).get('status') == 'partial_failure' for r in results),
            invalid_horizons=sum(row['reason'] not in ('valid', 'abstained')
                for r in results for row in r['predictions'].values()), reused_model_responses=0))
    original = read(check_ref(plan['gold']))
    price_labels.validate_artifact(original)
    selected = [v for v in original['manifest']['cases'] if v['id'] == plan['case_id']]
    if len(selected) != 1:
        raise ValueError('Exactly one matching diagnostic case required')
    labels = price_labels.generate_labels(dict(conditions=CONDITIONS, cases=selected), original['reference'])
    save(output/'development_labels.json', labels)
    scores = score_forecasts.score_domain_run(labels['cases'], results, CONDITIONS)
    save(output/'scores.json', dict(scope='N=1 diagnostic only; not evidence of specialization superiority',
                                  original_gold=plan['gold'], scores=scores))
    print(c.canonical(runner.snapshot()), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--previous-ledger', type=Path,
        default=ROOT/'benchmarks/runs/direction_real_controls_20261019_v1/summary.json')
    args = parser.parse_args()
    asyncio.run(execute(args.output)) if args.execute else prepare(args.output, args.previous_ledger)
