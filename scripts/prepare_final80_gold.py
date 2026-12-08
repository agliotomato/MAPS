"""Release separately held labels for the frozen 80 cases; print no outcomes."""
import argparse
import csv
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
import re

from benchmarks import final80, price_labels
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.run_final80 import ref, checked


INPUT = ROOT/'outputs/final80_inputs_20261022_v1'
PRICES = ROOT/'outputs/final80_prices_20261022_v1/krx_price_receipts.json'
KIND = ROOT/'outputs/final80_kind_20261022_v4/inventory.json'
EXTRA = ROOT/'outputs/final80_gold_review_20261022_v1/extra_filings.json'
PATTERN = '상장|증자|감자|분할|합병|소각|정지|재개|주식배당|투자경고|투자위험|기준가격|권리락|배당락'
# Individual body decisions, not automatic classifications from title keywords.
DECISIONS = {
    '20260928000391': ('preferred_share_only', ['삼성전자', '1우선주', '2026-09-29']),
    '20260928000389': ('cash_dividend_no_factor', ['기준가격 변동없음', '2026-09-29']),
    '20260819000340': ('treasury_purchase_then_future_cancellation', ['2026-11-19', '자본금은 감소하지', '취득 완료 후']),
    '20260724000133': ('new_adr_backing_shares_not_uniform_split', ['17,790,000', '2026년07월29일']),
    '20260715000045': ('adr_issuance_completed', ['17,790,000', '2026-07-14', '실제발행주식수']),
    '20260713000494': ('foreign_listing_same_adr_issue', ['17,790,000', '2026년 7월 29일']),
    '20260710000080': ('adr_issuance_terms', ['17,790,000', '시설자금']),
    '20260710000015': ('foreign_listing_terms', ['17,790,000', '원주']),
    '20260706000705': ('adr_issuance_amendment', ['시설자금', '신주']),
    '20260624000798': ('foreign_listing_decision', ['시설자금', '신주']),
    '20260624000795': ('adr_issuance_decision', ['시설자금', '신주']),
}


