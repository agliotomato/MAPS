"""Build and freeze all 80 source packets from official CSVs; never calculate labels."""
import argparse
from collections import Counter
from copy import deepcopy
import csv
from datetime import date,timedelta
from pathlib import Path

from benchmarks import final80 as f, contribution as c
from scripts.prepare_historical_development import ROOT,read,save,sha_file
from scripts.prepare_final80 import file_ref
from scripts.run_final80 import validate_inputs,input_references


def load_prices(receipt):
    path=Path(receipt['path'])
    if sha_file(path)!=receipt['sha256'] or receipt.get('adjusted') is not False:
        raise ValueError('Need hash-bound official unadjusted data')
    if receipt.get('source_url','').split('/')[2]!='data.krx.co.kr' or not receipt.get('identity_evidence'):
        raise ValueError('Official source and selected-company evidence required')
    with path.open(encoding=receipt['encoding'],newline='') as handle:
        reader=csv.DictReader(handle)
        fields=reader.fieldnames
        volume=receipt['volume_column']
        if not {'일자','종가',volume}<=set(fields or []):raise ValueError('Unexpected KRX columns')
        records=[]
        for row in reader:
            day=row['일자'].replace('/','-');date.fromisoformat(day)
            close=float(row['종가'].replace(',',''));vol=float(row[volume].replace(',',''))
            if close<=0 or vol<0:raise ValueError('Invalid official bar')
            records.append(dict(trade_date=day,close=close,volume=vol,available_at=None))
    records.sort(key=lambda r:r['trade_date'])
    if len({r['trade_date'] for r in records})!=len(records):raise ValueError('Duplicate official bar')
    return records


