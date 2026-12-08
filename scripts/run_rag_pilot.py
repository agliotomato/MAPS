"""Freeze real DB text and official supplements; run a zero-API reference-retrieval pilot.

This evaluates the production lexical scoring function over an exported corpus,
not the full production SQL/vector/LLM pipeline. No database writes are made.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, time, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import sqlite3
import sys
from time import perf_counter
from unittest.mock import patch
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'semiconductor_agent_design')]
from app.rag.lexical import _query_terms, _score, COMPANY_HINTS
from evidence_time import publication_bounds
from rag_quality import body_key, usable_body

REGISTRY = ROOT / 'outputs/final80_documents_20261022_v3/source_registry.json'
CASES = ROOT / 'benchmarks/rag_pilot_cases_20261026.json'
# Fixed before any pilot scores. General bilingual vocabulary, not source IDs/answers.
ALIASES = {
    '삼성전자': 'Samsung', '하이닉스': 'SK hynix', '한국은행': 'Bank of Korea',
    '연준': 'Federal Reserve', '기준금리': 'Base Rate', '연방기금': 'federal funds',
    '금리': 'rate', '결정': 'decision', '성명': 'statement', '실적': 'financial results',
    '매출': 'revenue', '영업이익': 'operating profit', '양산': 'mass production',
    '표준': 'standard', '규격': 'specifications', '인디애나': 'Indiana',
    '공장': 'fab', '착공': 'groundbreaking', '자사주': 'treasury shares',
    '매입': 'repurchase', '소각': 'cancellation', '주주환원': 'shareholder return',
    '투자': 'investment', '용인': 'Yongin', '청주': 'Cheongju',
    '협력': 'collaboration', '브로드컴': 'Broadcom', '메모리': 'memory',
    '파운드리': 'foundry', '개념': 'concept', '로드맵': 'roadmap',
    '스토리지': 'storage', '개발': 'development', '온디바이스': 'on-device',
}
MONTHS = 'January February March April May June July August September October November December'.split()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, default=str, allow_nan=False)
        stream.write('\n')


def timestamp(value):
    dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Timestamp requires timezone')
    return dt


def document_id(url):
    value = urlsplit(str(url or ''))
    if not value.hostname:
        raise ValueError('Source URL required')
    canonical = value.hostname.lower().removeprefix('www.') + value.path.rstrip('/')
    if value.query:
        canonical += '?' + value.query
    return hashlib.sha256(canonical.encode()).hexdigest()[:24]


def available_end(value, zone=None):
    if not value:
        return None
    try:
        value = value.isoformat() if hasattr(value, 'isoformat') else str(value)
        precision = 'date' if len(value) in (8, 10) else 'timestamp'
        if precision == 'timestamp':
            dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
            if dt.tzinfo is None:
                return None
            if dt.utcoffset().total_seconds() == 0 and dt.time() == time.min:
                precision, zone = 'date', 'UTC'
        start, end = publication_bounds(value, precision, zone if precision == 'date' else None)
        # Exact instants require start < cutoff; encode the next representable instant.
        return (end or start + timedelta(microseconds=1)).isoformat()
    except (ValueError, TypeError):
        return None


def companies(title, declared=None):
    if declared:
        return [str(declared)]
    return [code for code, hints in COMPANY_HINTS.items() if any(h in title.casefold() for h in hints)]


def chunk_text(text, limit=1200):
    # Paragraph boundaries first; overlap only for paragraphs exceeding the budget.
    out, pending = [], ''
    for paragraph in str(text).replace('\r', '\n').splitlines():
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) > limit:
            if pending:
                out.append(pending); pending = ''
            for start in range(0, len(paragraph), limit - 150):
                out.append(paragraph[start:start + limit])
            continue
        if len(pending) + len(paragraph) + 1 > limit:
            out.append(pending); pending = ''
        pending = (pending + '\n' + paragraph).strip()
    if pending:
        out.append(pending)
    return out


def expand_query(query):
    extra = [english for korean, english in ALIASES.items() if korean in query]
    extra += [MONTHS[int(month) - 1] for month in re.findall(r'(?<!\d)(1[0-2]|[1-9])월', query)]
    for quarter in re.findall(r'([1-4])분기', query):
        extra.append(['first', 'second', 'third', 'fourth'][int(quarter) - 1] + ' quarter')
        for year in re.findall(r'20\d{2}', query):
            extra.append(quarter + 'Q' + year[-2:])
    return query + (' ' + ' '.join(extra) if extra else '')


def eligible(doc, case):
    cutoff = timestamp(case['as_of'])
    return (doc['role'] == case['role']
            and (not case['company'] or case['company'] in doc['companies'])
            and doc['available_until'] is not None
            and timestamp(doc['available_until']) <= cutoff
            and (not doc.get('observed_modified_at') or timestamp(doc['observed_modified_at']) < cutoff))


def rank(corpus, case, expanded=False):
    query = expand_query(case['query']) if expanded else case['query']
    terms = _query_terms(query)
    best = {}
    for doc in corpus:
        if not eligible(doc, case):
            continue
        for index, text in enumerate(doc['chunks']):
            payload = dict(title=doc['title'], text=text, tags=doc.get('tags', []))
            if not usable_body(payload):
                continue
            score = _score(terms, payload)
            if score <= 0:
                continue
            item = dict(doc_id=doc['doc_id'], title=doc['title'], url=doc['url'],
                        chunk_index=index, text=text, score=score,
                        available_until=doc['available_until'], companies=doc['companies'])
            if doc['doc_id'] not in best or score > best[doc['doc_id']]['score']:
                best[doc['doc_id']] = item
    result, bodies = [], set()
    for item in sorted(best.values(), key=lambda x: (-x['score'], x['doc_id'])):
        key = body_key(item['text'])
        if key not in bodies:
            result.append(item); bodies.add(key)
        if len(result) == 5:
            break
    return result


def export_database():
    from dotenv import dotenv_values
    import psycopg2
    from psycopg2.extras import RealDictCursor
    config = dotenv_values(ROOT.parent / 'All_Agent/.env')
    config.update({k: v for k, v in dotenv_values(ROOT / '.env').items() if v})
    docs, queries, protected = [], 0, {}
    with closing(psycopg2.connect(config['POSTGRES_DSN'], connect_timeout=10,
                 options='-c default_transaction_read_only=on -c statement_timeout=30000')) as conn:
        conn.set_session(readonly=True, isolation_level='REPEATABLE READ')
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute('SHOW transaction_read_only'); queries += 1
            assert cur.fetchone()['transaction_read_only'] == 'on'
            # Export parent text once, rather than multiplying large bodies by chunk count.
            cur.execute('SELECT doc_uid,title,url,published_at,extra,tags,content,summary FROM public.tech_documents'); queries += 1
            grouped = {}
            for row in cur.fetchall():
                if not row['url']:
                    continue
                if row['doc_uid'] not in grouped:
                    extra = row['extra'] or {}
                    grouped[row['doc_uid']] = dict(doc_id=document_id(row['url']), url=row['url'],
                        title=row['title'] or '', companies=companies(row['title'] or '', extra.get('company_code') or extra.get('company')),
                        role='semiconductor', available_until=available_end(row['published_at']),
                        observed_modified_at=None, chunks=[], tags=row['tags'] or [],
                        provenance='PostgreSQL tech_documents/tech_document_chunks',
                        fallback_text=row['content'] or row['summary'] or '')
            cur.execute('SELECT doc_uid,chunk_index,chunk_text FROM public.tech_document_chunks'); queries += 1
            for row in sorted(cur.fetchall(), key=lambda r: (r['doc_uid'], r['chunk_index'])):
                if row['doc_uid'] in grouped and row['chunk_text']:
                    grouped[row['doc_uid']]['chunks'].append(row['chunk_text'])
            for doc in grouped.values():
                fallback = doc.pop('fallback_text')
                if not doc['chunks']:
                    doc['chunks'] = [fallback] if fallback else []
                docs.append(doc)
            cur.execute('SELECT title,published_at,rcept_no,company_code,extracted FROM public.disclosures ORDER BY id'); queries += 1
            for row in cur.fetchall():
                url = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=' + str(row['rcept_no'])
                docs.append(dict(doc_id=document_id(url), url=url, title=row['title'] or '',
                    companies=[row['company_code']], role='news', available_until=available_end(row['published_at']),
                    chunks=[json.dumps(row['extracted'], ensure_ascii=False)] if row['extracted'] else [],
                    provenance='PostgreSQL disclosures structured_extract; not certified full text'))
    news_path = Path(config.get('NEWS_DB_PATH') or ROOT.parent / 'All_Agent/news_data.db').resolve()
    protected[str(news_path)] = sha(news_path)
    with closing(sqlite3.connect(news_path.as_uri() + '?mode=ro', uri=True)) as conn:
        conn.execute('PRAGMA query_only=ON'); conn.row_factory = sqlite3.Row
        for row in conn.execute('SELECT id,title,url,content,description,pub_date FROM news'):
            if not row['url']:
                continue
            stamp = str(row['pub_date'] or '')
            try:
                if stamp and datetime.fromisoformat(stamp).tzinfo is None:
                    stamp += '+09:00'
            except ValueError:
                stamp = ''
            docs.append(dict(doc_id=document_id(row['url']), url=row['url'], title=row['title'] or '',
                companies=companies(row['title'] or ''), role='news', available_until=available_end(stamp),
                chunks=[row['content'] or row['description'] or ''],
                provenance='SQLite news full_content' if row['content'] else 'SQLite news description_only'))
        queries += 1
    chroma_path = Path(config['CHROMA_PERSIST_DIR'])
    if not chroma_path.is_absolute():
        chroma_path = ROOT.parent / 'All_Agent' / chroma_path
    chroma_path = (chroma_path / 'chroma.sqlite3').resolve()
    protected[str(chroma_path)] = sha(chroma_path)
    with closing(sqlite3.connect(chroma_path.as_uri() + '?mode=ro', uri=True)) as conn:
        conn.execute('PRAGMA query_only=ON')
        meta = {}
        for ident, key, s, i, f, b in conn.execute('SELECT id,key,string_value,int_value,float_value,bool_value FROM embedding_metadata'):
            meta.setdefault(ident, {})[key] = next((v for v in (s, i, f, b) if v is not None), None)
        queries += 1
        from retrieval_time import publication_zone
        for row in meta.values():
            if not row.get('url'):
                continue
            docs.append(dict(doc_id=document_id(row['url']), url=row['url'], title=row.get('title') or '',
                companies=[], role='economy',
                available_until=available_end(row.get('published_at') or row.get('published_date'), publication_zone(row)),
                chunks=[row.get('chroma:document') or ''], provenance='Chroma SQLite stored chunk; vectors not queried'))
    assert all(sha(path) == digest for path, digest in protected.items())
    return docs, dict(read_only=True, select_queries=queries, local_files_sha256=protected,
                      scope='Stored technology/news/disclosure/economy document text; no prices, labels, embeddings or model APIs')


def prepare(output):
    output.mkdir(parents=True, exist_ok=False)
    registry = read(REGISTRY)['documents']
    original_hashes = {str(REGISTRY): sha(REGISTRY), str(CASES): sha(CASES)}
    supplements = {}
    for row in registry:
        for field in ('raw', 'receipt', 'extracted'):
            ref = row[field]
            assert sha(ref['path']) == ref['sha256'], row['id']
            original_hashes[ref['path']] = ref['sha256']
        source = row['source']
        url = source['source_ref'] if str(source.get('source_ref', '')).startswith('http') else source['origin']
        supplements[row['id']] = dict(doc_id=document_id(url), url=url,
            title=source['payload']['title'], companies=[row['company_code']] if row['company_code'] else [],
            role=source['role'], available_until=source['available_until'],
            observed_modified_at=row.get('observed_modified_at'), chunks=chunk_text(source['payload']['text']),
            provenance='Saved official candidate, AI review, historical body version unverified', source_id=row['id'])
    seed = read(CASES)
    cases = []
    family_splits = {}
    for index, group in enumerate(seed['groups'], 1):
        doc = supplements[group['source']]
        old_split = family_splits.setdefault(group['family'], group['split'])
        assert old_split == group['split'], 'Event family crosses split'
        source = next(r for r in registry if r['id'] == group['source'])
        quote = ''
        if not group.get('negative'):
            quote = next(line.strip() for line in source['source']['payload']['text'].splitlines()
                         if group['quote_contains'].casefold() in line.casefold())
        for language in ('ko', 'en'):
            case = dict(id=f'RAG{index:02d}_{language}', split=group['split'], family=group['family'],
                language=language, query=group[language], as_of=group.get('as_of', seed['default_as_of']),
                company=group.get('company', source['company_code']), role=doc['role'],
                expected_doc_id=doc['doc_id'], expected_source=group['source'], reference_url=doc['url'],
                reference_quote=quote, negative=group.get('negative'), reviewer='AI; human review pending')
            assert eligible(doc, case) == (not bool(case['negative'])), case['id']
            cases.append(case)
    assert len(cases) == 32 and sum(not c['negative'] for c in cases) == 24
    save(output / 'cases.json', cases)
    base, receipt = export_database()
    supplement_ids = {d['doc_id'] for d in supplements.values()}
    enriched = [d for d in base if d['doc_id'] not in supplement_ids] + list(supplements.values())
    save(output / 'baseline_corpus.json', base)
    save(output / 'enriched_corpus.json', enriched)
    save(output / 'database_receipt.json', receipt)
    code_paths = [Path(__file__), ROOT/'semiconductor_agent_design/app/rag/lexical.py',
                  ROOT/'rag_quality.py', ROOT/'evidence_time.py', ROOT/'retrieval_time.py']
    protocol = dict(version='rag_reference_pilot_v1', prepared_at=datetime.now(timezone.utc).isoformat(),
        cases=32, positive_queries=24, boundary_negative_queries=8, independent_positive_events=12,
        negative_meaning='Target reference must be excluded by company/date; not semantic answer-absence gold',
        primary_metric='Known-reference hit@5 (one predesignated document); not exhaustive recall',
        conditions=['baseline_lexical', 'enriched_lexical', 'enriched_bilingual_lexical'],
        split_note='AI-authored exploratory pilot; event families disjoint, bilingual pairs correlated; not unseen stock forecast data',
        algorithm='Frozen production _score best chunk per document; optional fixed bilingual query expansion; deterministic top5',
        production_equivalence=False, exclusions='No SQL candidate prelimit, vector ANN, learned reranker, LLM, human adjudication or stock labels',
        model_calls=0, embedding_calls=0, incremental_cost_usd='0',
        counts=dict(baseline_records=len(base), enriched_records=len(enriched),
                    baseline_documents=len({d['doc_id'] for d in base}), enriched_documents=len({d['doc_id'] for d in enriched}),
                    supplemented_urls=len(supplement_ids), aliases=len(ALIASES)),
        code_sha256={str(p): sha(p) for p in code_paths}, source_hashes=original_hashes,
        frozen_files={name:sha(output/name) for name in ('cases.json','baseline_corpus.json','enriched_corpus.json')})
    assert all(sha(path) == digest for path, digest in original_hashes.items())
    save(output / 'protocol.json', protocol)
    print(json.dumps(dict(status='prepared', counts=protocol['counts'], cases=len(cases)), ensure_ascii=False))


def metrics(rows):
    positive = [r for r in rows if not r['negative']]
    negative = [r for r in rows if r['negative']]
    n = len(positive)
    return dict(positive_queries=n, reference_hits_at5=sum(r['rank'] is not None for r in positive),
        known_reference_hit_at5=sum(r['rank'] is not None for r in positive)/n if n else None,
        known_reference_ndcg_at5=sum(1/math.log2(r['rank']+1) if r['rank'] else 0 for r in positive)/n if n else None,
        reference_excerpt_hits=sum(r['quote_delivered'] for r in positive),
        negative_queries=len(negative), forbidden_reference_returns=sum(r['rank'] is not None for r in negative),
        no_results=sum(not r['results'] for r in rows), elapsed_seconds=sum(r['elapsed_seconds'] for r in rows))


def evaluate(output, split):
    protocol = read(output/'protocol.json')
    for path, digest in protocol['code_sha256'].items():
        assert sha(path) == digest, 'Code changed after freeze: ' + path
    for name, digest in protocol['frozen_files'].items():
        assert sha(output/name) == digest, name
    result_path = output / (split + '_results.json')
    if result_path.exists():
        raise FileExistsError(result_path)
    cases = [c for c in read(output/'cases.json') if c['split'] == split]
    corpora = {name:read(output/(name+'_corpus.json')) for name in ('baseline', 'enriched')}
    records = []
    def offline(*args, **kwargs):
        raise AssertionError('Network disabled during frozen retrieval evaluation')
    with patch.object(socket.socket, 'connect', offline), patch.object(socket, 'create_connection', offline):
        for condition in protocol['conditions']:
            corpus = corpora['baseline' if condition.startswith('baseline') else 'enriched']
            for case in cases:
                start = perf_counter()
                results = rank(corpus, case, condition == 'enriched_bilingual_lexical')
                elapsed = perf_counter() - start
                position = next((i for i,r in enumerate(results, 1) if r['doc_id'] == case['expected_doc_id']), None)
                quote_found = any(r['doc_id'] == case['expected_doc_id'] and body_key(case['reference_quote']) in body_key(r['text'])
                                  for r in results) if case['reference_quote'] else False
                records.append(dict(case_id=case['id'], family=case['family'], language=case['language'],
                    condition=condition, negative=case['negative'], rank=position,
                    quote_delivered=quote_found, elapsed_seconds=elapsed, results=results))
    summary = {condition: metrics([r for r in records if r['condition'] == condition]) for condition in protocol['conditions']}
    save(result_path, dict(split=split, summary=summary, records=records, protocol_sha256=sha(output/'protocol.json'),
                          network_blocked=True, model_calls=0, embedding_calls=0, incremental_cost_usd='0', human_review=False))
    print(json.dumps(dict(split=split, summary=summary), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'development', 'validation'])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare(args.output.resolve())
    else:
        evaluate(args.output.resolve(), args.command)
