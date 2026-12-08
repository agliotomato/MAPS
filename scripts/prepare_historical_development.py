"""Build calendar drafts and explicitly ineligible historical development packets.

Uses preserved holiday lists and saved document/price drafts. Does not infer
publication times, approve vintages, release golds, or enable the main evaluation.
"""
import argparse
from copy import deepcopy
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path

from benchmarks import contribution as c

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'outputs/evaluation_packet_data_20261017_v1'
CROSSWALK = ROOT/'docs/results/packet_source_crosswalk_20261017.json'
DEVELOPMENT_FLAGS = ['NOT_EVALUATION_ELIGIBLE', 'VINTAGE_UNVERIFIED', 'HUMAN_REVIEW_PENDING',
                     'CALENDAR_UNVERIFIED', 'PRICE_AVAILABILITY_UNVERIFIED', 'PRICE_ADJUSTMENT_UNVERIFIED']


def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write('\n')


def calendar_draft(case, start, holiday_lists):
    years = {year for year in range(date.fromisoformat(start).year,
                                   (date.fromisoformat(case['as_of'][:10])+timedelta(days=37)).year+1)}
    if not years <= set(holiday_lists):
        raise ValueError('Missing calendar year')
    holidays = {row['calnd_dd'] for year in years for row in holiday_lists[year]['block1']}
    anchor = date.fromisoformat(case['as_of'][:10])
    end = anchor + timedelta(days=30)
    # Bounded next-session search using the preserved calendar rule, never prices.
    for _ in range(8):
        if end.weekday() < 5 and end.isoformat() not in holidays:
            break
        end += timedelta(days=1)
    else:
        raise ValueError('No candidate session within seven-day holiday delay')
    day, sessions = date.fromisoformat(start), []
    while day <= end:
        if day.weekday() < 5 and day.isoformat() not in holidays:
            sessions.append(day.isoformat())
        day += timedelta(days=1)
    if anchor.isoformat() not in sessions:
        raise ValueError('Analysis date is not a candidate trading session')
    return dict(version='maps_calendar_draft_v1', company_code=case['company_code'],
        available_at=None, historical_version_verified=False, eligible=False,
        derivation='Weekdays minus preserved KRX holiday list; retrospective reconstruction, not authenticated point-in-time calendar',
        coverage_start=start, coverage_end=end.isoformat(), sessions=sessions,
        excluded_holidays=sorted(day for day in holidays if start <= day <= end.isoformat()),
        limitations=['First publication and contemporary file version unknown',
                    'Issuer-specific suspensions/resumptions and special sessions require review'])


def build(output, data=DATA, crosswalk=CROSSWALK):
    mapping, draft_manifest = read(crosswalk), read(data/'DRAFT_MANIFEST.json')
    assets = {a['asset_id']: a for a in mapping['assets']}
    inventory = {r['path']: r['observed_sha256'] for r in mapping['file_inventory']}
    drafts = {row['asset_id']: row for row in draft_manifest['files']}
    for row in drafts.values():
        if sha_file(row['path']) != row['sha256']:
            raise ValueError('Document/price draft changed')
    holidays, source_hashes = {}, {}
    for source in mapping['calendar_sources']:
        path = Path(source['inventory_path'])
        actual = sha_file(path)
        if actual != inventory[str(path).replace('\\', '/')]:
            raise ValueError('Calendar source hash changed')
        holidays[source['year']] = read(path)
        source_hashes[str(path)] = actual
    output.mkdir(parents=True, exist_ok=False)
    audit = dict(status='development_only_not_evaluation_eligible', main_execution_enabled=False,
        eligible_cases=0, model_calls=0, labels_generated=0, approvals_created=0,
        input_manifest_sha256=sha_file(data/'DRAFT_MANIFEST.json'), source_hashes=source_hashes,
        calendar_files=[], cases=[],
        exposure='Forty historical inputs assembled from previously exposed sources; no claim of an untouched holdout.')
    for case in mapping['cases']:
        price = read(drafts['price:'+case['id']]['path'])
        calendar = calendar_draft(case, price['rows'][0]['trade_date'], holidays)
        prior_sessions = [d for d in calendar['sessions'] if d < case['as_of'][:10]]
        if prior_sessions != [r['trade_date'] for r in price['rows']] or len(prior_sessions) != 252:
            raise ValueError('Calendar/252-price-date mismatch')
        calendar['source_hashes'] = source_hashes
        calendar_path = data/assets[case['calendar_asset_id']]['normalization']['planned_relative_path']
        save(calendar_path, calendar)
        audit['calendar_files'].append(dict(path=str(calendar_path), sha256=sha_file(calendar_path)))
        evidence = []
        for binding in case['bindings']:
            asset = assets[binding['asset_id']]
            src = deepcopy(asset['subject_candidate'])
            src.pop('payload_ref')
            payload_path = Path(drafts[binding['asset_id']]['path'])
            src.update(id=binding['id'], role=binding['role'], parents=[], payload=read(payload_path),
                version_ref='local-draft-sha256:'+sha_file(payload_path)+';historical-vintage-unverified',
                availability_basis='Preserved publication interval; content/vintage review pending')
            if src['kind'] == 'price':
                src.pop('publication_timezone')
                src.pop('available_until')
                src.update(available_at=None, precision='unknown',
                    availability_basis='Trade date observed; actual first availability unknown, development reconstruction only')
                src['payload'].update(calendar_ref='unverified-draft-sha256:'+sha_file(calendar_path),
                    corporate_action_review='PENDING: docs/results/corporate_action_effective_audit_20261017.json')
            evidence.append(src)
        packet = dict(id=case['id'], company_code=case['company_code'], as_of=case['as_of'],
                      evidence=evidence, limitations=DEVELOPMENT_FLAGS)
        c.validate_packet(packet, development=True)
        try:
            c.validate_packet(packet)
        except ValueError:
            pass
        else:
            raise AssertionError('Unverified price availability passed strict validation')
        path = output/'packets'/(case['id']+'.json')
        save(path, packet)
        audit['cases'].append(dict(id=case['id'], packet_path=str(path), input_sha256=c.sha(packet),
            calendar_path=str(calendar_path), calendar_sha256=sha_file(calendar_path),
            cutoff=case['as_of'], price_rows=252, publication_intervals_checked=True,
            strict_validation='rejected_as_expected', historical_eligible=False))
    assert len(audit['cases']) == len(audit['calendar_files']) == 40
    audit['counts'] = dict(calendar_drafts=40, development_packets=40, original_document_price_drafts=53,
                          normalized_planned_paths=93, eligible_packets=0)
    save(output/'manifest.json', audit)
    return audit


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve())['counts']))
