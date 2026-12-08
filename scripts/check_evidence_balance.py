"""Freeze/run/audit three exposed B/C diagnostics; no retry-until-correct."""
import argparse
import asyncio
from collections import Counter
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
import shutil

from benchmarks import contribution as c, price_labels, score_forecasts as sf
from benchmarks.request_runner import RequestRunner, PRICING_4O, reservation, usage_cost
from domain_reasoning import prepare as domain_prepare, field_payload, FORECAST_POLICY, normalize_forecasts
from scripts.compare_retrospective_evaluations import delivery_audit
from scripts.diagnose_direction_collapse import load_key
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.release_retrospective_gold import INPUT, ref
from scripts.run_retrospective_evaluation import GOLD, CODE, check_ref, ledger_opening

CONDITIONS = ['generic_panel', 'specialist_panel']
BASELINES = {
    'MAPS-V2-20260105-005930':'samsung_volatility_repair_20261020_v2',
    'MAPS-V2-20260114-005930':'retrospective_full40_live_20261019_v3',
    'MAPS-V2-20260226-000660':'retrospective_full40_live_20261019_v3',
}
PREVIOUS_LEDGER=ROOT/'benchmarks/runs/samsung_volatility_repair_20261020_v2/summary.json'


def prepare(output, analysis_baseline=None, freeze_forecasts=False, local_only=False):
    if local_only and not freeze_forecasts:
        raise ValueError('Local revalidation requires frozen forecasts')
    if freeze_forecasts and analysis_baseline is None:
        raise ValueError('Frozen forecast revalidation requires a baseline')
    entries={r['id']:r for r in read(INPUT)['cases']}
    cases=[]
    for case_id, baseline in BASELINES.items():
        entry=entries[case_id];packet=read(check_ref(entry['packet']))
        c.validate_packet(packet,development=True)
        sources,_=c.domain_sources(packet)
        if c.sha(packet)!=entry['input_sha256'] or c.sha(sources)!=entry['effective_source_sha256']:
            raise ValueError('Underlying sources changed')
        context,items,excluded=domain_prepare(sources,f"{packet['company_code']} 기준일: {packet['as_of'][:10]}, 1/7/30달력일")
        cases.append(dict(id=case_id,packet=entry['packet'],input_sha256=c.sha(packet),effective_source_sha256=c.sha(sources),
            role_hashes={r:c.sha(field_payload(context,items,excluded,r)) for r in c.ROLES},
            baseline=ref(analysis_baseline/'predictions.json' if analysis_baseline else ROOT/'benchmarks/runs'/baseline/'predictions.json')))
    ledger=analysis_baseline/'summary.json' if analysis_baseline else PREVIOUS_LEDGER
    opening=ledger_opening(ledger)
    max_calls=6 if freeze_forecasts else 12 if analysis_baseline else 36
    code=list(dict.fromkeys(CODE+['scripts/check_evidence_balance.py','tests/test_evidence_balance.py','tests/test_observation_roles.py',
        'scripts/diagnose_direction_collapse.py','scripts/prepare_historical_development.py','scripts/release_retrospective_gold.py']))
    plan=dict(version='evidence_balance_three_case_v2',forecast_policy=FORECAST_POLICY,
        scope='Three exposed development cases; 6 B/C workflows, not a 40-case benchmark or causal ablation.',
        selection='Jan05 Samsung recurring C error plus Jan14 Samsung and Feb26 SK hynix where old C alone was correct at d1. Fixed before new outputs.',
        historical_control_limit=('All cases compare the specified analysis baseline; identical analyst responses, new integration policy and model responses. Exposed development only.'
            if analysis_baseline else 'Jan05 compares latest repaired run; other two precede later news/semantic/volatility changes. Not a contract-only effect.'),
        cases=dict(eligible_packets=3,company_date_packets=3),diagnostic_cases=cases,execution_enabled=True,
        execution_order=CONDITIONS,max_requests=max_calls,expected_initial_calls=0 if freeze_forecasts else 6 if analysis_baseline else 30,max_explanation_repairs=6,
        opening_accounted_usd=str(opening),previous_ledger=ref(ledger),gold=ref(GOLD),
        generation=dict(model_snapshot=PRICING_4O['model'],temperature=0,seed=20260929,retries=0,
            forecast_policy=FORECAST_POLICY,semantic_repair_attempts=0 if local_only else 1,initial_token_limit=3000,final_token_limit=6000,
            monetary_budget=str(opening+max_calls*reservation(6000,PRICING_4O))),
        code=[ref(ROOT/p) for p in code],fresh_analyses=analysis_baseline is None,
        reused_analysis_predictions=ref(analysis_baseline/'predictions.json') if analysis_baseline else None,
        reused_model_responses=24 if analysis_baseline else 0,
        frozen_forecasts=freeze_forecasts,frozen_integration_objects=6 if freeze_forecasts else 0,
        local_only=local_only,include_rejected_patch_candidates=local_only,
        human_reviews=0,untouched_holdout=False,historical_vintages_verified=False,
        acceptance='No required direction/score; inspect reference balance, opposing observations, period isolation, receipts and original preservation.')
    output.mkdir(parents=True,exist_ok=False)
    save(output/'plan.json',plan)
    for source in plan['code']:
        dest=output/'source_code'/source['path'];dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(check_ref(source),dest)
    print(c.canonical(dict(output=str(output),max_calls=max_calls,opening=str(opening),cases=list(BASELINES))))


