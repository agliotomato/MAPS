"""Bind actual draft files and archive evidence; leave unavailable price vintages blocked.

Offline follow-up to collect_remaining_vintages. AI findings are not human approvals.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from benchmarks import build_packets, contribution as c
from scripts.collect_remaining_vintages import archive_identity, write

ROOT = Path(__file__).resolve().parents[1]
COLLECTED = ROOT/'outputs/remaining_vintages_20261019_v1'
PRIOR = ROOT/'outputs/historical_version_audit_20261018_v1'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def ref(path):
    path = Path(path).resolve()
    return dict(path=path.relative_to(ROOT).as_posix(), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def captures():
    result = {}
    for manifest in (COLLECTED/'manifest.json', COLLECTED/'legacy_url/manifest.json'):
        for doc in read(manifest)['documents']:
            if 'selected_capture' not in doc:
                continue
            receipt = doc['receipts'][-1]
            raw = Path(receipt['path']).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == receipt['sha256']
            archive_identity(receipt, doc['selected_capture'], datetime.fromisoformat(doc['first_cutoff']), raw)
            result[doc['id']] = dict(url=receipt['final_url'], raw=ref(receipt['path']),
                capture=doc['selected_capture']['timestamp'], reused=False,
                receipt=ref(Path(receipt['path']).parent/(doc['id']+'.receipt.json')))
    indexes = read(PRIOR/'expanded_cdx_receipts.json')
    for ident, prefix in [('samsung_q3', 'samsung_news_first'), ('fed_oct_statement', 'fomc_html_first')]:
        old = next(r for r in read(PRIOR/'archived_html_receipts.json') if Path(r['file']).name.startswith(prefix))
        stamp = old['final_url'].split('/web/')[1][:14]
        original = old['final_url'].split('id_/')[1]
        matches = [dict(zip(index['response'][0], row)) for index in indexes for row in index['response'][1:]
                   if row[0] == stamp and row[1] == original]
        assert len(matches) == 1
        raw = (ROOT/old['file']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == old['sha256']
        receipt = dict(status=200, final_url=old['final_url'], headers={'Memento-Datetime':old['headers']['memento-datetime']})
        archive_identity(receipt, matches[0], datetime(2025,11,3,tzinfo=timezone.utc), raw)
        result[ident] = dict(url=old['final_url'], raw=ref(ROOT/old['file']), capture=stamp,
                            reused=True, receipt=ref(PRIOR/'archived_html_receipts.json'))
    assert len(result) == 13
    return result


def review(output):
    mapping_path = ROOT/'docs/results/packet_source_crosswalk_20261017.json'
    mapping = read(mapping_path)
    original_root = ROOT/mapping['planned_data_root']
    archive = captures()
    output.mkdir(parents=True, exist_ok=False)
    subjects, assets, documents = {}, [], []
    # Preserve original summaries and run inputs. One wording correction is a NEW candidate.
    text = read(original_root/'documents/samsung_q3.json')
    before = '2026년 HBM4 양산 확대와 첨단 제품 공급 계획은 당시 전망이며 실현된 성과로 취급하지 않는다.'
    after = '2026년 HBM4 양산에 집중하고 HBM 판매 기반과 첨단 제품 공급을 확대한다는 계획은 당시 전망이며 실현된 성과로 취급하지 않는다.'
    assert text.count(before) == 1
    write(output/'samsung_q3.reviewed.json', text.replace(before, after))
    for asset in mapping['assets']:
        path = original_root/asset['normalization']['planned_relative_path']
        original = ref(path)
        row = dict(asset_id=asset['asset_id'], kind=asset['kind'], original_payload=original,
                   candidate_payload=original, human_reviewed=False)
        if asset['kind'] == 'document':
            ident = asset['source_id']; saved = archive[ident]
            known_by = datetime.strptime(saved['capture'], '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc).isoformat()
            value = deepcopy(asset['subject_candidate'])
            if ident == 'samsung_q3':
                row['candidate_payload'] = ref(output/'samsung_q3.reviewed.json')
            value.update(payload_ref=row['candidate_payload'], version_ref=saved['url'],
                availability_basis='Recorded official publication interval retained; this version was independently observed by '
                    +known_by+' in verified archive capture '+saved['raw']['sha256']
                    +'. Both publication interval and capture precede every assigned cutoff; capture is NOT first release.')
            subjects[asset['asset_id']] = value
            documents.append(dict(id=ident, publication=asset['publication'], archive=saved,
                known_by=known_by, summary_payload=row['candidate_payload'], subject_sha256=c.sha(value),
                historical_cited_content_supported=True, ai_content_review='summary claims supported; see review notes',
                human_reviewed=False, revision_chain_exhaustive=False))
            row.update(status='ai_reviewed_human_signoff_pending', subject=value, subject_sha256=c.sha(value))
        elif asset['kind'] == 'price':
            value = deepcopy(asset['subject_candidate']); value['payload_ref'] = original
            subjects[asset['asset_id']] = value
            row.update(status='blocked_price_availability_vintage_action_coverage', subject=value)
        else:
            row.update(status='blocked_calendar_vintage_and_issuer_status')
        assets.append(row)
    by_asset = {a['asset_id']:a for a in assets}
    cases, case_reviews = [], []
    actions_path = ROOT/'docs/results/corporate_action_effective_audit_20261017.json'
    cancellations = read(actions_path)['prior_events_with_date_roles'][:3]
    links = 0
    development = {r['id']:r for r in read(ROOT/'outputs/historical_development_20261019_v1/manifest.json')['cases']}
    for case in mapping['cases']:
        cutoff = datetime.fromisoformat(case['as_of'])
        evidence = []
        for binding in case['bindings']:
            source = dict(subjects[binding['asset_id']], **{k:binding[k] for k in ('id','role','parents')})
            assert set(source) == build_packets.SOURCE
            if source['kind'] != 'price':
                assert datetime.fromisoformat(source['available_at']) < cutoff
                stamp=archive[binding['origin']]['capture']
                assert datetime.strptime(stamp,'%Y%m%d%H%M%S').replace(tzinfo=timezone.utc) < cutoff
            evidence.append(source)
        links += len(case['selected_document_ids'])
        calendar_ref = by_asset[case['calendar_asset_id']]['candidate_payload']
        calendar = read(ROOT/calendar_ref['path'])
        price_ref = by_asset['price:'+case['id']]['candidate_payload']
        price = read(ROOT/price_ref['path'])
        assert len(price['rows']) == 252 and all(r['available_at'] is None for r in price['rows'])
        assert price['adjustment'] == 'unadjusted' and price['corporate_action_review'] is None
        frozen = dict(id=case['id'], company_code=case['company_code'], as_of=case['as_of'], evidence=evidence,
            calendar=dict(payload_ref=calendar_ref, source_ref='Preserved KRX holiday sources; see payload source_hashes',
                          version_ref=None, available_at=None))
        cases.append(frozen)
        case_reviews.append(dict(id=case['id'], prior_development_packet=ref(development[case['id']]['packet_path']),
            document_ids=case['selected_document_ids'], document_known_by_gate_passed=True,
            price_window_start=price['rows'][0]['trade_date'], price_window_end=price['rows'][-1]['trade_date'],
            audit_coverage_end=calendar['coverage_end'],
            known_non_split_cancellations=[dict(code=e['code'], legal_date=e['legal_cancellation_date'],
                listing_date=e['krx_first_changed_listed_share_count_date'], price_adjustment='none_for_this_event',
                notice=ref(ROOT/e['confirmed_listing_notice']['body_path']), source_url=e['confirmed_listing_notice']['body_url'])
                for e in cancellations if e['code']==case['company_code'] and
                price['rows'][0]['trade_date'] <= e['legal_cancellation_date'] <= calendar['coverage_end']],
            blockers=['price_first_availability_and_contemporary_version', 'calendar_version_and_issuer_trading_status',
                      'full_range_corporate_action_coverage', 'human_content_signoff', 'retrospective_exposure_policy'],
            eligible=False))
    assert len(cases)==40 and len(assets)==93 and links==85
    manifest = dict(version=build_packets.VERSION, protocol_sha256=c.sha(read(c.PROTOCOL)), scope='historical', cases=cases)
    approvals = dict(version='maps_packet_approvals_v1', manifest_sha256=c.sha(manifest), scope='historical', reviews={})
    write(output/'builder_manifest.pending.json',manifest)
    write(output/'approvals.pending.json',approvals)
    build_result = build_packets.build(manifest, approvals, ROOT)
    assert build_result['audit']['status']=='blocked' and not build_result['packets']
    write(output/'builder_block_check.json',build_result['audit'])
    result = dict(status='document_evidence_bound_price_vintage_blocks_release', model_calls=0, cost_usd=0,
        data_root=str(ROOT), execution_enabled=False, eligible_packets=0, approvals_created=0, human_reviews=0,
        counts=dict(actual_draft_files=93, cases=40, documents=13, new_archive_documents=11,
                    reused_archive_documents=2, document_case_links_before_cutoff=85),
        source_crosswalk=ref(mapping_path), corporate_action_review=ref(actions_path),
        all_agent_storage=ref(COLLECTED/'all_agent_storage_audit.json'), documents=documents, assets=assets, cases=case_reviews,
        decisions=['Keep raw KRX closes. Treasury cancellation is not a uniform split factor.',
            'Cash dividends remain excluded from the price-return estimand; never add dividend cash or use dividend-adjusted prices.',
            'Known cash-dividend ex-date gaps do not imply an unknown split multiplier; keep the outstanding event ledger separate.',
            'No absence-of-actions certificate or complete revision history is inferred from these checks.',
            'All source bodies and retrospective action evidence remain outside production model inputs until release gates pass.',
            'This cohort is exposed retrospective material; do not relabel it an untouched holdout.'],
        document_notes=dict(samsung_q3='HBM4 mass-production focus and HBM sales-base expansion wording corrected in a new candidate only; original preserved.',
            sk_q1_26='Archived metadata 2026-04-22T22:35:35Z is April 23 KST, consistent with body date. Footer says January 28 and is inconsistent; not used as release time.',
            all='AI comparison covers selected summary claims, not complete article fidelity, every intervening revision or human approval. Capture time is a conservative availability bound, not inferred first release.'))
    write(output/'review.json',result)
    print(json.dumps(dict(counts=result['counts'], eligible_packets=0, builder_status='blocked')))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    review(parser.parse_args().output.resolve())
