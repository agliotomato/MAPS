"""Fresh latest-policy full40 inference, with three independently bounded journals.

Each transport retains serial ownership. Shard budgets sum to the main budget;
only the aggregate ledger carries the prior balance. No implicit retry or reuse.
"""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal, ROUND_DOWN
import json
from pathlib import Path
import shutil

from benchmarks import contribution as c, score_forecasts as sf, price_labels
from benchmarks.request_runner import RequestRunner, PRICING_4O, reservation, money
from benchmarks.magnitude_calibration import PROTOCOL as CALIBRATION_PROTOCOL
from domain_reasoning import prepare as domain_prepare, field_payload, FORECAST_POLICY, SEMANTIC_POLICY
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.release_retrospective_gold import INPUT, CONDITIONS, ref
from scripts.run_retrospective_evaluation import (GOLD, CODE, check_ref, check_inputs,
                                                ledger_opening, mock_http, score)
from scripts.diagnose_direction_collapse import load_key

BASELINE = ROOT/'benchmarks/runs/retrospective_full40_live_20261019_v3'
COMPARISON_BASELINE = ROOT/'benchmarks/runs/counter_condition_full40_live_20261020_v1'
PREVIOUS_LEDGER = ROOT/'benchmarks/runs/conflict_counter_live_20261021_v2/summary.json'
SHARDS = 3


def latest_manifest(original):
    updated = deepcopy(original)
    for entry in updated['cases']:
        packet = read(check_ref(entry['packet']))
        sources, excluded = c.domain_sources(packet)
        if (c.sha(packet) != entry['input_sha256'] or c.sha(sources) != entry['effective_source_sha256']
                or excluded != entry['excluded_derived_sources']):
            raise ValueError('Original raw or derived sources changed')
        task = f"{packet['company_code']} 기준일: {packet['as_of'][:10]}, 1/7/30달력일"
        context, items, blocked = domain_prepare(sources, task)
        entry['role_input_sha256'] = {role:c.sha(field_payload(context, items, blocked, role)) for role in c.ROLES}
    check_inputs(updated)
    return updated


def max_calls(order):
    return sum((1 if condition == 'single_llm' else 5) + 1 for _, condition in order)


