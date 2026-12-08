"""Prepare separate unreleased DB price labels; print coverage, never outcomes."""
import argparse
from contextlib import closing
import csv
from datetime import date,timedelta
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dotenv import dotenv_values
from scripts.verify_db_asof_handoff import save,sha


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))


def run(manifest,output,official_reference=None):
    cases=read(manifest)['cases'];assert len(cases)==54
    output.mkdir(parents=True,exist_ok=False)
    prices={code:{} for code in ('005930','000660')}
    if official_reference:
        with Path(official_reference).open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):
                assert row['Source']=='KRX_12003_regular_raw'
                prices[row['AssetCode']][row['Date']]=Decimal(row['Close'])
    else:
        values=dotenv_values(ROOT.parent/'All_Agent/.env')
        import psycopg2
        with closing(psycopg2.connect(values['POSTGRES_DSN'],connect_timeout=10,
              options='-c default_transaction_read_only=on -c statement_timeout=30000')) as con, con.cursor() as cur:
            cur.execute('SHOW transaction_read_only');assert cur.fetchone()[0]=='on'
            cur.execute('SELECT company_code,trade_date,close FROM public.price_daily WHERE company_code IN (%s,%s) AND trade_date >= %s ORDER BY company_code,trade_date',
                ('005930','000660','2026-08-01'))
            for code,day,close in cur.fetchall():
                assert close is not None and close>0
                prices[code][day.isoformat()]=Decimal(str(close))
    receipts_path=ROOT/'outputs/final80_prices_20261022_v1/krx_price_receipts.json'
    receipts=read(receipts_path);official={};refs=[]
    for receipt in receipts:
        path=Path(receipt['path']);assert sha(path)==receipt['sha256']
        with path.open(encoding=receipt['encoding'],newline='') as handle:
            official[receipt['code']]={r['일자'].replace('/','-'):Decimal(r['종가'].replace(',','')) for r in csv.DictReader(handle)}
        refs.append(dict(path=str(path),sha256=receipt['sha256']))
    labels=[];mismatches=[];checked=set();missing=[]
    for case in cases:
        code=case['company_code'];day=case['as_of'][:10];history=prices[code]
        base=max(s for s in history if s<day);assert base==case['base_session']
        row=dict(case_id=case['id'],company_code=code,as_of=case['as_of'],base_session=base,base_close=str(history[base]),horizons={})
        for h in (1,7,30):
            nominal=(date.fromisoformat(day)+timedelta(days=h)).isoformat()
            target=next((s for s in sorted(history) if s>=nominal),None)
            if target is None:
                row['horizons'][str(h)]=dict(status='missing_future_endpoint',nominal_target=nominal)
                missing.append(dict(case_id=case['id'],horizon=h));continue
            for session in (base,target):
                checked.add((code,session))
                if official.get(code,{}).get(session)!=history[session]:mismatches.append(dict(company_code=code,session=session))
            change=(history[target]/history[base]-1)*100
            row['horizons'][str(h)]=dict(status='prepared_not_released',nominal_target=nominal,target_session=target,
                 target_close=str(history[target]),price_return_pct=str(change),direction='UP' if change>0 else 'NON_UP')
        labels.append(row)
    # No individual price, sign, or return is printed or copied to model inputs.
    save(output/'labels_unreleased.json',dict(version='maps_krx_price_labels_draft_v1' if official_reference else 'maps_db_price_labels_draft_v1',released_for_scoring=False,
         case_manifest_sha256=sha(manifest),price_basis='raw_close_price_return_excluding_cash_dividends',cases=labels))
    save(output/'validation.json',dict(status='prepared_separate_labels_not_released' if not mismatches else 'blocked_DB_KRX_price_mismatch',
        case_count=len(labels),endpoint_available={str(h):sum(r['horizons'][str(h)]['status']=='prepared_not_released' for r in labels) for h in (1,7,30)},
        missing_endpoints=missing,unique_official_compared_price_points=len(checked),DB_KRX_mismatch_dates=sorted({(r['company_code'],r['session']) for r in mismatches}),
        input_manifest_sha256=sha(manifest),gold_sha256=sha(output/'labels_unreleased.json'),official_receipts=refs,
        existing_corporate_action_review=str(ROOT/'outputs/final80_gold_20261022_v1/review.json'),
        corporate_action_review_revalidated=False,price_label_binding_to_final_inputs_complete=False,
        actual_generation_calls=0,actual_embedding_calls=0,new_cost_usd='0',DB_read_only=True,
        canonical_price_reference=dict(path=str(official_reference),sha256=sha(Path(official_reference))) if official_reference else None,
        comparison_left_source='canonical_official_reference' if official_reference else 'PostgreSQL price_daily',
        limitation='DB sessions reconciled only at used price endpoints; final official calendar/action review linkage and frozen input hashes still required'))
    print(json.dumps(dict(cases=len(labels),available={str(h):sum(r['horizons'][str(h)]['status']=='prepared_not_released' for r in labels) for h in (1,7,30)},
        mismatched_dates=len({(r['company_code'],r['session']) for r in mismatches}),released=False)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--official-reference',type=Path)
    args=parser.parse_args();run(args.manifest.resolve(),args.output.resolve(),args.official_reference)
