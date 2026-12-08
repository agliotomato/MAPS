"""Read existing DB/catalogue metadata and date coverage; no generation or ingestion.

Remote SQL is read-only, local SQLite opens mode=ro, and Chroma is inspected via
SQLite without constructing an embedding client. No credentials are serialized.
"""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from zoneinfo import ZoneInfo

from dotenv import dotenv_values
import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT.parent/'All_Agent'
COMPANIES = {'005930':('samsung','삼성전자'), '000660':('hynix','하이닉스')}


def save(path, value):
    with path.open('x', encoding='utf8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, default=str, allow_nan=False)
        handle.write('\n')


def ref(path):
    return dict(path=str(path.resolve()), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def span(values):
    values = sorted(str(x) for x in values if x)
    return dict(earliest=values[0] if values else None, latest=values[-1] if values else None)


def names(text):
    return [code for code, aliases in COMPANIES.items() if any(a in text.casefold() for a in aliases)]


def connect(dsn):
    con = psycopg2.connect(dsn, connect_timeout=10,
        options='-c statement_timeout=30000 -c default_transaction_read_only=on')
    con.set_session(readonly=True, isolation_level='REPEATABLE READ')
    return con


def postgres(dsn):
    with connect(dsn) as con, con.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('SHOW transaction_read_only'); assert cur.fetchone()['transaction_read_only']=='on'
        cur.execute("SELECT table_schema,table_name FROM information_schema.tables WHERE table_type='BASE TABLE' AND table_schema IN ('public','economy') ORDER BY 1,2")
        tables=cur.fetchall(); inventory=[]
        for table in tables:
            schema,name=table['table_schema'],table['table_name']
            cur.execute('SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position',(schema,name))
            columns=cur.fetchall()
            cur.execute(sql.SQL('SELECT count(*) AS n FROM {}.{}').format(sql.Identifier(schema),sql.Identifier(name)))
            row=dict(schema=schema,table=name,rows=cur.fetchone()['n'],columns=columns,time_ranges={})
            for column in columns:
                if column['data_type'] in ('date','timestamp with time zone','timestamp without time zone'):
                    cur.execute(sql.SQL('SELECT min({}) AS earliest,max({}) AS latest FROM {}.{}').format(
                        sql.Identifier(column['column_name']),sql.Identifier(column['column_name']),sql.Identifier(schema),sql.Identifier(name)))
                    row['time_ranges'][column['column_name']]=dict(cur.fetchone())
            inventory.append(row)
        cur.execute("SELECT d.doc_uid,d.source,d.source_type,d.title,d.url,d.published_at,d.collected_at,d.tags,d.extra,coalesce(d.content,'') AS content,coalesce(d.summary,'') AS summary,count(c.id) AS chunks,count(c.id) FILTER(WHERE length(btrim(coalesce(c.chunk_text,'')))>0) AS nonempty_chunks FROM public.tech_documents d LEFT JOIN public.tech_document_chunks c USING(doc_uid) GROUP BY d.id ORDER BY d.doc_uid")
        documents=[]
        for row in cur.fetchall():
            content=row.pop('content');summary=row.pop('summary');extra=row.pop('extra') or {}
            declared=str(extra.get('company_code') or extra.get('company') or '')
            row.update(content_characters=len(content.strip()),summary_characters=len(summary.strip()),
                content_sha256=hashlib.sha256(content.encode()).hexdigest() if content else None,
                declared_company=declared, title_company_candidates=names(row['title'] or ''),
                name_mention_candidates=names((row['title'] or '')+' '+content+' '+summary+' '+' '.join(row['tags'] or [])),
                publication_precision_hint={k:extra[k] for k in ('published_raw','year','content_basis','source_tier') if k in extra})
            documents.append(dict(row))
        cur.execute('SELECT company_code,trade_date FROM public.price_daily ORDER BY company_code,trade_date')
        prices=defaultdict(list)
        for row in cur.fetchall(): prices[row['company_code']].append(row['trade_date'].isoformat())
        cur.execute('SELECT metric_name,time,created_at,updated_at,metadata FROM economy.macro_metrics ORDER BY metric_name,time')
        macro=[]
        for row in cur.fetchall():
            meta=row.pop('metadata') or {}
            row['availability_metadata']={k:meta[k] for k in ('published_at','release_date','realtime_start','realtime_end','vintage_date','available_at') if k in meta}
            macro.append(dict(row))
        cur.execute("SELECT company_code,count(*) AS n,min(published_at) AS earliest,max(published_at) AS latest,count(*) FILTER(WHERE extracted IS NOT NULL AND extracted<>'{}'::jsonb) AS nonempty_extracted FROM public.disclosures GROUP BY company_code ORDER BY company_code")
        disclosures=[dict(row) for row in cur.fetchall()]
        cur.execute("SELECT id,title,published_date,crawled_at,vector_ingested,vector_chunks,length(coalesce(body,'')) AS body_characters FROM economy.news_articles ORDER BY published_date")
        economic_news=[dict(row) for row in cur.fetchall()]
        return dict(read_only=True,tables=inventory,technology_documents=documents,price_sessions=dict(prices),
            macro_rows=macro,disclosures_by_company=disclosures,economic_news=economic_news)


def sqlite_news(path):
    before=ref(path)
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as con:
        con.execute('PRAGMA query_only=ON');con.row_factory=sqlite3.Row
        tables=[]
        for table,col in [('news','pub_date'),('disclosure','filed_at'),('threads_post','posted_at')]:
            rows=[dict(r) for r in con.execute(f'SELECT * FROM "{table}"')]
            table_rows=[]
            for r in rows:
                body=str(r.get('content') or r.get('description') or '')
                table_rows.append(dict(id=r['id'],title=r.get('title'),published=r.get(col),
                    body_characters=len(body.strip()),full_content_characters=len(str(r.get('content') or '').strip()),
                    company_id=r.get('company_id'),name_mention_candidates=names(str(r.get('title') or '')+' '+body)))
            tables.append(dict(table=table,rows=len(rows),publication_range=span(r.get(col) for r in rows),documents=table_rows))
        company=[dict(r) for r in con.execute('SELECT id,corp_name,stock_code FROM company')]
    assert before==ref(path)
    return dict(file=before,read_only=True,company=company,tables=tables)


def chroma(path):
    before=ref(path)
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as con:
        con.execute('PRAGMA query_only=ON')
        collections=[dict(zip(('id','name','dimension'),r)) for r in con.execute('SELECT id,name,dimension FROM collections')]
        chunks={}
        for ident,key,s,i,f,b in con.execute('SELECT id,key,string_value,int_value,float_value,bool_value FROM embedding_metadata'):
            chunks.setdefault(ident,{})[key]=next((v for v in (s,i,f,b) if v is not None),None)
        created=dict(con.execute('SELECT id,created_at FROM embeddings'))
        docs={}
        for ident,row in chunks.items():
            key=row.get('url') or row.get('content_hash') or str(ident)
            d=docs.setdefault(key,{k:row.get(k) for k in ('url','title','source_type','published_date','date_source','retrieved_at','ingested_at')})
            d.setdefault('chunk_ids',[]).append(ident)
            d['body_characters']=d.get('body_characters',0)+len(str(row.get('chroma:document') or ''))
            d.setdefault('embedding_created_at',[]).append(created.get(ident))
    assert before==ref(path)
    return dict(file=before,read_only=True,collections=collections,chunks=len(chunks),unique_documents=len(docs),
        documents=list(docs.values()),published_range=span(d['published_date'] for d in docs.values()),
        note='Raw SQLite metadata only; no Chroma client, embedding generation or vector query executed.')


def market_files():
    results=[]
    for base in (ROOT,ARCHIVE):
        for name in ('market_price_data.csv','market_flow_data.csv'):
            path=base/'market_agent/market_agent_data'/name
            if not path.exists():continue
            groups=defaultdict(list)
            with path.open(encoding='utf-8-sig',newline='') as handle:
                reader=csv.DictReader(handle)
                for row in reader:
                    code=str(row.get('AssetCode') or row.get('Code') or '')
                    if code.isdigit():code=code.zfill(6)
                    if code not in COMPANIES:continue
                    day=str(row.get('Date') or '')[:10].replace('/','-')
                    if day:date.fromisoformat(day);groups[code].append(day)
            results.append(dict(file=ref(path),active_path=base==ROOT,kind='price' if 'price' in name else 'flow',
                by_company={c:dict(rows=len(ds),dates=sorted(set(ds)),**span(ds)) for c,ds in groups.items()}))
    return results


def endpoints(sessions,start,horizon):
    nominal=date.fromisoformat(start)+timedelta(days=horizon)
    return next((d for d in sessions if d>=nominal.isoformat()),None)


def coverage(pg,ch,files):
    sessions=sorted(set(pg['price_sessions'].get('005930',[])) & set(pg['price_sessions'].get('000660',[])))
    first_public=min(d['published_date'] for d in ch['documents'] if d.get('published_date'))
    # A date-only publication is conservatively available the following local day.
    first_day=(date.fromisoformat(first_public)+timedelta(days=1)).isoformat()
    dates=[d for d in sessions if d>=first_day and all(sum(x<d for x in pg['price_sessions'][c])>=273 for c in COMPANIES)]
    horizons={}
    for h in (1,7,30):
        valid=[d for d in dates if endpoints(sessions,d,h)]
        horizons[str(h)]=dict(date_count=len(valid),company_date_cases=2*len(valid),**span(valid),dates=valid)
    active=next((f for f in files if f['active_path'] and f['kind']=='price'),None)
    if active is None:active=next((f for f in files if f['kind']=='price'),None)
    max_cache=min((r['latest'] for r in active['by_company'].values()),default=None) if active else None
    compatible=[d for d in dates if max_cache and d<=max_cache]
    return dict(current_chroma_earliest_publication=first_public,conservative_first_analysis_date=first_day,
        postgres_common_sessions=span(sessions),current_market_cache_last_date=max_cache,
        dates_with_current_chroma_and_nonstale_market_cache=compatible,
        provisional_after_point_in_time_adapters_and_db_market_bridge=horizons,
        strict_point_in_time_certified_cases=0,
        limitations=['Date counts prove endpoint/history availability only; not qualified or independent evaluation cases.',
            'Macro observation time is not release time; historical revisions/releases need verification.',
            'Existing documents were collected/ingested after many candidate dates; historical bodies unverified.',
            'Price daily dates/adjustment/provider require calendar/corporate-action audit before use as gold.',
            'Prior final80 dates/labels are already exposed; do not describe overlapping dates as unseen holdout.'])


def technical_search(values):
    os.environ.update({k:v for k,v in values.items() if v is not None})
    os.environ.update(PGOPTIONS='-c default_transaction_read_only=on -c statement_timeout=30000',PGCONNECT_TIMEOUT='10')
    sys.path.insert(0,str(ROOT/'semiconductor_agent_design'))
    from app.rag.lexical import search_lexical_payload,requested_company
    results=[]
    for query in ('Samsung HBM 삼성전자','SK hynix HBM 하이닉스'):
        company=requested_company(query)
        hits=search_lexical_payload(query,top_k=10,company=company)
        results.append(dict(query=query,company=company,returned=len(hits),
            hits=[{k:r.get(k) for k in ('id','doc_uid','title','source_type','company','published_at','score')} |
                  dict(body_characters=len(str(r.get('text') or '')),body_sha256=hashlib.sha256(str(r.get('text') or '').encode()).hexdigest()) for r in hits]))
    return dict(actual_product_function='app.rag.lexical.search_lexical_payload',retrieval_only=True,
        date_cutoff_supported=False,model_calls=0,embedding_calls=0,queries=results)


def audit(output):
    output.mkdir(parents=True,exist_ok=False)
    values=dotenv_values(ARCHIVE/'.env')
    pg=postgres(values['POSTGRES_DSN']);save(output/'postgres_inventory.json',pg)
    print('PostgreSQL inventory saved',flush=True)
    if values.get('TIMESCALE_DSN') and values['TIMESCALE_DSN']!=values['POSTGRES_DSN']:
        save(output/'timescale_inventory.json',postgres(values['TIMESCALE_DSN']))
    news=sqlite_news(ARCHIVE/'news_data.db');save(output/'news_inventory.json',news)
    path=Path(values.get('CHROMA_PERSIST_DIR','data/chroma_db'));path=path if path.is_absolute() else ARCHIVE/path
    ch=chroma(path/'chroma.sqlite3');save(output/'chroma_inventory.json',ch)
    files=market_files();save(output/'market_cache_inventory.json',files)
    dates=coverage(pg,ch,files);save(output/'date_coverage.json',dates)
    try:search=technical_search(values)
    except Exception as e:search=dict(status='failed',error_type=type(e).__name__,model_calls=0,embedding_calls=0)
    save(output/'technical_search_probe.json',search)
    summary=dict(status='inventory_complete_not_ready_for_paid_evaluation',checked_at_kst=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        read_only=True,controller=ref(Path(__file__)),actual_model_calls=0,actual_embedding_calls=0,new_model_cost_usd='0',
        qdrant_enabled_in_current_product=values.get('RAG_QDRANT_DISABLED','0').lower() not in ('1','true','yes','y'),
        qdrant_point_inventory_not_queried=True,technology_documents=len(pg['technology_documents']),
        technology_chunks=next(t['rows'] for t in pg['tables'] if t['table']=='tech_document_chunks'),
        chroma_unique_documents=ch['unique_documents'],chroma_chunks=ch['chunks'],date_coverage=dates,
        files=[ref(p) for p in sorted(output.glob('*.json'))])
    save(output/'summary.json',summary)
    print(json.dumps({k:summary[k] for k in ('status','technology_documents','technology_chunks','chroma_unique_documents','chroma_chunks')},ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    if args.self_test:
        assert endpoints(['2026-09-18','2026-09-21','2026-09-22'],'2026-09-18',1)=='2026-09-21'
        assert endpoints(['2026-09-18','2026-09-21'],'2026-09-18',7) is None
        assert names('Samsung HBM and SK hynix')==['005930','000660']
        print('3 metadata/date checks passed; no DB/API access')
    elif args.output:audit(args.output.resolve())
    else:parser.error('--output or --self-test required')
