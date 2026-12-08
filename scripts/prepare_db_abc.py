"""Prepare a closed DB/RAG A/B/C protocol and real-tool input rehearsal, no APIs."""
import argparse
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from benchmarks import db_abc as abc
from benchmarks.final80_wire import expand,TABLE
from domain_reasoning import prepare,field_payload,FORECAST_POLICY
from retrieval_time import digest
from scripts.verify_db_asof_handoff import save,sha


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))


def run(tool_root,quality_root,output,price_alignment=None):
    output.mkdir(parents=True,exist_ok=False)
    verification=read(tool_root/'validation.json')
    assert 'cached_actual_query_embeddings' in verification['status'] and verification['original_files_unchanged']
    assert not verification['unexpected_http_attempts']
    inventory=ROOT/'outputs/db_rag_readiness_20261023_v1'
    quality=read(quality_root/'summary.json');cost=read(quality_root/'cost_receipt.json')
    sourcequality=read(inventory/'candidate_quality.json')
    coverage=read(inventory/'date_coverage.json')['provisional_after_point_in_time_adapters_and_db_market_bridge']
    aligned=read(Path(price_alignment)/'validation.json') if price_alignment else None
    aligned_cases={r['case_id']:r for r in aligned['cases']} if aligned else {}
    draft=[]
    for day in sourcequality['seven_day_dates']:
        for company in day['companies']:
            draft.append(dict(id=day['as_of']+'_'+company['company'],as_of=day['as_of']+'T09:00:00+09:00',
                company_code=company['company'],base_session=company['base_session'],
                flow_present_on_base=company['flow_present_on_base'],
                latest_technology_publication=company['latest_technology_publication'],
                latest_technology_age_days=company['latest_technology_age_days'],
                latest_news_publication=company['latest_news_publication'],
                auxiliary_30d_endpoint_available=day['as_of'] in coverage['30']['dates'],
                status='candidate_only_not_input_frozen',availability_basis='linked inventory snapshot, not a fresh complete DB export'))
            if aligned:
                item=draft[-1];price=aligned_cases[item['id']]
                assert price['base_session']==item['base_session']
                item['auxiliary_30d_endpoint_available']=price['horizon_target_sessions']['30'] is not None
                item['canonical_price_input']=price['canonical_input']
                item['price_basis']='KRX_12003_regular_raw'
    assert len(draft)==54
    save(output/'candidate_manifest.json',dict(cases=draft,selected_by_outcomes=False,input_frozen=False,
        inventory_sha256=sha(inventory/'candidate_quality.json'),all_candidates_retained=True))
    protocol=dict(version='maps_db_rag_abc_preparation_v1',execution_enabled=False,status='prepared_rehearsal_not_paid_release',
        candidate_cases=54,diagnostic_tool_cases=len(verification['cases']),source='existing DBs, production retrieval/tools with as_of',
        conditions=dict(A='single_llm: actual production core single condition on union of raw tool sources',
            B='generic_panel: four source partitions, common general analysis instructions, actual production validators/integrator',
            C='specialist_panel: four specialist field instructions and exact current production validators/integrator'),
        four_fields=['뉴스·공시','경제·정책','시장 가격·수급·기술지표','반도체 기술·사업화'],
        common_collection='Execute four as-of production tools once; share identical source ledgers. Do not feed generated tool summaries as observed facts.',
        transport='Existing final80_wire lossless shared-object/schema references; roundtrip asserted for every request; no source truncation.',
        claim_scope='Added specialist interpretation in the actual production reasoning core on real DB retrieval. Not total internal tool specialization, RAG vs no-RAG causality, or conversational selector quality.',
        upstream_native_analysis='Economy/technology tool-native model analysis is a common preprocessing cost, not a C-only advantage; preparation currently mocks it.',
        shared_hash_checks=['raw source union A/B/C equal','B/C same role evidence payload','same final policy/model/output schema','source IDs/date/body hash retained'],
        time=dict(cutoff='09:00 KST strictly prior',base='last verified common session before cutoff',
            target='first verified session on/after analysis date plus calendar horizon',primary_horizon=7,auxiliary=[1,30],
            missing_30d='retain case and mark unavailable, never invent or silently shrink primary cohort'),
        cohort=dict(candidate_dates=coverage['7']['dates'],stocks=['005930','000660'],frozen=False,
            missing_fields='retain cases and label missing/stale; no outcome-based replacement',
            exposure='Retrospective recorded-publication comparison; historical vintage not certified. Previous 80-case company/date overlap and RAG diagnostic reuse must be disclosed; not an untouched holdout.'),
        generation=dict(model_snapshot='gpt-4o-2024-08-06',temperature=0,seed=20260929,retries=0,
            initial_token_limit=3000,final_token_limit=6000,semantic_repair_attempts=1,forecast_policy=FORECAST_POLICY),
        calls=dict(abc_base_per_case=11,abc_max_per_case=14,abc_base_54=594,abc_max_54=756,
            optional_role_generalization_base_54=216,optional_role_generalization_max_54=432,
            native_tool_calls_and_embeddings='additional common collection cost; measure and budget before release'),
        budget=dict(overall_cap_usd='200',opening_accounted_usd=cost['accounted_total_usd'],pending_usd=cost['pending_reservation_usd'],
            remaining_usd=str(__import__('decimal').Decimal('200')-__import__('decimal').Decimal(cost['accounted_total_usd'])),
            live_transport='Reuse bounded RequestRunner with a newly frozen protocol; do not bypass its live-release gates.'),
        scoring=dict(primary='post-validation 7-day MCC',denominator='all released cases incl failure/abstention',
            extras=['accuracy','confusion matrix','coverage','initial vs final','numeric-only MAE with n','independent/reuse cost'],
            paired_date_block_bootstrap=dict(repetitions=10000,blocks=[4,2,6],CI=0.975),
            comparisons=['C-A','C-B'],practical_delta=0.05,MCC_undefined='not computable, never zero'),
        release_gates=['RAG gaps and duplicate/relevance policy recorded before cohort freeze','all candidate input snapshots frozen and hashes verified',
            'separate price-label file generated with endpoint coverage and price/calendar reconciliation',
            'case/date exposure ledger attached; no untouched-holdout claim',
            'bounded transport and worst-case native tool+ABC+repair cost plan frozen','full cohort offline rehearsal including failures and role replacement'],
        references=dict(actual_tools=str(tool_root),quality=str(quality_root),cost=str(quality_root/'cost_receipt.json')))
    if aligned:
        protocol['references']['price_alignment']=str(price_alignment)
        protocol['time']['price_basis']='unadjusted KRX regular-session OHLC, exact same source for base and labels'
        protocol['remaining_price_gate']='Use matched official inputs/labels and verify their binding; old DB/caches stay unchanged.'
    save(output/'protocol.json',protocol)
    # The preparation never decodes final-price labels or creates a live transport.
    import httpx
    def blocked(*args,**kwargs):raise AssertionError('No HTTP in DB A/B/C preparation')
    records=[]
    with patch.object(httpx.Client,'send',blocked),patch.object(httpx.AsyncClient,'send',blocked):
        for case in verification['cases']:
            cid=case['as_of']+'_'+case['company_code'];folder=tool_root/cid
            tools={r:read(folder/(r+'_tool_output.json')) for r in ('news','economy','market','technology')}
            sources=abc.source_union(tools)
            task=f"{case['company_code']} 기준일: {case['as_of']}, 1/7/30달력일"
            context,items,excluded=prepare(sources,task)
            if context['base_date']>=case['as_of']:raise AssertionError('Future base price')
            dest=output/cid;dest.mkdir()
            save(dest/'sources.json',dict(task=task,sources=sources,source_sha256=digest(sources),
                mock_tool_generation=True,actual_natural_query_embeddings=True,tool_folder=str(folder)))
            results={};calls={}
            for condition in abc.CONDITIONS:
                requests=[]
                def generate(wire):
                    requests.append(deepcopy(wire));return abc.mock_response(wire)
                results[condition]=asyncio.run(abc.run(sources,task,condition,generate,semantic_repair=True))
                calls[condition]=requests
                if results[condition]['report']['forecast_errors']:raise AssertionError('Mock forecasts failed production validators')
                save(dest/(condition+'_mock.json'),results[condition])
                # Exact original schemas and prompts; not simulated substitutes.
                save(dest/(condition+'_requests.json'),requests)
            assert len({v['source_sha256'] for v in results.values()})==1
            for i,role in enumerate(abc.ROLES):
                def unpack(request):
                    value=json.loads(request['messages'][1]['content']);table=value.pop(TABLE)
                    return expand(value,table)
                b=unpack(calls['generic_panel'][i])
                c=unpack(calls['specialist_panel'][i])
                assert b==c==field_payload(context,items,excluded,role)
                assert calls['generic_panel'][i]['messages'][0]['content']!=calls['specialist_panel'][i]['messages'][0]['content']
            swaps=[]
            for index,role in enumerate(abc.ROLES):
                original=results['specialist_panel']['report']['analyses']
                replaced=deepcopy(original)
                replaced[index]=deepcopy(results['generic_panel']['report']['analyses'][index])
                assert all(replaced[j]==original[j] for j in range(4) if j!=index)
                swap=asyncio.run(abc.run(sources,task,'specialist_panel',abc.mock_response,
                    semantic_repair=True,prior_records=replaced))
                assert swap['report'] and not swap['report']['forecast_errors'] and len(swap['calls'])==1
                save(dest/('generalize_'+role+'_mock.json'),swap)
                swaps.append(dict(role=role,replaced_analysis_sha256=digest(replaced[index]),
                    other_three_preserved=True,source_sha256=digest(sources),new_calls=1))
            failed=asyncio.run(abc.run(sources,task,'single_llm',lambda wire:(_ for _ in ()).throw(RuntimeError('offline failure sentinel'))))
            assert failed['report'] is None and len(failed['predictions'])==3 and len(failed['calls'])==1
            save(dest/'failure_denominator_check.json',failed)
            record=dict(case_id=cid,source_sha256=digest(sources),source_count=len(sources),
                accepted_catalog_items=len(items),excluded=excluded,base_date=context['base_date'],
                calls={k:len(v) for k,v in calls.items()},all_abc_sources_identical=True,B_C_role_payloads_identical=True,
                expected_mock_direction='ABSTAIN',forecast_errors=0,not_a_predictive_result=True)
            record['role_replacements']=swaps;record['failed_case_retained']=True
            save(dest/'validation.json',record);records.append(record)
    save(output/'validation.json',dict(status='passed_real_tool_source_ABC_production_core_mock_rehearsal',cases=records,
        actual_model_calls=0,actual_embedding_calls=0,new_cost_usd='0',candidate_cases=54,frozen_evaluation_cases=0,
        paid_release=False,actual_full_conversational_team=False,gold_labels_loaded=False,
        source_code_sha256={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'benchmarks/db_abc.py',Path(__file__),ROOT/'domain_reasoning.py',ROOT/'role_prompts.py')}))
    print('PASS: 4 actual-tool source cases x A/B/C; 54 candidate manifest; paid execution disabled',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--tools',type=Path,required=True)
    parser.add_argument('--quality',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--price-alignment',type=Path)
    args=parser.parse_args();run(args.tools.resolve(),args.quality.resolve(),args.output.resolve(),args.price_alignment)