def frozen_forecasts(result, include_rejected=False):
    """Use prior raw forecasts plus accepted repairs, never rejected patches or gold."""
    call=next(c for c in result['calls'] if c['phase']=='final')
    value=c.decode_json(call['response']['content'])
    repair=result['report'].get('semantic_repair')
    if repair:
        keys=repair.get('patches',{}) if include_rejected else repair['accepted_horizons']
        for key in keys:
            patch=repair['patches'][key]
            if set(patch)-{'rationale','counter_condition','limitations','magnitude_assumption','priority_reason','no_opposing_reason','evidence_roles'}:
                raise ValueError('Frozen candidate patch changed a numerical field')
            if 'evidence_roles' in patch and {(r['basis_id'],tuple(r['observation_ids'])) for r in patch['evidence_roles']}!={
                    (r['basis_id'],tuple(r['observation_ids'])) for r in value[key]['evidence_roles']}:
                raise ValueError('Frozen candidate patch changed observation groups')
            value[key].update(patch)
    return value


async def execute(output):
    plan=read(output/'plan.json')
    for source in plan['code']+[plan['previous_ledger'],plan['gold']]+[s for x in plan['diagnostic_cases'] for s in (x['packet'],x['baseline'])]:
        check_ref(source)
    if str(ledger_opening(check_ref(plan['previous_ledger'])))!=plan['opening_accounted_usd']:
        raise ValueError('Opening ledger mismatch')
    load_key()
    replay={(r['case_id'],r['condition']):r for r in read(check_ref(plan['reused_analysis_predictions']))} if plan['reused_analysis_predictions'] else {}
    runner=RequestRunner(output/'transport',max_requests=plan['max_requests'],
        max_cost_usd=plan['generation']['monetary_budget'],opening_accounted_usd=plan['opening_accounted_usd'],
        protocol_path=output/'plan.json',timeout_seconds=90)
    results=[]
    try:
        for case in plan['diagnostic_cases']:
            packet=read(check_ref(case['packet']))
            for condition in plan['execution_order']:
                original={x['phase']:x for x in replay[case['id'],condition]['calls']} if replay else {}
                def generate(request):
                    phase=request['response_format']['json_schema']['name']
                    if plan.get('frozen_forecasts') and phase=='final':
                        prior=replay[case['id'],condition]
                        return dict(content=c.canonical(frozen_forecasts(prior,plan.get('include_rejected_patch_candidates',False))),finish_reason='stop',reused=False,
                            local_revalidation=True,origin=plan['reused_analysis_predictions'],
                            scope='Local object from prior response plus accepted patches, not a fresh API response or exact request replay')
                    if replay and phase.startswith('analysis_'):
                        prior=original[phase]
                        if prior['request']!=request:
                            raise ValueError('Analysis replay request changed')
                        return dict(deepcopy(prior['response']),reused=True)
                    if plan.get('local_only'):
                        raise ValueError('Network calls disabled in local revalidation')
                    return runner(request)
                result=await c.run_domain_condition(packet,condition,generate,development=True,generation=plan['generation'])
                result['execution']='local_revalidation_no_new_api_response' if plan.get('local_only') else 'three_case_evidence_balance_live'
                save(output/'results'/f"{case['id']}_{condition}.json",result)
                results.append(result)
                print(c.canonical(dict(case_id=case['id'],condition=condition,failure=result['failure'],predictions=result['predictions'])),flush=True)
        save(output/'predictions.json',results)
        save(output/'generation_complete.json',dict(predictions=ref(output/'predictions.json'),
            plan_sha256=sha_file(output/'plan.json'),gold_read=False,workflows=len(results)))
    finally:
        runner.close()
        save(output/'summary.json',dict(**runner.snapshot(),workflows=len(results),
            reused_model_responses=sum(call['response'].get('reused',False) for r in results for call in r['calls']),
            frozen_integration_objects=sum(call['response'].get('local_revalidation',False) for r in results for call in r['calls']),
            failures=sum(r['failure'] is not None for r in results),
            partial_failures=sum(r.get('final_validation',{}).get('status')=='partial_failure' for r in results),
            invalid_horizons=sum(p['reason'] not in ('valid','abstained') for r in results for p in r['predictions'].values())))
    original=read(check_ref(plan['gold']));price_labels.validate_artifact(original)
    selected=[x for x in original['manifest']['cases'] if x['id'] in BASELINES]
    labels=price_labels.generate_labels(dict(conditions=CONDITIONS,cases=selected),original['reference'])
    save(output/'development_labels.json',labels)
    save(output/'scores.json',sf.score_domain_run(labels['cases'],results,CONDITIONS))
    save(output/'audit.json',audit(output))
    print(c.canonical(dict(summary=read(output/'summary.json'),audit_passed=True)),flush=True)


