"""Review-only file/hash/approval crosswalk. Never normalize or approve model bodies.

Saved metadata is parsed; referenced source bytes are read only for SHA-256.
Use a new output name. Pending fields stay null, including approval subject hashes.
"""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks import build_packets as builder, contribution as c

PREP = 'docs/results/common_packet_preparation_intervals_20261017.json'
LEDGER = 'docs/results/evaluation_input_provenance_20261017.json'
AUDIT = 'docs/results/evaluation_input_audit_20261017.json'
PROTOCOL = 'benchmarks/contribution_protocol_v2.json'
DATA_ROOT = 'outputs/evaluation_packet_data_20261017_v1'
CORPORATE = ['docs/results/' + name + '_20261017.json' for name in (
    'corporate_action_effective_audit', 'market_notice_audit', 'samsung_exdiv_audit',
    'hynix_bond_cleanup_audit', 'hynix_share_delivery_audit', 'hynix_february_dates_audit')]


def read(ref):
    return c.decode_json((ROOT / ref).read_text(encoding='utf-8'))


def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def approval(checks):
    return dict(status='pending', subject_sha256=None, reviewer=None, reviewed_at=None,
                checks={name: dict(status='pending', candidate_evidence_refs=refs,
                                   approved_evidence_refs=[]) for name, refs in checks.items()})


def planned_payload(relative):
    path = ROOT / DATA_ROOT / relative
    # A pre-existing file is not automatically a reviewed payload either.
    return dict(planned_relative_path=relative, file_exists=path.is_file(),
                observed_file_sha256=sha_file(path) if path.is_file() else None,
                payload_ref=None, status='pending_content_and_metadata_review')


