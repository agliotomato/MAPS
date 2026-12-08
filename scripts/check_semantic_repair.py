"""Bounded live explanation repair of preserved Samsung responses, with exact replay."""
import argparse
import asyncio
from collections import Counter
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path

from benchmarks import contribution as c, score_forecasts as sf
from benchmarks.request_runner import RequestRunner, PRICING_4O, reservation, usage_cost
from domain_reasoning import normalize_forecasts, validate_forecast
from scripts.check_direction_fix import CODE
from scripts.diagnose_direction_collapse import load_key
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.release_retrospective_gold import CONDITIONS, ref
from scripts.run_retrospective_evaluation import check_ref, ledger_opening


def prepare(output, baseline, previous_ledger=None, completed=None):
    previous = read(baseline/'plan.json')
    results = read(baseline/'predictions.json')
    requested = {}
    revalidation = {}
    for result in results:
        call = next(v for v in result['calls'] if v['phase'] == 'final')
        payload = c.decode_json(call['request']['messages'][1]['content'])
        _, errors = normalize_forecasts(c.decode_json(call['response']['content']), payload)
        revalidation[result['condition']] = dict(stored_errors=result['report']['forecast_errors'],current_errors=errors)
        if errors:
            requested[result['condition']] = sorted(errors)
    assert requested and set(requested)<=set(CONDITIONS)
    carried = None
    if completed:
        carried = {r['condition']:r for r in read(completed/'predictions.json')}
        assert all(not carried[k]['failure'] and not carried[k]['report']['forecast_errors']
                   for k in CONDITIONS if k != 'single_llm')
        requested = {'single_llm': requested['single_llm']}
    ledger = previous_ledger or baseline/'summary.json'
    opening = ledger_opening(ledger)
    code = list(dict.fromkeys(CODE + ['scripts/check_semantic_repair.py','tests/test_domain_semantics.py','tests/test_consensus_rsi.py','tests/test_volatility_reference.py',
        'tests/test_market_reading.py','evidence_contract.py','benchmarks/score_forecasts.py']))
    plan = dict(version='samsung_explanation_repair_v1', execution_enabled=True,
        case_id=previous['case_id'], cases=previous['cases'], max_requests=len(requested),
        scope='Gold-exposed N=1 explanation-only repair; exact prior responses and any completed B/C outputs are explicitly reused.',
        untouched_holdout=False, human_reviews=0, strict_point_in_time_eligible=False,
        generation=dict(previous['generation'], semantic_repair_attempts=1,
            monetary_budget=str(opening + len(requested)*reservation(3000, PRICING_4O))),
        opening_accounted_usd=str(opening), previous_ledger=ref(ledger),
        packet=previous['packet'], labels=ref(baseline/'development_labels.json'),
        baseline_predictions=ref(baseline/'predictions.json'), requested_repairs=requested,
        revalidation=revalidation,
        completed_predictions=ref(completed/'predictions.json') if completed else None,
        expected_reused_responses=sum(
            len(carried[r['condition']]['calls']) if carried and r['condition'] not in requested else
            sum(call['phase']!='final_semantic_repair' for call in r['calls']) for r in results),
        execution_order=CONDITIONS, code=[ref(ROOT/p) for p in code],
        baseline_artifacts=[ref(baseline/p) for p in ('plan.json','predictions.json','scores.json','summary.json',
            'input_audit.json','generation_complete.json','transport/requests.jsonl')]+(
                [ref(completed/p) for p in ('predictions.json','summary.json','audit.json')] if completed else []),
        acceptance='One semantic repair per failing workflow, fixed multipliers/basis IDs, valid periods unchanged. No score target or retry-until-correct.')
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    print(c.canonical(dict(output=str(output), max_fresh_calls=len(requested), reused_responses=plan['expected_reused_responses'],
                           opening=str(opening))), flush=True)