def freeze(receipts_path,documents,output):
    protocol=read(f.PROTOCOL)
    receipts=read(receipts_path)
    if {r['code'] for r in receipts}!={'005930','000660'} or len(receipts)!=2:
        raise ValueError('Exactly two company-specific official price receipts required')
    prices={r['code']:load_prices(r) for r in receipts}
    output.mkdir(parents=True,exist_ok=False)
    registry_path=documents/'source_registry.json';plans_path=documents/'document_plan_80.json'
    registry={r['id']:r for r in read(registry_path)['documents']}
    plans=read(plans_path)['cases']
    holidays_paths=[ROOT.parent/'All_Agent/benchmarks/runs/domestic_price_validation_20261006_v1/krx_holidays_2025.json',
        ROOT.parent/'All_Agent/benchmarks/runs/domestic_evaluation_readiness_20261007_v1/krx_holidays_2026.json']
    holidays=sorted({r['calnd_dd'] for p in holidays_paths for r in read(p)['block1']})
    if {d[:4] for d in holidays}!={'2025','2026'}:raise ValueError('Wrong holiday years')
    common=sorted(set.intersection(*[{r['trade_date'] for r in rows} for rows in prices.values()]))
    start=max(rows[0]['trade_date'] for rows in prices.values());end=min(rows[-1]['trade_date'] for rows in prices.values())
    expected=[];day=date.fromisoformat(start)
    while day.isoformat()<=end:
        if day.weekday()<5 and day.isoformat() not in holidays:expected.append(day.isoformat())
        day+=timedelta(days=1)
    differences={code:dict(missing=sorted(set(expected)-{r['trade_date'] for r in rows}),
        unexpected=sorted({r['trade_date'] for r in rows}-set(expected))) for code,rows in prices.items()}
    if any(r['missing'] or r['unexpected'] for r in differences.values()):
        save(output/'calendar_mismatch.json',differences)
        raise ValueError('Review calendar/issuer differences before any input freeze')
    accepted_exposure=ROOT/'outputs/final80_exposure_20261022_v2/accepted_scope_review.json'
    excluded=read(accepted_exposure)['case_identity_exclusion_dates']
    selected=f.select_dates(common,excluded,protocol)
    if sorted({p['as_of'][:10] for p in plans})!=selected:raise ValueError('Document assignments need rebuild for changed official dates')
    kind=ROOT/'outputs/final80_kind_20261022_v4/inventory.json'
    kind_inventory=read(kind)
    halt_rows=[r for r in kind_inventory['items'] if '2026-06-01'<=r['published_at'][:10]<='2026-10-22'
               and any(k in r['title'] for k in ('거래정지','거래재개','주식분할','주식병합','감자','합병','권리락'))]
    if halt_rows:raise ValueError('Issuer corporate-action/suspension rows require explicit review')
    review_sources=[file_ref(receipts_path),file_ref(kind)]+[file_ref(p) for p in holidays_paths]+[file_ref(r['path']) for r in receipts]
    review_sources+=kind_inventory['reused_search_pages']
    review_sources += [file_ref(s['receipt']['path']) for s in kind_inventory['new_searches']]
    review_sources += [file_ref(s['path']) for row in kind_inventory['selected_corporate_action_filings'] for s in row['receipts']]
    save(output/'calendar_review.json',dict(status='complete',reviewer_kind='ai',
        completed_checks=['common_sessions','issuer_suspensions','target_coverage'],sources=review_sources,
        official_rows={code:len(rows) for code,rows in prices.items()},coverage_start=start,coverage_end=end,
        differences=differences,issuer_halt_split_search_matches=len(halt_rows),
        daily_session_note='Every expected official-calendar session has a positive close in both official CSVs. This is a daily-close review, not certification of no intraday VI/halts.',
        corporate_actions='SK hynix DR issuance: original June24, corrections July6/10, completion July15, listing July29. Samsung cash ex-date September29 says no reference-price change. Raw unadjusted closes retained; no total-return or split adjustment invented.',
        historical_vintages_verified=False,human_reviews=0))
    calendars={}
    for code in protocol['companies']:
        calendar=dict(version='maps_calendar_draft_v1',company_code=code,available_at=None,
            historical_version_verified=False,eligible=False,derivation='KRX official current daily bars crosschecked against preserved official 2025/2026 holidays',
            coverage_start=start,coverage_end=end,sessions=common,excluded_holidays=holidays,
            limitations=['Current retrospective calendar; original historical delivery time and vintage unverified'],
            source_hashes=[file_ref(r['path']) for r in receipts]+[file_ref(p) for p in holidays_paths])
        path=output/'calendars'/f'{code}.json';save(path,calendar);calendars[code]=file_ref(path)
    cases=[]
    for plan in plans:
        code=plan['company_code'];cid=plan['id'];cutoff=plan['as_of']
        prior=[r for r in prices[code] if r['trade_date']<cutoff[:10]][-273:]
        if len(prior)!=273:raise ValueError('Insufficient pre-cutoff history')
        receipt=next(r for r in receipts if r['code']==code)
        evidence=[deepcopy(registry[ident]['source']) for ident in plan['source_ids']]
        evidence.append(dict(id=f'krx_price_{code}',role='market',kind='price',origin='KRX:12003:'+code,parents=[],
            payload=dict(company_code=code,rows=prior,adjustment='official_krx_12003_unadjusted_current_vintage',
                calendar_ref=calendars[code]['sha256'],expected_sessions=[r['trade_date'] for r in prior],
                corporate_action_review='SHA256:'+sha_file(output/'calendar_review.json')),
            available_at=None,precision='unknown',source_ref=receipt['source_url'],version_ref='sha256:'+receipt['sha256'],
            availability_basis='Current official download; historical availability timestamp unverified; only rows strictly before cutoff included'))
        packet=dict(id=cid,company_code=code,as_of=cutoff,evidence=evidence,
            limitations=['NOT_EVALUATION_ELIGIBLE','VINTAGE_UNVERIFIED','HUMAN_REVIEW_PENDING',
                'CALENDAR_UNVERIFIED','PRICE_AVAILABILITY_UNVERIFIED','PRICE_ADJUSTMENT_UNVERIFIED'])
        c.validate_packet(packet,development=True)
        packet_path=output/'packets'/f'{cid}.json';save(packet_path,packet)
        source_refs=[file_ref(registry_path),file_ref(plans_path),file_ref(receipts_path),file_ref(receipt['path'])]
        for ident in plan['source_ids']:
            row=registry[ident]
            source_refs.extend(row[k] for k in ('raw','receipt','extracted'))
            if row.get('publication_metadata'):source_refs.append(row['publication_metadata'])
        metadata_path=ROOT/'outputs/final80_publication_metadata_20261022_v1/publication_metadata.json'
        source_refs += [file_ref(r['receipt']['path']) for r in read(metadata_path)['documents'] if r['id'] in plan['source_ids']]
        source_refs=list({r['path']:r for r in source_refs}.values())
        sr=output/'reviews'/f'{cid}_sources.json'
        save(sr,dict(status='complete',reviewer_kind='ai',completed_checks=['presence','publication_cutoff','freshness','duplicates','technology_distinctness'],
            sources=source_refs,packet_sha256=sha_file(packet_path),role_counts=dict(Counter(s['role'] for s in evidence)),
            audit=f.source_audit(packet),publication_scope='Declared official publication intervals precede cutoff; current article bytes may differ from those published then.',
            source_price_exposure='Prior Samsung source history accepted by explicit user amendment; not pristine holdout.',
            sources_with_observed_later_modification=plan.get('sources_with_observed_later_modification',[]),
            historical_vintages_verified=False,strict_point_in_time_verified=False,human_reviews=0,
            duplicate_limits='Issuer releases can repeat earnings/product themes. Separate technology articles retain technical explanation; shared issuer and conference topics do not provide independent corroboration.',
            freshness_policy='All ages retained in audit; no outcome-based stale-source exclusions or case replacements.'))
        er=output/'reviews'/f'{cid}_events.json'
        save(er,dict(status='complete',reviewer_kind='ai',completed_checks=['event_categories','seven_day_window','search_coverage'],
            sources=[file_ref(registry_path),file_ref(plans_path)],events=plan['events'],search_complete=False,
            coverage='Dated official company, KIND and central-bank documents; targeted universe does not certify every public policy/event announcement. Unobserved events stay unknown, never no.'))
        cases.append(dict(id=cid,company_code=code,as_of=cutoff,packet=file_ref(packet_path),calendar=calendars[code],
            input_audit=f.payload_hashes(packet),source_audit=f.source_audit(packet),source_review=file_ref(sr),event_review=file_ref(er),
            regimes=dict(volatility=f.volatility_regime(packet),event=f.event_regime(cutoff,plan['events'],False,protocol))))
    manifest=dict(version='maps_final80_inputs_v1',scope='new_forecast_cases_prior_source_price_exposure_disclosed_vintage_limited',
        protocol=file_ref(f.PROTOCOL),selection=dict(calendar_review=file_ref(output/'calendar_review.json'),
            exposure_review=file_ref(accepted_exposure),common_sessions=common,exposed_dates=excluded,selected_dates=selected),
        cases=cases,historical_vintages_verified=False,strict_point_in_time_verified=False)
    validate_inputs(manifest,protocol)
    save(output/'manifest.json',manifest)
    files=input_references(manifest)
    save(output/'input_freeze.json',dict(status='frozen_inputs_only',input_manifest=file_ref(output/'manifest.json'),
        protocol=file_ref(f.PROTOCOL),files=files,case_count=80,date_count=40,all_input_validations_passed=True,
        code=[file_ref(ROOT/p) for p in ('benchmarks/final80.py','benchmarks/contribution.py','scripts/run_final80.py',
            'scripts/freeze_final80_inputs.py','scripts/prepare_final80_documents.py','domain_reasoning.py','role_prompts.py','evidence_time.py')],
        actual_llm_calls=0,new_model_cost_usd='0',target_returns_computed=False,
        current_raw_target_prices_ref=[file_ref(r['path']) for r in receipts],
        score_labels_created=False,paid_execution_plan_frozen=False,
        next_stage='Separate reviewed labels, current rate/model check, full-run rehearsal and paid execution plan; no further authorization required within accepted scope/budget.',
        limits=['Prior source-price exposure disclosed','Retrospective document/price vintages unverified',
            'Some article bodies have later modification timestamps','Event absence not certified; unknown group retained','Human reviews 0']))
    print(dict(frozen_cases=80,date_clusters=40,input_file_references=len(files),model_calls=0,
        volatility=dict(Counter(x['regimes']['volatility']['group'] for x in cases)),
        event=dict(Counter(x['regimes']['event']['group'] for x in cases))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--price-receipts',type=Path,required=True);p.add_argument('--documents',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    freeze(a.price_receipts,a.documents,a.output)
