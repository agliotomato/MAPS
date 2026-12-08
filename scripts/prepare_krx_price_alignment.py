"""Build canonical official prices and past-only actual market inputs; no APIs."""
import argparse
from contextlib import ExitStack
import csv
from datetime import date,timedelta
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import retrieval_time as rt
import price_reference
from scripts.verify_db_asof_handoff import save,sha


def read(path):return json.loads(path.read_text(encoding='utf8'))


def run(output):
    output.mkdir(parents=True,exist_ok=False)
    receipt_path=ROOT/'outputs/final80_prices_20261022_v1/krx_price_receipts.json'
    receipts=read(receipt_path);rows=[];official={}
    active=ROOT/'market_agent/market_agent_data'
    protected={str(p):sha(p) for p in (active/'market_price_data.csv',active/'market_flow_data.csv')}
    columns=['Date','AssetCode','AssetName','Market','Source','Open','High','Low','Close','Volume','Value']
    for receipt in receipts:
        path=Path(receipt['path']);assert sha(path)==receipt['sha256'] and receipt['adjusted'] is False
        code=receipt['code'];name={'005930':'Samsung Electronics','000660':'SK Hynix'}[code]
        with path.open(encoding=receipt['encoding'],newline='') as handle:
            for original in csv.DictReader(handle):
                row=dict(Date=original['일자'].replace('/','-'),AssetCode=code,AssetName=name,Market='KR_STOCK',Source='KRX_12003_regular_raw')
                row.update({k:int(original[v].replace(',','')) for k,v in [('Open','시가'),('High','고가'),('Low','저가'),('Close','종가'),('Volume','거래량_정규시장'),('Value','거래대금_정규시장')]})
                assert 0<row['Low']<=min(row['Open'],row['Close'])<=max(row['Open'],row['Close'])<=row['High']
                assert row['Volume']>0 and row['Value']>0
                official[code,row['Date']]=row;rows.append(row)
    rows.sort(key=lambda r:(r['AssetCode'],r['Date']))
    assert len(rows)==len(official)==876
    sessions={code:sorted(r['Date'] for r in rows if r['AssetCode']==code) for code in ('005930','000660')}
    assert sessions['005930']==sessions['000660']
    reference=output/'official_reference.csv'
    def write_csv(path,values):
        with path.open('x',encoding='utf-8-sig',newline='') as handle:
            writer=csv.DictWriter(handle,fieldnames=columns);writer.writeheader();writer.writerows(values)
    write_csv(reference,rows)
    save(output/'reference_manifest.json',dict(path=str(reference),sha256=sha(reference),rows=len(rows),
        target_stocks_only=True,price_basis='unadjusted KRX regular-session OHLC',volume_column='거래량_정규시장',
        value_column='거래대금_정규시장',reference_not_a_model_input=True,
        auxiliary_assets='Omitted rather than mixing unverified index/global/Hanmi prices into an all-official evaluation layer. Missing relative strengths stay missing.',
        source_receipts=dict(path=str(receipt_path),sha256=sha(receipt_path)),raw_files=receipts))
    candidates=read(ROOT/'outputs/db_abc_preparation_20261023_v3/candidate_manifest.json')['cases']
    import httpx
    import integration_tools
    from market_agent import market_agent as market
    def blocked(*args,**kwargs):raise AssertionError('Official alignment has no external/model API')
    records=[]
    with ExitStack() as stack:
        stack.enter_context(patch.object(httpx.Client,'send',blocked));stack.enter_context(patch.object(httpx.AsyncClient,'send',blocked))
        stack.enter_context(price_reference.use(reference,sha(reference)))
        for candidate in candidates:
            day=candidate['as_of'][:10];code=candidate['company_code'];folder=output/candidate['id'];folder.mkdir()
            with rt.scope(day) as scope:
                selected=price_reference.history()
                assert all(r['Date']<day for r in selected)
                write_csv(folder/'market_price_data.csv',selected)
                tool=json.loads(integration_tools.analyze_market_technicals(False,code,as_of=day))
                assert tool['analysis_status']!='error',tool.get('error')
                source=next(s for s in tool['evidence_handoff']['sources'] if s['id']=='market:price:'+code)
                delivered=json.loads(source['text'])
                for point in delivered:
                    session=point['Date'][:10]
                    assert session<day and point['Source']=='KRX_12003_regular_raw'
                    assert point['Close']==official[code,session]['Close']
                base=max(s for s in sessions[code] if s<day)
                assert delivered[-1]['Date'][:10]==base and delivered[-1]['Close']==official[code,base]['Close']
                assert any(e['stage']=='price_reference.history' for e in scope['events'])
                moves=price_reference.moves([code]);assert moves
                start=moves[0]['observed_from'];end=moves[0]['data_as_of']
                expected=100*(official[code,end]['Close']/official[code,start]['Close']-1)
                assert abs(moves[0]['change_pct']-expected)<1e-10
                save(folder/'market_tool_output.json',tool);save(folder/'technical_market_observations.json',moves)
                save(folder/'price_trace.json',scope['events'])
            horizons={str(h):next((s for s in sessions[code] if s>=(date.fromisoformat(day)+timedelta(days=h)).isoformat()),None) for h in (1,7,30)}
            records.append(dict(case_id=candidate['id'],as_of=candidate['as_of'],company_code=code,base_session=base,
                base_price_sha256=rt.digest(official[code,base]['Close']),delivered_price_rows=len(delivered),
                canonical_input=dict(path=str(folder/'market_price_data.csv'),sha256=sha(folder/'market_price_data.csv')),
                tool_output=dict(path=str(folder/'market_tool_output.json'),sha256=sha(folder/'market_tool_output.json')),
                horizon_target_sessions=horizons,market_status=tool['analysis_status'],input_future_rows=0,official_price_mismatches=0))
            if len(records)%10==0:print('Official market inputs',len(records),flush=True)
    assert len(records)==54 and all(sha(Path(p))==v for p,v in protected.items())
    save(output/'validation.json',dict(status='passed_official_price_inputs_54_candidates',cases=records,
        candidate_count=54,whole_RAG_inputs_frozen=False,original_files_unchanged=True,protected_files=protected,
        price_reference=dict(path=str(reference),sha256=sha(reference)),future_input_rows=0,price_mismatch_points=0,
        horizon_endpoint_coverage={str(h):sum(r['horizon_target_sessions'][str(h)] is not None for r in records) for h in (1,7,30)},
        actual_model_calls=0,actual_embedding_calls=0,new_cost_usd='0',db_writes=0,controller_sha256=sha(Path(__file__))))
    print('PASS: 54 actual market inputs use official KRX OHLCV, no future prices',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    run(parser.parse_args().output.resolve())
