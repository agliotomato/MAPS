"""Audit latest live receipts; fit the unchanged rule, then evaluate separately.

No inference or repair occurs here. Missing outputs remain in accuracy denominators;
MAE comparisons also include explicitly identified common-valid subsets.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path

from benchmarks import score_forecasts as sf, magnitude_calibration as mc, contribution as c
from benchmarks.request_runner import usage_cost, PRICING_4O
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.release_retrospective_gold import ref, CONDITIONS
from scripts.run_retrospective_evaluation import check_ref
from scripts.compare_retrospective_evaluations import delivery_audit
from scripts.run_latest_full40 import BASELINE
from domain_reasoning import basis_observations


def audit_run(folder, *, allow_diagnostic=False):
    plan=read(folder/'plan.json');complete=read(folder/'generation_complete.json')
    summary=read(folder/'summary.json');results=read(check_ref(complete['predictions']))
    if complete['mock'] or complete['plan_sha256']!=sha_file(folder/'plan.json'):
        raise ValueError('Complete, unchanged live plan required')
    for source in plan['code']+plan['comparison_baseline']+[plan[k] for k in ('input_manifest','original_input_manifest',
            'gold','gold_review','calibration_protocol','calibration_baseline','previous_ledger')]:
        check_ref(source)
    cases=read(check_ref(plan['gold']))['cases']
    if plan.get('diagnostic_case_ids'):
        if not allow_diagnostic:
            raise ValueError('Diagnostic subset cannot be used as a full40 calibration/evaluation run')
        from benchmarks import price_labels
        original=read(check_ref(plan['gold']))
        expected=price_labels.generate_labels(dict(conditions=CONDITIONS,cases=[
            x for x in original['manifest']['cases'] if x['id'] in plan['diagnostic_case_ids']]),original['reference'])
        if expected!=read(folder/'development_labels.json'):
            raise ValueError('Diagnostic gold subset mismatch')
        cases=expected['cases']
    aligned=sf.align(cases,results,CONDITIONS)
    if len(results)!=plan['expected_workflows'] or {(r['case_id'],r['condition']) for r in results}!={(x['id'],cond) for x in cases for cond in CONDITIONS}:
        raise ValueError('Complete planned cohort required')
    if sf.score_domain_run(cases,results,CONDITIONS)!=read(folder/'scores.json')['domain_direction_and_magnitude']:
        raise ValueError('Score mismatch')
    reserved,settled={},{}
    for slot in range(1,plan['shard_n']+1):
        name=f'shard_{slot}'
        journal=folder/name/'transport/requests.jsonl'
        for line in journal.read_text(encoding='utf8').splitlines():
            event=json.loads(line)
            if event['event'] in ('reserved','settled','unknown'):
                key=(name,event['request_number'])
                target=reserved if event['event']=='reserved' else settled
                if key in target:raise ValueError('Duplicate request receipt')
                target[key]=event
    if reserved.keys()!=settled.keys():raise ValueError('Unreconciled transport request')
    entries={x['id']:x for x in read(check_ref(plan['input_manifest']))['cases']}
    costs={};observed=[];normalizations=[];phase_counts=Counter();scope_errors=[]
    for condition in CONDITIONS:
        known,held=Decimal(0),Decimal(0)
        tokens,status,phases=Counter(),Counter(),Counter();sent=blocked=0
        for result in (r for r in results if r['condition']==condition):
            for call in result['calls']:
                phase=call['phase'];phase_counts[phase]+=1;phases[phase]+=1
                payload=c.decode_json(call['request']['messages'][1]['content'])
                if phase.startswith('analysis_'):
                    if c.sha(payload)!=entries[result['case_id']]['role_input_sha256'][phase[9:]]:
                        raise ValueError('Actual role input differs from frozen latest preprocessing')
                if phase=='final' and (payload['forecast_policy']!=plan['forecast_policy'] or payload['semantic_policy']!=plan['semantic_policy']):
                    raise ValueError('Actual final policy mismatch')
                receipt=call['response'];transport=receipt['transport']
                if phase=='final' and receipt.get('finish_reason')=='stop' and receipt.get('content'):
                    try:raw=c.decode_json(receipt['content'])
                    except (ValueError,TypeError):raw={}
                    if isinstance(raw,dict):
                        universe={oid for key in payload['basis'] for oid in basis_observations(payload,key)}
                        for h in ('1','7','30'):
                            candidate=raw.get('d'+h)
                            if not isinstance(candidate,dict):continue
                            for role in candidate.get('evidence_roles',[]):
                                key=role.get('basis_id');ids=role.get('observation_ids')
                                if key not in payload['basis'] or not isinstance(ids,list):continue
                                allowed=set(basis_observations(payload,key));foreign=set(ids)-allowed
                                if foreign or len(ids)!=len(set(ids)):
                                    scope_errors.append(dict(case_id=result['case_id'],condition=condition,horizon=h,
                                        basis_id=key,provided=ids,allowed=sorted(allowed),foreign_ids=sorted(foreign),
                                        all_foreign_ids_exist_elsewhere=bool(foreign) and foreign<=universe,
                                        final_status=result['predictions'][h]['reason'],scope='initial raw final response; diagnostic only, not a repaired prediction'))
                if receipt.get('reused'):raise ValueError('Fresh run unexpectedly reused an API response')
                if not transport['attempted']:
                    blocked+=1;continue
                key=(result['transport_shard'],transport['request_number']);observed.append(key);sent+=1
                if reserved[key]['request_sha256']!=call['request_sha256'] or settled[key]['response']!=receipt:
                    raise ValueError('Receipt does not match recorded request/response')
                if c.sha(call['request'])!=call['request_sha256']:raise ValueError('Request was modified')
                amount=transport.get('cost_usd')
                if amount is None:held+=Decimal(transport['reserved_usd'])
                else:
                    actual=usage_cost(receipt['usage'],call['request']['max_tokens'],PRICING_4O)
                    if actual!=Decimal(amount):raise ValueError('Cost receipt differs from frozen rate calculation')
                    known+=actual
                usage=receipt.get('usage') or {}
                tokens.update({k:usage.get(k,0) for k in ('prompt_tokens','completion_tokens','total_tokens')})
                tokens['cached_tokens']+=(usage.get('prompt_tokens_details') or {}).get('cached_tokens',0)
                status[str(receipt.get('http_status'))]+=1
            for key,forecast in result.get('report',{}).get('forecasts',{}).items():
                if forecast and forecast.get('explanation_normalization'):
                    normalizations.append(dict(case_id=result['case_id'],condition=condition,horizon=key[1:],
                        details=forecast['explanation_normalization']))
        costs[condition]=dict(calls=sent,blocked_callbacks=blocked,known_usage_cost_usd=str(known),
            unknown_reserved_usd=str(held),tokens=dict(tokens),http_status=dict(status),phases=dict(phases))
    if len(observed)!=len(set(observed)) or set(observed)!=set(reserved):
        raise ValueError('Missing or duplicate request assignment')
    if len(observed)!=summary['actual_api_calls'] or len(observed)>plan['max_requests']:
        raise ValueError('Actual call count mismatch')
    if sum(Decimal(x['known_usage_cost_usd']) for x in costs.values())!=Decimal(summary['known_usage_cost_usd']):
        raise ValueError('Aggregate known cost mismatch')
    if sum(Decimal(x['unknown_reserved_usd']) for x in costs.values())!=Decimal(summary['unknown_reserved_usd']):
        raise ValueError('Aggregate unknown cost mismatch')
    if Decimal(summary['accounted_usd'])!=sum(Decimal(summary[k]) for k in ('opening_accounted_usd','known_usage_cost_usd','unknown_reserved_usd')):
        raise ValueError('Aggregate opening balance mismatch')
    failure=sf.failure_summary(results)
    if failure!=summary['failure_summary']:raise ValueError('Failure tally mismatch')
    return dict(costs=costs,phase_counts=dict(phase_counts),failure_summary=failure,
        explanation_normalizations=normalizations,initial_cross_basis_observation_errors=scope_errors,wire=delivery_audit(results),
        actual_calls=len(observed),same_frozen_raw_packets=True,latest_role_payload_hashes_verified=True,
        receipt_accounting_verified=True,summary=summary)


def numerical_rows(cases,results):
    indexed={x['id']:x for x in cases}
    return [dict(case_id=r['case_id'],condition=r['condition'],horizon=h,
        as_of=indexed[r['case_id']]['as_of'],actual=mc.actual_return(indexed[r['case_id']],h),raw=r['predictions'][h])
        for r in results for h in ('1','7','30')]


def table(rows, keys):
    return {condition:{h:{key:dict(direction=sf.metrics(['UP' if r['actual']>0 else 'NON_UP' for r in selected],
        [r[key] for r in selected]),magnitude=sf.return_metrics([r['actual'] for r in selected],[r[key] for r in selected]))
        for key in keys} for h in ('1','7','30','all')
        for selected in [[r for r in rows if r['condition']==condition and (h=='all' or r['horizon']==h)]]}
        for condition in CONDITIONS}


def paired_rows(old,new):
    index={(r['case_id'],r['condition'],r['horizon']):r for r in old}
    pairs=[]
    for row in new:
        before=index[row['case_id'],row['condition'],row['horizon']]
        if before['actual']!=row['actual']:raise ValueError('Different gold')
        pairs.append(dict(row,old_raw=before['raw'],new_raw=row['raw']))
    return pairs


def calibrated_rows(cases,results,models,protocol,scope):
    selected=[]
    for row in numerical_rows(cases,results):
        if scope=='time_split':
            if mc.timestamp(row['as_of'])<mc.timestamp(protocol['evaluation_start']):continue
            cutoff=protocol['evaluation_start']
        else:
            if row['case_id'] not in protocol['regression_ids']:continue
            cutoff=row['as_of']
        model=models[cutoff][row['horizon']]
        selected.append(dict(row,calibrated=mc.calibrate_row(row['raw'],model['factor']),
            factor=model['factor'],fit_cutoff=cutoff,fit_status=model['status']))
    return selected


def evaluate(folder,models,protocol,cases,results):
    old=read(BASELINE/'predictions.json')
    if {(r['case_id'],r['condition'],r['original_input_sha256'],r['effective_source_sha256']) for r in old}!={
            (r['case_id'],r['condition'],r['original_input_sha256'],r['effective_source_sha256']) for r in results}:
        raise ValueError('Source identity drift across versions')
    pairs=paired_rows(numerical_rows(cases,old),numerical_rows(cases,results))
    valid=[r for r in pairs if r['old_raw']['reason']==r['new_raw']['reason']=='valid']
    calibration={scope:calibrated_rows(cases,results,models,protocol,scope) for scope in ('time_split','regression')}
    old_calibration=read(check_ref(read(folder/'plan.json')['calibration_baseline']))
    old_time={(r['case_id'],r['condition'],r['horizon']):r for r in old_calibration['rows']['time_split']}
    time_pairs=[]
    for row in calibration['time_split']:
        previous=old_time[row['case_id'],row['condition'],row['horizon']]
        time_pairs.append(dict(row,old_raw=previous['raw'],old_calibrated=previous['calibrated']))
    all_keys=['old_raw','old_calibrated','raw','calibrated']
    time_common=[r for r in time_pairs if all(r[k]['reason']=='valid' for k in all_keys)]
    prior_regression={(r['case_id'],r['condition'],r['horizon']):r for r in old_calibration['rows']['diagnostic_regression']}
    regression_pairs=[dict(r,previous_raw=prior_regression[r['case_id'],r['condition'],r['horizon']]['raw'])
        for r in calibration['regression'] if (r['case_id'],r['condition'],r['horizon']) in prior_regression]
    old_cost=read(BASELINE/'analysis.json')['by_condition_costs']
    audit=read(folder/'latest_audit.json')
    old_sum=read(BASELINE/'summary.json');new_sum=audit['summary']
    transitions=Counter()
    for r in pairs:
        gold='UP' if r['actual']>0 else 'NON_UP'
        state=lambda v: ('correct' if v['prediction']==gold else 'wrong') if v['reason']=='valid' else v['reason']
        transitions[f"{r['condition']}/{r['horizon']}/{state(r['old_raw'])}->{state(r['new_raw'])}"]+=1
    return dict(scope='Latest same-policy full40 fresh run plus unchanged chronological magnitude calibration',
        raw_full40=table(pairs,['old_raw','new_raw']),common_valid_full40=table(valid,['old_raw','new_raw']),
        common_valid_ids=[{k:r[k] for k in ('case_id','condition','horizon')} for r in valid],
        time_split=table(time_pairs,all_keys),common_valid_time_split=table(time_common,all_keys),
        time_split_rows=time_pairs,regression=table(calibration['regression'],['raw','calibrated']),
        regression_rows=calibration['regression'],direction_changed_by_calibration=sum(
            r['raw']['prediction']!=r['calibrated']['prediction'] for rows in calibration.values() for r in rows),
        diagnostic_revision=table(regression_pairs,['previous_raw','raw','calibrated']),
        diagnostic_revision_note='Previous B/C diagnostic predictions were locally revalidated saved responses. New rows are fresh full40 analyses/integrations; no repeated accepted/rejected candidate revalidation.',
        cost_comparison={cond:dict(old=old_cost[cond],new=audit['costs'][cond],
            delta_usd=str(Decimal(audit['costs'][cond]['known_usage_cost_usd'])-Decimal(old_cost[cond]['known_usage_cost_usd']))) for cond in CONDITIONS},
        cost_total=dict(old_usd=old_sum['known_usage_cost_usd'],new_usd=new_sum['known_usage_cost_usd'],
            delta_usd=str(Decimal(new_sum['known_usage_cost_usd'])-Decimal(old_sum['known_usage_cost_usd'])),
            old_calls=old_sum['actual_api_calls'],new_calls=new_sum['actual_api_calls'],
            unknown_reserved_usd=new_sum['unknown_reserved_usd'],accounted_usd=new_sum['accounted_usd']),
        failures=dict(old=sf.failure_summary(old),new=audit['failure_summary']),correctness_transitions=dict(transitions),
        explanation_normalizations=audit['explanation_normalizations'],
        initial_cross_basis_observation_errors=audit['initial_cross_basis_observation_errors'],
        latest_primary_statistics=read(folder/'scores.json')['statistics'],
        limitations=['Same 40 exposed historical cases; not an untouched holdout, price vintages unverified.',
            'Latest forecasting policy is now identical in training and evaluation; boundaries, quarantine, maturity, scalar fitter and bounds unchanged.',
            'Training uses common-valid A/B/C cases only; new failures can reduce eligible training counts. Identity fallback is not a fitted calibration.',
            'MAE is on valid numeric outputs only. Full denominators and common-valid version comparisons are both shown.',
            'Prompt/preprocessing/validation/token budget/repair and parallel scheduling changed together; not a single-factor causal ablation.',
            'Code normalization of explanations is counted separately from model reasoning success.',
            'Costs are receipt usage times frozen rates, not provider invoices. No API calls occur in calibration.'],
        production_calibration_enabled=False,human_reviews=0,untouched_holdout=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--phase',choices=['fit','evaluate','audit'],required=True)
    args=parser.parse_args();folder=args.run.resolve()
    plan=read(folder/'plan.json');protocol=read(check_ref(plan['calibration_protocol']))
    for source in plan['comparison_baseline']:check_ref(source)
    cases=read(check_ref(plan['gold']))['cases'];results=read(folder/'predictions.json')
    if args.phase=='fit':
        audit=audit_run(folder)
        save(folder/'latest_audit.json',audit)
        models=mc.fit_models(cases,results,protocol)
        save(folder/'calibration_models.json',models)
        save(folder/'calibration_fit_receipt.json',dict(plan=ref(folder/'plan.json'),predictions=ref(folder/'predictions.json'),
            protocol=plan['calibration_protocol'],models=ref(folder/'calibration_models.json'),
            comparison_code=ref(Path(__file__)),audit=ref(folder/'latest_audit.json'),
            status='Latest same-policy models frozen before calibration evaluation; no rule retuning'))
        print({cut:{h:(v['factor'],v['informative_case_n'],v['status']) for h,v in hs.items()} for cut,hs in models.items()})
        return
    receipt=read(folder/'calibration_fit_receipt.json')
    for key in ('plan','predictions','protocol','models','comparison_code','audit'):check_ref(receipt[key])
    models=read(check_ref(receipt['models']))
    if models!=mc.fit_models(cases,results,protocol):raise ValueError('Training-only reconstruction differs')
    report=evaluate(folder,models,protocol,cases,results)
    if args.phase=='evaluate':save(folder/'latest_comparison.json',report)
    else:
        if audit_run(folder)!=read(folder/'latest_audit.json') or report!=read(folder/'latest_comparison.json'):
            raise ValueError('Audit reconstruction differs')
    print(dict(phase=args.phase,cost=report['cost_total'],changed_directions=report['direction_changed_by_calibration']))


if __name__=='__main__':main()
