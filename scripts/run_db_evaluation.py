"""Freeze and evaluate the declared DB/RAG cohort; labels open only after generation."""
import argparse
import asyncio
from collections import Counter
from copy import deepcopy
import csv
from datetime import date,datetime,timedelta
from decimal import Decimal
import json
import logging
import os
from pathlib import Path
import random
import re
import shutil
import sys
import time
from zoneinfo import ZoneInfo

from scripts.verify_db_asof_handoff import ROOT,save,sha
from dotenv import dotenv_values
# Native Settings freezes credentials at import. Configure before importing the
# benchmark transport (which imports the production forecast package).
os.environ.update({k:v for k,v in dotenv_values(ROOT.parent/'All_Agent/.env').items() if v is not None})
from benchmarks import db_abc as abc,final80 as f,score_forecasts as sf,arima
from domain_reasoning import prepare,field_payload
from retrieval_time import digest

OPENING='92.09395806'
CAP='200'
BASE=ROOT/'outputs/db_abc_preparation_20261023_v4'
REFERENCE=ROOT/'outputs/krx_price_alignment_20261023_v1/official_reference.csv'


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def ref(path):return dict(path=str(Path(path).resolve()),sha256=sha(Path(path)))
def checked(value):
    path=Path(value['path'])
    assert sha(path)==value['sha256'],'Frozen file changed: '+str(path)
    return path


