"""Frozen retrospective S0/S1/M1 comparison using the existing reasoning and ledger."""
import argparse
import asyncio
from collections import Counter
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
import gzip
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

import httpx

from benchmarks import db_abc as abc, score_forecasts as sf
from benchmarks.db_transport import DBRunner
from benchmarks.final80_wire import expand, TABLE
from domain_reasoning import prepare as prepare_evidence
from retrieval_time import digest

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT/'outputs/db_evaluation_plan_20261023_v1'
REGISTRY = ROOT/'outputs/final80_documents_20261022_v3/source_registry.json'
LEDGER = ROOT/'outputs/rag_answer_ab_20261027_v1/live/summary.json'
GOLD = ROOT/'outputs/db_evaluation_gold_20261023_v1/labels_unreleased.json'
BASELINES = ROOT/'outputs/db_evaluation_baselines_20261023_v1/predictions.json'
CONDITIONS = ('S0', 'S1', 'M1')
PREFIX = dict(news='search', economy='economy', semiconductor='technology')
CODE = ['scripts/compare_common_facts.py','domain_reasoning.py','independent_reasoning.py',
        'evidence_contract.py','evidence_claims.py','evidence_lineage.py','retrieval_time.py',
        'benchmarks/db_abc.py','benchmarks/db_transport.py','benchmarks/request_runner.py',
        'benchmarks/final80_wire.py','benchmarks/score_forecasts.py','scripts/score_db_evaluation.py']


