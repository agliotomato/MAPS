"""Freeze, generate and separately score the new 80-case evaluation.

Generation never decodes golds. Existing raw records and output directories are
exclusive. One experiment lock prevents silently resetting the USD 100 budget.
"""
import argparse
import asyncio
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import random
import shutil
import time

from benchmarks import final80 as f, contribution as c, price_labels, score_forecasts as sf
from benchmarks.request_runner import RequestRunner, PRICING_4O
from domain_reasoning import FORECAST_POLICY, SEMANTIC_POLICY
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.run_retrospective_evaluation import CODE, mock_http
from scripts.compare_frozen_baselines_20261021 import baseline_record, retrospective_context, initial_record, layer_scores


def ref(path):
    path=Path(path).resolve()
    return dict(path=str(path),sha256=sha_file(path))


def checked(source):
    path=Path(source['path'])
    path=path if path.is_absolute() else ROOT/path
    if sha_file(path)!=source['sha256']:
        raise ValueError('Frozen reference changed: '+str(path))
    return path


def review(source, required):
    value=read(checked(source))
    if (value.get('status')!='complete' or value.get('reviewer_kind') not in ('ai','human')
            or not set(required)<=set(value.get('completed_checks',[])) or not value.get('sources')):
        raise ValueError('Incomplete evidence review: '+str(source['path']))
    for item in value['sources']:
        checked(item)
    return value


def validate_inputs(manifest, protocol):
    if manifest.get('version')!='maps_final80_inputs_v1' or len(manifest.get('cases',[]))!=80:
        raise ValueError('Require a complete new 80-case input manifest')
    selection=manifest['selection']
    review(selection['calendar_review'],['common_sessions','issuer_suspensions','target_coverage'])
    review(selection['exposure_review'],['prior_cases','source_exposure','outcome_exposure'])
    dates=f.select_dates(selection['common_sessions'],selection['exposed_dates'],protocol)
    if selection['selected_dates']!=dates:
        raise ValueError('Dates differ from prespecified outcome-blind selection')
    expected={(code,d) for code in protocol['companies'] for d in dates}
    if {(x['company_code'],x['as_of'][:10]) for x in manifest['cases']}!=expected:
        raise ValueError('Case identity differs from selected paired dates')
    packets, calendars, regimes={}, {}, {}
    for case in manifest['cases']:
        packet=read(checked(case['packet']))
        if (case['id'] in packets or tuple(packet[k] for k in ('id','company_code','as_of'))
                !=tuple(case[k] for k in ('id','company_code','as_of'))):
            raise ValueError('Duplicate or mismatched packet identity')
        if packet['as_of']!=packet['as_of'][:10]+'T09:00:00+09:00':
            raise ValueError('Every cutoff must be exactly 09:00 KST')
        c.validate_packet(packet,development=True)
        if f.payload_hashes(packet)!=case['input_audit'] or f.source_audit(packet)!=case['source_audit']:
            raise ValueError('Packet/role/source audit mismatch')
        source=review(case['source_review'],['presence','publication_cutoff','freshness','duplicates','technology_distinctness'])
        if source.get('packet_sha256')!=case['packet']['sha256']:
            raise ValueError('Source review not bound to packet')
        calendar=read(checked(case['calendar']))
        # Existing retrospective calendar adapter keeps the vintage limit visible.
        context=retrospective_context(packet,calendar,{})
        from benchmarks import arima
        for horizon in (1,7,30):
            arima.target(context,horizon)
        prices=next(s['payload']['rows'] for s in packet['evidence'] if s['kind']=='price')
        if len(prices)<273 or [r['trade_date'] for r in prices]!=[
                s for s in calendar['sessions'] if s<packet['as_of'][:10]][-len(prices):]:
            raise ValueError('Need >=273 consecutive pre-cutoff closes for regimes')
        events=review(case['event_review'],['event_categories','seven_day_window','search_coverage'])
        if any(e['source_id'] not in {s['id'] for s in packet['evidence']} for e in events['events']):
            raise ValueError('Event reference is absent from frozen packet')
        computed=dict(volatility=f.volatility_regime(packet), event=f.event_regime(packet['as_of'],
            events['events'],events['search_complete'],protocol))
        if case['regimes']!=computed:
            raise ValueError('Regimes differ from pre-outcome evidence')
        packets[case['id']],calendars[case['id']],regimes[case['id']]=packet,calendar,computed
    return packets,calendars,regimes