def freeze(tool_root,output):
    output.mkdir(parents=True,exist_ok=False)
    verification=read(tool_root/'validation.json')
    assert len(verification['cases'])==54 and verification['original_files_unchanged']
    assert not verification['unexpected_http_attempts']
    native_review=ROOT/'outputs/db_native_adapter_mock_20261023_v4/validation.json'
    native=read(native_review)
    assert native['status']=='passed' and native['mock_requests']==12 and native['actual_model_calls']==0
    assert native['adapter_sha256']==sha(ROOT/'scripts/db_native_agents.py')
    access=ROOT/'outputs/db_model_access_20261023_v1.json'
    assert read(access)['http_status']==200 and read(access)['model_id']=='gpt-4o-2024-08-06'
    original=read(BASE/'candidate_manifest.json')
    cases=deepcopy(original['cases'])
    assert {(r['as_of'],r['company_code']) for r in verification['cases']}=={(c['as_of'][:10],c['company_code']) for c in cases}
    old=read(ROOT/'outputs/final80_inputs_20261022_v1/manifest.json')
    old_ids={(c['as_of'][:10],c['company_code']) for c in old['cases']}
    exposure_source=ROOT/'outputs/final80_exposure_20261022_v1/exposure_review.json'
    prior_exposure=read(exposure_source)
    exposed={code:set() for code in ('005930','000660')}
    for evidence in prior_exposure['evidence']:
        checked(evidence['request'])
        if evidence.get('receipt',{}).get('status')=='success':exposed[evidence['company_code']].update(evidence['dates'])
    aligned={r['case_id']:r for r in read(ROOT/'outputs/krx_price_alignment_20261023_v1/validation.json')['cases']}
    exposure=[]
    summary=[];regimes={};references=[];requests=[]
    import tiktoken
    enc=tiktoken.encoding_for_model('gpt-4o-2024-08-06')
    for case in cases:
        cid=case['id'];folder=output/cid;folder.mkdir()
        tools={r:read(tool_root/cid/(r+'_tool_output.json')) for r in ('news','economy','market','technology')}
        sources=abc.source_union(tools)
        import retrieval_time as rt
        with rt.scope(case['as_of']):
            for s in sources:
                if s['kind']=='document' and s['text'].strip():
                    meta=s.get('metadata',{})
                    assert rt.visible(meta.get('published_at') or meta.get('published_date'),zone=rt.publication_zone(meta)),(cid,s['id'],'nonhistorical document')
        task=f"{case['company_code']} 기준일: {case['as_of'][:10]}, 1/7/30달력일"
        context,items,excluded=prepare(sources,task)
        assert context['base_date']==case['base_session']
        value=dict(task=task,sources=sources,source_sha256=digest(sources),tools_dir=str(tool_root/cid),
                   retrieval_real=True,native_generation_at_freeze='mock; actual bounded native pipeline will be recorded at execution')
        save(folder/'sources.json',value);references.append(ref(folder/'sources.json'))
        case.update(source=ref(folder/'sources.json'),status='frozen_actual_DB_retrieval',input_sha256=digest(sources),
            previous_80_case_overlap=(case['as_of'][:10],case['company_code']) in old_ids)
        exposure.append(dict(case_id=cid,previous_80_scored_case_overlap=case['previous_80_case_overlap'],
            base_price_in_prior_actual_request=case['base_session'] in exposed[case['company_code']],
            seven_day_target_price_in_prior_actual_request=aligned[cid]['horizon_target_sessions']['7'] in exposed[case['company_code']],
            unexposed_certified=False,price_values_emitted=False))
        price=case['canonical_price_input'];checked(price);references.append(price)
        with Path(price['path']).open(encoding='utf-8-sig',newline='') as handle:
            rows=[r for r in csv.DictReader(handle) if r['AssetCode']==case['company_code']]
        assert rows and all(r['Date']<case['as_of'][:10] for r in rows)
        assert Decimal(rows[-1]['Close'])==Decimal(str(context['base_close']))
        regime=f.volatility_regime(dict(evidence=[dict(kind='price',payload=dict(rows=[dict(trade_date=r['Date'],close=float(r['Close'])) for r in rows]))]))
        event_ids=[];start=case['as_of'][:10]
        lower=(date.fromisoformat(start)-timedelta(days=7)).isoformat()
        for s in sources:
            meta=s.get('metadata',{});stamp=str(meta.get('published_at') or meta.get('published_date') or '')[:10]
            title=str(meta.get('title') or '')
            if lower<=stamp<start and re.search(r'금리|통화정책|실적|양산|출시|출하|투자|설비|FOMC|rate|production|launch|guidance|earnings',title,re.I):event_ids.append(s['id'])
        regimes[cid]=dict(volatility=regime,event=dict(group='yes' if event_ids else 'unknown',source_ids=event_ids,
            search_complete=False,classification='pre-outcome DB title/publication rule; no full event coverage claim'))
        results={};callsets={}
        for condition in abc.CONDITIONS:
            local=[]
            def generate(wire):
                phase=wire['response_format']['json_schema']['name']
                count=sum(len(enc.encode(m['content'])) for m in wire['messages'])+len(enc.encode(json.dumps(wire['response_format'],ensure_ascii=False)))+1024
                assert count+wire['max_tokens']<=122000,(cid,condition,phase,count)
                size=dict(phase=phase,input_tokens_estimate=count,max_output_tokens=wire['max_tokens'],sha256=digest(wire))
                local.append(size);requests.append(size)
                return abc.mock_response(wire)
            result=asyncio.run(abc.run(sources,task,condition,generate))
            assert result['report'] and not result['report']['forecast_errors']
            results[condition]=result;callsets[condition]=local
        for i,role in enumerate(abc.ROLES):
            assert results['generic_panel']['calls'][i]['payload_sha256']==results['specialist_panel']['calls'][i]['payload_sha256']==digest(field_payload(context,items,excluded,role))
            records=deepcopy(results['specialist_panel']['analyses']);records[i]=deepcopy(results['generic_panel']['analyses'][i])
            assert all(records[j]==results['specialist_panel']['analyses'][j] for j in range(4) if i!=j)
            swap=asyncio.run(abc.run(sources,task,'specialist_panel',generate,prior_records=records))
            assert swap['report'] and not swap['report']['forecast_errors'] and len(swap['calls'])==1
        failed=asyncio.run(abc.run(sources,task,'single_llm',lambda wire:(_ for _ in ()).throw(RuntimeError('offline sentinel'))))
        assert len(failed['predictions'])==3 and all(r['prediction']=='INVALID' for r in failed['predictions'].values())
        summary.append(dict(case_id=cid,source_sha256=digest(sources),raw_sources=len(sources),catalog_items=len(items),
            excluded=excluded,statuses={r:t.get('analysis_status') for r,t in tools.items()},
            source_counts={r:len(t.get('evidence_metadata',{}).get('documents',[])) for r,t in tools.items()},
            source_body_dedup_aliases=sum(len(s.get('metadata',{}).get('duplicate_source_aliases',[])) for s in sources),
            identical_ABC_sources=True,BC_payloads_equal=True,swaps=4,failed_case_retained=True))
        print('Frozen/rehearsed',cid,flush=True)
    save(output/'candidate_manifest.json',dict(cases=cases,input_frozen=True,selected_by_outcomes=False,all_candidates_retained=True,
        selection='All 27 paired dates from pre-outcome DB availability inventory; no outcome filtering',
        supersedes_80=False,original_candidates=ref(BASE/'candidate_manifest.json')))
    save(output/'regimes.json',regimes)
    save(output/'exposure_review.json',dict(cases=exposure,prior_request_audit=ref(exposure_source),prior80_manifest=ref(ROOT/'outputs/final80_inputs_20261022_v1/manifest.json'),
        policy='Disclosed retrospective paired comparison; no exclusion based on realized labels and no untouched-holdout claim',
        prior80_overlap=sum(c['previous_80_scored_case_overlap'] for c in exposure),
        prior_target_price_exposure=sum(c['seven_day_target_price_in_prior_actual_request'] for c in exposure)))
    with REFERENCE.open(encoding='utf-8-sig',newline='') as handle:
        calendar=sorted({r['Date'] for r in csv.DictReader(handle)})
    save(output/'calendar.json',dict(sessions=calendar,historical_vintage_certified=False,source=ref(REFERENCE)))
    save(output/'rehearsal.json',dict(status='passed_54_cases_actual_DB_sources_mock_generations',cases=summary,
        ABC_workflows=162,role_generalizations=216,other_analyses_preserved=648,failure_denominator_checks=54,
        model_calls=0,new_cost_usd='0',gold_labels_loaded=False,max_initial_input_tokens=max(r['input_tokens_estimate'] for r in requests),
        base_requests=54*15,request_sizes=requests))
    protocol=read(BASE/'protocol.json');protocol.update(version='maps_actual_db_54_v1',execution_enabled=True,
        status='frozen_DB_inputs_full_mock_passed',native_agent_formats_enabled=True,
        cases=dict(eligible_packets=54,company_date_packets=54,analysis_dates=sorted({c['as_of'][:10] for c in cases})),
        cohort=dict(dates=27,cases=54,start=cases[0]['as_of'][:10],end=cases[-1]['as_of'][:10],
            selection='All prior availability candidates; missing/stale fields retained; separate from previous80',
            previous_80_overlapping_cases=sum(c['previous_80_case_overlap'] for c in cases),untouched_holdout=False,historical_vintage_certified=False),
        native_generation='Actual production macro/geo/technology prompts/graphs; model snapshot standardized and retries disabled by bounded transport',
        source_freeze='Full DB retrieval source union frozen before any actual generation; native summaries not asserted as observations',
        gold_policy='Separate canonical KRX labels; score only after all generation frozen. 30d missing/pending actions disclosed.',
        opening_accounted_usd=OPENING,max_cost_usd=CAP,max_requests=54*28,
        role_conditions=f.HYBRIDS,conditions=list(f.CONDITIONS),regimes=dict(min_cases=15,min_dates=8))
    protocol['generation']['monetary_budget']=CAP
    protocol['budget']=dict(overall_cap_usd=CAP,opening_accounted_usd=OPENING,remaining_usd=str(Decimal(CAP)-Decimal(OPENING)),
        native_max_calls=324,ABC_max_calls=756,role_max_calls=432,max_total_calls=1512,
        cached_input_rate_per_million='1.25',input_rate_per_million='2.50',output_rate_per_million='10.00',
        official_source='https://developers.openai.com/api/docs/models/gpt-4o',checked_on='2026-10-23',
        per_request_reservation='Full 128000 input tokens plus output cap before send; unresolved usage stays reserved',
        full_context_worst_case_usd=str(Decimal(1512)*Decimal('.38')),
        completion_guaranteed_by_worst_case=False,
        base_ABC_and_roles_local_input_cost_estimate_usd=str(sum(Decimal(r['input_tokens_estimate'])*Decimal('2.50')/1000000 for r in requests)),
        base_ABC_and_roles_output_cap_cost_usd=str(sum(Decimal(r['max_output_tokens'])*Decimal('10')/1000000 for r in requests)),
        estimates_exclude_dynamic_final_growth_repairs_native_and_cache_discounts=True,
        stop_rule='Hard global $200 including previous accounted balance. No retries or automatic cap increase. Partial never complete.')
    sources=[ROOT/'rag_quality.py',ROOT/'retrieval_time.py',ROOT/'price_reference.py',ROOT/'integration_tools.py',
        ROOT/'evidence_contract.py',ROOT/'domain_reasoning.py',ROOT/'role_prompts.py',ROOT/'independent_reasoning.py',ROOT/'evidence_claims.py',
        ROOT/'benchmarks/db_abc.py',ROOT/'benchmarks/db_transport.py',ROOT/'benchmarks/final80_wire.py',ROOT/'benchmarks/request_runner.py',
        Path(__file__),ROOT/'scripts/db_native_agents.py',ROOT/'scripts/verify_db_asof_handoff.py',ROOT/'scripts/score_db_evaluation.py',
        ROOT/'benchmarks/score_forecasts.py',ROOT/'benchmarks/arima.py']
    for name in ('economy_agent/src/macro_agent','semiconductor_agent_design/app','market_agent','search_agent'):
        sources.extend((ROOT/name).rglob('*.py'))
    protocol['code']=[ref(p) for p in sorted(set(sources))]
    protocol['references']=[ref(output/'candidate_manifest.json'),ref(output/'regimes.json'),ref(output/'rehearsal.json'),ref(output/'calendar.json'),ref(output/'exposure_review.json'),
        ref(native_review),ref(access),ref(ROOT/'outputs/db_corporate_actions_20261023_v1/review.json'),
        ref(REFERENCE),ref(tool_root/'validation.json'),ref(ROOT/'outputs/db_rag_quality_20261023_v2/summary.json'),*references]
    save(output/'protocol.json',protocol)
    print('Full input freeze and mock complete. Native + ABC live transport released subject to gold binding and global cap.',flush=True)


