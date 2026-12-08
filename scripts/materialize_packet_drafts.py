"""Materialize saved document/price drafts; never create approvals or infer release times.

No network, model, target-price label generation, calendar inference or evaluation.
Missing availability and vintage fields remain null. Originals are hash checked.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(crosswalk, output):
    read = lambda path: json.loads(Path(path).read_text(encoding='utf-8'))
    mapping = read(crosswalk)
    documents = {}
    for case in read(mapping['documents_summary_container_ref'])['cases']:
        for doc in case['evidence']:
            if doc['id'] in documents and documents[doc['id']] != doc['content']:
                raise ValueError('Conflicting preserved document summaries')
            documents[doc['id']] = doc['content']
    inventory = {row['path']: row for row in mapping['file_inventory']}
    output.mkdir(parents=True, exist_ok=False)
    audit = dict(status='draft_materialized_not_approved', eligible_packets=0, model_calls=0,
        cost_usd=0, labels_generated=0, calendar_files_created=0, approvals_created=0,
        original_crosswalk=str(crosswalk), crosswalk_sha256=sha(crosswalk),
        output_root=str(output), files=[], price_rows=0, original_hashes={},
        exposure='Saved AI summaries and per-case pre-cutoff price windows normalized. No target labels generated; dates overlap across cases, preserve prior exposure restrictions.')
    for asset in mapping['assets']:
        if asset['kind'] == 'calendar':
            continue  # No invented session calendar or availability timestamp.
        for source in asset['source_files']:
            path = Path(source)
            actual = sha(path)
            expected = inventory[source].get('observed_sha256')
            if expected is None or actual != expected:
                raise ValueError('Preserved source hash mismatch')
            audit['original_hashes'][source] = actual
        if asset['kind'] == 'document':
            value = documents[asset['source_id']]
            if hashlib.sha256(value.encode()).hexdigest() != asset['recorded_summary_utf8_sha256']:
                raise ValueError('Preserved summary hash mismatch')
        else:
            window = asset['window']
            rows = []
            with Path(asset['source_files'][0]).open(encoding='cp949', newline='') as handle:
                for row in csv.DictReader(handle):
                    day = row['일자'].replace('/', '-')
                    if window['start'] <= day <= window['end']:
                        rows.append(dict(trade_date=day, close=int(row['종가']), volume=int(row['거래량']), available_at=None))
            rows.sort(key=lambda row: row['trade_date'])
            dates = [row['trade_date'] for row in rows]
            encoded = json.dumps([[r['trade_date'], r['close']] for r in rows], separators=(',', ':')).encode()
            if (len(rows) != 252 or len(set(dates)) != 252 or dates[0] != window['start']
                    or dates[-1] != window['end'] or any(r['close'] <= 0 or r['volume'] < 0 for r in rows)
                    or hashlib.sha256(encoded).hexdigest() != window['raw_date_close_sha256']):
                raise ValueError('Historical price window mismatch')
            case = next(c for c in mapping['cases'] if 'price:' + c['id'] == asset['asset_id'])
            if any(day >= case['as_of'][:10] for day in dates):
                raise ValueError('Future row in model draft')
            value = dict(company_code=case['company_code'], rows=rows, adjustment='unadjusted',
                         calendar_ref=None, expected_sessions=dates, corporate_action_review=None)
            audit['price_rows'] += len(rows)
        path = output / asset['normalization']['planned_relative_path']
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8') as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write('\n')
        assert read(path) == value
        audit['files'].append(dict(asset_id=asset['asset_id'], kind=asset['kind'], path=str(path), sha256=sha(path),
            unresolved=[x for x in asset['unresolved'] if x not in ('normalized_reviewed_text_missing', 'normalized_252_rows_missing')],
            human_reviewed=False, historical_eligible=False))
    audit['counts'] = {kind: sum(row['kind'] == kind for row in audit['files']) for kind in ('document', 'price')}
    assert audit['counts'] == dict(document=13, price=40)
    assert audit['price_rows'] == 40 * 252
    assert all(sha(Path(path)) == digest for path, digest in audit['original_hashes'].items())
    audit['remaining'] = ['40 calendars and their historical versions', 'Document content/vintage review',
        'Row availability, corporate-action and calendar review', 'Frozen-cohort/exposure review and manifest',
        'Bounded historical A/B/C execution and separate gold scoring']
    with (output/'DRAFT_MANIFEST.json').open('x', encoding='utf8') as handle:
        json.dump(audit, handle, ensure_ascii=False, indent=2)
    return audit


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = build(ROOT/'docs/results/packet_source_crosswalk_20261017.json', args.output.resolve())
    print(json.dumps(dict(counts=result['counts'], price_rows=result['price_rows'], eligible_packets=0,
                         model_calls=0, cost_usd=0), ensure_ascii=False))