def audit(output):
    plan,results,summary,done=(read(output/p) for p in ('plan.json','predictions.json','summary.json','generation_complete.json'))
    for source in plan['code']+[plan['previous_ledger'],plan['gold'],done['predictions']]+[
            s for x in plan['diagnostic_cases'] for s in (x['packet'],x['baseline'])]:
        check_ref(source)
    assert done['gold_read'] is False and done['plan_sha256']==sha_file(output/'plan.json')
    assert {(r['case_id'],r['condition']) for r in results}=={(x['id'],k) for x in plan['diagnostic_cases'] for k in CONDITIONS}
    assert len(results)==6
    wire=delivery_audit(results)
    journal_path=output/'transport/requests.jsonl'
    journal=[json.loads(s) for s in journal_path.read_text(encoding='utf8').splitlines()] if journal_path.exists() else []
    reserved={r['request_number']:r for r in journal if r['event']=='reserved'}
    settled={r['request_number']:r for r in journal if r['event']=='settled'}
    assert reserved.keys()==settled.keys() and len(reserved)==summary['actual_api_calls']<=plan['max_requests']
    labels=read(output/'development_labels.json')['cases'];golds={x['id']:x for x in labels}
    assert read(output/'scores.json')==sf.score_domain_run(labels,results,CONDITIONS)
    costs={};comparisons=[];numbers=[];reused=0;local_objects=0
    replay={(r['case_id'],r['condition']):r for r in read(check_ref(plan['reused_analysis_predictions']))} if plan['reused_analysis_predictions'] else {}
    for result in results:
        entry=next(x for x in plan['diagnostic_cases'] if x['id']==result['case_id'])
        prior=next(r for r in read(check_ref(entry['baseline'])) if (r['case_id'],r['condition'])==(result['case_id'],result['condition']))
        assert result['original_input_sha256']==entry['input_sha256']==prior['original_input_sha256']
        assert result['effective_source_sha256']==entry['effective_source_sha256']==prior['effective_source_sha256']
        cost=Decimal(0);tokens=Counter();roles={};fresh=0
        for call in result['calls']:
            if call['phase'].startswith('analysis_'):
                roles[call['phase'].removeprefix('analysis_')]=c.sha(c.decode_json(call['request']['messages'][1]['content']))
            if call['response'].get('local_revalidation'):
                assert plan['frozen_forecasts'] and call['phase']=='final'
                assert c.decode_json(call['response']['content'])==frozen_forecasts(replay[result['case_id'],result['condition']],plan.get('include_rejected_patch_candidates',False))
                assert 'usage' not in call['response'] and 'transport' not in call['response']
                local_objects+=1
                continue
            if call['response'].get('reused'):
                prior_call=next(x for x in replay[result['case_id'],result['condition']]['calls'] if x['phase']==call['phase'])
                assert call['phase'].startswith('analysis_') and call['request']==prior_call['request']
                assert call['response']==dict(prior_call['response'],reused=True)
                reused+=1
                continue
            receipt=call['response'];n=receipt['transport']['request_number'];numbers.append(n)
            fresh+=1
            assert receipt==settled[n]['response'] and call['request_sha256']==reserved[n]['request_sha256']
            assert receipt['http_status']==200 and receipt['finish_reason']=='stop' and not receipt['reused']
            amount=usage_cost(receipt['usage'],call['request']['max_tokens'],PRICING_4O)
            assert amount==Decimal(receipt['transport']['cost_usd']);cost+=amount
            tokens.update({k:receipt['usage'][k] for k in ('prompt_tokens','completion_tokens','total_tokens')})
            tokens['cached_tokens']+=receipt['usage']['prompt_tokens_details']['cached_tokens']
        assert roles==entry['role_hashes']
        costs[result['case_id']+'_'+result['condition']]=dict(calls=fresh,cost_usd=str(cost),tokens=dict(tokens))
        for h in ('1','7','30'):
            target=golds[result['case_id']]['targets'][h];v=target['price_return']
            actual=100*float(Fraction(v['numerator'])/Fraction(v['denominator']))
            before,after=prior['predictions'][h],result['predictions'][h]
            if plan.get('frozen_forecasts'):
                source=replay[result['case_id'],result['condition']]
                frozen=frozen_forecasts(source,plan.get('include_rejected_patch_candidates',False))
                raw=frozen['d'+h]
                final=result['report']['forecasts']['d'+h]
                if final is not None:
                    assert final['scale_multiple']==raw['scale_multiple']
                    assert {(r['basis_id'],tuple(r['observation_ids'])) for r in final['evidence_roles']}=={
                        (r['basis_id'],tuple(r['observation_ids'])) for r in raw['evidence_roles']}
                final_call=next(x for x in result['calls'] if x['phase']=='final')
                migrated_initial,_=normalize_forecasts(frozen,c.decode_json(final_call['request']['messages'][1]['content']))
                if getattr(migrated_initial,'d'+h) is not None:
                    assert final==getattr(migrated_initial,'d'+h).model_dump()
            comparisons.append(dict(case_id=result['case_id'],condition=result['condition'],horizon=h,
                gold=target['gold'],actual_return_pct=actual,baseline=entry['baseline'],old=before,new=after,
                old_correct=before['prediction']==target['gold'],new_correct=after['prediction']==target['gold'],
                old_absolute_error_pp=abs(before['expected_return_pct']-actual) if before.get('expected_return_pct') is not None else None,
                new_absolute_error_pp=abs(after['expected_return_pct']-actual) if after.get('expected_return_pct') is not None else None))
    assert sorted(numbers)==list(range(1,len(reserved)+1))
    assert reused==summary['reused_model_responses']==plan['reused_model_responses']
    assert local_objects==summary.get('frozen_integration_objects',0)==plan.get('frozen_integration_objects',0)
    if plan.get('local_only'):assert not reserved and not settled and summary['actual_api_calls']==0
    assert sum(Decimal(v['cost_usd']) for v in costs.values())==Decimal(summary['known_usage_cost_usd'])
    assert Decimal(summary['opening_accounted_usd'])+Decimal(summary['known_usage_cost_usd'])==Decimal(summary['accounted_usd'])
    return dict(scope=plan['scope'],wire=wire,costs=costs,comparisons=comparisons,
        failures=sf.failure_summary(results),same_paired_domain_inputs=True,source_code_and_old_results_unchanged=True,
        human_reviews=0,semantic_scope='Structural and known semantic checks only; AI review and forecast accuracy are separate.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--audit',action='store_true')
    parser.add_argument('--analysis-baseline',type=Path)
    parser.add_argument('--freeze-forecasts',action='store_true',help='Revalidate prior forecasts and accepted patches under the new policy; only repair failures, freeze all numbers and valid periods')
    parser.add_argument('--local-only',action='store_true',help='No API calls: include latest saved patch candidates, preserve numbers/references, disclose code explanation normalization')
    args=parser.parse_args()
    if args.audit:
        result=audit(args.output);print(c.canonical(dict(costs=result['costs'],failures=result['failures'])))
    elif args.execute: asyncio.run(execute(args.output))
    else: prepare(args.output,args.analysis_baseline,args.freeze_forecasts,args.local_only)
