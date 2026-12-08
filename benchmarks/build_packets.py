"""Offline approved-JSON loader. Any unresolved case blocks the whole cohort.

Review records are explicit, hash-bound declarations, not authenticated signatures.
No retrieval, approval creation, timestamp inference, model calls or live enablement.
"""
import argparse
from copy import deepcopy
from datetime import timezone
import hashlib
from pathlib import Path
import re
import tempfile

from benchmarks import arima, contribution as c, price_labels
from evidence_time import publication_bounds, publication_before_cutoff

VERSION = 'maps_packet_build_v1'
SOURCE = (c.SOURCE_FIELDS - {'payload'}) | c.TIME_FIELDS | {'payload_ref'}
CALENDAR = {'payload_ref', 'source_ref', 'version_ref', 'available_at'}
TEXT_KINDS = {'news', 'disclosure', 'economy', 'technology', 'derived'}
SOURCE_CHECKS = {'content', 'availability', 'historical_version'}


def fields(value, expected):
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError('unexpected_fields')


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def subject(source):
    """Role aliases reuse one reviewed payload; cohort review binds their selection/edges."""
    return {k: v for k, v in source.items() if k not in ('id', 'role', 'parents')}


def reviewed(reviews, value, checks):
    record = reviews.get(c.sha(value))
    if record is None:
        raise ValueError('approval_record_missing')
    fields(record, {'status', 'reviewer', 'reviewed_at', 'checks'})
    if record['status'] != 'approved' or not nonempty(record['reviewer']):
        raise ValueError('approval_missing_or_unapproved')
    c.timestamp(record['reviewed_at'])  # Review time is never substituted for release time.
    fields(record['checks'], checks)
    if any(not isinstance(refs, list) or not refs or not all(nonempty(r) for r in refs)
           for refs in record['checks'].values()):
        raise ValueError('approval_evidence_missing')


def payload_path(ref, root):
    fields(ref, {'path', 'sha256'})
    if (not nonempty(ref['path']) or not isinstance(ref['sha256'], str)
            or not re.fullmatch('[0-9a-f]{64}', ref['sha256'])):
        raise ValueError('payload_reference_invalid')
    relative = Path(ref['path'])
    resolved = (root / relative).resolve()
    if relative.is_absolute() or not resolved.is_relative_to(root) or resolved == root:
        raise ValueError('payload_outside_data_root')
    return resolved


