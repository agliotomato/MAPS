"""Read-only historical news/disclosure retrieval for the production Search tool."""
from datetime import datetime
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

from retrieval_time import cutoff, visible, record, KST


def search_from_db(query, news_count=10):
    if cutoff() is None:
        raise ValueError('Historical DB retrieval requires an explicit cutoff')
    if not 1 <= news_count <= 100:
        raise ValueError('news_count must be 1..100')
    from evidence_contract import COMPANY_ALIASES
    aliases = next((tuple(a) for a in COMPANY_ALIASES if any(str(n).casefold() in query.casefold() for n in a)), ())
    terms = [str(x).casefold() for x in aliases] or [query.casefold()]
    code = next((str(x) for x in aliases if str(x).isdigit() and len(str(x))==6), None)
    path = Path(os.environ.get('NEWS_DB_PATH') or Path(__file__).resolve().parents[2]/'All_Agent/news_data.db')
    docs=[]; excluded=0
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as con:
        con.execute('PRAGMA query_only=ON');con.row_factory=sqlite3.Row
        for row in con.execute('SELECT id,title,url,content,description,pub_date FROM news'):
            row=dict(row);text=row['content'] or row['description'] or ''
            if not any(t in (row['title']+' '+text).casefold() for t in terms):continue
            stamp=str(row['pub_date'] or '')
            try:
                dt=datetime.fromisoformat(stamp)
                stamp=dt.replace(tzinfo=KST).isoformat() if dt.tzinfo is None else dt.isoformat()
            except ValueError:pass
            if not visible(stamp):excluded+=1;continue
            docs.append(dict(id='sqlite:news:'+str(row['id']),source_id='sqlite:news:'+str(row['id']),
                title=row['title'],url=row['url'],source='news_sqlite',source_type='news',
                published_at=stamp,content=text,publication_timezone='Asia/Seoul',
                source_scope='full_content' if row['content'] else 'description_only',
                provenance=dict(store=str(path.resolve()),table='news',row_id=row['id'])))
    docs.sort(key=lambda r:r['published_at'],reverse=True)
    docs=docs[:news_count]
    limitations=['Historical current DB contents; historical body versions unverified.',
        'News description is not full article text; absent bodies remain absent.']
    disclosures=[]
    if code:
        try:
            import psycopg2
            with closing(psycopg2.connect(os.environ['POSTGRES_DSN'], connect_timeout=10,
                         options='-c default_transaction_read_only=on')) as con, con.cursor() as cur:
                cur.execute("SELECT id,title,published_at,rcept_no,extracted FROM public.disclosures WHERE company_code=%s AND published_at::date < %s ORDER BY published_at DESC,id DESC LIMIT %s",
                    (code,cutoff().astimezone(KST).date(),news_count))
                for ident,title,published,rcept,extracted in cur.fetchall():
                    if not extracted:continue
                    disclosures.append(dict(id='postgres:disclosure:'+str(ident),source_id='postgres:disclosure:'+str(ident),
                        title=title,published_at=published.isoformat(),source='DART via PostgreSQL',source_type='disclosure',
                        content=json.dumps(extracted,ensure_ascii=False,default=str),source_scope='structured_extract',
                        provenance=dict(table='public.disclosures',row_id=ident,rcept_no=rcept)))
        except Exception as exc:
            limitations.append('Disclosure DB lookup failed: '+type(exc).__name__)
    delivered=docs+disclosures
    record('news.agent_handoff', delivered, query=query, excluded_news_count=excluded,
           retrieval='read_only_SQL_keyword_and_company_filter_before_limit',external_api_calls=0)
    return dict(agent='Search Agent',analysis_status='partial' if delivered else 'no_data',keyword=query,
        news_count=len(docs),disclosure_count=len(disclosures),threads_count=0,
        collection_status=dict(news='database',disclosures='database',threads='not_retrieved'),
        evidence_metadata=dict(documents=delivered),
        key_evidence=[r['title'] for r in delivered],limitations=limitations,
        handoff_message='Use only these stored source records; dates and source_scope are not full-text/vintage certification.')