def bind(plan,gold):
    manifest=read(plan/'candidate_manifest.json');labels=read(gold/'labels_unreleased.json')
    validation=read(gold/'validation.json')
    assert labels['case_manifest_sha256']==sha(plan/'candidate_manifest.json')
    assert not validation['DB_KRX_mismatch_dates']
    byid={r['case_id']:r for r in labels['cases']}
    prior=ROOT/'outputs/db_corporate_actions_20261023_v1/review.json';review=read(prior)
    calendar=ROOT/'outputs/final80_inputs_20261022_v1/calendar_review.json';cal=read(calendar)
    assert cal['status']=='complete' and all(not v['missing'] and not v['unexpected'] for v in cal['differences'].values())
    rows=[];pending=[]
    for case in manifest['cases']:
        source=read(checked(case['source']));context,_,_=prepare(source['sources'],source['task']);label=byid[case['id']]
        assert context['base_date']==label['base_session'] and Decimal(str(context['base_close']))==Decimal(label['base_close'])
        assert digest(source['sources'])==case['input_sha256']==source['source_sha256']
        assert review['coverage_start']<=label['base_session']<=review['coverage_end']
        for h,target in label['horizons'].items():
            if not target.get('target_session'):continue
            assert target['target_session']<=cal['coverage_end']
            if target['target_session']>review['coverage_end']:pending.append(dict(case_id=case['id'],horizon=h,target_session=target['target_session']))
        rows.append(dict(case_id=case['id'],source_sha256=source['source_sha256'],base_price_matched=True))
    assert not any(p['horizon'] in ('1','7') for p in pending)
    save(gold/'input_binding.json',dict(complete_RAG_input_binding=True,cases=rows,primary_7d_review_complete=True,
        gold=ref(gold/'labels_unreleased.json'),manifest=ref(plan/'candidate_manifest.json'),calendar=ref(calendar),action_review=ref(prior),
        auxiliary_action_review_pending=pending,auxiliary_policy='Primary includes all54. Report 30d only on labels with endpoint and covered action review; missing/pending counts always shown.',
        individual_returns_exposed=False))
    print('BOUND: all54 full RAG source hashes and official base prices; no future outcomes in stdout',flush=True)