def create():
    prep, ledger, audit, protocol = map(read, (PREP, LEDGER, AUDIT, PROTOCOL))
    expected = [(f'MAPS-V2-{day.replace("-", "")}-{code}', code, day + 'T09:00:00+09:00')
                for day in protocol['cases']['analysis_dates'] for code in protocol['companies']]
    assert [(x['case_id'], x['identity_mapping']['company_code'], x['identity_mapping']['as_of'])
            for x in prep['cases']] == expected
    assert [x['ledger_case_id'] for x in ledger['cases']] == [x[0] for x in expected]
    known = {str((ROOT / x['path']).resolve()): x['sha256'] for x in ledger['source_files']}
    files = {}

    def register(ref, purpose, recorded=None):
        path = (ROOT / ref).resolve()
        key = path.as_posix()
        if key not in files:
            prior = recorded or known.get(str(path))
            digest = sha_file(path) if path.is_file() else None
            files[key] = dict(path=key, recorded_sha256=prior, observed_sha256=digest,
                              status=('missing' if digest is None else 'mismatch' if prior and prior != digest
                                      else 'matched_prior_record' if prior else 'current_snapshot_only'),
                              purposes=[])
        if purpose not in files[key]['purposes']:
            files[key]['purposes'].append(purpose)
        if recorded:
            assert files[key]['recorded_sha256'] in (None, recorded), 'conflicting recorded hashes'
        return key

    for ref in (PREP, LEDGER, AUDIT, PROTOCOL, *CORPORATE):
        register(ref, 'saved_metadata_or_prior_audit')
    for item in prep['inputs']:
        assert sha_file(ROOT / item['path']) == item['sha256'], 'preparation input changed'

    docs, assets, cases = {}, [], []
    for index, doc in enumerate(prep['documents']):
        old = next(x for x in ledger['documents'] if x['id'] == doc['source_id'])
        assert old['raw_file_ref'] == doc['preserved_file']
        raw = register(doc['preserved_file'], 'document_preserved_source', doc['preserved_file_sha256'])
        supporting = [register(x['file_ref'], 'document_verification_extract') for x in old['verification_files']]
        ref = f'{LEDGER}#/documents/{ledger["documents"].index(old)}'
        asset_id = 'doc:' + doc['source_id']
        asset = dict(asset_id=asset_id, kind='document', title=old['title'],
            source_id=doc['source_id'], roles=doc['roles'], source_files=[raw], supporting_files=supporting,
            preserved_format=doc['preserved_format'], summary_kind=doc['summary_kind'],
            recorded_summary_utf8_sha256=doc['summary_sha256'],
            summary_hash_recomputed=False, retrieved_at=doc['retrieved_at'],
            publication=deepcopy(doc['publication']), publication_conflict=doc['publication_conflict'],
            normalization=planned_payload('documents/' + doc['source_id'] + '.json'),
            subject_candidate=dict(kind=doc['proposed_kind'], origin=doc['shared_origin'],
                source_ref=doc['source_ref'], version_ref=doc['version_ref'], availability_basis=None,
                payload_ref=None, **doc['publication']['packet_field_candidate']),
            missing_fields=['payload_ref', 'version_ref', 'availability_basis'],
            approval=approval(dict(content=[ref, *supporting],
                availability=[ref + '/date_basis', *supporting], historical_version=[ref])),
            unresolved=['normalized_reviewed_text_missing', 'historical_version_evidence_missing',
                        'human_content_review_missing'] + (['publication_date_conflict'] if doc['publication_conflict'] else []))
        assert set(asset['approval']['checks']) == builder.SOURCE_CHECKS
        assert set(asset['subject_candidate']) == builder.SOURCE - {'id', 'role', 'parents'}
        assets.append(asset); docs[doc['source_id']] = asset_id

    calendar_sources = []
    for calendar in ledger['calendars']:
        item = deepcopy(calendar)
        item['inventory_path'] = register(calendar['file_ref'], 'calendar_preserved_source')
        calendar_sources.append(item)
    for price in ledger['price_sources']:
        register(price['file_ref'], 'price_preserved_source')

    for idx, case in enumerate(prep['cases']):
        identity, price = case['identity_mapping'], case['price_mapping']
        old = ledger['cases'][idx]
        window_index = next(i for i, w in enumerate(audit['windows'])
                            if w['code'] == identity['company_code'] and w['analysis_date'] == identity['as_of'][:10])
        window = audit['windows'][window_index]
        assert all(window[k] == v for k, v in price['window'].items())
        assert price['window']['observed'] == 252
        assert old['selected_document_ids'] == case['selected_document_ids']
        case_id = case['case_id']
        price_id, calendar_id = 'price:' + case_id, 'calendar:' + case_id
        source_file = register(price['file_ref'], 'price_preserved_source', price['file_sha256'])
        price_ref = f'{AUDIT}#/windows/{window_index}'
        ledger_ref = f'{LEDGER}#/cases/{idx}'
        assets.append(dict(asset_id=price_id, kind='price', source_files=[source_file],
            window=deepcopy(price['window']), window_hash_recomputed=False,
            normalization=planned_payload('prices/' + case_id + '.json'),
            subject_candidate=dict(kind='price', origin='krx:' + identity['company_code'],
                source_ref=price['source_ref'], version_ref=None, availability_basis=None,
                available_at=None, available_until=None, precision=None, publication_timezone=None, payload_ref=None),
            missing_fields=['payload_ref', 'version_ref', 'availability_basis', 'available_at', 'precision',
                            'publication_timezone', 'rows[].available_at', 'adjustment', 'calendar_ref',
                            'expected_sessions', 'corporate_action_review'],
            approval=approval(dict(content=[price_ref, source_file], availability=[ledger_ref],
                historical_version=[ledger_ref], price_adjustment=[PROTOCOL, AUDIT, *CORPORATE[:2]],
                corporate_actions=CORPORATE)),
            unresolved=['normalized_252_rows_missing', 'exact_row_availability_evidence_missing',
                        'historical_version_evidence_missing', 'price_adjustment_and_corporate_scope_unapproved']))
        assert set(assets[-1]['approval']['checks']) == builder.SOURCE_CHECKS | {'price_adjustment', 'corporate_actions'}
        assets.append(dict(asset_id=calendar_id, kind='calendar',
            source_files=[register(ref, 'calendar_preserved_source') for ref in case['calendar_refs']],
            normalization=planned_payload('calendars/' + case_id + '.json'),
            descriptor_candidate=dict(source_ref=None, version_ref=None, available_at=None, payload_ref=None),
            coverage_requirement=dict(history_start=window['start'], history_end=window['end'],
                horizons_calendar_days=[1, 7, 30], end_rule='through_first_valid_session_on_or_after_day_plus_30'),
            missing_fields=['payload_ref', 'source_ref', 'version_ref', 'available_at', 'sessions',
                            'coverage_start', 'coverage_end'],
            approval=approval(dict(availability=[ledger_ref], historical_version=[ledger_ref],
                                  sessions=[AUDIT + '#/sources/calendars', *case['calendar_refs']])),
            unresolved=['normalized_sessions_missing', 'exact_availability_evidence_missing',
                        'historical_version_evidence_missing', 'sessions_review_pending']))
        assert set(assets[-1]['descriptor_candidate']) == builder.CALENDAR
        bindings = [dict(id=b['planned_id'], role=b['role'], origin=b['origin'], parents=[],
                         asset_id=price_id if b['role'] == 'market' else docs[b['source_ref']])
                    for b in case['planned_bindings']]
        cases.append(dict(**identity, bindings=bindings, calendar_asset_id=calendar_id,
            selected_document_ids=case['selected_document_ids'],
            inherited_exposure_events=case['exposure_event_refs'], new_exposure_events=['E08'],
            inherited_blocking_issues=case['blocking_issues'],
            status='pending', packet_sha256=None, eligible=False))

    for event in ledger['exposure_events']:
        for ref in event['evidence_files']:
            register(ref, 'prior_exposure_record')
    result = dict(format='maps_packet_source_crosswalk_v1', status='review_only_all_pending',
        is_model_input=False, execution_enabled=False, eligible_packets=0, actual_packets=0,
        protocol_file_sha256=sha_file(ROOT / PROTOCOL), protocol_canonical_sha256=c.sha(protocol),
        planned_data_root=DATA_ROOT, builder_manifest=None, builder_manifest_sha256=None,
        whole_manifest_approval=approval(dict(source_selection=[PREP + '#/cases', LEDGER + '#/source_selection_rule'],
            exposure_policy=[LEDGER + '#/exposure_events', LEDGER + '#/cases'])),
        documents_summary_container_ref='C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json',
        price_sources=ledger['price_sources'], calendar_sources=calendar_sources,
        assets=assets, cases=cases, file_inventory=list(files.values()),
        new_exposure_event=dict(id='E08', record_date='2026-10-17', exact_first_view_time=None,
            category='metadata_crosswalk_and_opaque_file_hash_audit', affected_cases=[x['id'] for x in cases],
            content_parsed=False, model_input_loaded=False, new_forecast_or_outcome_generated=False),
        execution=dict(network_calls=0, model_api_calls=0, project_api_cost_usd=0, model_payload_loads=0,
            price_rows_parsed=0, calendar_sessions_parsed=0, arima_fits=0, labels_generated=0,
            human_reviews=0, approval_records_created=0, model_responses_reused=0))
    kinds = Counter(a['kind'] for a in assets)
    roles = Counter(b['role'] for case in cases for b in case['bindings'])
    result['counts'] = dict(cases=len(cases), planned_assets=dict(kinds), planned_payload_paths=len(assets),
        existing_planned_payload_files=sum(a['normalization']['file_exists'] for a in assets),
        document_case_links=sum(len(x['selected_document_ids']) for x in cases), role_bindings=dict(roles),
        approval_targets=len(assets) + 1,
        required_check_slots=sum(len(a['approval']['checks']) for a in assets) + 2,
        approved_targets=0, source_file_statuses=dict(Counter(x['status'] for x in files.values())))
    # Runnable integrity check; these count logical targets, not independent samples.
    assert kinds == {'document': 13, 'price': 40, 'calendar': 40}
    assert roles == {'market': 40, 'news': 45, 'semiconductor': 45, 'economy': 40}
    assert result['counts']['document_case_links'] == 85
    assert len({a['normalization']['planned_relative_path'] for a in assets}) == len(assets)
    assert len({a['asset_id'] for a in assets}) == len(assets)
    ids = {a['asset_id'] for a in assets}
    assert all(b['asset_id'] in ids for x in cases for b in x['bindings'])
    assert all(x['calendar_asset_id'] in ids for x in cases)
    # Guard against accidentally treating a crosswalk / case row as an approved input.
    with patch.object(Path, 'read_bytes', side_effect=AssertionError('unapproved payload read')):
        blocked = builder.build(result, {}, ROOT / DATA_ROOT)
        assert blocked['audit']['payload_files_read'] == 0 and not blocked['packets']
        assert len(blocked['audit']['cases']) == 40
        for case in cases:
            try:
                c.validate_packet(case)
            except (ValueError, KeyError, TypeError):
                pass
            else:
                raise AssertionError('review case accepted as model input')
    result['validation'] = dict(cohort_and_bindings_checked=True, source_contract_keys_checked=True,
        price_window_metadata_matched=40, review_cases_rejected_as_packets=40,
        builder_direct_use=blocked['audit'],
        source_hash_issues=[x for x in files.values() if x['status'] in ('missing', 'mismatch')])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise FileExistsError(output)
    result = create()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write('\n')
    print(json.dumps(result['counts'], ensure_ascii=False))
    if result['validation']['source_hash_issues']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