def prepare(output, case_ids=None, previous_ledger=PREVIOUS_LEDGER, *, run_budget_usd=None,
            authorization=None, comparison_baseline=COMPARISON_BASELINE):
    old = read(BASELINE/'plan.json')
    manifest = latest_manifest(read(INPUT))
    opening = ledger_opening(previous_ledger)
    selected = set(case_ids) if case_ids else {x['id'] for x in manifest['cases']}
    if not selected or not selected <= {x['id'] for x in manifest['cases']}:
        raise ValueError('Unknown diagnostic case IDs')
    order = [pair for pair in old['execution_order'] if pair[0] in selected]
    smoke = len(selected) != 40
    count = max_calls(order)
    worst = count * reservation(6000, PRICING_4O)
    budget = worst if run_budget_usd is None else money(run_budget_usd)
    if not 0 < budget <= worst:
        raise ValueError('Run budget must be positive and no larger than the technical bound')
    authorized = bool(authorization and authorization.strip())
    comparison = [ref(comparison_baseline/name) for name in ('plan.json','predictions.json','scores.json','summary.json')]
    code = list(dict.fromkeys(CODE + ['scripts/run_latest_full40.py', 'tests/test_latest_full40.py',
        'benchmarks/magnitude_calibration.py', 'tests/test_magnitude_calibration.py',
        'scripts/diagnose_direction_collapse.py', 'scripts/prepare_historical_development.py',
        'scripts/release_retrospective_gold.py','scripts/compare_latest_full40.py',
        'scripts/compare_frozen_baselines_20261021.py',
        'tests/test_reference_role_contract.py','tests/test_market_reading.py']))
    output.mkdir(parents=True, exist_ok=False)
    save(output/'input_manifest.json', manifest)
    plan = dict(version='maps_latest_full40_v2', status='ready_for_execution' if authorized else 'pending_paid_authorization', execution_enabled=authorized,
        scope='retrospective_reconstruction', forecast_policy=FORECAST_POLICY, semantic_policy=SEMANTIC_POLICY,
        cases=dict(company_date_packets=len(selected), eligible_packets=len(selected), strict_eligible_packets=0,
                   date_clusters=len({x['as_of'][:10] for x in manifest['cases'] if x['id'] in selected})),
        diagnostic_case_ids=sorted(selected) if smoke else None,
        diagnostic_selection='Explicit case IDs frozen before generation; exposed development subset, not a random sample or untouched holdout.' if smoke else None,
        primary_conditions=CONDITIONS, primary_horizon=7, expected_workflows=len(order), expected_predictions=3*len(order),
        generation=dict(model_snapshot=PRICING_4O['model'],temperature=0,seed=20260929,retries=0,
            initial_token_limit=3000,final_token_limit=6000,semantic_repair_attempts=1,
            forecast_policy=FORECAST_POLICY,monetary_budget=str(opening+budget)),
        max_requests=count, opening_accounted_usd=str(opening), technical_run_bound_usd=str(worst),
        run_budget_usd=str(budget),
        previous_ledger=ref(previous_ledger), pricing=PRICING_4O, execution_order=order,
        shard_n=SHARDS, scheduling='Stable round-robin assignment of prior shuffled workflow order; serial within each shard, concurrent across three shards. Global wire interleaving/cache usage may differ.',
        input_manifest=ref(output/'input_manifest.json'), original_input_manifest=ref(INPUT),
        gold=ref(GOLD),gold_review=old['gold_review'],statistics_protocol=old['statistics_protocol'],
        source_protocol=old['source_protocol'],calibration_protocol=ref(CALIBRATION_PROTOCOL),
        calibration_baseline=ref(ROOT/'benchmarks/runs/magnitude_calibration_20261020_v2/evaluation.json'),
        comparison_baseline=comparison,
        code=[ref(ROOT/name) for name in code], reuse_prior_model_responses=False,generation_before_scoring=True,
        evaluation_layers=dict(primary_horizon=7,denominator_per_condition_horizon=40,
            numeric='Extract initial final-response numbers even when explanations are rejected; report accuracy, MCC, MAE/RMSE and numeric coverage.',
            explanation='Review original and repaired text against only contemporaneous sources. Separate correct, incorrect, unverifiable and unreviewed; automatic acceptance is not semantic ground truth.',
            acceptance='Report valid, abstained, failed and repaired counts; keep failures in all-case accuracy denominators.',
            review_boundary='Freeze responses and outcome-free explanation packet before scoring; never feed scoring labels into explanation review or repair.',
            calibration='No new fit or tuning after scoring; saved deterministic baselines only.',
            comparison='Latest saved full40 v15 versus current fresh generation; not an isolated explanation-only causal effect.'),
        untouched_holdout=False,historical_vintages_verified=False,human_reviews=0,
        authorization=authorization if authorized else None,
        comparison_limit='Same raw packets and cohort; compare frozen baseline generation settings explicitly. Policy, prompts and validation revisions are a bundled descriptive comparison, not a single-factor causal ablation or untouched holdout.',
        recovery='No automatic retries/resume. Preserve all shard journals on interruption; reconcile before any new run.')
    save(output/'plan.json', plan)
    for source in plan['code']+[plan['calibration_protocol']]:
        dest=output/'source_code'/source['path'];dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(check_ref(source),dest)
    print(c.canonical(dict(output=str(output),policy=FORECAST_POLICY,max_requests=count,
        opening=str(opening),run_budget=str(budget),technical_upper_bound=str(worst),raw_packets=len(selected),execution_enabled=authorized)))


