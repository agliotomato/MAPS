"""One preselected historical development case: real A/B/C then provisional scoring.

Preserves the closed main-evaluation gates. Prices for scoring are opened only
after immutable predictions exist. Unverified vintages/actions remain unverified.
"""
import argparse
import asyncio
from copy import deepcopy
import csv
from decimal import Decimal
import importlib.util
import json
import os
from pathlib import Path
import random
import sys

from benchmarks import contribution as c
from benchmarks.score_forecasts import metrics, return_metrics
from scripts.prepare_historical_development import ROOT, CROSSWALK, read, save, sha_file

CONDITIONS = ('single_llm', 'generic_panel', 'specialist_panel')
CASE_ID = 'MAPS-V2-20251103-005930'  # Frozen before reading this run's responses/outcomes.
SHARED_CAP = Decimal('15.48615315')


def provisional_score(folder, price_path, expected_price_sha256):
    """Development-only raw-close check; never emits verified main gold artifacts."""
    plan = read(folder/'plan.json')
    generation = read(folder/'generation_complete.json')
    if sha_file(folder/'predictions.json') != generation['predictions_sha256']:
        raise ValueError('Predictions changed after freezing')
    packet, calendar = read(folder/'input.json'), read(folder/'calendar.json')
    results = read(folder/'predictions.json')
    if (c.sha(packet) != plan['input_sha256'] or sha_file(folder/'calendar.json') != plan['calendar_sha256']
            or len(results) != len(CONDITIONS) or {r['condition'] for r in results} != set(CONDITIONS)
            or any(r['case_id'] != packet['id'] or r['original_input_sha256'] != c.sha(packet) for r in results)):
        raise ValueError('Frozen input/result alignment mismatch')
    anchor = c.timestamp(packet['as_of']).date()
    from datetime import timedelta
    base = max(d for d in calendar['sessions'] if d < anchor.isoformat())
    targets = {str(h):next(d for d in calendar['sessions'] if d >= (anchor+timedelta(days=h)).isoformat())
               for h in c.HORIZONS}
    if sha_file(price_path) != expected_price_sha256:
        raise ValueError('Separate scoring price file hash mismatch')
    closes = {}
    with price_path.open(encoding='cp949', newline='') as handle:
        for row in csv.DictReader(handle):
            day = row['일자'].replace('/', '-')
            if day in {base, *targets.values()}:
                if day in closes:
                    raise ValueError('Duplicate endpoint price')
                closes[day] = int(row['종가'])
    if set(closes) != {base, *targets.values()} or any(x <= 0 for x in closes.values()):
        raise ValueError('Missing/nonpositive raw endpoint')
    input_prices = next(s['payload']['rows'] for s in packet['evidence'] if s['kind'] == 'price')
    if input_prices[-1]['trade_date'] != base or input_prices[-1]['close'] != closes[base]:
        raise ValueError('Input base and scoring base differ')
    observed = {h:dict(target_session=d, target_raw_close=closes[d],
                      raw_return_pct=100*(closes[d]/closes[base]-1)) for h,d in targets.items()}
    scores = {r['condition']:{h:dict(
        direction=metrics(['UP' if v['raw_return_pct'] > 0 else 'NON_UP'], [r['predictions'][h]]),
        magnitude=return_metrics([v['raw_return_pct']], [r['predictions'][h]]))
        for h,v in observed.items()} for r in results}
    value = dict(status='provisional_development_score_not_main_evaluation', n_cases=1,
        case_id=packet['id'], eligible=False, main_gold_released=False,
        price_source=str(price_path), price_sha256=expected_price_sha256,
        predictions_sha256=generation['predictions_sha256'], input_sha256=c.sha(packet),
        base_session=base, base_raw_close=closes[base], observed=observed, scores=scores,
        limitations=['Retrospective preserved raw closes; first publication/vintages unverified',
                    'Corporate actions and issuer trading status not certified; raw-close diagnostic only',
                    'One previously exposed development case cannot establish predictive superiority',
                    'MCC is undefined for one case; do not pool three horizons as independent samples'])
    save(folder/'provisional_scores.json', value)
    return value