def release(output):
    frozen=read(INPUT/'input_freeze.json')
    for item in frozen['files']+frozen['code']+[frozen['input_manifest'],frozen['protocol']]:checked(item)
    inputs=read(checked(frozen['input_manifest']))
    manifest=dict(conditions=list(final80.CONDITIONS),cases=[dict(
        id=x['id'],company_code=x['company_code'],as_of=x['as_of'],input_sha256=x['input_audit']['input_sha256'])
        for x in inputs['cases']])
    price_labels.validate_manifest(manifest)
    assert len(manifest['cases'])==80
    calendars={x['company_code']:read(checked(x['calendar'])) for x in inputs['cases']}
    sessions=calendars['005930']['sessions']
    assert sessions==calendars['000660']['sessions']
    start=min(max(s for s in sessions if s<x['as_of'][:10]) for x in manifest['cases'])
    end=max(min(s for s in sessions if s>=(date.fromisoformat(x['as_of'][:10])+timedelta(days=30)).isoformat())
        for x in manifest['cases'])
    assert (start,end)==('2026-06-19','2026-10-19')
    sessions=[s for s in sessions if start<=s<=end]
    inventory=read(KIND)
    filings={x['acptno']:x for x in inventory['selected_corporate_action_filings']+read(EXTRA)}
    selected=[x for x in inventory['items'] if start<=x['published_at'][:10]<=end and re.search(PATTERN,x['title'])]
    assert {x['acptno'] for x in selected}==set(DECISIONS), 'Unreviewed relevant notice'
    decisions=[]
    for row in selected:
        filing=filings[row['acptno']]
        for receipt in filing['receipts']:checked(receipt)
        body=checked(filing['body_text']).read_text(encoding='utf-8')
        kind,tokens=DECISIONS[row['acptno']]
        compact=re.sub(r'\s+','',body)
        assert all(re.sub(r'\s+','',token) in compact for token in tokens),row['acptno']
        decisions.append(dict(acptno=row['acptno'],decision=kind,body=filing['body_text'],
            uniform_share_factor_applied=False,full_session_skipped=False))
    receipts=read(PRICES);bars={};company_review={}
    for receipt in receipts:
        checked(receipt);assert receipt['adjusted'] is False
        with Path(receipt['path']).open(encoding=receipt['encoding'],newline='') as handle:
            rows=sorted((r for r in csv.DictReader(handle) if start<=r['일자'].replace('/','-')<=end),key=lambda r:r['일자'])
        assert [r['일자'].replace('/','-') for r in rows]==sessions
        assert all(int(r['종가'].replace(',',''))>0 and int(r['거래량_정규시장'].replace(',',''))>0 for r in rows)
        changes=[dict(session=b['일자'].replace('/','-'),before=int(a['상장주식수'].replace(',','')),
            after=int(b['상장주식수'].replace(',',''))) for a,b in zip(rows,rows[1:]) if a['상장주식수']!=b['상장주식수']]
        expected=[] if receipt['code']=='005930' else [dict(session='2026-07-29',before=712702365,after=730492365)]
        assert changes==expected, 'Unexplained listed-share change'
        bars[receipt['code']]=rows
        company_review[receipt['code']]=dict(positive_daily_bars=len(rows),listed_share_changes=changes,
            unexplained_changes=[],full_session_suspensions=[],uniform_share_factor='1')
    output.mkdir(parents=True,exist_ok=False)
    review=dict(status='released_for_authorized_retrospective_scoring',reviewer_kind='ai',human_reviews=0,
        coverage_start=start,coverage_end=end,companies=company_review,notice_decisions=decisions,
        sources=[ref(INPUT/'calendar_review.json'),ref(PRICES),ref(KIND),ref(EXTRA)],
        policy='Daily raw-close price return. ADR new issuance does not multiply existing common shares; no split factor. Cash dividends excluded. Positive traded volume and complete daily sessions support daily-close usability.',
        exposure='This review reads corporate-action reference prices but prints no cohort label/return. Frozen prediction inputs are unchanged.',
        limits=['AI review, not regulator or historical-vintage certification','All relevant title matches reviewed, not every disclosure body',
            'No claim that all intraday interruptions were enumerated','August 19 treasury cancellation is planned after the purchase ending November 19; no listed-share decrease through October 19'])
    save(output/'review.json',review)
    provenance=dict(status='verified',source_ref=str(output/'review.json'),version_ref='sha256:'+sha_file(output/'review.json'))
    companies={}
    for receipt in receipts:
        code=receipt['code'];raw_ref=dict(status='verified',source_ref=receipt['path'],version_ref='sha256:'+receipt['sha256'])
        events=[]
        if code=='005930':events=[dict(provenance,id='kind_20260928000389',effective_session='2026-09-29',type='cash_dividend')]
        companies[code]=dict(currency='KRW',price_basis='raw_close',
            calendar=dict(provenance,coverage_start=start,coverage_end=end,sessions=sessions),
            closes=[dict(raw_ref,session=r['일자'].replace('/','-'),close=int(r['종가'].replace(',',''))) for r in bars[code]],
            actions=dict(provenance,coverage_start=start,coverage_end=end,events=events),
            trading_status=dict(provenance,coverage_start=start,coverage_end=end,events=[]))
    reference=dict(version='maps_price_reference_v1',data_kind='official_krx',companies=companies)
    labels=price_labels.generate_labels(manifest,reference)
    price_labels.validate_artifact(labels)
    for case,input_case in zip(labels['cases'],inputs['cases']):
        packet=read(checked(input_case['packet']))
        last=next(s['payload']['rows'][-1] for s in packet['evidence'] if s['kind']=='price')
        assert (last['trade_date'],last['close'])==(case['base_session'],case['base_close_raw']['close'])
        lookup={r['일자'].replace('/','-'):int(r['종가'].replace(',','')) for r in bars[case['company_code']]}
        for h,t in case['targets'].items():
            endpoint=min(s for s in sessions if s>=(date.fromisoformat(case['as_of'][:10])+timedelta(days=int(h))).isoformat())
            assert t['session']==endpoint and t['share_factor_new_per_old']=={'numerator':'1','denominator':'1'}
            expected=Fraction(lookup[endpoint],lookup[case['base_session']])-1
            assert Fraction(int(t['price_return']['numerator']),int(t['price_return']['denominator']))==expected
    for name,value in [('manifest',manifest),('reference',reference),('labels',labels)]:save(output/(name+'.json'),value)
    summary=dict(status='ready_retrospective_only',cases=80,targets=240,conditions=len(final80.CONDITIONS),
        review=ref(output/'review.json'),labels=ref(output/'labels.json'),input_manifest=ref(INPUT/'manifest.json'),
        independent_endpoint_arithmetic_checks=240,label_values_emitted=False,input_packets_unchanged=True,
        new_model_calls=0,new_model_cost_usd='0',historical_vintages_verified=False,human_reviews=0)
    save(output/'release.json',summary)
    print({k:v for k,v in summary.items() if k not in ('review','labels','input_manifest')})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    release(parser.parse_args().output.resolve())