def build(manifest, approvals, data_root):
    """Return audit plus all packets, or audit plus zero packets. Never change inputs."""
    protocol = c.decode_json(c.PROTOCOL.read_text(encoding='utf-8'))
    root = Path(data_root).resolve()
    identities = [dict(id=f'MAPS-V2-{day.replace("-", "")}-{code}', company_code=code,
                       as_of=day + 'T09:00:00+09:00')
                  for day in protocol['cases']['analysis_dates'] for code in protocol['companies']]
    audit = dict(version=VERSION, status='blocked', execution_enabled=False, eligible_packets=0,
        provenance_authenticated=False, validated_packets=0, payload_files_read=0,
        protocol_sha256=c.sha(protocol), scope=manifest.get('scope') if isinstance(manifest, dict) else None,
        cases=[identity | dict(status='blocked', issues=[], input_sha256=None) for identity in identities],
        files=[], global_issues=[])
    result = dict(audit=audit, packets=[], calendars={}, manifest=None)

    def block(code):
        audit['global_issues'].append(code)
        return result

    # Phase 1: validate every metadata/approval record before opening ANY payload.
    try:
        fields(manifest, {'version', 'protocol_sha256', 'scope', 'cases'})
        if (manifest['version'] != VERSION or manifest['scope'] not in ('synthetic', 'historical')
                or manifest['protocol_sha256'] != c.sha(protocol)):
            return block('manifest_protocol_or_scope_mismatch')
        audit['manifest_sha256'] = c.sha(manifest)
        audit['approvals_sha256'] = c.sha(approvals)
        if not isinstance(manifest['cases'], list) or len(manifest['cases']) != len(identities):
            return block('incomplete_frozen_cohort')
        by_id = {}
        for case in manifest['cases']:
            fields(case, {'id', 'company_code', 'as_of', 'evidence', 'calendar'})
            if not nonempty(case['id']) or case['id'] in by_id:
                return block('duplicate_case_id')
            by_id[case['id']] = case
        if set(by_id) != {i['id'] for i in identities}:
            return block('frozen_case_ids_changed')
        for identity in identities:
            case = by_id[identity['id']]
            if (case['company_code'] != identity['company_code']
                    or c.timestamp(case['as_of']) != c.timestamp(identity['as_of'])):
                return block('frozen_case_identity_changed')
        fields(approvals, {'version', 'manifest_sha256', 'scope', 'reviews'})
        if (approvals['version'] != 'maps_packet_approvals_v1'
                or approvals['scope'] != manifest['scope']
                or approvals['manifest_sha256'] != c.sha(manifest)
                or not isinstance(approvals['reviews'], dict)):
            return block('approvals_not_bound_to_manifest')
        reviews = approvals['reviews']
        reviewed(reviews, manifest, {'source_selection', 'exposure_policy'})
    except (ValueError, TypeError, KeyError):
        return block('manifest_or_cohort_approval_invalid')

    for record in audit['cases']:
        case = by_id[record['id']]
        context = 'case'
        try:
            cutoff = c.timestamp(case['as_of'])
            sources = case['evidence']
            if not isinstance(sources, list) or not sources:
                raise ValueError('missing_sources')
            ids, roles, price_count = set(), set(), 0
            for source in sources:
                fields(source, SOURCE)
                context = source['id']
                if (not nonempty(source['id']) or source['id'] in ids or source['role'] not in c.ROLES
                        or source['kind'] not in TEXT_KINDS | {'price'}
                        or not isinstance(source['parents'], list)
                        or not all(nonempty(p) for p in source['parents'])
                        or any(not nonempty(source[k]) for k in ('origin', 'source_ref', 'version_ref',
                                                               'availability_basis', 'publication_timezone'))):
                    raise ValueError('source_metadata_incomplete')
                ids.add(source['id']); roles.add(source['role'])
                price_count += source['kind'] == 'price'
                start, end = publication_bounds(source['available_at'], source['precision'], source['publication_timezone'])
                if not publication_before_cutoff(start, end, cutoff):
                    raise ValueError('source_crosses_cutoff')
                if end is None:
                    if source['available_until'] is not None:
                        raise ValueError('unexpected_interval_end')
                else:
                    actual_end, _ = publication_bounds(source['available_until'], 'timestamp', source['publication_timezone'])
                    if actual_end.astimezone(timezone.utc) != end.astimezone(timezone.utc):
                        raise ValueError('invalid_interval_end')
                payload_path(source['payload_ref'], root)
                checks = SOURCE_CHECKS | ({'price_adjustment', 'corporate_actions'} if source['kind'] == 'price' else set())
                reviewed(reviews, subject(source), checks)
            if roles != set(c.ROLES) or price_count != 1:
                raise ValueError('incomplete_role_partitions_or_price')
            calendar = case['calendar']
            context = 'calendar'
            fields(calendar, CALENDAR)
            if (not nonempty(calendar['source_ref']) or not nonempty(calendar['version_ref'])
                    or c.timestamp(calendar['available_at']) >= cutoff):
                raise ValueError('calendar_metadata_invalid')
            payload_path(calendar['payload_ref'], root)
            reviewed(reviews, calendar, {'availability', 'historical_version', 'sessions'})
        except (ValueError, TypeError, KeyError) as exc:
            # No arbitrary text from documents or malformed fields in the audit.
            code = str(exc) if re.fullmatch('[a-z_]+', str(exc)) else 'metadata_or_approval_invalid'
            record['issues'].append(dict(code=code, source=context))
    if any(r['issues'] for r in audit['cases']):
        return block('payload_loading_blocked_by_review')

    cache = {}

    def load(ref):
        path = payload_path(ref, root)
        key = str(path), ref['sha256']
        if key not in cache:
            raw = path.read_bytes()
            audit['payload_files_read'] += 1
            if hashlib.sha256(raw).hexdigest() != ref['sha256']:
                raise ValueError('payload_hash_mismatch')
            cache[key] = c.decode_json(raw.decode('utf-8'))
            audit['files'].append(deepcopy(ref))
        return deepcopy(cache[key])

    packets, calendars, hashes = [], {}, []
    # Phase 2: approved bytes only; validators still reject inconsistent approvals.
    for record in audit['cases']:
        case = by_id[record['id']]
        context = 'case'
        try:
            packet = {k: case[k] for k in ('id', 'company_code', 'as_of')}
            packet['limitations'] = ['NOT_EVALUATION_ELIGIBLE'] + (['SYNTHETIC_ONLY'] if manifest['scope'] == 'synthetic' else [])
            packet['evidence'] = []
            origins = {}
            by_source_id = {s['id']: s for s in case['evidence']}
            for source in case['evidence']:
                context = source['id']
                payload = load(source['payload_ref'])
                if source['kind'] in TEXT_KINDS and not nonempty(payload):
                    raise ValueError('document_payload_must_be_reviewed_text')
                value = {k: deepcopy(v) for k, v in source.items() if k != 'payload_ref'}
                value['payload'] = payload
                # One origin/version in a case cannot silently become different bytes or times.
                identity = c.sha(dict(source={k: v for k, v in value.items() if k not in ('id', 'role', 'parents')},
                    parent_origins=sorted(by_source_id[p]['origin'] for p in source['parents'])))
                if source['origin'] in origins and origins[source['origin']] != identity:
                    raise ValueError('conflicting_origin_alias')
                origins[source['origin']] = identity
                packet['evidence'].append(value)
            context = 'calendar'
            calendar = load(case['calendar']['payload_ref'])
            if not isinstance(calendar, dict) or any(calendar.get(k) != case['calendar'][k]
                    for k in ('source_ref', 'version_ref', 'available_at')):
                raise ValueError('calendar_payload_metadata_mismatch')
            context = 'packet_and_calendar'
            c.validate_packet(packet)
            price = next(s['payload'] for s in packet['evidence'] if s['kind'] == 'price')
            if len(price['rows']) != 252 or price['calendar_ref'] != calendar['version_ref']:
                raise ValueError('price_window_or_calendar_reference_invalid')
            context = arima.prepare(packet, calendar, protocol['arima_policy'], {})
            for h in c.HORIZONS:
                arima.target(context, h)  # Calendar coverage only, no fitting/target closes.
            packets.append(packet)
            calendars[case['id']] = calendar
            hashes.append(dict(input_sha256=c.sha(packet), calendar_sha256=c.sha(calendar),
                full_model_input_sha256=c.sha(c.model_packet(packet)),
                role_input_sha256={role: c.sha(c.model_packet(packet, role)) for role in c.ROLES}))
            record['status'] = 'validated'
        except (ValueError, TypeError, KeyError, OSError, StopIteration, OverflowError) as exc:
            code = str(exc) if re.fullmatch('[a-z_]+', str(exc)) else 'approved_payload_invalid'
            record['issues'].append(dict(code=code, source=context))
    if any(r['issues'] for r in audit['cases']):
        for r in audit['cases']:
            if not r['issues']:
                r.update(status='batch_blocked', issues=[dict(code='another_case_blocked', source='batch')])
        return block('no_partial_packet_export')

    frozen = dict(conditions=protocol['primary_condition_ids'], cases=[
        {k: p[k] for k in ('id', 'company_code', 'as_of')} | {'input_sha256': c.sha(p)} for p in packets])
    price_labels.validate_manifest(frozen)
    for record, digests in zip(audit['cases'], hashes):
        record.update(digests)
    audit.update(status='ready', validated_packets=len(packets))
    return dict(audit=audit, packets=packets, calendars=calendars, manifest=frozen)


def write_bundle(result, output):
    """Publish a new directory only after all files exist; never overwrite old runs."""
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.packet-build-', dir=output.parent) as temp:
        values = {'audit.json': result['audit']}
        if result['audit']['status'] == 'ready':
            values.update({'packets.json': result['packets'], 'calendars.json': result['calendars'],
                           'manifest.json': result['manifest']})
        for name, value in values.items():
            (Path(temp) / name).write_text(c.canonical(value) + '\n', encoding='utf-8')
        Path(temp).rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--approvals', type=Path, required=True)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    result = build(c.decode_json(args.manifest.read_text(encoding='utf-8')),
                   c.decode_json(args.approvals.read_text(encoding='utf-8')), args.data_root)
    write_bundle(result, args.output)
    print(c.canonical({k: result['audit'][k] for k in ('status', 'validated_packets', 'payload_files_read')}))
    return int(result['audit']['status'] != 'ready')


if __name__ == '__main__':
    raise SystemExit(main())