def input_references(manifest):
    """Keep every reviewed byte reference, including evidence behind review documents."""
    references=[]
    reviews=[manifest['selection'][key] for key in ('calendar_review','exposure_review')]
    for case in manifest['cases']:
        references.extend(case[key] for key in ('packet','calendar'))
        reviews.extend(case[key] for key in ('source_review','event_review'))
    references.extend(reviews)
    for source in reviews:
        references.extend(read(checked(source))['sources'])
    return sorted({str(checked(source).resolve()):ref(checked(source)) for source in references}.values(),key=lambda x:x['path'])


def freeze(manifest_path, gold_path, rate_review, output):
    protocol=read(f.PROTOCOL)
    manifest=read(manifest_path)
    packets,_,_=validate_inputs(manifest,protocol)
    rates=review(ref(rate_review),['model_snapshot_available','current_api_rates'])
    if (rates.get('pricing')!={k:PRICING_4O[k] for k in ('model','input_per_million','cached_input_per_million','output_per_million')}
            or rates.get('checked_on_kst','')<protocol['adopted_on_kst']):
        raise ValueError('Current model/rates verification missing or differs from bounded transport')
    if protocol['generation']['forecast_policy']!=FORECAST_POLICY:
        raise ValueError('Product policy drift; do not silently update final evaluation')
    # Hash bytes only. Labels are parsed solely by score() after prediction freeze.
    gold=ref(gold_path)
    rng=random.Random(protocol['generation']['seed'])
    ids=sorted(packets);rng.shuffle(ids)
    order=[]
    for cid in ids:
        first=list(f.PRIMARY);rng.shuffle(first)
        hybrids=list(f.HYBRIDS);rng.shuffle(hybrids)
        order.extend((cid,condition) for condition in first+hybrids+list(f.BASELINES))
    code=list(dict.fromkeys(CODE+['benchmarks/final80.py','scripts/run_final80.py',
        'scripts/compare_frozen_baselines_20261021.py','benchmarks/arima.py']))
    plan=dict(version='maps_final80_run_v1',execution_enabled=True,scope='new_forecast_cases_prior_source_price_exposure_disclosed_vintage_limited',
        exposure_policy=protocol['cohort']['source_price_exposure_policy'],
        protocol=ref(f.PROTOCOL),input_manifest=ref(manifest_path),gold=gold,rate_review=ref(rate_review),
        input_files=input_references(manifest),
        generation=protocol['generation'],semantic_policy=SEMANTIC_POLICY,pricing=PRICING_4O,
        cases=dict(company_date_packets=80,eligible_packets=80,date_clusters=40),
        max_requests=1760,opening_accounted_usd='0',run_budget_usd='100.00',
        code=[ref(ROOT/name) for name in code],execution_order=order,
        authorization=protocol['authorization'],historical_vintages_verified=False,
        recovery='No automatic retry/resume. Interrupted paid run retains the global experiment lock and reservations.')
    output.mkdir(parents=True,exist_ok=False)
    save(output/'plan.json',plan)
    for item in plan['code']:
        path=checked(item)
        target=output/'source_code'/path.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
    print('Frozen 80 cases; labels hashed without decoding; new experiment cap USD 100 / 1760 calls.')


def initial_numbers(record):
    safe=deepcopy(record)
    try:
        call=next(call for call in record['calls'] if call['phase']=='final')
        payload=json.loads(call['request']['messages'][1]['content'])
        safe.setdefault('report',{})['context']=payload['context']
        return initial_record(safe)
    except (KeyError,TypeError,ValueError,StopIteration):
        return dict(case_id=record['case_id'],condition=record['condition'],
            original_input_sha256=record['original_input_sha256'],failure='NoUsableInitialResponse',
            predictions=c.invalid('generation_or_validation_failed'))


