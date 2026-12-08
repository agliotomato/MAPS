"""Post-generation audit of the fixed diagnostic subset; never fits to labels."""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
from copy import deepcopy
import shutil

from domain_reasoning import normalize_forecasts, basis_observations, prepare, FORECAST_POLICY
from benchmarks import contribution as c
from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import ref, CONDITIONS
from scripts.run_retrospective_evaluation import check_ref
from scripts.compare_latest_full40 import audit_run, numerical_rows, paired_rows, table


def inspect(rows):
    result={}
    for condition in CONDITIONS:
        selected=[r for r in rows if r['condition']==condition]
        initial_valid=repairs=accepted=normalized=0
        errors,patch_errors,phases,status=Counter(),Counter(),Counter(),Counter()
        cost=Decimal(0)
        for row in selected:
            final=next(c for c in row['calls'] if c['phase']=='final')
            payload=json.loads(final['request']['messages'][1]['content'])
            _,initial_errors=normalize_forecasts(json.loads(final['response']['content']),payload)
            initial_valid+=3-len(initial_errors)
            repair=row['report'].get('semantic_repair')
            if repair:
                repairs+=1
                accepted+=len(repair['accepted_horizons'])
                patch_errors.update(e for es in repair.get('rejected_patch_errors',{}).values() for e in es)
            errors.update(e for es in row['report']['forecast_errors'].values() for e in es)
            normalized+=sum(bool(f and f.get('explanation_normalization')) for f in row['report']['forecasts'].values())
            for call in row['calls']:
                receipt=call['response'];phases[call['phase']]+=1
                if receipt['transport']['cost_usd'] is None:
                    raise ValueError('Unknown charge must be reconciled first')
                cost+=Decimal(receipt['transport']['cost_usd'])
                status[str(receipt.get('http_status'))]+=1
        result[condition]=dict(workflows=len(selected),periods=3*len(selected),initial_valid=initial_valid,
            final_status=dict(Counter(p['reason'] for r in selected for p in r['predictions'].values())),
            repair_calls=repairs,accepted_repaired_periods=accepted,code_normalized_periods=normalized,
            original_failed_period_errors=dict(errors),rejected_patch_errors=dict(patch_errors),
            phases=dict(phases),calls=sum(phases.values()),known_usage_cost_usd=str(cost),http_status=dict(status))
    return result


def summarize(folder,output):
    audit=audit_run(folder,allow_diagnostic=True)
    plan=read(folder/'plan.json')
    if not plan.get('diagnostic_case_ids'):
        raise ValueError('Diagnostic subset required')
    cases=read(folder/'development_labels.json')['cases']
    ids={x['id'] for x in cases}
    current=read(folder/'predictions.json')
    comparisons={}
    histories={}
    for label,previous in [('v10',ROOT/'benchmarks/runs/latest_full40_live_20261020_v1'),
                           ('v11',ROOT/'benchmarks/runs/reference_role_smoke_live_20261020_v1')]:
        old=[r for r in read(previous/'predictions.json') if r['case_id'] in ids]
        if {(r['case_id'],r['condition'],r['original_input_sha256'],r['effective_source_sha256']) for r in old} != {
                (r['case_id'],r['condition'],r['original_input_sha256'],r['effective_source_sha256']) for r in current}:
            raise ValueError('Comparison source identity mismatch')
        pairs=paired_rows(numerical_rows(cases,old),numerical_rows(cases,current))
        common=[r for r in pairs if r['old_raw']['reason']==r['new_raw']['reason']=='valid']
        comparisons[label]=dict(all_periods=table(pairs,['old_raw','new_raw']),
            common_valid=table(common,['old_raw','new_raw']),
            common_valid_ids=[{k:r[k] for k in ('case_id','condition','horizon')} for r in common])
        histories[label]=dict(predictions=ref(previous/'predictions.json'),diagnostics=inspect(old))
    manifest=read(check_ref(plan['input_manifest']))
    raw_A=[]
    for row in current:
        if row['condition']!='single_llm':
            continue
        entry=next(x for x in manifest['cases'] if x['id']==row['case_id'])
        packet=read(check_ref(entry['packet']))
        sources,_=c.domain_sources(packet)
        task=f"{packet['company_code']} 기준일: {packet['as_of'][:10]}, 1/7/30달력일"
        _,items,_=prepare(sources,task)
        call=next(c for c in row['calls'] if c['phase']=='final')
        payload=json.loads(call['request']['messages'][1]['content'])
        restored={oid:{k:v for k,v in obs.items() if k!='evidence_id'} for key in payload['basis']
                  for oid,obs in basis_observations(payload,key).items()}
        if restored!=items:
            raise ValueError('Raw A regrouping changed or dropped an observation')
        raw_A.append(dict(case_id=row['case_id'],observations=len(items),sha256=c.sha(items)))
    value=dict(scope='Three exposed output-contract diagnostics, not full40 or untouched predictive evaluation',
        policy=plan['forecast_policy'],plan=ref(folder/'plan.json'),predictions=ref(folder/'predictions.json'),
        summary=ref(folder/'summary.json'),script=ref(Path(__file__).resolve()),
        source_histories=histories,diagnostics=inspect(current),comparisons=comparisons,
        audit=audit,raw_A_observations_preserved=raw_A,human_reviews=0,
        calibration_fitted=False,price_or_gold_changes=False,
        selection='Nov12 Samsung A reference mismatch/C RSI; Nov21 SK midrange RSI; Nov03 SK missing opposing reason with a previously fully valid C control. Chosen before fresh outputs, not by future direction.')
    save(output,value)
    print(json.dumps(dict(output=str(output),diagnostics=value['diagnostics'],scope_errors=len(
        audit['initial_cross_basis_observation_errors'])),ensure_ascii=False))


