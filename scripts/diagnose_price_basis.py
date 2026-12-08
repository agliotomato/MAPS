"""Trace cached prices to Naver, official KRX and the preserved DB append log.

Reads DB only. Public source responses are archived, no model APIs or writes.
Only aggregate comparisons are printed, never individual target returns.
"""
import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import datetime
from decimal import Decimal
import hashlib
import inspect
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dotenv import dotenv_values
from scripts.verify_db_asof_handoff import save,sha


def read(path):return json.loads(path.read_text(encoding='utf8'))


def run(output):
    output.mkdir(parents=True,exist_ok=False)
    import FinanceDataReader as fdr
    import FinanceDataReader.naver.data as naver
    import requests
    import psycopg2
    values=dotenv_values(ROOT.parent/'All_Agent/.env')
    with closing(psycopg2.connect(values['POSTGRES_DSN'],connect_timeout=10,
          options='-c default_transaction_read_only=on -c statement_timeout=30000')) as con,con.cursor() as cur:
        cur.execute('SHOW transaction_read_only');assert cur.fetchone()[0]=='on'
        cur.execute('SELECT company_code,trade_date,open,high,low,close,volume FROM price_daily WHERE company_code IN (%s,%s) AND trade_date BETWEEN %s AND %s ORDER BY 1,2',
                    ('005930','000660','2025-01-01','2026-10-16'))
        db={(code,day.isoformat()):dict(zip(('Open','High','Low','Close','Volume'),map(Decimal,nums))) for code,day,*nums in cur.fetchall()}
    market_path=ROOT/'market_agent/market_agent_data/market_price_data.csv'
    with market_path.open(encoding='utf-8-sig',newline='') as f:
        cache={(r['AssetCode'],r['Date'][:10]):r for r in csv.DictReader(f) if r['AssetCode'] in ('005930','000660')}
    official={};receipts=read(ROOT/'outputs/final80_prices_20261022_v1/krx_price_receipts.json')
    for receipt in receipts:
        path=Path(receipt['path']);assert sha(path)==receipt['sha256']
        with path.open(encoding=receipt['encoding'],newline='') as f:
            for r in csv.DictReader(f):
                official[receipt['code'],r['일자'].replace('/','-')]={e:Decimal(r[k].replace(',','')) for e,k in
                    [('Open','시가'),('High','고가'),('Low','저가'),('Close','종가'),('Volume','거래량_정규시장')]}
    public=[];naver_rows={}
    for code in ('005930','000660'):
        url='https://fchart.stock.naver.com/sise.nhn?timeframe=day&count=6000&requestType=0&symbol='+code
        response=requests.get(url,timeout=30);response.raise_for_status()
        path=output/('naver_'+code+'.xml');path.write_bytes(response.content)
        for item in re.findall(r'<item data="(.*?)"\s*/>',response.text):
            parts=item.split('|')
            if len(parts)!=6:continue
            day=datetime.strptime(parts[0],'%Y%m%d').date().isoformat()
            naver_rows[code,day]=dict(zip(('Open','High','Low','Close','Volume'),map(Decimal,parts[1:])))
        public.append(dict(url=url,path=str(path),sha256=sha(path),received_at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat()))
    faq_url='https://help.pay.naver.com/faq/content.help?faqId=18245'
    response=requests.get(faq_url,timeout=30);response.raise_for_status()
    (output/'naver_policy.html').write_bytes(response.content)
    public.append(dict(url=faq_url,path=str(output/'naver_policy.html'),sha256=sha(output/'naver_policy.html')))
    sync_root=ROOT/'benchmarks/runs/production_price_sync_20261019_v1'
    sync=read(sync_root/'summary.json');new=read(sync_root/'new_rows.json')
    inserts={(r[0],r[1][:10]):Decimal(str(r[5])) for r in new['rows']}
    targets=set()
    for c in read(ROOT/'outputs/db_abc_gold_20261023_v1/labels_unreleased.json')['cases']:
        targets.add((c['company_code'],c['base_session']))
        targets.update((c['company_code'],h['target_session']) for h in c['horizons'].values() if h.get('target_session'))
    counts=Counter();bad=[];ohlc=Counter()
    for key in sorted(db.keys() & official.keys() & cache.keys()):
        counts['all_common_points']+=1
        counts['db_cache_close_equal']+=int(db[key]['Close']==Decimal(cache[key]['Close']))
        counts['db_current_naver_close_equal']+=int(db[key]['Close']==naver_rows.get(key,{}).get('Close'))
        counts['db_official_close_equal']+=int(db[key]['Close']==official[key]['Close'])
        for field in ('Open','High','Low','Close','Volume'):
            ohlc[field+'_different']+=int(db[key][field]!=official[key][field])
        if db[key]['Close']!=official[key]['Close']:
            bad.append(dict(company_code=key[0],session=key[1],included_in_previous_66=key in targets,
                equals_current_naver=naver_rows.get(key,{}).get('Close')==db[key]['Close'],
                equals_preserved_insert=inserts.get(key)==db[key]['Close']))
    focused=[r for r in bad if r['included_in_previous_66']]
    assert len(targets)==66 and len(focused)==38
    routing=inspect.getsource(fdr.DataReader);reader=inspect.getsource(naver._naver_data_reader)
    save(output/'source_route.json',dict(installed_fdr_version=fdr.__version__,
        routing_code=routing,naver_reader_code=reader,installed_source_file=inspect.getfile(naver),
        installed_source_sha256=sha(Path(inspect.getfile(naver))),
        call_site='market_agent/market_agent.py:MarketDataCollector.fetch_fdr_kr_stock_prices',
        cache_source_label='FinanceDataReader (underlying source NAVER)',sync_summary=sync,
        preserved_sync_source=dict(path=str(sync_root/'new_rows.json'),sha256=sha(sync_root/'new_rows.json'))))
    result=dict(status='source_and_session_basis_traced',read_only=True,all_overlap=dict(counts),OHLCV_differences=dict(ohlc),
        differences=bad,previous_endpoint_differences=focused,first_difference=min(r['session'] for r in bad),
        focused_count=38,focused_naver_equal=sum(r['equals_current_naver'] for r in focused),
        focused_preserved_append_equal=sum(r['equals_preserved_insert'] for r in focused),
        public_sources=public,source_refs=[dict(path=str(market_path),sha256=sha(market_path))],
        cause='Bare ticker routed to NAVER daily chart; collection copied chart Close into generic cached Close and appended to DB without venue/session reconciliation. Aftermarket-inclusive provider convention diverges from official regular-session close from 2026-09-14.',
        evidence_limit='Current public Naver policy and repeated endpoint response; no archived day-by-day execution tape. Do not claim every historical after-market trade independently verified.',
        new_model_calls=0,new_embedding_calls=0,new_model_cost_usd='0',db_writes=0)
    save(output/'diagnosis.json',result)
    print(json.dumps({k:result[k] for k in ('first_difference','focused_count','focused_naver_equal','focused_preserved_append_equal')},ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    run(parser.parse_args().output.resolve())