def cost_summary(results):
    """Standalone estimates attribute reused analysis receipts without charging twice."""
    by_key={(r['case_id'],r['condition']):r for r in results}
    totals={}
    for condition in (*f.PRIMARY,*f.HYBRIDS):
        calls=[]; reused=[]; seconds=0
        for result in (r for r in results if r['condition']==condition):
            calls.extend(result['calls']);seconds+=result['elapsed_seconds']
            if result.get('reuse'):
                for role in c.ROLES:
                    origin='generic_panel' if role==f.HYBRIDS[condition] else 'specialist_panel'
                    reused.extend(call for call in by_key[result['case_id'],origin]['calls'] if call['phase']=='analysis_'+role)
        def costs(selected):
            receipts=[x['response']['transport'] for x in selected if x.get('response',{}).get('transport',{}).get('attempted')]
            return dict(attempted_calls=len(receipts),known_usd=str(sum((Decimal(r['cost_usd']) for r in receipts
                if r.get('cost_usd') is not None),Decimal(0))),unknown_reserved_usd=str(sum((Decimal(r['reserved_usd'])
                for r in receipts if r.get('cost_usd') is None),Decimal(0))))
        totals[condition]=dict(experiment_incremental=costs(calls),reused_analysis_receipts=costs(reused),
            standalone_receipt_based_estimate=costs(calls+reused),elapsed_seconds=seconds,
            timing_limit='Measured incremental run time; standalone latency not measured. Cached pricing/order may differ on independent execution.')
    return totals


def execute(plan_path, output, mock=False):
    plan=read(plan_path)
    for item in plan['code']+plan['input_files']+[plan[k] for k in ('protocol','input_manifest','gold','rate_review')]:
        checked(item)
    protocol=read(checked(plan['protocol']))
    if (plan.get('execution_enabled') is not True or plan['generation']!=protocol['generation']
            or plan['generation']['forecast_policy']!=FORECAST_POLICY or plan['semantic_policy']!=SEMANTIC_POLICY
            or plan['max_requests']!=1760 or plan['opening_accounted_usd']!='0'
            or plan['run_budget_usd']!=protocol['generation']['monetary_budget']
            or plan['run_budget_usd'] not in ('100.00','200.00')):
        raise ValueError('Frozen generation/budget policy mismatch')
    manifest=read(checked(plan['input_manifest']))
    if input_references(manifest)!=plan['input_files']:
        raise ValueError('Frozen input/reference inventory differs')
    packets,calendars,_=validate_inputs(manifest,protocol)
    order=plan['execution_order']
    if len(order)!=880 or {tuple(p) for p in order}!={(cid,cond) for cid in packets for cond in f.CONDITIONS}:
        raise ValueError('Incomplete evaluation schedule')
    for cid in packets:
        seen=set()
        for case_id,condition in order:
            if case_id!=cid:continue
            if condition in f.HYBRIDS and not {'generic_panel','specialist_panel'}<=seen:
                raise ValueError('Hybrid scheduled before its parents')
            seen.add(condition)
    if not mock:
        import os
        if not os.environ.get('OPENAI_API_KEY'):
            from scripts.diagnose_direction_collapse import load_key
            load_key()
        # A new output path cannot silently create a second USD 100 allowance.
        save(ROOT/'benchmarks/runs/final80_experiment_lock.json',dict(plan=ref(plan_path),output=str(output.resolve())))
    output.mkdir(parents=True,exist_ok=False)
    save(output/'plan.json',plan)
    runner=RequestRunner(output/'transport',max_requests=1760,max_cost_usd=plan['run_budget_usd'],opening_accounted_usd='0',
        timeout_seconds=90,mock_handler=mock_http if mock else None,protocol_path=output/'plan.json')
    results=[];parents={};started=time.perf_counter()
    try:
        for cid,condition in order:
            if condition in f.BASELINES:
                result=baseline_record(packets[cid],calendars[cid],condition)
            else:
                result=asyncio.run(f.run_llm(packets[cid],condition,runner,plan['generation'],
                    parents=parents.get(cid),mock=mock))
                if condition in f.PRIMARY:parents.setdefault(cid,{})[condition]=result
            save(output/'results'/f'{cid}__{condition}.json',result)
            results.append(result)
            print(f'[{len(results)}/880] {cid} {condition}: {result["failure"]}',flush=True)
    finally:
        runner.close()
        save(output/'summary.json',dict(runner.snapshot(),elapsed_seconds=time.perf_counter()-started,
            workflows_finished=len(results),full_evaluation_completed=False))
    save(output/'predictions.json',results)
    save(output/'initial_predictions.json',[initial_numbers(r) if r['condition'] not in f.BASELINES else r for r in results])
    save(output/'condition_costs.json',cost_summary(results))
    for item in plan['code']+plan['input_files']+[plan['input_manifest'],plan['protocol']]:checked(item)
    all_files=[ref(p) for p in sorted(output.rglob('*.json'))]+[ref(output/'transport/requests.jsonl')]
    summary=runner.snapshot()
    save(output/'generation_complete.json',dict(mock=mock,plan_sha256=sha_file(output/'plan.json'),
        files=all_files,workflows=len(results),generation_frozen=True,
        full_evaluation_completed=False,execution_complete_without_budget_halt=(summary['blocked_requests']==0 and not summary['halted_reason']),
        note='Frozen responses include failures; label scoring is a separate command. Budget/transport halt means partial execution.'))


