"""Preserve one pre-cutoff archive per remaining document; never approve inputs."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
import hashlib
import json
from pathlib import Path
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    with path.open('x', encoding='utf8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def retrieve(url, path):
    record = dict(url=url, path=str(path), started_at=datetime.now(timezone.utc).isoformat(), attempts=1)
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'MAPS research source audit', 'Accept-Encoding': 'identity'})
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read()
            record.update(status=response.status, final_url=response.url,
                headers={k: response.headers.get(k) for k in ('Content-Type', 'Content-Encoding', 'Memento-Datetime', 'Date')})
        path.write_bytes(raw)
        record.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    except Exception as exc:
        record.update(error=type(exc).__name__, message=str(exc)[:240])
    record['completed_at'] = datetime.now(timezone.utc).isoformat()
    return record


def archive_identity(record, capture, cutoff, raw):
    """Validate actual response identity, not just a date embedded in the URL."""
    expected = 'https://web.archive.org/web/' + capture['timestamp'] + 'id_/' + capture['original']
    when = datetime.strptime(capture['timestamp'], '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
    memento = parsedate_to_datetime(record['headers']['Memento-Datetime'])
    # CDX hashes the captured payload, including original gzip encoding.
    digest = base64.b32encode(hashlib.sha1(raw).digest()).decode().rstrip('=')
    if (record['status'] != 200 or record['final_url'] != expected or when != memento
            or when >= cutoff or digest != capture['digest']):
        raise ValueError('archive_identity_or_digest_mismatch')
    return gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw


def collect(doc, output):
    ident = doc['id']
    cutoff = datetime.fromisoformat(doc['first_cutoff']).astimezone(timezone.utc)
    params = urllib.parse.urlencode(dict(url=doc['official_url'], output='json',
        filter='statuscode:200', to=(cutoff-timedelta(seconds=1)).strftime('%Y%m%d%H%M%S'),
        fl='timestamp,original,mimetype,statuscode,digest'))
    index = retrieve('https://web.archive.org/cdx/search/cdx?' + params, output/(ident+'.cdx.json'))
    result = dict(id=ident, first_cutoff=doc['first_cutoff'], official_url=doc['official_url'],
                  receipts=[index], status='pending', historical_eligible=False)
    try:
        data = json.loads((output/(ident+'.cdx.json')).read_bytes())
        captures = [dict(zip(data[0], row)) for row in data[1:]] if data else []
        result['capture_count'] = len(captures)
        if not captures:
            result['status'] = 'no_capture_returned_not_proof_of_absence'
        else:
            capture = max(captures, key=lambda row: row['timestamp'])
            result['selected_capture'] = capture
            url = 'https://web.archive.org/web/'+capture['timestamp']+'id_/'+capture['original']
            path = output/(ident+'.archive.raw')
            receipt = retrieve(url, path)
            result['receipts'].append(receipt)
            decoded = archive_identity(receipt, capture, cutoff, path.read_bytes())
            target = output/(ident+'.decoded.html')
            target.write_bytes(decoded)
            result.update(status='archive_identity_verified_content_review_pending',
                          decoded_path=str(target), decoded_sha256=hashlib.sha256(decoded).hexdigest())
    except Exception as exc:
        result.update(status='collection_or_identity_failed', error=type(exc).__name__, message=str(exc)[:240])
    write(output/(ident+'.receipt.json'), result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    source = ROOT/'docs/results/remaining_document_review_priority_20261018.json'
    documents = json.loads(source.read_text(encoding='utf8'))['documents']
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda doc: collect(doc, args.output), documents))
    write(args.output/'manifest.json', dict(source=str(source), source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        documents=results, model_calls=0, approvals_created=0, automatic_retries=0))
    print(json.dumps([dict(id=d['id'], status=d['status'], captures=d.get('capture_count')) for d in results], ensure_ascii=False))


if __name__ == '__main__':
    main()