def revalidate(folder, output):
    """Recheck stored first responses plus accepted patches only; never call a model."""
    previous=read(ROOT/'docs/results/reference_role_smoke_20261020_v2.json')
    for field in ('plan','predictions','summary'):
        if check_ref(previous[field]) != folder/(field+'.json'):
            raise ValueError('Previously audited run required')
    results=read(folder/'predictions.json')
    plan=dict(execution='local_revalidation_no_new_model_response',policy=FORECAST_POLICY,
        input=ref(folder/'predictions.json'),baseline_audit=ref(ROOT/'docs/results/reference_role_smoke_20261020_v2.json'),
        gold=ref(folder/'development_labels.json'),actual_api_calls=0,cost_usd='0',
        rejected_patch_candidates_used=0,human_reviews=0,
        code=[ref(ROOT/name) for name in ('domain_reasoning.py','independent_reasoning.py',
            'scripts/summarize_reference_role_smoke.py','tests/test_reference_role_contract.py')])
    output.mkdir(parents=True,exist_ok=False)
    save(output/'plan.json',plan)
    for source in plan['code']:
        dest=output/'source_code'/source['path'];dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(check_ref(source),dest)
    candidates=[]
    for result in results:
        call=next(c for c in result['calls'] if c['phase']=='final')
        payload=json.loads(call['request']['messages'][1]['content'])
        payload['forecast_policy']=FORECAST_POLICY
        raw=json.loads(call['response']['content'])
        repair=result['report'].get('semantic_repair')
        accepted=repair['accepted_horizons'] if repair else []
        for key in accepted:
            raw[key].update(deepcopy(repair['patches'][key]))
        rows,errors=normalize_forecasts(raw,payload)
        predictions={}
        for h in ('1','7','30'):
            row=getattr(rows,'d'+h)
            prediction=(dict(prediction='INVALID',reason='validation_failed') if row is None else
                dict(prediction='INVALID' if row.direction=='ABSTAIN' else row.direction,
                    reason='abstained' if row.direction=='ABSTAIN' else 'valid',expected_return_pct=row.expected_return_pct))
            before=result['predictions'][h]
            if before['reason']=='valid' and before!=prediction:
                raise ValueError('Previously valid numerical prediction changed')
            predictions[h]=prediction
        candidates.append(dict(case_id=result['case_id'],condition=result['condition'],
            execution=plan['execution'],predictions=predictions,before_predictions=result['predictions'],
            forecasts=rows.model_dump(),errors=errors,accepted_old_patch_horizons=accepted,
            stored_response_sha256=c.sha(raw),frozen_input_sha256=c.sha(payload)))
    save(output/'candidates.json',candidates)
    cases=read(check_ref(plan['gold']))['cases']
    pairs=paired_rows(numerical_rows(cases,results),numerical_rows(cases,candidates))
    summary=dict(execution=plan['execution'],actual_api_calls=0,additional_cost_usd='0',
        stored_final_responses_read=len(results),stored_accepted_patch_periods=sum(len(x['accepted_old_patch_horizons']) for x in candidates),
        forecast_numbers_or_references_edited=False,original_results_overwritten=False,
        before_valid=sum(p['old_raw']['reason']=='valid' for p in pairs),
        after_valid=sum(p['new_raw']['reason']=='valid' for p in pairs),periods=len(pairs),
        by_condition={cond:dict(Counter(p['reason'] for r in candidates if r['condition']==cond
            for p in r['predictions'].values())) for cond in CONDITIONS},
        remaining=[dict(case_id=r['case_id'],condition=r['condition'],errors=r['errors']) for r in candidates if r['errors']],
        comparisons=table(pairs,['old_raw','new_raw']))
    save(output/'summary.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k!='comparisons'},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--local-revalidate',action='store_true')
    args=parser.parse_args()
    (revalidate if args.local_revalidate else summarize)(args.run.resolve(),args.output.resolve())