def score(output):
    complete=read(output/'generation_complete.json')
    if sha_file(output/'plan.json')!=complete['plan_sha256']:
        raise ValueError('Plan changed after generation')
    for item in complete['files']:checked(item)
    plan=read(output/'plan.json')
    for item in plan['code']+plan['input_files']:
        checked(item)
    protocol=read(checked(plan['protocol']))
    manifest=read(checked(plan['input_manifest']))
    # This is the only label decoding point in this module.
    labels=read(checked(plan['gold']))
    price_labels.validate_artifact(labels)
    if labels['conditions']!=list(f.CONDITIONS):
        raise ValueError('Gold conditions do not cover all planned systems')
    expected={(x['id'],x['company_code'],x['as_of'],x['input_audit']['input_sha256']) for x in manifest['cases']}
    if {(x['id'],x['company_code'],x['as_of'],x['input_sha256']) for x in labels['cases']}!=expected:
        raise ValueError('Gold/input identity mismatch')
    results=read(output/'predictions.json');initial=read(output/'initial_predictions.json')
    report=dict(scope='mock_only_no_performance_claim' if complete['mock'] else 'new_cases_retrospective_vintage_limited',
        final=layer_scores(labels['cases'],results,f.CONDITIONS),initial=layer_scores(labels['cases'],initial,f.CONDITIONS),
        statistics=f.primary_statistics(labels['cases'],results,protocol),
        exploratory=f.exploratory(labels['cases'],results,{x['id']:x['regimes'] for x in manifest['cases']},protocol),
        failures=sf.failure_summary(results),costs=read(output/'condition_costs.json'),
        full_evaluation_completed=not complete['mock'] and complete['execution_complete_without_budget_halt'],
        historical_vintages_verified=False,human_explanation_review_completed=False)
    save(output/'scores.json',report)
    for item in complete['files']:checked(item)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    p=sub.add_parser('freeze');p.add_argument('--manifest',type=Path,required=True);p.add_argument('--gold',type=Path,required=True)
    p.add_argument('--rate-review',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p=sub.add_parser('run');p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--mock',action='store_true')
    p=sub.add_parser('score');p.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.command=='freeze':freeze(args.manifest,args.gold,args.rate_review,args.output)
    elif args.command=='run':execute(args.plan,args.output,args.mock)
    else:score(args.output)
