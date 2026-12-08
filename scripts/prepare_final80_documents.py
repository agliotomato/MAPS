"""Extract audited article regions and plan pre-cutoff documents; no price/label release."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
import re
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from benchmarks import final80 as f, contribution as c
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.prepare_final80 import file_ref

# Reviewed public datelines. Date-only pages use a complete local-day interval.
DATES={
 'samsung_q1':('2026-04-30','Asia/Seoul','earnings'),
 'samsung_q2':('2026-07-30','Asia/Seoul','earnings'),
 'samsung_q2_guidance':('2026-07-07','Asia/Seoul','guidance'),
 'hynix_q1':('2026-04-23','Asia/Seoul','earnings'),
 'hynix_q2':('2026-07-29','Asia/Seoul','earnings'),
 'hynix_indiana':('2026-08-28','Asia/Seoul','investment'),
 'samsung_hbm4e':('2026-06-01','Europe/London','technology'),
 'samsung_pm1763':('2026-07-08','Asia/Seoul','technology'),
 'samsung_fms':('2026-08-05','America/Los_Angeles','technology'),
 'hynix_hbm4e':('2026-06-18','Asia/Seoul','technology'),
 'hynix_hbf':('2026-08-04','Asia/Seoul','technology'),
 'hynix_ihbm':('2026-05-26','Asia/Seoul','technology'),
 'bok_may':('2026-05-28','Asia/Seoul','bok'),
 'bok_july':('2026-07-16','Asia/Seoul','bok'),
 'bok_august':('2026-08-27','Asia/Seoul','bok'),
 'fomc_june':('2026-06-17T14:00:00','America/New_York','fomc'),
 'fomc_july':('2026-07-29T14:00:00','America/New_York','fomc'),
 'fomc_september':('2026-09-16T14:00:00','America/New_York','fomc')}


def extract(raw, ident):
    soup=BeautifulSoup(raw,'html.parser')
    selector=('.single_contents' if ident.startswith('samsung') else '.post-contents' if ident.startswith('hynix')
              else '.bd-view' if ident.startswith('bok') else '#content')
    matches=soup.select(selector)
    if len(matches)!=1:raise ValueError('Ambiguous article body: '+ident)
    body=matches[0]
    for tag in body.select('script,style,nav,footer,header,noscript'):tag.decompose()
    text=body.get_text('\n',strip=True)
    if ident.startswith('bok'):
        # The title contains "Opening Remarks" too; retain the policy decision body only.
        start=text.index('The Monetary Policy Board')
        end=text.find('Opening Remarks',start)
        text=text[start:end if end!=-1 else None].strip()
    if ident.startswith('hynix'):
        ends=[text.find(mark) for mark in ('Disclaimer','About SK hynix Inc.') if text.find(mark)>=0]
        if ends:text=text[:min(ends)].strip()
    if not text or len(text)<300:raise ValueError('Missing substantive article body')
    if 'AI Summary' in text:raise ValueError('AI page summary must not be source text')
    return text,selector


def prepare(output):
    output.mkdir(parents=True,exist_ok=False)
    registry=[]
    publication_path=ROOT/'outputs/final80_publication_metadata_20261022_v1/publication_metadata.json'
    publications={r['id']:r for r in read(publication_path)['documents']}
    omitted=[]
    for version in (1,2,3,6):
        root=ROOT/f'outputs/final80_official_sources_20261022_v{version}'
        for row in read(root/'collection.json')['sources']:
            ident=row['source']['id']
            if ident not in DATES and version!=6:continue
            if ident=='samsung_hbm4e':
                omitted.append(dict(id=ident,reason='UK republication of the May 29 global HBM4E release; original global release is canonical'))
                continue
            if 'conference_call_invitation' in ident:
                omitted.append(dict(id=ident,reason='Invitation only; no actual results or guidance; archived but not supplied'))
                continue
            raw=root/(ident+'.html')
            if sha_file(raw)!=row['receipt']['sha256']:raise ValueError('Changed source')
            text,selector=extract(raw.read_bytes(),ident)
            path=output/(ident+'.txt')
            with path.open('x',encoding='utf8') as handle:handle.write(text+'\n')
            if ident in DATES:
                stamp,zone,stream=DATES[ident]
            else:
                stamp=row['source']['index_date'];zone='Asia/Seoul'
                stream='technology' if row['source']['role']=='semiconductor' else 'corporate_news'
                if ident.startswith('samsung'):
                    head=BeautifulSoup(raw.read_bytes(),'html.parser').select_one('.single_top_box').get_text(' ',strip=True)
                    if 'USA on ' in head:zone='America/Los_Angeles'
                    elif 'Netherlands on ' in head:zone='Europe/Amsterdam'
                    elif 'Germany on ' in head:zone='Europe/Berlin'
                else:
                    metadata=publications[ident]['metadata']
                    published=c.timestamp(metadata['date_gmt']+'+00:00').astimezone(ZoneInfo('Asia/Seoul')).date().isoformat()
                    stamp=max(stamp,published)
                if ident in ('hynix_fab_facility_investment_2026','hynix_sk_hynix_ventures'):
                    stream='investment'
                if ident=='hynix_skhynix_nvidia_partnership_2026':stream='technology'
            start=datetime.fromisoformat(stamp).replace(tzinfo=ZoneInfo(zone))
            precise='T' in stamp
            end=start+timedelta(minutes=1) if precise else start+timedelta(days=1)
            role='semiconductor' if stream=='technology' else row['source'].get('role','news')
            category=('earnings_guidance' if stream in ('earnings','guidance') else 'investment_capacity'
                if stream=='investment' else 'product_mass_production' if stream=='technology' else 'interest_rate_policy'
                if stream in ('bok','fomc') else None)
            # Editorial explanations, conference recaps and agreements are not product launches.
            if version==6 and stream=='technology' and not any(k in ident for k in ('ufs_5_0','ssds_featuring','hbm4e_samples')):
                category=None
            source=dict(id=ident,role=role,kind='technology' if role=='semiconductor' else role,
                origin=row['source']['url'],parents=[],payload=dict(title=row['title'],text=text),
                available_at=start.isoformat(),available_until=end.isoformat(),publication_timezone=zone,
                precision='minute' if precise else 'date',source_ref=row['source']['url'],
                version_ref='sha256:'+sha_file(raw),availability_basis='Official displayed dateline/release minute; current retrieval only; historical bytes not certified')
            registry.append(dict(id=ident,company_code=row['source'].get('company_code'),stream=stream,
                source=source,raw=file_ref(raw),receipt=file_ref(root/(ident+'.receipt.json')),extracted=file_ref(path),
                selector=selector,event_category=category,historical_vintage_verified=False,
                publication_metadata=file_ref(publication_path) if ident in publications else None,
                observed_modified_at=(publications[ident]['metadata']['modified_gmt']+'+00:00') if ident in publications else None,
                body_version_limit='Current extracted body; later modification timestamps cannot establish what the historical text was. Retrospective, vintage-limited input only.',
                publication_note=('Body dateline April 23 used over page display April 22' if ident=='hynix_q1'
                    else 'USA dateline day conservatively assigned America/Los_Angeles; earlier Korea metadata not used'
                    if ident=='samsung_fms' else 'Visible release at 2:00 p.m. EDT' if precise else 'Metadata creation times not treated as first-publication proof')))
    inventory_path=ROOT/'outputs/final80_kind_20261022_v4/inventory.json'
    for row in read(inventory_path)['selected_corporate_action_filings']:
        if row['company_code']!='000660':continue  # Samsung September notices are after all input cutoffs.
        ident='kind_'+row['acptno'];text=Path(row['body_text']['path']).read_text(encoding='utf8').strip()
        if '유상증자 결정' in text:text=text[text.rindex('유상증자 결정'):]
        path=output/(ident+'.txt')
        with path.open('x',encoding='utf8') as handle:handle.write(text+'\n')
        start=datetime.fromisoformat(row['published_at']).replace(tzinfo=ZoneInfo('Asia/Seoul'))
        source=dict(id=ident,role='news',kind='disclosure',origin='KIND:'+row['acptno'],parents=[],
            payload=dict(title=row['title'],text=text),available_at=start.isoformat(),
            available_until=(start+timedelta(minutes=1)).isoformat(),precision='minute',publication_timezone='Asia/Seoul',
            source_ref=row['receipts'][0]['url'],version_ref='sha256:'+row['receipts'][-1]['sha256'],
            availability_basis='KIND disclosure list minute and original selected document; historical bytes not certified')
        registry.append(dict(id=ident,company_code='000660',stream='capital_decision' if row['acptno'] in
            ('20260624000795','20260706000705','20260710000080') else 'capital_followup',source=source,
            raw=file_ref(row['receipts'][-1]['path']),receipt=file_ref(inventory_path),extracted=file_ref(path),
            selector='Original selected KIND body; current main form after amendment log',
            event_category='investment_capacity',duplicate_event_group='hynix_2026_adr_facility_funding',
            historical_vintage_verified=False,publication_note='Use each original version only after its own receipt minute; no later-correction backfill'))
    if len(registry)!=50 or len({r['id'] for r in registry})!=50:raise ValueError('Expected 50 distinct input candidate documents')
    save(output/'source_registry.json',dict(status='reviewed_document_candidates_not_frozen_packets',reviewer_kind='ai',
        historical_vintages_verified=False,documents=registry,omitted_documents=omitted,
        limits=['Official issuer statements are not independent verification of their technology claims.',
                'Same-issuer releases and earnings repeat product themes; distinct documents are not independent corroboration.',
                'Event absence is not certified by a targeted document search.',
                'Current-body extraction excludes later related-article navigation but cannot establish historical bytes.']))
    dates=read(ROOT/'outputs/final80_preparation_20261022_v2/readiness.json')['provisional_dates']
    plans=[]
    for day in dates:
        cutoff=c.timestamp(day+'T09:00:00+09:00')
        for code in ('005930','000660'):
            available=[r for r in registry if r['company_code'] in (None,code)
                       and c.timestamp(r['source']['available_until'])<=cutoff]
            selected=[]
            for stream in ('earnings','bok','fomc','technology','guidance','investment','corporate_news','capital_decision','capital_followup'):
                pool=sorted([r for r in available if r['stream']==stream],key=lambda r:r['source']['available_at'])
                if stream in ('investment','corporate_news','capital_followup'):
                    pool=[r for r in pool if cutoff-c.timestamp(r['source']['available_until'])<=timedelta(days=30)]
                if stream=='guidance':
                    latest_earnings=max((r['source']['available_until'] for r in selected if r['stream']=='earnings'),default='')
                    pool=[r for r in pool if r['source']['available_until']>latest_earnings]
                selected.extend(pool[-2:] if stream=='technology' else pool[-1:])
            # Event classification must not lose a known recent announcement simply
            # because a newer editorial article occupied a latest-document slot.
            selected_ids={r['id'] for r in selected}
            selected.extend(r for r in available if r['id'] not in selected_ids and r['event_category']
                and c.timestamp(r['source']['available_until'])>cutoff-timedelta(days=7))
            events=[dict(source_id=r['id'],category=r['event_category'],publication_start=r['source']['available_at'],
                publication_end=r['source']['available_until']) for r in selected if r['event_category']]
            plans.append(dict(id=f'MAPS-F80-{day.replace("-", "")}-{code}',company_code=code,as_of=cutoff.isoformat(),
                source_ids=[r['id'] for r in selected],roles=dict(Counter(r['source']['role'] for r in selected)),
                age_days={r['id']:round((cutoff-c.timestamp(r['source']['available_at'])).total_seconds()/86400,3) for r in selected},
                sources_with_observed_later_modification=[r['id'] for r in selected if r.get('observed_modified_at')
                    and c.timestamp(r['observed_modified_at'])>=cutoff],
                event=f.event_regime(cutoff.isoformat(),events,False,read(f.PROTOCOL)),events=events,
                missing=['official_market_price_series','issuer_calendar_validation','volatility_regime'],packet_frozen=False))
    save(output/'document_plan_80.json',dict(status='80_document_assignments_only_not_input_freeze',
        selection='Existing provisional uniform dates retained, awaiting official issuer price/session validation',
        rule='Latest earnings; newer guidance; latest BOK/FOMC; latest two technology articles; investment, corporate news and capital followup within 30 days; latest capital decision version; retain every known announcement whose publication interval overlaps the prior 7 days.',
        event_search_complete=False,source_registry=file_ref(output/'source_registry.json'),cases=plans))
    print(dict(reviewed_documents=len(registry),source_assignments=len(plans),frozen_packets=0,
        event_counts=dict(Counter(p['event']['group'] for p in plans))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    prepare(p.parse_args().output)