def execute(plan,output,gold):
    from benchmarks.db_transport import DBRunner
    protocol=read(plan/'protocol.json')
    for item in protocol['code']+protocol['references']:checked(item)
    manifest=read(plan/'candidate_manifest.json');cases=manifest['cases']
    goldcheck=read(gold/'validation.json')
    assert not goldcheck['DB_KRX_mismatch_dates'] and goldcheck['input_manifest_sha256']==sha(plan/'candidate_manifest.json')
    assert goldcheck['comparison_left_source']=='canonical_official_reference'
    binding=read(gold/'input_binding.json')
    assert binding['complete_RAG_input_binding'] and binding['manifest']==ref(plan/'candidate_manifest.json')
    assert binding['gold']==ref(gold/'labels_unreleased.json') and goldcheck['gold_sha256']==sha(gold/'labels_unreleased.json')
    lock=ROOT/'benchmarks/runs/db54_experiment_lock.json'
    if lock.exists():raise ValueError('Existing DB54 experiment lock; recover its ledger, never reset the opening balance')
    output.mkdir(parents=True,exist_ok=False)
    save(lock,dict(output=str(output),protocol=ref(plan/'protocol.json'),opening_accounted_usd=OPENING,max_cost_usd=CAP,
        created_at_kst=datetime.now(ZoneInfo('Asia/Seoul')).isoformat()))
    save(output/'plan.json',dict(protocol=ref(plan/'protocol.json'),manifest=ref(plan/'candidate_manifest.json'),
        gold=ref(gold/'labels_unreleased.json'),binding=ref(gold/'input_binding.json'),regimes=ref(plan/'regimes.json')))
    sys.path[:0]=[str(ROOT/'economy_agent/src'),str(ROOT/'semiconductor_agent_design')]
    from dotenv import dotenv_values
    values=dotenv_values(ROOT.parent/'All_Agent/.env')
    os.environ.update({k:v for k,v in values.items() if v is not None})
    os.environ.update(ANONYMIZED_TELEMETRY='False',PGOPTIONS='-c default_transaction_read_only=on -c statement_timeout=30000',
        PGCONNECT_TIMEOUT='10',NEWS_DB_PATH=str(ROOT.parent/'All_Agent/news_data.db'))
    chroma=Path(values['CHROMA_PERSIST_DIR']);chroma=chroma if chroma.is_absolute() else ROOT.parent/'All_Agent'/chroma
    shutil.copytree(chroma,output/'chroma_snapshot');os.environ['CHROMA_PERSIST_DIR']=str(output/'chroma_snapshot')
    logging.disable(logging.CRITICAL)
    import price_reference
    from scripts.db_native_agents import run_case
    runner=DBRunner(output/'transport',max_requests=protocol['max_requests'],max_cost_usd=CAP,opening_accounted_usd=OPENING,
        timeout_seconds=120,protocol_path=plan/'protocol.json')
    records=[];native=[];started=time.time();halt=None
    (output/'native').mkdir()
    try:
        with price_reference.use(REFERENCE,sha(REFERENCE)):
            for number,case in enumerate(cases):
                source=read(checked(case['source']))
                # Native retrieval must match the frozen first-stage inputs before API sends.
                native_result=run_case(case,plan,output/'native',runner)
                native.append(native_result)
                if runner.halted or runner.blocked:raise RuntimeError('Bounded transport halted')
                results={};order=list(abc.CONDITIONS);random.Random(20261023+number).shuffle(order)
                for condition in order:
                    before=runner.snapshot();tick=time.perf_counter()
                    result=asyncio.run(abc.run(source['sources'],source['task'],condition,runner))
                    result.update(case_id=case['id'],condition=condition,original_input_sha256=case['input_sha256'],elapsed_seconds=time.perf_counter()-tick,
                        incremental_cost_usd=str(runner.known-Decimal(before['known_usage_cost_usd'])))
                    results[condition]=result;records.append(result);save(output/(case['id']+'_'+condition+'.json'),result)
                    print('SAVED',case['id'],condition,'calls',runner.sent,'accounted',runner.snapshot()['accounted_usd'],flush=True)
                    if runner.halted or runner.blocked:raise RuntimeError('Bounded transport halted')
                for condition,role in f.HYBRIDS.items():
                    before=runner.known;tick=time.perf_counter();index=abc.ROLES.index(role)
                    if len(results['generic_panel']['analyses'])==len(results['specialist_panel']['analyses'])==4:
                        prior=deepcopy(results['specialist_panel']['analyses']);prior[index]=deepcopy(results['generic_panel']['analyses'][index])
                        assert all(prior[j]==results['specialist_panel']['analyses'][j] for j in range(4) if j!=index)
                        result=asyncio.run(abc.run(source['sources'],source['task'],'specialist_panel',runner,prior_records=prior))
                    else:result=dict(report=None,calls=[],analyses=[],failure='Missing_parent_analysis',predictions={h:dict(prediction='INVALID',reason='generation_failed') for h in sf.HORIZONS})
                    result.update(case_id=case['id'],condition=condition,original_input_sha256=case['input_sha256'],
                        elapsed_seconds=time.perf_counter()-tick,incremental_cost_usd=str(runner.known-before),reuse=dict(role=role,other_three_preserved=True))
                    records.append(result);save(output/(case['id']+'_'+condition+'.json'),result)
                    print('SAVED',case['id'],condition,'calls',runner.sent,'accounted',runner.snapshot()['accounted_usd'],flush=True)
                    if runner.halted or runner.blocked:raise RuntimeError('Bounded transport halted')
                print('CASE COMPLETE',number+1,'/54',flush=True)
    except Exception as exc:
        halt=dict(type=type(exc).__name__,reason='Execution stopped; inspect transport/native validation before any new spend')
        save(output/'halt.json',halt)
        raise
    finally:
        runner.close()
        save(output/'summary.json',dict(**runner.snapshot(),elapsed_seconds=time.time()-started,native=native,stored_workflows=len(records),halt=halt))
        save(output/'predictions.json',records)
        complete=len(records)==54*7 and halt is None
        save(output/'generation_complete.json',dict(generation_frozen=True,all_primary_and_role_workflows_executed=complete,
            actual_generation=True,mock=False,files=[ref(p) for p in output.glob('*.json') if p.name!='generation_complete.json'],
            transport=ref(output/'transport/requests.jsonl.gz'),gold_decoded=False))
    print('ALL PREDICTIONS FROZEN; labels may now be opened for scoring.',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='command',required=True)
    p=sub.add_parser('freeze');p.add_argument('--tools',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p=sub.add_parser('run');p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--gold',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True);p.add_argument('--results',type=Path,required=True)
    p=sub.add_parser('bind');p.add_argument('--plan',type=Path,required=True);p.add_argument('--gold',type=Path,required=True)
    args=parser.parse_args()
    if args.command=='freeze':freeze(args.tools.resolve(),args.output.resolve())
    elif args.command=='bind':bind(args.plan.resolve(),args.gold.resolve())
    else:
        assert not args.results.exists(),'Result directory already exists'
        baseline=read(args.baseline/'validation.json')
        assert baseline['workflows']==216 and baseline['manifest']==ref(args.plan/'candidate_manifest.json')
        checked(baseline['predictions'])
        execute(args.plan.resolve(),args.output.resolve(),args.gold.resolve())
        from scripts.score_db_evaluation import score
        score(args.plan.resolve(),args.output.resolve(),args.baseline.resolve(),args.results.resolve())
