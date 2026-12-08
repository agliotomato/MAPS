"""Real read-only DB/tool execution with mock generation.

Stored document vectors exercise Chroma ranking without external API calls. This
proves source/time handoff, not semantic retrieval quality or prediction accuracy.
--embedding-cache instead reuses an audited actual natural-query embedding batch.
"""
import argparse
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'economy_agent/src'),str(ROOT/'semiconductor_agent_design')]
from dotenv import dotenv_values
import retrieval_time as rt


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf8') as handle:
        json.dump(value,handle,ensure_ascii=False,indent=2,default=str,allow_nan=False)
        handle.write('\n')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def run(output, embedding_cache=None, price_reference_path=None, manifest=None):
    output.mkdir(parents=True,exist_ok=False)
    values=dotenv_values(ROOT.parent/'All_Agent/.env')
    os.environ.update({k:v for k,v in values.items() if v is not None})
    os.environ.update(OPENAI_API_KEY='mock-no-network',ANONYMIZED_TELEMETRY='False',
        PGOPTIONS='-c default_transaction_read_only=on -c statement_timeout=30000',PGCONNECT_TIMEOUT='10',
        NEWS_DB_PATH=str(ROOT.parent/'All_Agent/news_data.db'))
    original=Path(values['CHROMA_PERSIST_DIR']);original=original if original.is_absolute() else ROOT.parent/'All_Agent'/original
    protected=[p for p in original.rglob('*') if p.is_file()]
    protected += [ROOT.parent/'All_Agent/news_data.db',ROOT/'market_agent/market_agent_data/market_price_data.csv',ROOT/'market_agent/market_agent_data/market_flow_data.csv']
    hashes={str(p):sha(p) for p in protected}
    actual_embeddings = None
    if embedding_cache:
        actual_embeddings = json.loads(Path(embedding_cache).read_text(encoding='utf8'))
        if actual_embeddings['mode'] != 'actual_natural_query_embedding':
            raise ValueError('Only actual natural-query embeddings may be replayed')
    shutil.copytree(original,output/'chroma_snapshot')
    os.environ['CHROMA_PERSIST_DIR']=str((output/'chroma_snapshot').resolve())
    logging.disable(logging.CRITICAL)
    import psycopg2
    actual_connect=psycopg2.connect
    connections=[]
    def readonly(*args,**kwargs):
        con=actual_connect(*args,**kwargs);con.set_session(readonly=True)
        connections.append('read_only_postgres');return con
    network=[]
    def forbidden(*args,**kwargs):
        network.append('unexpected_HTTP')
        with (output/'blocked_http_attempts.jsonl').open('a',encoding='utf8') as handle:
            handle.write(json.dumps(dict(attempt=len(network),blocked_before_transport=True))+'\n')
        raise AssertionError('No external HTTP/API in this dry run')
    import httpx
    from chromadb.api.models.Collection import Collection
    original_query=Collection.query
    embedding_receipts=[]
    def stored_vector_query(self,*args,**kwargs):
        if kwargs.get('query_texts'):
            query=kwargs.pop('query_texts')
            if actual_embeddings:
                kwargs['query_embeddings']=[actual_embeddings['vectors'][text] for text in query]
            else:
                vectors=self.get(ids=kwargs['ids'],include=['embeddings'])['embeddings']
                kwargs['query_embeddings']=[vectors[0].tolist()]
            embedding_receipts.append(dict(query=query,eligible_ids=list(kwargs['ids']),
                mode='cached_actual_natural_query_embedding' if actual_embeddings else 'mock_query_embedding_from_existing_document_vector',
                not_semantic_search_quality=not bool(actual_embeddings)))
        return original_query(self,*args,**kwargs)
    from macro_agent.nodes import macro_analyst,geo_analyst
    from app.agent import steps,reporter
    import integration_tools as tools
    active={};cases=[]
    def capture(name,payload):
        save(active['folder']/(name+'.json'),dict(kind='actual_production_model_input_mock_response',
            payload=payload,payload_sha256=rt.digest(payload)))
        active.setdefault('inputs',{})[name]=payload
    def macro_mock(payload):
        capture('economy_macro_input',payload)
        return dict(is_my_domain=True,macro_analysis=dict(phase='UNKNOWN',key_data_points={}),
            overall_risk_level=None,confidence_score=0,summary='MOCK dry-run, no forecast',data_sources=[],key_signals=[])
    def geo_mock(payload):
        capture('economy_geo_input',payload)
        return dict(overall_geo_risk='UNKNOWN',risk_events=[],watchlist=[])
    def technology_mock(system,user):
        number=active.get('technical_calls',0);active['technical_calls']=number+1
        capture('technology_input_'+str(number+1),dict(system=system,user=user))
        if number==0:return dict(innovation_score=1,trl=1,reproducibility='low',prior_art_exists=False,key_claims=[],summary='MOCK no quality claim')
        if number==1:return dict(beneficiaries=[dict(company=active['company'],code=active['code'],reason='MOCK')],threats=[],ripple_effects=[],competitive_summary='MOCK')
        return dict(p_realization=0,p_benefit=0,impact_magnitude='small',time_horizon='short',ev_score='low',rationale='MOCK')
    def headline_mock(system,user):
        capture('technology_reporter_input',dict(system=system,user=user))
        return 'MOCK report heading, no quality or forecast claim'
    with ExitStack() as stack:
        if price_reference_path:
            import price_reference
            stack.enter_context(price_reference.use(price_reference_path,sha(Path(price_reference_path))))
        stack.enter_context(patch('psycopg2.connect',readonly))
        stack.enter_context(patch.object(httpx.Client,'send',forbidden))
        stack.enter_context(patch.object(httpx.AsyncClient,'send',forbidden))
        stack.enter_context(patch.object(Collection,'query',stored_vector_query))
        stack.enter_context(patch.object(macro_analyst,'_invoke_llm',macro_mock))
        stack.enter_context(patch.object(geo_analyst,'_invoke_geo_llm',geo_mock))
        stack.enter_context(patch.object(steps,'call_llm_json',technology_mock))
        stack.enter_context(patch.object(reporter,'call_llm',headline_mock))
        dates = sorted({row['as_of'][:10] for row in json.loads(Path(manifest).read_text(encoding='utf8'))['cases']}) if manifest else ('2026-09-03','2026-09-18')
        for day in dates:
            for code,company in (('005930','삼성전자'),('000660','SK하이닉스')):
                folder=output/(day+'_'+code);folder.mkdir()
                active.clear();active.update(folder=folder,company=company,code=code,inputs={})
                with rt.scope(day) as scope:
                    outputs={}
                    outputs['news']=json.loads(tools.search_news_and_disclosures(company,news_count=3,as_of=day))
                    outputs['economy']=json.loads(tools.analyze_macro_economy(company+' 반도체 금리 환율 전망',as_of=day))
                    outputs['market']=json.loads(tools.analyze_market_technicals(False,code,as_of=day))
                    outputs['technology']=json.loads(tools.analyze_semiconductor_tech(company+' HBM',as_of=day))
                    for role,value in outputs.items():save(folder/(role+'_tool_output.json'),value)
                    save(folder/'retrieval_trace.json',scope['events'])
                checks={}
                econ=outputs['economy'].get('evidence_metadata',{}).get('documents',[])
                tech=outputs['technology'].get('evidence_metadata',{}).get('documents',[])
                for role,documents,prefix in (('economy',econ,'economy_'),('technology',tech,'technology_')):
                    def strings(value):
                        if isinstance(value,str):return [value]
                        if isinstance(value,dict):return [s for v in value.values() for s in strings(v)]
                        return []
                    text='\n'.join(strings({k:v for k,v in active['inputs'].items() if k.startswith(prefix)}))
                    matches=[dict(source_id=d.get('source_id') or d.get('id'),title=d.get('title'),
                        text_sha256=hashlib.sha256(str(d.get('content') or '').encode()).hexdigest(),
                        prefix_present_in_actual_model_input=str(d.get('content') or '').strip()[:80] in text)
                        for d in documents if str(d.get('content') or '').strip()]
                    checks[role]=dict(documents=len(documents),matched_documents=sum(m['prefix_present_in_actual_model_input'] for m in matches),matches=matches)
                    assert not matches or any(m['prefix_present_in_actual_model_input'] for m in matches),(day,code,role,'DB content not delivered')
                assert not outputs['economy']['evidence_metadata'].get('metrics'), 'Unknown-release macro rows must be withheld'
                for row in outputs['market'].get('reports',[]):assert row['as_of_date']<day
                assert outputs['news']['evidence_metadata']['documents']
                assert not any(v.get('analysis_status')=='error' for v in outputs.values()),(day,code,'tool error')
                save(folder/'input_provenance_checks.json',checks)
                cases.append(dict(as_of=day,company_code=code,checks=checks,trace_events=len(scope['events']),
                    news_documents=len(outputs['news']['evidence_metadata']['documents']),mock_generation_inputs=len(active['inputs'])))
                print(day,code,'DB-to-agent-input checked',flush=True)
    assert not network and all(sha(Path(path))==value for path,value in hashes.items())
    save(output/'validation.json',dict(status='passed_real_DB_handoff_with_mock_generation_and_cached_actual_query_embeddings' if actual_embeddings else 'passed_real_DB_handoff_with_mock_generation_and_query_embeddings',
        cases=cases,read_only_postgres_connections=len(connections),original_files_unchanged=True,
        actual_model_calls=0,actual_embedding_calls=0,new_model_cost_usd='0',unexpected_http_attempts=network,
        mock_query_embeddings=embedding_receipts,
        embedding_cache_sha256=sha(Path(embedding_cache)) if embedding_cache else None,
        price_reference=dict(path=str(price_reference_path),sha256=sha(Path(price_reference_path))) if price_reference_path else None,
        scope='Production tools/DB queries and prompt construction real; generation mocked; cached actual natural query embeddings.' if actual_embeddings else 'Production tools/DB queries and prompt construction real; generation and query embedding mocked. No predictive or retrieval-quality claim.',
        protected_file_hashes=hashes,controller_sha256=sha(Path(__file__))))
    print(f'PASS: {len(cases)} DB cases, actual tool inputs, no paid APIs',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--embedding-cache',type=Path)
    parser.add_argument('--price-reference',type=Path)
    parser.add_argument('--manifest',type=Path)
    args=parser.parse_args()
    run(args.output.resolve(),args.embedding_cache,args.price_reference,args.manifest)