async def execute(output):
    plan = read(output/'plan.json')
    for record in plan['code']+plan['baseline_artifacts']+[plan['packet'],plan['labels'],plan['previous_ledger']]:
        check_ref(record)
    assert str(ledger_opening(check_ref(plan['previous_ledger']))) == plan['opening_accounted_usd']
    old = {r['condition']:r for r in read(check_ref(plan['baseline_predictions']))}
    completed = ({r['condition']:r for r in read(check_ref(plan['completed_predictions']))}
                 if plan.get('completed_predictions') else {})
    packet = read(check_ref(plan['packet']))
    load_key()
    runner = RequestRunner(output/'transport', max_requests=plan['max_requests'],
        max_cost_usd=plan['generation']['monetary_budget'], opening_accounted_usd=plan['opening_accounted_usd'],
        protocol_path=output/'plan.json', timeout_seconds=90)
    results = []
    reused = 0
    try:
        for condition in plan['execution_order']:
            if completed and condition not in plan['requested_repairs']:
                result = deepcopy(completed[condition])
                for call in result['calls']:
                    call['response']['reused'] = True
                    call['response'].setdefault('reuse_origin',dict(artifact=plan['completed_predictions'],
                        condition=condition,phase=call['phase']))
                    call['response']['reuse_cost_usd'] = '0'
                    reused += 1
                result.update(execution='carried_completed_result_no_model_call',reused_from=plan['completed_predictions'])
                save(output/'results'/f'{condition}.json',result)
                results.append(result)
                continue
            original = {call['phase']:call for call in old[condition]['calls']}
            def generate(request):
                nonlocal reused
                phase = request['response_format']['json_schema']['name']
                if phase == 'final_semantic_repair':
                    return runner(deepcopy(request))
                source = original[phase]
                if request != source['request']:
                    raise ValueError('Replay request differs from frozen original: '+phase)
                reused += 1
                response = deepcopy(source['response'])
                response.update(reused=True, reuse_origin=dict(artifact=plan['baseline_predictions'],
                    condition=condition, phase=phase), reuse_cost_usd='0')
                return response
            result = await c.run_domain_condition(packet,condition,generate,development=True,generation=plan['generation'])
            result.update(execution='live_explanation_repair_with_exact_prior_response_replay',
                          reused_from=plan['baseline_predictions'])
            save(output/'results'/f'{condition}.json', result)
            results.append(result)
            print(c.canonical(dict(condition=condition, failure=result['failure'],
                validation=result.get('final_validation'), predictions=result['predictions'])), flush=True)
        save(output/'predictions.json', results)
        save(output/'generation_complete.json',dict(predictions=ref(output/'predictions.json'),
            plan_sha256=sha_file(output/'plan.json'), gold_read=False))
    finally:
        runner.close()
        save(output/'summary.json',dict(**runner.snapshot(), workflows=len(results),reused_model_responses=reused,
            failures=sum(r['failure'] is not None for r in results),
            partial_failures=sum(r.get('final_validation',{}).get('status')=='partial_failure' for r in results),
            invalid_horizons=sum(v['reason'] not in ('valid','abstained') for r in results for v in r['predictions'].values())))
    labels = read(check_ref(plan['labels']))
    save(output/'scores.json',dict(scope=plan['scope'],scores=sf.score_domain_run(labels['cases'],results,CONDITIONS)))
    save(output/'audit.json', audit(output))
    print(c.canonical(runner.snapshot()), flush=True)


