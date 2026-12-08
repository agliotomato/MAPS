"""Natural-query retrieval audit; actual embeddings, no prediction generation.

Uses production Chroma and technical search functions. Existing document vectors
are never used as query substitutes. Only embeddings can leave this process.
"""
import argparse
from decimal import Decimal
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
from scripts.verify_db_asof_handoff import save,sha

# Fixed before retrieval; URL targets establish source finding, not answer accuracy.
ECONOMIC_QUERIES=[
    ('bok','한국은행 기준금리 결정과 물가 성장 전망', 'bok.or.kr'),
    ('fomc','Federal Reserve FOMC September 2026 target federal funds rate decision','federalreserve.gov'),
    ('beige','Beige Book employment wages consumer spending September 2026','minneapolisfed.org'),
    ('fx','2026년 9월 17일 원달러 환율 일별 ECOS 시계열',None),
    ('export','2026년 9월 미국 반도체 대중국 수출통제 신규 규정 원문',None),
    ('samsung','삼성전자 반도체 금리 환율 전망',None),
    ('hynix','SK하이닉스 반도체 금리 환율 전망',None)]
TECH_QUERIES=[
    ('samsung_hbm','삼성전자 HBM4 양산 출하', '005930'),
    ('samsung_ssd','Samsung PM1763 SSD mass production performance', '005930'),
    ('hynix_hbm','SK하이닉스 HBM3E 양산 수율', '000660'),
    ('hynix_bonding','SK hynix hybrid bonding HBM4 packaging', '000660'),
    ('paper_bonding','hybrid bonding copper interconnect HBM thermal resistance', None),
    ('absent_contract','SK하이닉스 2026년 9월 17일 신규 수주 계약 공시 원문', '000660')]


def quality(rows,query,company=None):
    from app.rag.lexical import _query_terms, company_matches
    texts=[str(r.get('text') or r.get('content') or '') for r in rows]
    hashes=[hashlib.sha256(t.strip().encode()).hexdigest() for t in texts]
    urls=[r.get('url') or (r.get('metadata') or {}).get('url') for r in rows]
    terms=_query_terms(query)
    return dict(returned=len(rows),unique_bodies=len(set(hashes)),duplicate_body_count=len(hashes)-len(set(hashes)),
        unique_source_urls=len(set(u for u in urls if u)),empty_bodies=sum(not t.strip() for t in texts),
        company_mismatch_count=sum(not company_matches(r,company) for r in rows) if company else None,
        query_token_overlap=[sum(t in (str(r.get('title') or '')+' '+body).casefold() for t in terms) for r,body in zip(rows,texts)],
        note='Token overlap and source match are diagnostic heuristics, not relevance judgments or recall gold.')


def run(output, embedding_cache=None):
    output.mkdir(parents=True,exist_ok=False)
    values=dotenv_values(ROOT.parent/'All_Agent/.env')
    values.update({k:v for k,v in dotenv_values(ROOT/'.env').items() if v})
    os.environ.update({k:v for k,v in values.items() if v is not None})
    os.environ.update(ANONYMIZED_TELEMETRY='False',PGOPTIONS='-c default_transaction_read_only=on -c statement_timeout=30000',
                      PGCONNECT_TIMEOUT='10',NEWS_DB_PATH=str(ROOT.parent/'All_Agent/news_data.db'))
    logging.disable(logging.CRITICAL)
    model=os.environ.get('EMBEDDING_MODEL','text-embedding-3-small')
    if model!='text-embedding-3-small':raise ValueError('Only checked embedding model allowed')
    original=Path(values['CHROMA_PERSIST_DIR'])
    if not original.is_absolute():original=ROOT.parent/'All_Agent'/original
    protected=[p for p in original.rglob('*') if p.is_file()]+[ROOT.parent/'All_Agent/news_data.db']
    before={str(p):sha(p) for p in protected}
    shutil.copytree(original,output/'chroma_snapshot')
    os.environ['CHROMA_PERSIST_DIR']=str(output/'chroma_snapshot')
    save(output/'query_protocol.json',dict(defined_before_retrieval=True,economy=ECONOMIC_QUERIES,technology=TECH_QUERIES,
         dates=['2026-09-03','2026-09-18'],expected_source_is_not_full_relevance_gold=True))
    import httpx
    if embedding_cache:
        saved=json.loads(Path(embedding_cache).read_text(encoding='utf8'))
        assert saved['mode']=='actual_natural_query_embedding' and saved['model']==model
        cache=saved['vectors']
        assert all(q in cache for _,q,_ in ECONOMIC_QUERIES)
        save(output/'query_embeddings.json',saved)
        save(output/'cost_receipt.json',dict(actual_embedding_requests=0,actual_generation_calls=0,
             incremental_cost_usd='0',accounted_total_usd='92.09395806',pending_reservation_usd='0',
             reused_embedding_cache=dict(path=str(embedding_cache),sha256=sha(Path(embedding_cache)))))
    else:
        cache=fresh_embeddings(output,model)
    retrieval_audit(output,cache,before)