def shard_budgets(plan):
    budget = money(plan['generation']['monetary_budget']) - money(plan['opening_accounted_usd'])
    caps = [max_calls(plan['execution_order'][i::plan['shard_n']]) for i in range(plan['shard_n'])]
    total = sum(caps)
    if not total or not 0 < budget <= total * reservation(6000, PRICING_4O):
        raise ValueError('Invalid aggregate run budget')
    if 'run_budget_usd' in plan and budget != money(plan['run_budget_usd']):
        raise ValueError('Declared run budget differs from aggregate cap')
    amounts = [(budget * cap / total).quantize(Decimal('.00000001'), rounding=ROUND_DOWN) for cap in caps]
    amounts[-1] += budget - sum(amounts)
    return amounts


def aggregate(summaries, plan, mock):
    known=sum(Decimal(s['known_usage_cost_usd']) for s in summaries)
    held=sum(Decimal(s['unknown_reserved_usd']) for s in summaries)
    opening=Decimal(plan['opening_accounted_usd'])
    return dict(mode='mock_http' if mock else 'live',
        actual_api_calls=sum(s['actual_api_calls'] for s in summaries),
        attempted_requests=sum(s['attempted_requests'] for s in summaries),
        blocked_requests=sum(s['blocked_requests'] for s in summaries),
        unknown_cost_requests=sum(s['unknown_cost_requests'] for s in summaries),
        opening_accounted_usd=str(opening),known_usage_cost_usd=str(known),unknown_reserved_usd=str(held),
        accounted_usd=str(opening+known+held),max_requests=plan['max_requests'],
        actual_api_cost_usd='0' if mock else str(known) if held==0 else None,
        cost_basis='usage_times_frozen_rates_not_provider_invoice',
        reused_model_responses=0,halted_reasons=[s['halted_reason'] for s in summaries if s['halted_reason']])