def audit(output):
    plan,results,summary,done=(read(output/p) for p in ('plan.json','predictions.json','summary.json','generation_complete.json'))
    for record in plan['code']+plan['baseline_artifacts']+[plan['packet'],plan['labels'],plan['previous_ledger'],done['predictions']]:
        check_ref(record)
    assert done['gold_read'] is False and done['plan_sha256']==sha_file(output/'plan.json')
    old={r['condition']:r for r in read(check_ref(plan['baseline_predictions']))}
    completed=({r['condition']:r for r in read(check_ref(plan['completed_predictions']))}
               if plan.get('completed_predictions') else {})
    journal=[json.loads(line) for line in (output/'transport/requests.jsonl').read_text(encoding='utf-8').splitlines()]
    reserved={r['request_number']:r for r in journal if r['event']=='reserved'}
    settled={r['request_number']:r for r in journal if r['event']=='settled'}
    assert set(reserved)==set(settled) and len(reserved)==summary['actual_api_calls']<=plan['max_requests']
    costs,initial_errors,final_errors,periods={}, {}, {}, []
    numbers,reused,blocked=[],0,0
    for result in results:
        condition=result['condition']; cost=Decimal(0); tokens=Counter(); fresh=0
        prior=completed[condition] if completed and condition not in plan['requested_repairs'] else old[condition]
        original={v['phase']:v for v in prior['calls']}
        for key in ('original_input_sha256','effective_source_sha256'):
            assert result[key]==prior[key]
        assert result['report']['analyses']==prior['report']['analyses']
        for call in result['calls']:
            response=call['response']
            if response.get('reused'):
                expected=original[call['phase']]
                assert call['request']==expected['request']
                assert all(response[k]==v for k,v in expected['response'].items() if k!='reused')
                reused+=1
            else:
                assert call['phase']=='final_semantic_repair'
                if not response['transport']['attempted']:
                    assert response['transport']['request_number'] is None and response['transport']['blocked_reason']
                    blocked+=1
                    continue
                n=response['transport']['request_number']; numbers.append(n)
                assert response==settled[n]['response'] and call['request_sha256']==reserved[n]['request_sha256']
                assert response['http_status']==200 and response['finish_reason']=='stop'
                amount=usage_cost(response['usage'],3000,PRICING_4O)
                assert amount==Decimal(response['transport']['cost_usd'])
                cost+=amount; fresh+=1
                tokens.update({k:response['usage'][k] for k in ('prompt_tokens','completion_tokens','total_tokens')})
                tokens['cached_tokens']+=response['usage']['prompt_tokens_details']['cached_tokens']
        assert fresh<=1
        costs[condition]=dict(fresh_calls=fresh,cost_usd=str(cost),tokens=dict(tokens))
        call=original['final']; payload=c.decode_json(call['request']['messages'][1]['content'])
        raw=c.decode_json(call['response']['content'])
        initial,errors=normalize_forecasts(raw,payload); initial_errors[condition]=errors
        final_errors[condition]=result['report']['forecast_errors']
        revised=deepcopy(raw)
        repair=result['report'].get('semantic_repair')
        if repair:
            for key in repair['accepted_horizons']:
                revised[key].update(repair['patches'][key])
        recomputed,remaining=normalize_forecasts(revised,payload)
        assert recomputed.model_dump()==result['report']['forecasts'] and remaining==final_errors[condition]
        for h in c.HORIZONS:
            key=f'd{h}'; row=result['report']['forecasts'][key]
            if row is not None:
                assert row['scale_multiple']==raw[key]['scale_multiple'] and row['basis_ids']==raw[key]['basis_ids']
                validate_forecast(row,payload,h)
            if getattr(initial,key) is not None:
                assert row==getattr(initial,key).model_dump()
            if completed and condition not in plan['requested_repairs'] and prior['report']['forecasts'][key] is not None:
                assert row==prior['report']['forecasts'][key]
            periods.append(dict(condition=condition,horizon=h,before_valid=getattr(initial,key) is not None,
                after_valid=row is not None,original_multiplier=raw[key]['scale_multiple'],after=row))
    assert reused==summary['reused_model_responses']==plan['expected_reused_responses']
    assert blocked==summary['blocked_requests']
    assert sorted(numbers)==list(range(1,len(reserved)+1))
    assert sum(Decimal(v['cost_usd']) for v in costs.values())==Decimal(summary['known_usage_cost_usd'])
    assert Decimal(summary['opening_accounted_usd'])+Decimal(summary['known_usage_cost_usd'])==Decimal(summary['accounted_usd'])
    labels=read(check_ref(plan['labels']))
    assert read(output/'scores.json')['scores']==sf.score_domain_run(labels['cases'],results,CONDITIONS)
    return dict(scope=plan['scope'],human_reviews=0,actual_api_calls=summary['actual_api_calls'],
        reused_initial_responses=reused,cost_by_condition=costs,initial_errors=initial_errors,final_errors=final_errors,
        numeric_multipliers_and_basis_ids_unchanged=True,previously_valid_periods_unchanged=True,
        original_analyses_and_observations_unchanged=True,periods=periods,failure_summary=sf.failure_summary(results),
        code_and_baseline_hashes_verified=True,receipt_accounting_verified=True,scores_recomputed=True,
        semantic_scope='Bounded code checks only; no general factual/semantic certification or forecast improvement claim.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--baseline',type=Path,default=ROOT/'benchmarks/runs/samsung_semantic_news_20261020_v1')
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--previous-ledger',type=Path)
    parser.add_argument('--completed',type=Path,help='Carry valid B/C results; run only the revised A explanation repair')
    parser.add_argument('--audit',action='store_true')
    args=parser.parse_args()
    if args.audit:
        result=audit(args.output)
        print(c.canonical({k:result[k] for k in ('actual_api_calls','reused_initial_responses','cost_by_condition','initial_errors','final_errors')}))
    elif args.execute:
        asyncio.run(execute(args.output))
    else:
        prepare(args.output,args.baseline,args.previous_ledger,args.completed)