def fresh_embeddings(output,model):
    # A single batch, zero retries. Reserve the full per-input model limit before send.
    inputs=[q for _,q,_ in ECONOMIC_QUERIES]
    opening=Decimal('92.0939550');rate=Decimal('0.02')
    reserved=Decimal(len(inputs)*8192)*rate/1000000
    assert reserved<Decimal('0.05') and opening+reserved<Decimal('200')
    save(output/'embedding_reservation.json',dict(status='reserved_before_send',model=model,requests=1,
         inputs=len(inputs),reserved_usd=str(reserved),opening_accounted_usd=str(opening),overall_cap_usd='200',
         audit_incremental_cap_usd='0.05',price_per_million=str(rate),
         pricing_source='https://developers.openai.com/api/docs/models/text-embedding-3-small',checked_on='2026-10-23',retries=0))
    import httpx
    from openai import OpenAI
    sends=[];original_send=httpx.Client.send
    def embeddings_only(client,request,*args,**kwargs):
        if request.url.host!='api.openai.com' or request.url.path!='/v1/embeddings' or request.method!='POST':
            raise AssertionError('Only the single declared embedding request is authorized here')
        if sends:raise AssertionError('One embedding batch only')
        sends.append('embedding_batch')
        return original_send(client,request,*args,**kwargs)
    with patch.object(httpx.Client,'send',embeddings_only):
        with OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url='https://api.openai.com/v1',max_retries=0,timeout=45,
                    http_client=httpx.Client(trust_env=False,follow_redirects=False,timeout=45)) as client:
            try:
                response=client.embeddings.create(model=model,input=inputs,encoding_format='float')
            except Exception as exc:
                save(output/'embedding_failure.json',dict(type=type(exc).__name__,unknown_reserved_usd=str(reserved),
                     actual_generation_calls=0,attempted_embedding_requests=len(sends)))
                raise RuntimeError('Embedding audit failed; reservation preserved; no retry') from None
    cache={inputs[r.index]:r.embedding for r in response.data}
    assert len(cache)==len(inputs) and all(len(v)==1536 for v in cache.values())
    cost=Decimal(response.usage.prompt_tokens)*rate/1000000
    assert cost<=reserved
    save(output/'query_embeddings.json',dict(model=model,mode='actual_natural_query_embedding',vectors=cache))
    save(output/'cost_receipt.json',dict(actual_embedding_requests=1,actual_embedding_inputs=len(inputs),actual_generation_calls=0,
        provider_request_id=getattr(response,'_request_id',None),usage=response.usage.model_dump(),
        incremental_cost_usd=str(cost),opening_accounted_usd=str(opening),accounted_total_usd=str(opening+cost),
        pending_reservation_usd='0',billing_invoice_verified=False))
    return cache


def retrieval_audit(output,cache,before):
    import httpx
    from chromadb.api.models.Collection import Collection
    original_query=Collection.query
    def cached_actual_query(self,*args,**kwargs):
        texts=kwargs.pop('query_texts')
        kwargs['query_embeddings']=[cache[t] for t in texts]
        return original_query(self,*args,**kwargs)
    def no_http(*args,**kwargs):raise AssertionError('No generation, fresh embedding or external fetching in retrieval phase')
    from macro_agent.db.vector.repository import query_vector_db
    from app.rag.retriever import search
    from search_agent.db_retrieval import search_from_db
    records=[]
    with patch.object(Collection,'query',cached_actual_query),patch.object(httpx.Client,'send',no_http),patch.object(httpx.AsyncClient,'send',no_http):
        for day in ('2026-09-03','2026-09-18'):
            for name,query,target in ECONOMIC_QUERIES:
                with rt.scope(day) as scope:
                    rows=query_vector_db(query,n_results=5)
                    source_rank=next((i for i,r in enumerate(rows,1) if target and target in r['metadata'].get('url','')),None)
                    rec=dict(id=day+'_economy_'+name,role='economy',as_of=day,query=query,expected_source_host=target,
                        expected_source_rank=source_rank,results=rows,quality=quality(rows,query),trace=scope['events'])
                    save(output/(rec['id']+'.json'),rec);records.append(rec)
            for name,query,company in TECH_QUERIES:
                with rt.scope(day) as scope:
                    rows=search(query,top_k=5,filter_company=company)
                    rec=dict(id=day+'_technology_'+name,role='technology',as_of=day,query=query,company=company,
                        configured_backend='PostgreSQL lexical fallback; Qdrant disabled' if os.environ.get('RAG_QDRANT_DISABLED')=='1' else 'production search configuration',
                        results=rows,quality=quality(rows,query,company),trace=scope['events'])
                    save(output/(rec['id']+'.json'),rec);records.append(rec)
            for company in ('삼성전자','SK하이닉스'):
                with rt.scope(day):
                    result=search_from_db(company,5)
                    save(output/(day+'_news_'+('005930' if company=='삼성전자' else '000660')+'.json'),result)
            print(day,'natural-query retrieval checked',flush=True)
    assert all(sha(Path(p))==v for p,v in before.items())
    save(output/'summary.json',dict(status='actual_retrieval_complete_requires_content_review',queries=len(records),
        economy_queries=14,technology_queries=12,original_files_unchanged=True,cost_receipt='cost_receipt.json',
        results=[{k:r[k] for k in ('id','role','as_of','query','quality')} | {k:r[k] for k in ('expected_source_host','expected_source_rank') if k in r} for r in records],
        full_relevance_or_recall_gold=False,controller_sha256=sha(Path(__file__)),protected_file_hashes=before))
    print('PASS: actual embeddings and production searches; no forecast generation',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--embedding-cache',type=Path)
    args=parser.parse_args();run(args.output.resolve(),args.embedding_cache)
