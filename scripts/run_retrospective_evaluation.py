"""Prepare, rehearse or execute all 40 frozen cases under the original A/B/C pipeline.

One exclusive directory per run; no implicit retries, resume or earlier-response reuse.
Generation receives only frozen pre-cutoff packets. Gold is parsed after predictions
are durably frozen. A mock run exercises the same SDK transport without network access.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import random

import httpx
from benchmarks import contribution as c, price_labels, score_forecasts
from benchmarks.request_runner import RequestRunner, PRICING_4O, reservation, money
from domain_reasoning import prepare as domain_prepare, field_payload, FORECAST_POLICY
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.release_retrospective_gold import INPUT, CONDITIONS, ref

GOLD = ROOT/'outputs/retrospective_gold_20261019_v1/labels.json'
CODE = ['scripts/run_retrospective_evaluation.py', 'benchmarks/contribution.py',
    'benchmarks/request_runner.py', 'benchmarks/price_labels.py', 'benchmarks/score_forecasts.py',
    'domain_reasoning.py', 'evidence_contract.py', 'integration_tools.py',
    'market_agent/market_agent.py', 'role_prompts.py', 'financial_claims.py', 'independent_reasoning.py',
    'tests/test_domain_reasoning.py', 'tests/test_retrospective_execution.py',
    'scripts/summarize_retrospective_evaluation.py', 'scripts/compare_retrospective_evaluations.py']


def check_ref(record):
    path = ROOT/record['path']
    if sha_file(path) != record['sha256']:
        raise ValueError('Frozen file changed: '+record['path'])
    return path


def check_inputs(manifest):
    expected = read(ROOT/'benchmarks/contribution_protocol_v2.json')
    identity = {(x['company_code'], x['as_of'][:10]) for x in manifest['cases']}
    if len(manifest['cases']) != 40 or identity != {(code, day) for code in expected['companies'] for day in expected['cases']['analysis_dates']}:
        raise ValueError('Require the entire original 40-case cohort')
    packets = {}
    for case in manifest['cases']:
        packet = read(check_ref(case['packet']))
        check_ref(case['calendar'])
        c.validate_packet(packet, development=True)
        if packet['id'] in packets or (packet['id'], packet['company_code'], packet['as_of']) != tuple(case[k] for k in ('id','company_code','as_of')):
            raise ValueError('Duplicate or mismatched case identity')
        sources, excluded = c.domain_sources(packet)
        task = f"{packet['company_code']} 기준일: {packet['as_of'][:10]}, 1/7/30달력일"
        context, items, blocked = domain_prepare(sources, task)
        roles = {role:c.sha(field_payload(context, items, blocked, role)) for role in c.ROLES}
        if (c.sha(packet) != case['input_sha256'] or c.sha(sources) != case['effective_source_sha256']
                or excluded != case['excluded_derived_sources'] or roles != case['role_input_sha256']):
            raise ValueError('Frozen input/domain payload changed: '+case['id'])
        packets[case['id']] = packet
    return packets


def ledger_opening(path):
    ledger = read(path)
    opening = money(ledger['accounted_usd'])
    if (ledger.get('mode') != 'live' or opening != sum(money(ledger[k]) for k in
            ('opening_accounted_usd', 'known_usage_cost_usd', 'unknown_reserved_usd'))):
        raise ValueError('Previous live ledger balance is inconsistent')
    return opening


def prepare_run(output, previous_ledger):
    frozen = read(INPUT)
    check_inputs(frozen)
    labels = read(GOLD)
    price_labels.validate_artifact(labels)
    identity = [{k:case[k] for k in price_labels.IDENTITY} for case in frozen['cases']]
    if labels['manifest'] != dict(conditions=CONDITIONS, cases=identity):
        raise ValueError('Gold differs from frozen inputs/conditions')
    prior = read(check_ref(frozen['protocol']))
    opening = ledger_opening(previous_ledger)
    # Technical worst-case bound, not a new user spending restriction or expected bill.
    worst = 440 * reservation(3000, PRICING_4O)
    generation = dict(model_snapshot=prior['generation']['request_model'], temperature=0, seed=20260929,
        retries=0, initial_token_limit=3000, final_token_limit=3000, monetary_budget=str(opening+worst))
    order = [(case['id'], condition) for case in frozen['cases'] for condition in CONDITIONS]
    random.Random(generation['seed']).shuffle(order)
    baseline = ROOT/'benchmarks/runs/retrospective_full40_live_20261019_v2'
    plan = dict(version='maps_retrospective_full40_v3', forecast_policy=FORECAST_POLICY,
        status='ready_for_execution', execution_enabled=True,
        scope='user_authorized_retrospective_reconstruction', strict_point_in_time_eligible=False,
        untouched_holdout=False, human_reviews=0,
        authorization=dict(date_kst='2026-10-19', user_message='수정한 버전으로 40건 A/B/C 다시 돌려줘. 기간별 실패도 따로 집계하고, 이전 결과랑 정확도·유보율·변동폭 오차·비용까지 비교해서 전문 에이전트가 나아졌는지 확인해줘.',
            previous_monetary_cap_superseded=True),
        cases=dict(company_date_packets=40, eligible_packets=40, eligibility_scope='retrospective only',
                   strict_eligible_packets=0, date_clusters=20),
        primary_conditions=CONDITIONS, primary_horizon=7, generation=generation,
        max_requests=440, max_requests_per_case=11, expected_workflows=120, expected_predictions=360,
        opening_accounted_usd=str(opening), technical_run_bound_usd=str(worst), pricing=PRICING_4O,
        previous_ledger=ref(previous_ledger),
        comparison_baseline=[ref(baseline/name) for name in ('plan.json','predictions.json','scores.json','analysis.json')],
        comparison_policy='Same 40 exposed cases, input/gold/model/settings/order. Compare full denominator, abstention/failure, valid and common-valid MAE/RMSE, cost. New C vs new A/B uses unchanged primary statistics. Revision gains are descriptive development results.',
        cost_note='Usage estimate, not invoice; unknown charges remain reserved. Prior reserves carried in opening.',
        input_manifest=ref(INPUT), gold=ref(GOLD), gold_review=ref(GOLD.parent/'review.json'),
        statistics_protocol=ref(ROOT/'benchmarks/contribution_protocol_v2.json'),
        source_protocol=frozen['protocol'], code=[ref(ROOT/name) for name in CODE], execution_order=order,
        reuse_prior_model_responses=False, generation_before_scoring=True,
        recovery='No automatic retry/resume. Existing output is refused. Interrupted run keeps journal/results for manual reconciliation.',
        limitations=prior['input_policy'])
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    print(json.dumps(dict(status=plan['status'], cases=40, requests_max=440,
        technical_run_bound_usd=str(worst), model=generation['model_snapshot']),ensure_ascii=False))


def mock_http(request):
    from tests.test_domain_reasoning import fake_value
    wire = json.loads(request.content)
    phase = wire['response_format']['json_schema']['name']
    payload = json.loads(wire['messages'][1]['content'])
    content = json.dumps(fake_value(phase, payload), ensure_ascii=False)
    return httpx.Response(200, headers={'x-request-id':'mock-full40'}, json=dict(
        id='chatcmpl-mock-full40', object='chat.completion', created=0, model=wire['model'], service_tier='default',
        choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content=content))],
        usage=dict(prompt_tokens=1000,completion_tokens=100,total_tokens=1100,prompt_tokens_details=dict(cached_tokens=200))))


def score(output, plan):
    completion = read(output/'generation_complete.json')
    check_ref(completion['predictions'])
    if completion['plan_sha256'] != sha_file(output/'plan.json'):
        raise ValueError('Run plan changed')
    labels = read(check_ref(plan['gold']))
    results = read(output/'predictions.json')
    check_ref(plan['statistics_protocol'])
    scores = score_forecasts.score_labels(labels, results, with_statistics=True)
    scores['domain_direction_and_magnitude'] = score_forecasts.score_domain_run(labels['cases'], results, CONDITIONS)
    scores.update(scope='mock_pipeline_check' if completion['mock'] else 'retrospective_full40_comparison',
        strict_point_in_time_eligible=False, untouched_holdout=False, human_reviews=0)
    save(output/'scores.json', scores)
    return scores


async def run(plan_path, output, *, mock=False):
    plan = read(plan_path)
    if plan['status'] != 'ready_for_execution' or plan['scope'] != 'user_authorized_retrospective_reconstruction':
        raise ValueError('Released retrospective plan required')
    for reference in [*plan['code'], plan['source_protocol'], plan['statistics_protocol'], plan['gold_review'],
                      *plan.get('comparison_baseline', [])]:
        check_ref(reference)
    if 'previous_ledger' in plan:
        if ledger_opening(check_ref(plan['previous_ledger'])) != money(plan['opening_accounted_usd']):
            raise ValueError('Opening ledger differs from frozen plan')
    check_ref(plan['gold'])  # Hash only; no outcome parsing before generation.
    manifest = read(check_ref(plan['input_manifest']))
    packets = check_inputs(manifest)
    if (len(plan['execution_order']) != 120 or {tuple(v) for v in plan['execution_order']} !=
            {(case,condition) for case in packets for condition in CONDITIONS} or plan['max_requests'] != 440):
        raise ValueError('Full A/B/C execution schedule required')
    if not mock:
        from dotenv import dotenv_values
        key = os.environ.get('OPENAI_API_KEY') or dotenv_values(ROOT.parent/'All_Agent/.env').get('OPENAI_API_KEY')
        if not key:
            raise ValueError('Configured OPENAI_API_KEY missing')
        os.environ['OPENAI_API_KEY'] = key
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    runner = RequestRunner(output/'transport', max_requests=plan['max_requests'],
        max_cost_usd=plan['generation']['monetary_budget'], opening_accounted_usd=plan['opening_accounted_usd'],
        timeout_seconds=90, mock_handler=mock_http if mock else None, protocol_path=output/'plan.json')
    results = []
    try:
        for case_id, condition in plan['execution_order']:
            result = await c.run_domain_condition(packets[case_id], condition, runner, development=True,
                                                  mock=mock, generation=plan['generation'])
            result['execution'] = 'mock_http_full40' if mock else 'retrospective_live_full40'
            save(output/'results'/f'{case_id}__{condition}.json', result)
            results.append(result)
            print(f'[{len(results)}/120] {case_id} {condition} failure={result["failure"]}', flush=True)
        save(output/'predictions.json', results)
        save(output/'generation_complete.json', dict(predictions=ref(output/'predictions.json'),
            plan_sha256=sha_file(output/'plan.json'), workflows=len(results), mock=mock))
    finally:
        runner.close()
        summary = dict(runner.snapshot(), workflows_finished=len(results),
            workflow_failures=sum(r['failure'] is not None for r in results),
            failure_summary=score_forecasts.failure_summary(results),
            by_condition_failures={cond:score_forecasts.failure_summary([r for r in results if r['condition']==cond])
                                   for cond in CONDITIONS},
            new_predictions=0 if mock else len(results)*3, reused_model_responses=0,
            scope='mock_pipeline_check' if mock else plan['scope'])
        save(output/'summary.json', summary)
    score(output, plan)
    print(json.dumps(summary,ensure_ascii=False),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--mock', action='store_true')
    mode.add_argument('--execute', action='store_true')
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--previous-ledger', type=Path)
    args = parser.parse_args()
    if args.prepare:
        if not args.previous_ledger:
            parser.error('--previous-ledger is required for prepare; never reuse a stale opening balance')
        prepare_run(args.output.resolve(), args.previous_ledger.resolve())
    else:
        if not args.plan:
            parser.error('--plan is required for mock/execute')
        asyncio.run(run(args.plan.resolve(), args.output.resolve(), mock=args.mock))