async def run(output, preparation, opening, budget, reuse_analyses_from=None):
    if not opening.is_finite() or not budget.is_finite() or not 0 < budget <= 1 or not 0 <= opening < SHARED_CAP:
        raise ValueError('Finite shared ledger and at most USD 1 per development case required')
    cap = min(budget, SHARED_CAP-opening)
    manifest = read(preparation/'manifest.json')
    case = next(x for x in manifest['cases'] if x['id'] == CASE_ID)
    packet, calendar = read(case['packet_path']), read(case['calendar_path'])
    if c.sha(packet) != case['input_sha256'] or sha_file(case['calendar_path']) != case['calendar_sha256']:
        raise ValueError('Prepared case changed')
    c.validate_packet(packet, development=True)
    if not set(packet['limitations']) >= {'NOT_EVALUATION_ELIGIBLE','VINTAGE_UNVERIFIED','PRICE_AVAILABILITY_UNVERIFIED'}:
        raise ValueError('This command is for explicitly ineligible development cases only')
    protocol_path = ROOT/'benchmarks/contribution_protocol_v3.json'
    protocol = read(protocol_path)
    if protocol['execution_enabled'] or protocol['generation']['model_snapshot'] != 'gpt-4o':
        raise ValueError('Development policy changed; verify transport/model before execution')
    output.mkdir(parents=True, exist_ok=False)
    save(output/'input.json', packet)
    save(output/'calendar.json', calendar)
    order = list(CONDITIONS)
    random.Random(20260929).shuffle(order)
    api_cap = 3 if reuse_analyses_from else 11
    previous_results = {condition:read(reuse_analyses_from/(condition+'.json')) for condition in CONDITIONS} if reuse_analyses_from else {}
    if previous_results and any(r['original_input_sha256'] != c.sha(packet) for r in previous_results.values()):
        raise ValueError('Reused analyses have a different input packet')
    save(output/'plan.json', dict(scope='one-case-development-only', main_evaluation_enabled=False,
        case_selection='First frozen Samsung case selected before predictions/outcomes', case_id=CASE_ID,
        input_sha256=c.sha(packet), calendar_sha256=sha_file(output/'calendar.json'),
        preparation_manifest_sha256=sha_file(preparation/'manifest.json'),
        protocol_sha256=sha_file(protocol_path), execution_order=order, api_cap=api_cap,
        reused_analyses_from=str(reuse_analyses_from) if reuse_analyses_from else None,
        analysis_reuse_hashes={condition:sha_file(reuse_analyses_from/(condition+'.json')) for condition in previous_results},
        opening_accounted_usd=str(opening), case_cap_usd=str(cap), shared_cap_usd=str(SHARED_CAP),
        model='gpt-4o', expected_resolved_model=protocol['generation']['development_resolved_snapshot'],
        retries=0, generation_before_scoring=True,
        code_hashes={name:sha_file(ROOT/name) for name in ('benchmarks/contribution.py', 'domain_reasoning.py',
            'integration_tools.py','market_agent/market_agent.py','scripts/check_historical_development.py')}))
    # Reuse the existing diagnostic recorder without altering archived code.
    archive = ROOT.parent/'All_Agent'
    old_path = list(sys.path)
    spec = importlib.util.spec_from_file_location('historical_diagnostic_meter', archive/'benchmarks/run_real_production.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.path[:] = old_path
    meter = module.Meter(output, max_calls=api_cap, budget_usd=float(cap))
    meter.install()
    from dotenv import dotenv_values
    from openai import OpenAI
    key = dotenv_values(archive/'.env').get('OPENAI_API_KEY')
    if not key:
        raise ValueError('Configured API key missing')
    client = OpenAI(api_key=key, max_retries=0, timeout=90)
    def generate(request):
        response = client.chat.completions.create(**request)
        if response.model != protocol['generation']['development_resolved_snapshot']:
            raise ValueError('Resolved model changed; stop this condition')
        message = response.choices[0].message
        return dict(content=message.content, refusal=message.refusal,
                    finish_reason=response.choices[0].finish_reason, model=response.model,
                    usage=response.usage.model_dump() if response.usage else None)
    results = []
    try:
        for condition in order:
            def dispatch(request):
                phase=request['response_format']['json_schema']['name']
                if previous_results:
                    old=next(call for call in previous_results[condition]['calls'] if call['phase']==phase)
                    if request['messages'][1]['content'] != old['request']['messages'][1]['content']:
                        raise ValueError('Saved response context differs')
                    if phase!='final':
                        return dict(deepcopy(old['response']),reused_from=str(reuse_analyses_from))
                return generate(request)
            result = await c.run_domain_condition(packet, condition, dispatch, development=True)
            if previous_results:
                result['execution']='live_final_with_saved_analyses_after_outcome_exposure'
                for call in result['calls']:
                    call['transport']='saved_response' if call['phase']!='final' else 'real_api'
            save(output/(condition+'.json'), result)
            results.append(result)
            print('[CONDITION]',condition,'failure='+str(result['failure']),flush=True)
        save(output/'predictions.json', results)
        save(output/'generation_complete.json', dict(predictions_sha256=sha_file(output/'predictions.json'),
            input_sha256=c.sha(packet), condition_count=len(results)))
    finally:
        client.close()
        known = sum(Decimal(str(row.get('cost_usd',0))) for row in meter.rows)
        held = sum(Decimal(str(row['reserved_usd'])) for row in meter.rows if 'cost_usd' not in row)
        save(output/'summary.json', dict(scope='one-case-development-only', actual_api_calls=len(meter.rows),
            successful_http=sum(row.get('http_status')==200 for row in meter.rows),
            failed_http_or_transport=sum(row.get('status')=='error' for row in meter.rows),
            conditions_finished=len(results), condition_failures=sum(r['failure'] is not None for r in results),
            cost_usd=float(known), unresolved_reserved_usd=float(held),
            opening_accounted_usd=str(opening), closing_accounted_usd=str(opening+known+held),
            case_cap_usd=str(cap), main_evaluation_executed=False, model_analyses_reused=8 if previous_results else 0,
            source_packet_reused_across_conditions=True, sdk_retries=0))
    # Scoring references and target closes are deliberately loaded after generation.
    mapping = read(CROSSWALK)
    source = next(s for s in mapping['price_sources'] if s['code'] == packet['company_code'])
    path = ROOT/source['file_ref']
    inventory = next(x for x in mapping['file_inventory'] if Path(x['path']) == path)
    provisional_score(output,path,inventory['observed_sha256'])
    print('SUMMARY',json.dumps(read(output/'summary.json')),flush=True)


async def replay_saved(output, previous):
    """Recheck all saved responses under code arithmetic; no new model inference.

    This is explicitly post-outcome development, not a replacement benchmark run.
    """
    prior_plan = read(previous/'plan.json')
    packet = read(previous/'input.json')
    if c.sha(packet) != prior_plan['input_sha256']:
        raise ValueError('Original input changed')
    output.mkdir(parents=True,exist_ok=False)
    save(output/'input.json',packet)
    save(output/'calendar.json',read(previous/'calendar.json'))
    save(output/'plan.json',dict(prior_plan,mode='saved-response-replay-after-outcome-exposure',
        previous_run=str(previous),new_api_cap=0,
        calendar_sha256=sha_file(output/'calendar.json'),
        code_revision='Final wire omits expected_return_pct; shared code calculates it from unchanged model multiplier',
        original_artifacts={p.name:sha_file(p) for p in previous.glob('*.json')}))
    results=[]
    for condition in prior_plan['execution_order']:
        old=read(previous/(condition+'.json'))
        old_calls={call['phase']:call for call in old['calls']}
        def generate(request):
            phase=request['response_format']['json_schema']['name']
            call=old_calls[phase]
            if request['messages'][1]['content'] != call['request']['messages'][1]['content']:
                raise ValueError('Replay input differs from original; no response reuse allowed')
            response=deepcopy(call['response'])
            if phase=='final':
                value=json.loads(response['content'])
                for row in value.values():
                    row.pop('expected_return_pct')
                response['content']=json.dumps(value,ensure_ascii=False)
            return response
        result=await c.run_domain_condition(packet,condition,generate,development=True)
        result['execution']='saved_response_replay_after_outcome_exposure'
        result['new_model_calls']=0
        result['original_result_sha256']=sha_file(previous/(condition+'.json'))
        for call in result['calls']:
            call['transport']='not_sent; prior model response reused with explicit final-field migration'
        results.append(result)
        save(output/(condition+'.json'),result)
    save(output/'predictions.json',results)
    save(output/'generation_complete.json',dict(predictions_sha256=sha_file(output/'predictions.json'),
        mode='offline_replay',new_model_calls=0))
    mapping=read(CROSSWALK)
    source=next(s for s in mapping['price_sources'] if s['code']==packet['company_code'])
    path=ROOT/source['file_ref']
    inventory=next(x for x in mapping['file_inventory'] if Path(x['path'])==path)
    provisional_score(output,path,inventory['observed_sha256'])
    summary=dict(mode='saved_response_replay_after_outcome_exposure',actual_api_calls=0,cost_usd=0,
        reused_model_responses=sum(len(r['calls']) for r in results),
        conditions_finished=len(results),condition_failures=sum(r['failure'] is not None for r in results),
        original_benchmark_replaced=False,main_evaluation_executed=False)
    save(output/'summary.json',summary)
    print(json.dumps(summary),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preparation',type=Path)
    parser.add_argument('--replay-from',type=Path,help='Offline migration of all saved responses; no API calls')
    parser.add_argument('--reuse-analyses-from',type=Path,help='Reuse matching analyst responses and make only three fresh final API calls')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--opening-accounted-usd',type=Decimal)
    parser.add_argument('--run-budget-usd',default=Decimal('1'),type=Decimal)
    args=parser.parse_args()
    if args.replay_from:
        if args.execute:
            parser.error('Offline replay must not include --execute')
        asyncio.run(replay_saved(args.output.resolve(),args.replay_from.resolve()))
        raise SystemExit(0)
    if not args.execute or not args.preparation or args.opening_accounted_usd is None:
        parser.error('Explicit --execute required for the real one-case diagnostic')
    asyncio.run(run(args.output.resolve(),args.preparation.resolve(),args.opening_accounted_usd,args.run_budget_usd,
                    args.reuse_analyses_from.resolve() if args.reuse_analyses_from else None))
