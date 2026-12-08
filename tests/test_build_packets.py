"""Synthetic approval and atomic cohort controls; no real source certification."""
from copy import deepcopy
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from benchmarks import arima, build_packets as b, contribution as c
from benchmarks.price_labels import validate_manifest
from benchmarks.request_runner import run_packets


def put(root, name, value):
    path = root / name
    raw = (c.canonical(value) + '\n').encode('utf-8')
    path.write_bytes(raw)
    return dict(path=name, sha256=hashlib.sha256(raw).hexdigest())


def synthetic_approvals(manifest):
    """Test-only declarations. Never call these records human approval."""
    reviews = {}

    def add(value, checks):
        reviews[c.sha(value)] = dict(status='approved', reviewer='SYNTHETIC-TEST-NOT-A-PERSON',
            reviewed_at='2026-10-17T12:00:00+09:00',
            checks={k: ['synthetic://fixture/' + k] for k in sorted(checks)})

    add(manifest, {'source_selection', 'exposure_policy'})
    for case in manifest['cases']:
        for source in case['evidence']:
            add(b.subject(source), b.SOURCE_CHECKS | ({'price_adjustment', 'corporate_actions'} if source['kind'] == 'price' else set()))
        add(case['calendar'], {'availability', 'historical_version', 'sessions'})
    return dict(version='maps_packet_approvals_v1', manifest_sha256=c.sha(manifest),
                scope='synthetic', reviews=reviews)


def fixture(root):
    protocol = c.decode_json(c.PROTOCOL.read_text(encoding='utf-8'))
    manifest = dict(version=b.VERSION, protocol_sha256=c.sha(protocol), scope='synthetic', cases=[])
    first, last = date(2024, 8, 1), date(2026, 7, 31)
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    sessions = [d.isoformat() for d in days if d.weekday() < 5]  # Fictional calendar, NOT KRX.
    calendar_refs, document_refs = {}, {}
    for code in protocol['companies']:
        calendar = dict(version='maps_calendar_v1', company_code=code,
            source_ref='synthetic://calendar/' + code, version_ref='synthetic-calendar-v1-' + code,
            available_at='2024-07-01T00:00:00+09:00', coverage_start=str(first), coverage_end=str(last), sessions=sessions)
        calendar_refs[code] = {k: calendar[k] for k in ('source_ref', 'version_ref', 'available_at')}
        calendar_refs[code]['payload_ref'] = put(root, 'calendar-' + code + '.json', calendar)
        document_refs[code] = put(root, 'document-' + code + '.json', 'SYNTHETIC reviewed company document ' + code)
    macro_ref = put(root, 'macro.json', 'SYNTHETIC reviewed economic document')

    def source(sid, role, kind, origin, ref, when, precision='timestamp', until=None, zone='Asia/Seoul'):
        return dict(id=sid, role=role, kind=kind, origin=origin, parents=[], payload_ref=ref,
            available_at=when, precision=precision, available_until=until, publication_timezone=zone,
            source_ref='synthetic://source/' + origin, version_ref='synthetic-version-' + origin,
            availability_basis='SYNTHETIC availability; not a historical assertion')

    for day in protocol['cases']['analysis_dates']:
        for code in protocol['companies']:
            prior = [s for s in sessions if s < day][-252:]
            payload = dict(company_code=code,
                rows=[dict(trade_date=d, close=100 + i / 10, volume=1000 + i, available_at=d + 'T16:00:00+09:00') for i, d in enumerate(prior)],
                adjustment='synthetic unadjusted', calendar_ref=calendar_refs[code]['version_ref'],
                expected_sessions=prior, corporate_action_review='synthetic://no-share-actions')
            prices = source('price', 'market', 'price', 'prices-' + code,
                            put(root, f'price-{day}-{code}.json', payload), prior[-1] + 'T16:00:00+09:00')
            news = source('news', 'news', 'news', 'document-' + code, document_refs[code],
                          '2025-10-29T00:00:00+09:00', 'date', '2025-10-30T00:00:00+09:00')
            tech = deepcopy(news) | dict(id='tech', role='semiconductor')
            macro = source('macro', 'economy', 'economy', 'macro', macro_ref,
                           '2025-10-29T14:00:00-04:00', 'minute', '2025-10-29T14:01:00-04:00', 'America/New_York')
            manifest['cases'].append(dict(id=f'MAPS-V2-{day.replace("-", "")}-{code}', company_code=code,
                as_of=day + 'T09:00:00+09:00', evidence=[prices, news, tech, macro], calendar=deepcopy(calendar_refs[code])))
    return manifest, synthetic_approvals(manifest)


class PacketBuilderTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.manifest, self.approvals = fixture(self.root)

    def build(self):
        return b.build(self.manifest, self.approvals, self.root)

    def renew(self):
        self.approvals = synthetic_approvals(self.manifest)

    def blocked(self, result):
        self.assertEqual(result['audit']['status'], 'blocked')
        self.assertEqual(len(result['audit']['cases']), 40)
        self.assertEqual((result['packets'], result['calendars'], result['manifest']), ([], {}, None))
        self.assertTrue(all(r['input_sha256'] is None for r in result['audit']['cases']))
        self.assertEqual(result['audit']['eligible_packets'], 0)

    def test_ready_40_packets_price_calendar_hashes_and_shared_bytes(self):
        before = deepcopy((self.manifest, self.approvals))
        result = self.build()
        self.assertEqual(result['audit']['status'], 'ready')
        self.assertEqual(result['audit']['payload_files_read'], 45)
        self.assertEqual(len(result['packets']), 40)
        self.assertFalse(result['audit']['execution_enabled'])
        self.assertEqual(result['audit']['eligible_packets'], 0)
        validate_manifest(result['manifest'])
        for packet, record in zip(result['packets'], result['audit']['cases']):
            c.validate_packet(packet)
            self.assertEqual(record['input_sha256'], c.sha(packet))
            self.assertEqual(len(packet['evidence'][0]['payload']['rows']), 252)
            news, tech = packet['evidence'][1:3]
            self.assertEqual((news['origin'], news['payload']), (tech['origin'], tech['payload']))
            self.assertEqual(record['calendar_sha256'], c.sha(result['calendars'][packet['id']]))
            self.assertEqual(record['full_model_input_sha256'], c.sha(c.model_packet(packet)))
            self.assertEqual(record['role_input_sha256'], {role: c.sha(c.model_packet(packet, role)) for role in c.ROLES})
        self.assertEqual((self.manifest, self.approvals), before)

    def test_last_case_unapproved_prevents_all_payload_reads(self):
        key = c.sha(b.subject(self.manifest['cases'][-1]['evidence'][0]))
        self.approvals['reviews'][key]['status'] = 'pending'
        with patch.object(Path, 'read_bytes', side_effect=AssertionError('unapproved payload read')):
            result = self.build()
        self.blocked(result)
        self.assertEqual(result['audit']['payload_files_read'], 0)
        self.assertTrue(result['audit']['cases'][-1]['issues'])

    def test_missing_review_evidence_reviewer_and_checks_do_not_pass(self):
        original = deepcopy(self.approvals)
        source = self.manifest['cases'][0]['evidence'][1]
        key = c.sha(b.subject(source))
        for mutate in [lambda a: a['reviews'].pop(key),
                       lambda a: a['reviews'][key].update(reviewer=''),
                       lambda a: a['reviews'][key]['checks'].pop('historical_version'),
                       lambda a: a['reviews'][key]['checks'].update(content=[]),
                       lambda a: a['reviews'][key].update(reviewed_at='2026-10-17')]:
            self.approvals = deepcopy(original); mutate(self.approvals)
            result = self.build(); self.blocked(result)
            self.assertEqual(result['audit']['payload_files_read'], 0)

    def test_cohort_missing_duplicate_wrong_identity_cannot_reduce_denominator(self):
        original = deepcopy(self.manifest)
        for mutate in [lambda m: m['cases'].pop(),
                       lambda m: m['cases'].__setitem__(-1, deepcopy(m['cases'][0])),
                       lambda m: m['cases'][0].update(company_code='042700'),
                       lambda m: m['cases'][0].update(as_of='2025-11-03T10:00:00+09:00'),
                       lambda m: m.update(protocol_sha256='0' * 64)]:
            self.manifest = deepcopy(original); mutate(self.manifest); self.renew()
            result = self.build(); self.blocked(result)
            self.assertEqual(result['audit']['payload_files_read'], 0)

    def test_changed_manifest_and_single_approval_flags_cannot_bypass(self):
        self.manifest['cases'][0]['evidence'][1]['version_ref'] = 'changed-version'
        result = self.build(); self.blocked(result)
        self.assertEqual(result['audit']['payload_files_read'], 0)
        self.renew()
        self.manifest['execution_enabled'] = True
        self.blocked(self.build())
        del self.manifest['execution_enabled']
        self.manifest['scope'] = 'historical'
        self.blocked(self.build())

    def test_tampered_last_payload_blocks_all_export_with_no_partial_hashes(self):
        ref = self.manifest['cases'][-1]['evidence'][0]['payload_ref']
        (self.root / ref['path']).write_text('{"gold":"UP"}', encoding='utf-8')
        result = self.build(); self.blocked(result)
        self.assertEqual(result['audit']['cases'][0]['status'], 'batch_blocked')
        self.assertIn('payload_hash_mismatch', str(result['audit']['cases'][-1]['issues']))
        target = self.root / 'blocked-output'
        b.write_bundle(result, target)
        self.assertEqual([p.name for p in target.iterdir()], ['audit.json'])

    def test_missing_file_and_wrong_hash_format_are_blocked(self):
        ref = self.manifest['cases'][-1]['evidence'][0]['payload_ref']
        (self.root / ref['path']).unlink()
        result = self.build(); self.blocked(result)
        self.assertIn('approved_payload_invalid', str(result['audit']['cases'][-1]['issues']))
        ref['sha256'] = 'not-a-hash'; self.renew()
        result = self.build(); self.blocked(result)
        self.assertEqual(result['audit']['payload_files_read'], 0)

    def test_unapproved_calendar_exposure_and_price_adjustment_are_blocked(self):
        original = deepcopy(self.approvals)
        case = self.manifest['cases'][0]
        for key, check in [(c.sha(case['calendar']), 'sessions'),
                           (c.sha(self.manifest), 'exposure_policy'),
                           (c.sha(b.subject(case['evidence'][0])), 'corporate_actions'),
                           (c.sha(b.subject(case['evidence'][0])), 'price_adjustment')]:
            self.approvals = deepcopy(original)
            self.approvals['reviews'][key]['checks'][check] = []
            result = self.build(); self.blocked(result)
            self.assertEqual(result['audit']['payload_files_read'], 0)

    def test_future_unknown_or_malformed_time_blocks_even_after_test_approval(self):
        original = deepcopy(self.manifest)
        for change in [dict(available_at='2025-11-03T09:00:00+09:00', precision='timestamp', available_until=None),
                       dict(available_at=None), dict(version_ref=None),
                       dict(available_until='2025-10-30T00:01:00+09:00'),
                       dict(publication_timezone=None)]:
            self.manifest = deepcopy(original)
            self.manifest['cases'][0]['evidence'][1].update(change); self.renew()
            result = self.build(); self.blocked(result)
            self.assertEqual(result['audit']['payload_files_read'], 0)

    def test_outside_root_and_extra_gold_metadata_block_before_read(self):
        original = deepcopy(self.manifest)
        for path in ('../outside.json', str((self.root.parent / 'outside.json').resolve())):
            self.manifest = deepcopy(original)
            self.manifest['cases'][0]['evidence'][0]['payload_ref']['path'] = path; self.renew()
            result = self.build(); self.blocked(result)
            self.assertEqual(result['audit']['payload_files_read'], 0)
        self.manifest = original
        self.manifest['cases'][0]['gold'] = 'UP'; self.renew()
        self.blocked(self.build())

    def test_conflicting_role_copy_and_parent_lineage_are_rejected(self):
        original = deepcopy(self.manifest)
        tech = self.manifest['cases'][0]['evidence'][2]
        tech['payload_ref'] = put(self.root, 'conflict.json', 'Different approved text under same origin')
        self.renew()
        result = self.build(); self.blocked(result)
        self.assertIn('conflicting_origin_alias', str(result['audit']['cases'][0]['issues']))
        self.manifest = deepcopy(original)
        tech = self.manifest['cases'][0]['evidence'][2]
        tech.update(kind='derived', origin='derived-tech', parents=['news'])
        self.renew()
        self.blocked(self.build())  # Overlapping date intervals do not establish sequence.
        tech.update(precision='timestamp', available_at='2025-10-30T00:00:00+09:00', available_until=None)
        self.renew()
        self.assertEqual(self.build()['audit']['status'], 'ready')
        tech['parents'] = ['missing-parent']; self.renew()
        self.blocked(self.build())

    def test_price_rows_calendar_and_payload_gold_rejected_after_approval(self):
        original = deepcopy(self.manifest)
        ref = self.manifest['cases'][0]['evidence'][0]['payload_ref']
        price = json.loads((self.root / ref['path']).read_text())
        for change in [lambda p: p['rows'].pop(), lambda p: p.update(gold='UP'),
                       lambda p: p['rows'][-1].update(available_at=None),
                       lambda p: p['rows'][-1].update(trade_date='2025-11-03')]:
            self.manifest = deepcopy(original)
            value = deepcopy(price); change(value)
            self.manifest['cases'][0]['evidence'][0]['payload_ref'] = put(self.root, 'bad-price.json', value)
            self.renew(); self.blocked(self.build())
        self.manifest = deepcopy(original)
        ref = self.manifest['cases'][0]['calendar']['payload_ref']
        cal = json.loads((self.root / ref['path']).read_text())
        cal['sessions'].remove('2025-10-31')
        self.manifest['cases'][0]['calendar']['payload_ref'] = put(self.root, 'bad-calendar.json', cal)
        self.renew(); self.blocked(self.build())
        # Enough past sessions and 1/7-day targets, but no 30-day endpoint.
        self.manifest = deepcopy(original)
        cal = json.loads((self.root / ref['path']).read_text())
        cal['coverage_end'] = '2025-11-10'
        cal['sessions'] = [d for d in cal['sessions'] if d <= cal['coverage_end']]
        self.manifest['cases'][0]['calendar']['payload_ref'] = put(self.root, 'short-calendar.json', cal)
        self.renew(); self.blocked(self.build())

    def test_duplicate_nonfinite_or_structured_document_json_rejected(self):
        original = deepcopy(self.manifest)
        for raw in (b'{"x":1,"x":2}', b'NaN', b'{"gold":"UP"}'):
            self.manifest = deepcopy(original)
            (self.root / 'bad-doc.json').write_bytes(raw)
            self.manifest['cases'][0]['evidence'][1]['payload_ref'] = dict(path='bad-doc.json', sha256=hashlib.sha256(raw).hexdigest())
            self.renew(); self.blocked(self.build())

    def test_no_partial_writer_on_io_failure_and_no_overwrite(self):
        result = self.build()
        target = self.root / 'ready'
        with patch.object(Path, 'write_text', side_effect=OSError('synthetic disk failure')):
            with self.assertRaises(OSError):
                b.write_bundle(result, target)
        self.assertFalse(target.exists())
        b.write_bundle(result, target)
        self.assertEqual({p.name for p in target.iterdir()}, {'audit.json', 'packets.json', 'calendars.json', 'manifest.json'})
        before = (target / 'packets.json').read_bytes()
        with self.assertRaises(FileExistsError):
            b.write_bundle(result, target)
        self.assertEqual((target / 'packets.json').read_bytes(), before)

    def test_current_unapproved_preparation_cannot_become_a_packet(self):
        review = c.decode_json((c.ROOT / 'docs/results/common_packet_preparation_intervals_20261017.json').read_text(encoding='utf-8'))
        with patch.object(Path, 'read_bytes', side_effect=AssertionError('must not load real data')):
            result = b.build(review, dict(approved=True), self.root)
        self.blocked(result)
        self.assertEqual(result['audit']['payload_files_read'], 0)
        runner = Mock()
        with self.assertRaises(ValueError):
            run_packets(result['packets'], runner)
        self.assertEqual(runner.mock_calls, [])

    def test_cli_ready_blocked_and_repeat_output(self):
        put(self.root, 'manifest.json', self.manifest)
        put(self.root, 'approvals.json', self.approvals)
        command = [sys.executable, '-B', '-X', 'utf8', '-m', 'benchmarks.build_packets',
            '--manifest', str(self.root / 'manifest.json'), '--approvals', str(self.root / 'approvals.json'),
            '--data-root', str(self.root), '--output', str(self.root / 'cli-ready')]
        first = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.approvals['reviews'] = {}; put(self.root, 'approvals.json', self.approvals)
        command[-1] = str(self.root / 'cli-blocked')
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)
        self.assertEqual({p.name for p in (self.root / 'cli-blocked').iterdir()}, {'audit.json'})


if __name__ == '__main__':
    unittest.main()