def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def save(path, value):
    with Path(path).open('x', encoding='utf8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stamp(text):
    value = datetime.fromisoformat(text.replace('Z', '+00:00'))
    assert value.tzinfo is not None
    return value


def eligible(doc, case):
    return (doc['company_code'] in (None, case['company_code'])
            and stamp(doc['source']['available_until']) <= stamp(case['as_of'])
            and (not doc.get('observed_modified_at')
                 or stamp(doc['observed_modified_at']) < stamp(case['as_of'])))


def select_documents(docs, case):
    rows = sorted((d for d in docs if eligible(d, case)),
                  key=lambda d:(stamp(d['source']['available_until']), d['id']), reverse=True)
    selected = []
    # Fixed quotas chosen without labels. Preserve earnings + recent business news,
    # two recent technical announcements, and the latest BOK and FOMC decisions.
    for field, value, limit in [('stream','earnings',1),('source_role','business_news',2),
                                ('source_role','semiconductor',2),('stream','bok',1),('stream','fomc',1)]:
        def matches(d):
            if value == 'business_news':
                return d['source']['role']=='news' and d['stream'] not in ('earnings','guidance')
            return (d['source']['role'] if field=='source_role' else d[field]) == value
        selected.extend([d for d in rows if matches(d)][:limit])
    assert len({d['id'] for d in selected}) == len(selected)
    return selected


def excerpt(text, limit=2400):
    if len(text) <= limit:
        return text
    end = text.rfind('\n', 0, limit)
    if end < limit//2:
        end = text.rfind('. ', 0, limit) + 1
    if end <= 0:
        raise ValueError('No safe excerpt boundary')
    return text[:end]


def facts_for(doc):
    """Explicit, verifiable Q2 fields; do not generalize table column inference."""
    spec = {
        'samsung_q2': [('revenue','171.5'),('operating profit','89.5')],
        'hynix_q2': [('revenues','79.3187'),('operating profit','60.5426'),('net profit','93.9226')],
    }
    result=[]
    for metric, value in spec.get(doc['id'], []):
        text = doc['source']['payload']['text']
        assert value in text and metric in text.lower() and ('trillion' in text)
        company = 'Samsung Electronics' if doc['company_code']=='005930' else 'SK hynix'
        # All five values are explicitly present in the main release prose.
        quote = next(line for line in text.splitlines() if value in line and 'trillion' in line)
        result.append(dict(company_code=doc['company_code'], doc_id=doc['id'], period='2026Q2',
            metric=metric, original_value=value, original_unit='trillion KRW',
            value_krw=str(Decimal(value)*Decimal('1000000000000')),
            value_100m_krw=str(Decimal(value)*Decimal('10000')), source_quote=quote,
            text=f'{company} 2026Q2 earnings report: {metric} = {value} trillion KRW '
                 f'= {Decimal(value)*Decimal("1000000000000"):f} KRW '
                 f'= {Decimal(value)*Decimal("10000"):f} 억원 (historical reported observation).'))
    return result


def source(doc, text, suffix='', *, original_length=None):
    length = original_length or len(text)
    return dict(id=PREFIX[doc['source']['role']]+':supp:'+doc['id']+suffix,
        kind='document', text=text,
        source_scope=dict(state='complete' if length==len(text) else 'partial',unit='characters',
                          original=length,delivered=len(text),omitted=length-len(text)),
        metadata=dict(title=doc['source']['payload']['title'],url=doc['source']['origin'],
            published_at=doc['source']['available_at'],available_until=doc['source']['available_until'],
            observed_modified_at=doc.get('observed_modified_at'),
            company_codes=[doc['company_code']] if doc['company_code'] else [],
            doc_id=doc['id'],historical_vintage_verified=False,
            normalization='explicit_earnings_unit_conversion' if suffix else 'verbatim_prefix_excerpt'))


def prepare(output):
    output.mkdir(parents=True, exist_ok=False)
    cases=read(PLAN/'candidate_manifest.json')['cases']; docs=read(REGISTRY)['documents']
    protected={str(p):file_hash(p) for p in (REGISTRY,LEDGER,PLAN/'candidate_manifest.json',GOLD,BASELINES)}
    for doc in docs:
        for field in ('raw','receipt','extracted'):
            ref=doc[field]; assert file_hash(ref['path'])==ref['sha256']
            protected[ref['path']]=ref['sha256']
    with sqlite3.connect(output/'supplement.sqlite3') as db:
        db.execute('CREATE TABLE documents (id TEXT PRIMARY KEY, company_code TEXT, role TEXT, available_until TEXT, observed_modified_at TEXT, url TEXT, body TEXT, provenance_json TEXT)')
        db.execute('CREATE TABLE metric_observations (doc_id TEXT, metric TEXT, period TEXT, value_krw TEXT, unit TEXT, source_quote TEXT, PRIMARY KEY(doc_id,metric,period))')
        db.execute('CREATE TABLE case_documents (case_id TEXT, doc_id TEXT, excerpt TEXT, PRIMARY KEY(case_id,doc_id))')
        for doc in docs:
            s=doc['source']; db.execute('INSERT INTO documents VALUES (?,?,?,?,?,?,?,?)',
                (doc['id'],doc['company_code'],s['role'],s['available_until'],doc.get('observed_modified_at'),
                 s['origin'],s['payload']['text'],json.dumps(doc,ensure_ascii=False)))
            for fact in facts_for(doc):
                db.execute('INSERT INTO metric_observations VALUES (?,?,?,?,?,?)',
                    (doc['id'],fact['metric'],fact['period'],fact['value_krw'],'KRW',fact['source_quote']))
        audit=[]
        for case in cases:
            old=read(case['source']['path']); assert file_hash(case['source']['path'])==case['source']['sha256']
            protected[case['source']['path']]=case['source']['sha256']
            market=[deepcopy(s) for s in old['sources'] if s['id'].startswith('market:')]
            selected=select_documents(docs,case); added=[]; facts=[]
            for doc in selected:
                full=doc['source']['payload']['text']; text=excerpt(full)
                added.append(source(doc,text,original_length=len(full)))
                db.execute('INSERT INTO case_documents VALUES (?,?,?)',(case['id'],doc['id'],text))
                for i,fact in enumerate(facts_for(doc)):
                    added.append(source(doc,fact['text'],f':metric:{i}'));facts.append(fact)
            packet=dict(case_id=case['id'],company_code=case['company_code'],as_of=case['as_of'],
                task=old['task'],S0=market,S1=market+added,normalized_facts=facts,
                selected_document_ids=[d['id'] for d in selected])
            assert added and packet['S1'][:len(market)]==packet['S0']
            for condition in ('S0','S1'):
                context,items,excluded=prepare_evidence(packet[condition],packet['task'])
                assert context['base_date']==case['base_session'] and context['base_close']>0
                assert not excluded['excluded_source_ids']
                if condition=='S1':
                    retained={v['source_id'] for v in items.values()}
                    assert all(s['id'] in retained for s in added if ':metric:' in s['id'])
            save(output/(case['id']+'.json'),packet)
            audit.append(dict(case_id=case['id'],selected_document_ids=packet['selected_document_ids'],
                source_counts=dict(S0=len(market),S1=len(market+added)),normalized_facts=len(facts),
                newest_publication_age_days=min((stamp(case['as_of'])-stamp(d['source']['available_until'])).days for d in selected),
                blocked_evidence=len(excluded['blocked_evidence']),supplemental_characters=sum(len(s['text']) for s in added),
                packet_sha256=file_hash(output/(case['id']+'.json'))))
    opening=read(LEDGER);assert opening['unknown_cost_requests']==0
    protocol=dict(version='common_facts_S0_S1_M1_v1',execution_enabled=True,created_at=datetime.now().astimezone().isoformat(),
        cases=dict(eligible_packets=len(cases),company_date_packets=len(cases),ids=[c['id'] for c in cases]),
        conditions=dict(S0='market-only single',S1='market+official excerpts+normalized earnings single',
                        M1='same S1 facts plus four specialist analyses; final raw facts preserved'),
        generation=dict(model_snapshot='gpt-4o-2024-08-06',temperature=0,seed=20260929,retries=0,
            initial_token_limit=3000,final_token_limit=6000,semantic_repair_attempts=0,monetary_budget='200'),
        budget=dict(opening_accounted_usd=opening['accounted_usd'],max_cost_usd='200',max_requests=len(cases)*7),
        primary='7 calendar day initial numeric direction accuracy, MCC and return MAE; accepted forecasts separately',
        contrasts=['S1-S0','M1-S1'],bootstrap=dict(date_groups=27,blocks=[4,2,6],replicates=10000,seed=20261027,interval='97.5%'),
        scope='Previously exposed retrospective development cohort, not unseen holdout or production DB deployment',
        limitations=['Historical text versions unverified; later-modified-at-cutoff sources excluded',
            'S1-S0 jointly measures selected official information and deterministic normalization, not pure DB size',
            'M1 uses five calls versus one; division and extra inference budget are not separated',
            'Overlapping targets, only two correlated companies and 27 dates',
            'No trade execution, fees or deployable strategy PnL; numeric return forecasts only'],
        selection='Latest earnings1, other business news2, technology2, BOK1, FOMC1; <=2400 character verbatim prefix per document',
        protected_hashes=protected,code_sha256={p:file_hash(ROOT/p) for p in CODE},
        inputs_sha256={c['id']+'.json':file_hash(output/(c['id']+'.json')) for c in cases},
        supplemental_db_sha256=file_hash(output/'supplement.sqlite3'))
    for rel in CODE:
        dest=output/'source_code'/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((ROOT/rel).read_bytes())
    save(output/'data_audit.json',audit);save(output/'protocol.json',protocol)
    print(json.dumps(dict(cases=len(cases),documents=len(docs),selected_unique=len({d for r in audit for d in r['selected_document_ids']}),
        blocked_observations=sum(r['blocked_evidence'] for r in audit),opening=opening['accounted_usd']),ensure_ascii=False),flush=True)


def check_frozen(output):
    p=read(output/'protocol.json')
    for rel,h in p['code_sha256'].items():assert file_hash(ROOT/rel)==h,rel
    for rel,h in p['inputs_sha256'].items():assert file_hash(output/rel)==h,rel
    for path,h in p['protected_hashes'].items():assert file_hash(path)==h,path
    assert file_hash(output/'supplement.sqlite3')==p['supplemental_db_sha256']
    return p


def mock_http(request):
    wire=json.loads(request.content)
    return httpx.Response(200,json=dict(id='mock',object='chat.completion',created=0,
        model=wire['model'],service_tier='default',choices=[dict(index=0,finish_reason='stop',
        message=dict(role='assistant',content=json.dumps(abc.mock_response(wire),ensure_ascii=False)))],
        usage=dict(prompt_tokens=1000,completion_tokens=100,total_tokens=1100)))


def unpack(request):
    payload=json.loads(request['messages'][1]['content']);shared=payload.pop(TABLE,{})
    return expand(payload,shared)


def execute(output, mock=False):
    p=check_frozen(output)
    if not mock:
        pre=read(output/'preflight/summary.json')
        assert pre['complete'] and pre['actual_api_calls']==0 and pre['matched_facts']==54
        from dotenv import dotenv_values
        os.environ['OPENAI_API_KEY']=dotenv_values(ROOT.parent/'All_Agent/.env')['OPENAI_API_KEY']
    runner=DBRunner(output/('preflight' if mock else 'live'),**p['budget'],timeout_seconds=90,
                    mock_handler=mock_http if mock else None,protocol_path=output/'protocol.json')
    results=[];matches=[];tokens=[];failure=None
    try:
        for index,case_id in enumerate(p['cases']['ids']):
            packet=read(output/(case_id+'.json'));signatures={}
            # Rotate order to distribute cache/time effects; no response reuse.
            order=CONDITIONS[index%3:]+CONDITIONS[:index%3]
            for condition in order:
                def generate(request):
                    phase=request['response_format']['json_schema']['name']
                    payload=unpack(request)
                    if phase=='final':
                        signatures[condition]=dict(basis=digest(payload['basis']),context=digest(payload['context']),
                            system=digest(request['messages'][0]['content']),schema=digest(request['response_format']),
                            analyst_roles=[r['role'] for r in payload['analyst_notes']])
                    import tiktoken
                    enc=tiktoken.encoding_for_model(request['model'])
                    count=sum(len(enc.encode(m['content'])) for m in request['messages'])+len(enc.encode(json.dumps(request['response_format'])))+1024
                    tokens.append(dict(case_id=case_id,condition=condition,phase=phase,input_estimate=count))
                    return runner(request)
                started=time.perf_counter()
                record=asyncio.run(abc.run(packet['S0' if condition=='S0' else 'S1'],packet['task'],
                    'specialist_panel' if condition=='M1' else 'single_llm',generate,
                    semantic_repair=False,shared_facts=True))
                record.update(case_id=case_id,condition=condition,elapsed_seconds=time.perf_counter()-started,
                    shared_facts=True,source_packet_sha256=p['inputs_sha256'][case_id+'.json'])
                save(runner.output/(case_id+'_'+condition+'.json'),record);results.append(record)
                print(json.dumps(dict(case=case_id,condition=condition,calls=len(record['calls']),
                    workflows=len(results),ledger=runner.snapshot()),ensure_ascii=False),flush=True)
                if runner.halted or runner.blocked:raise RuntimeError('Transport stopped; retain all outputs')
            if 'S1' in signatures and 'M1' in signatures:
                for key in ('basis','context','system','schema'):assert signatures['S1'][key]==signatures['M1'][key],key
                assert signatures['S1']['analyst_roles']==[]
                assert signatures['M1']['analyst_roles']==list(abc.ROLES)
                matches.append(case_id)
            elif mock:raise AssertionError('Missing mock final')
        check_frozen(output)
    except Exception as exc:
        failure=type(exc).__name__
        raise
    finally:
        runner.close()
        save(runner.output/'predictions.json',results)
        save(runner.output/'context_audit.json',tokens)
        save(runner.output/'summary.json',dict(runner.snapshot(),complete=len(results)==162 and failure is None,
            workflows=len(results),matched_facts=len(matches),matched_case_ids=matches,failure=failure,
            protocol_sha256=file_hash(output/'protocol.json'),generation_sha256=digest(results)))


def score(output):
    p=check_frozen(output);summary=read(output/'live/summary.json')
    assert summary['complete'] and summary['mode']=='live'
    records=read(output/'live/predictions.json');assert digest(records)==summary['generation_sha256']
    # Outcome values are first loaded in this process after all generation is frozen.
    labels={c['case_id']:c for c in read(GOLD)['cases']}
    from scripts.score_db_evaluation import initial
    initial_index={};final_index={}
    for r in records:
        packet=read(output/(r['case_id']+'.json'))
        old=dict(task=packet['task'],sources=packet['S0' if r['condition']=='S0' else 'S1'])
        initial_index[r['case_id'],r['condition']]=initial(r,old)['predictions']
        final_index[r['case_id'],r['condition']]=r['predictions']
    for r in read(BASELINES):
        final_index[r['case_id'],r['condition']]=r['predictions']
        initial_index[r['case_id'],r['condition']]=r['predictions']
    conditions=(*CONDITIONS,'always_up','hold_price','momentum_20','arima')
    ids=p['cases']['ids'];layers={};intervals={}
    for layer,idx in [('initial_numeric',initial_index),('accepted',final_index)]:
        layers[layer]={}
        for condition in conditions:
            rows=[idx[i,condition]['7'] for i in ids];golds=[labels[i]['horizons']['7'] for i in ids]
            assert all(g['status']=='prepared_not_released' for g in golds)
            layers[layer][condition]=dict(direction=sf.metrics([g['direction'] for g in golds],rows),
                magnitude=sf.return_metrics([float(g['price_return_pct']) for g in golds],rows)
                    if condition not in ('always_up','momentum_20') else dict(status='direction_only'))
        dates=sorted({i[:10] for i in ids})
        groups=[[(labels[i]['horizons']['7']['direction'],{c:idx[i,c]['7'] for c in CONDITIONS})
                    for i in ids if i[:10]==day] for day in dates]
        intervals[layer]={str(b):sf.paired_bootstrap(groups,b,10000,20261027,p['contrasts']) for b in (4,2,6)}
    costs={c:dict(calls=sum(len(r['calls']) for r in records if r['condition']==c),
        usage_cost_usd=str(sum(Decimal(call['response']['transport']['cost_usd'])
            for r in records if r['condition']==c for call in r['calls']
            if call['response']['transport'].get('cost_usd') is not None)),
        elapsed_seconds=sum(r['elapsed_seconds'] for r in records if r['condition']==c)) for c in CONDITIONS}
    assert sum(Decimal(x['usage_cost_usd']) for x in costs.values())==Decimal(summary['known_usage_cost_usd'])
    result=dict(cohort_n=len(ids),dates=len({i[:10] for i in ids}),horizon=7,layers=layers,
        intervals=intervals,costs=costs,ledger=summary,limitations=p['limitations'],
        gold_sha256=file_hash(GOLD),baseline_sha256=file_hash(BASELINES),predictions_sha256=file_hash(output/'live/predictions.json'))
    save(output/'comparison.json',result)
    print(json.dumps(dict(layers=layers,costs=costs),ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('prepare','preflight','live','score'))
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();dest=args.output.resolve()
    if args.action=='prepare':prepare(dest)
    elif args.action=='score':score(dest)
    else:execute(dest,mock=args.action=='preflight')