def execute(plan_path, output, mock=False):
    plan=read(plan_path)
    if not mock and plan.get('execution_enabled') is not True:
        raise ValueError('Paid execution is not authorized in this plan')
    for source in plan['code']+plan['comparison_baseline']+[plan[k] for k in ('input_manifest','original_input_manifest',
            'gold','gold_review','statistics_protocol','source_protocol','calibration_protocol','calibration_baseline','previous_ledger')]:
        check_ref(source)
    if plan['forecast_policy'] != FORECAST_POLICY or plan['semantic_policy'] != SEMANTIC_POLICY:
        raise ValueError('Policy drift')
    if ledger_opening(check_ref(plan['previous_ledger'])) != Decimal(plan['opening_accounted_usd']):
        raise ValueError('Ledger drift')
    packets=check_inputs(read(check_ref(plan['input_manifest'])))
    order=plan['execution_order']
    selected=set(plan.get('diagnostic_case_ids') or packets)
    if (not selected <= packets.keys() or len(order)!=3*len(selected)
            or len(order)!=plan['expected_workflows']
            or {tuple(x) for x in order}!={(cid,cond) for cid in selected for cond in CONDITIONS}
            or plan['max_requests']!=max_calls(order)):
        raise ValueError('Incomplete schedule or insufficient repair budget')
    budgets=shard_budgets(plan)
    if not mock:
        load_key()
    output.mkdir(parents=True,exist_ok=False)
    save(output/'plan.json',plan)
    for source in plan['code']+[plan['calibration_protocol']]:
        dest=output/'source_code'/source['path'];dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(check_ref(source),dest)
    slots=[]
    for i in range(plan['shard_n']):
        assigned=order[i::plan['shard_n']]
        slot=output/f'shard_{i+1}'
        shard_plan=deepcopy(plan)
        cap=max_calls(assigned)
        shard_plan.update(execution_order=assigned,max_requests=cap,opening_accounted_usd='0',
            parent_plan=ref(output/'plan.json'),ledger_scope='This transport only; aggregate carries the prior balance exactly once')
        shard_plan['generation']['monetary_budget']=str(budgets[i])
        save(slot/'plan.json',shard_plan)
        slots.append((slot,shard_plan))
    if sum(p['max_requests'] for _,p in slots)!=plan['max_requests']:
        raise ValueError('Shard budgets do not sum to main budget')

    def worker(slot, shard_plan):
        runner=RequestRunner(slot/'transport',max_requests=shard_plan['max_requests'],
            max_cost_usd=shard_plan['generation']['monetary_budget'],opening_accounted_usd='0',
            timeout_seconds=90,mock_handler=mock_http if mock else None,protocol_path=slot/'plan.json')
        rows=[]
        try:
            for cid,condition in shard_plan['execution_order']:
                result=asyncio.run(c.run_domain_condition(packets[cid],condition,runner,development=True,
                    mock=mock,generation=plan['generation']))
                result.update(execution='mock_latest_run' if mock else 'latest_live_diagnostic' if plan.get('diagnostic_case_ids') else 'latest_live_full40',transport_shard=slot.name)
                save(output/'results'/f'{cid}__{condition}.json',result)
                rows.append(result)
                print(f'{slot.name} [{len(rows)}/{len(shard_plan["execution_order"])}] {cid} {condition} failure={result["failure"]}',flush=True)
        finally:
            runner.close()
            save(slot/'summary.json',dict(runner.snapshot(),workflows_finished=len(rows)))
        return rows

    rows=[]
    try:
        with ThreadPoolExecutor(max_workers=plan['shard_n']) as pool:
            futures=[pool.submit(worker,*slot) for slot in slots]
            for future in futures:
                rows.extend(future.result())
        indexed={(r['case_id'],r['condition']):r for r in rows}
        rows=[indexed[tuple(pair)] for pair in order]
        save(output/'predictions.json',rows)
        save(output/'generation_complete.json',dict(predictions=ref(output/'predictions.json'),
            plan_sha256=sha_file(output/'plan.json'),workflows=len(rows),mock=mock))
    finally:
        summaries=[read(slot/'summary.json') for slot,_ in slots if (slot/'summary.json').exists()]
        summary=aggregate(summaries,plan,mock)
        summary.update(workflows_finished=len(list((output/'results').glob('*.json'))),
            shards_completed=len(summaries),scope=plan['scope'],shard_summaries=[ref(slot/'summary.json') for slot,_ in slots if (slot/'summary.json').exists()])
        if len(rows)==plan['expected_workflows']:
            summary.update(failure_summary=sf.failure_summary(rows),by_condition_failures={cond:sf.failure_summary(
                [r for r in rows if r['condition']==cond]) for cond in CONDITIONS})
        save(output/'summary.json',summary)
    if plan.get('diagnostic_case_ids'):
        original=read(check_ref(plan['gold']))
        price_labels.validate_artifact(original)
        cases=[x for x in original['manifest']['cases'] if x['id'] in selected]
        labels=price_labels.generate_labels(dict(conditions=CONDITIONS,cases=cases),original['reference'])
        save(output/'development_labels.json',labels)
        save(output/'scores.json',dict(scope='exposed_failure_diagnostics_not_full40',
            domain_direction_and_magnitude=sf.score_domain_run(labels['cases'],rows,CONDITIONS)))
    else:
        score(output,plan)
    print(c.canonical(summary),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',choices=['prepare','mock','execute'],required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--case-id',action='append')
    parser.add_argument('--previous-ledger',type=Path,default=PREVIOUS_LEDGER)
    parser.add_argument('--run-budget-usd',help='New usage plus unknown reservations; excludes the prior ledger balance')
    parser.add_argument('--authorization',help='Explicit human authorization for paid execution; omit for a disabled preview')
    parser.add_argument('--comparison-baseline',type=Path,default=COMPARISON_BASELINE)
    args=parser.parse_args()
    if args.phase=='prepare':prepare(args.output.resolve(),args.case_id,args.previous_ledger.resolve(),
        run_budget_usd=args.run_budget_usd,authorization=args.authorization,comparison_baseline=args.comparison_baseline.resolve())
    else:
        if args.plan is None:parser.error('--plan required')
        execute(args.plan.resolve(),args.output.resolve(),args.phase=='mock')
