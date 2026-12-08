"""Synthetic golds only: dates, exact adjustments, blocked release and scorer wiring."""
from copy import deepcopy
from datetime import date, timedelta
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import price_labels as p
from benchmarks.score_forecasts import score_labels, score_run

ROOT = Path(__file__).resolve().parents[1]


def review(**extra):
    return dict(status='verified', source_ref='synthetic-only:not-KRX', version_ref='synthetic-v1', **extra)


def action(kind='split', effective='2025-11-06', **extra):
    return review(id='event-1', type=kind, effective_session=effective, **extra)


def fixture():
    days = [date(2025, 10, 20) + timedelta(days=i) for i in range(60)]
    sessions = [d.isoformat() for d in days if d.weekday() < 5 and d.isoformat() != '2025-11-04']
    coverage = dict(coverage_start=days[0].isoformat(), coverage_end=days[-1].isoformat())
    companies, cases = {}, []
    for code, base in [('005930', 100), ('000660', 200)]:
        closes = [review(session=s, close=str(base)) for s in sessions]
        companies[code] = dict(currency='KRW', price_basis='raw_close',
            calendar=review(**coverage, sessions=sessions), closes=closes,
            actions=review(**coverage, events=[]), trading_status=review(**coverage, events=[]))
        cases.append(dict(id='synthetic-' + code, company_code=code,
            as_of='2025-11-03T09:00:00+09:00', input_sha256=('a' if code == '005930' else 'b')*64))
    reference = dict(version='maps_price_reference_v1', data_kind='synthetic', companies=companies)
    source = companies['005930']
    source['actions']['events'] = [action(new_shares='2', old_shares='1')]
    for row in source['closes']:
        if row['session'] >= '2025-11-06':
            row['close'] = '50'
    set_close(reference, '2025-11-05', '99')
    set_close(reference, '2025-11-10', '51')
    set_close(reference, '2025-11-05', '210', '000660')
    set_close(reference, '2025-11-10', '190', '000660')
    return dict(conditions=['hold_price', 'always_up'], cases=cases), reference


def set_close(reference, session, value, code='005930'):
    next(r for r in reference['companies'][code]['closes'] if r['session'] == session)['close'] = value


def predictions(manifest):
    return [dict(case_id=c['id'], condition=condition, original_input_sha256=c['input_sha256'], failure=None,
        predictions={h: dict(prediction='NON_UP' if condition == 'hold_price' else 'UP', reason='valid')
                     for h in p.HORIZONS}) for c in manifest['cases'] for condition in manifest['conditions']]


class PriceLabelTests(unittest.TestCase):
    def test_calendar_days_base_and_fictional_holiday(self):
        manifest, reference = fixture()
        labels = p.generate_labels(manifest, reference)
        self.assertEqual(labels['status'], 'ready')
        case = labels['cases'][0]
        self.assertEqual(case['base_session'], '2025-10-31')
        for h, nominal, endpoint in [('1', '2025-11-04', '2025-11-05'),
                                     ('7', '2025-11-10', '2025-11-10'),
                                     ('30', '2025-12-03', '2025-12-03')]:
            self.assertEqual((case['targets'][h]['nominal_date'], case['targets'][h]['session']),
                             (nominal, endpoint))
        self.assertEqual(case['targets']['1']['calendar_delay_days'], 1)
        manifest['cases'][0]['as_of'] = '2025-11-21T00:00:00Z'
        # Extend the declared calendar for a December 21 + weekend endpoint.
        source = reference['companies']['005930']
        for name in ('calendar', 'actions', 'trading_status'):
            source[name]['coverage_end'] = '2025-12-23'
        for session in ('2025-12-19', '2025-12-22', '2025-12-23'):
            source['calendar']['sessions'].append(session)
            source['closes'].append(review(session=session, close='50'))
        case = p.generate_labels(manifest, reference)['cases'][0]
        self.assertEqual(case['targets']['1']['session'], '2025-11-24')
        self.assertEqual(case['targets']['30']['session'], '2025-12-22')

    def test_split_removes_mechanical_drop_and_equal_is_non_up(self):
        manifest, reference = fixture()
        labels = p.generate_labels(manifest, reference)
        target = labels['cases'][0]['targets']['7']
        self.assertEqual((target['gold'], target['adjusted_base_close'], target['price_return']),
                         ('UP', p.exact(Fraction(50)), p.exact(Fraction(1, 50))))
        self.assertEqual(labels['cases'][0]['targets']['30']['gold'], 'NON_UP')
        self.assertEqual(labels['cases'][0]['targets']['1']['applied_action_ids'], [])

    def test_reverse_split_bonus_stock_dividend_and_multiple_actions(self):
        manifest, reference = fixture()
        source = reference['companies']['005930']
        source['actions']['events'] = [action('reverse_split', new_shares='1', old_shares='5')]
        set_close(reference, '2025-11-10', '501')
        self.assertEqual(p.generate_labels(manifest, reference)['cases'][0]['targets']['7']['gold'], 'UP')
        source['actions']['events'].extend([
            dict(action('bonus_issue', '2025-11-07', new_shares='3', old_shares='2'), id='bonus'),
            dict(action('stock_dividend', '2025-11-10', new_shares='2', old_shares='1'), id='stock')])
        set_close(reference, '2025-11-10', '167')
        target = p.generate_labels(manifest, reference)['cases'][0]['targets']['7']
        self.assertEqual(target['share_factor_new_per_old'], p.exact(Fraction(3, 5)))
        self.assertEqual(target['adjusted_base_close'], p.exact(Fraction(500, 3)))
        self.assertEqual(target['gold'], 'UP')

    def test_action_boundary_base_exclusive_endpoint_inclusive_and_cash_excluded(self):
        manifest, reference = fixture()
        source = reference['companies']['005930']
        source['actions']['events'] = [action(effective='2025-10-31', new_shares='2', old_shares='1'),
            dict(action('cash_dividend', '2025-11-05'), id='cash')]
        set_close(reference, '2025-11-05', '99')
        target = p.generate_labels(manifest, reference)['cases'][0]['targets']['1']
        self.assertEqual((target['gold'], target['applied_action_ids'], target['excluded_cash_dividend_ids']),
                         ('NON_UP', [], ['cash']))
        source['actions']['events'][0]['effective_session'] = '2025-11-05'
        set_close(reference, '2025-11-05', '50')
        target = p.generate_labels(manifest, reference)['cases'][0]['targets']['1']
        self.assertEqual((target['gold'], target['applied_action_ids']), ('NON_UP', ['event-1']))

    def test_comparison_does_not_round_at_decimal_context_precision(self):
        manifest, reference = fixture()
        source = reference['companies']['005930']
        source['actions']['events'] = [action(new_shares='3', old_shares='1')]
        set_close(reference, '2025-10-31', '100.000000000000000000000000000003')
        set_close(reference, '2025-11-10', '33.333333333333333333333333333335')
        self.assertEqual(p.generate_labels(manifest, reference)['cases'][0]['targets']['7']['gold'], 'UP')
        set_close(reference, '2025-11-10', '33.333333333333333333333333333334')
        self.assertEqual(p.generate_labels(manifest, reference)['cases'][0]['targets']['7']['gold'], 'NON_UP')

    def test_missing_disputed_and_nonfinite_prices_block_whole_cohort(self):
        for session in ('2025-10-31', '2025-11-05', '2025-11-10', '2025-12-03'):
            for value in (None, 'NaN', 'Infinity', '0', '-1', 99.0, True, 'disputed', 'missing'):
                manifest, reference = fixture()
                source = reference['companies']['005930']
                if value == 'missing':
                    source['closes'] = [r for r in source['closes'] if r['session'] != session]
                elif value == 'disputed':
                    next(r for r in source['closes'] if r['session'] == session)['status'] = 'disputed'
                else:
                    set_close(reference, session, value)
                with self.subTest(session=session, value=value):
                    labels = p.generate_labels(manifest, reference)
                    self.assertEqual((labels['status'], len(labels['cases']), len(labels['errors'])), ('blocked', 2, 1))
                    with self.assertRaises(ValueError):
                        score_labels(labels, predictions(manifest))
                    with self.assertRaises(ValueError):
                        score_run(labels['cases'][1:], [], manifest['conditions'])

    def test_missing_factor_ambiguous_actions_and_inverted_ratios_block(self):
        for event in [action(), action('rights_issue', new_shares='2', old_shares='1'),
                      action('merger'), action('spinoff'), action(new_shares='1', old_shares='2'),
                      action('reverse_split', new_shares='2', old_shares='1'),
                      action(new_shares='0', old_shares='1'),
                      action('cash_dividend', new_shares='2', old_shares='1')]:
            manifest, reference = fixture()
            reference['companies']['005930']['actions']['events'] = [event]
            with self.subTest(event=event):
                self.assertEqual(p.generate_labels(manifest, reference)['status'], 'blocked')

    def test_review_coverage_provenance_currency_and_double_adjustment_block(self):
        changes = [lambda s: s.update(price_basis='adjusted_close'), lambda s: s.update(currency='USD'),
            lambda s: s['actions'].update(status='pending'),
            lambda s: s['actions'].update(coverage_end='2025-11-10'),
            lambda s: s['trading_status'].update(source_ref=''),
            lambda s: s['calendar'].update(coverage_end='2025-11-20'),
            lambda s: s['calendar']['sessions'].remove('2025-11-03'),
            lambda s: s['closes'].append(deepcopy(s['closes'][0])),
            lambda s: s['actions']['events'].append(deepcopy(s['actions']['events'][0]))]
        for change in changes:
            manifest, reference = fixture()
            change(reference['companies']['005930'])
            with self.subTest(change=change):
                self.assertEqual(p.generate_labels(manifest, reference)['status'], 'blocked')

    def test_officially_documented_suspension_moves_target_and_base_only(self):
        manifest, reference = fixture()
        source = reference['companies']['005930']
        source['trading_status']['events'] = [review(id='suspension', start_session='2025-11-05',
                                                    resumption_session='2025-11-07')]
        source['closes'] = [r for r in source['closes'] if r['session'] not in ('2025-11-05', '2025-11-06')]
        target = p.generate_labels(manifest, reference)['cases'][0]['targets']['1']
        self.assertEqual((target['scheduled_session'], target['session'], target['suspension_delay_days']),
                         ('2025-11-05', '2025-11-07', 2))
        self.assertEqual(len(target['skipped_sessions']), 2)
        source['trading_status']['events'][0]['source_ref'] = ''
        self.assertEqual(p.generate_labels(manifest, reference)['status'], 'blocked')
        manifest, reference = fixture()
        source = reference['companies']['005930']
        source['trading_status']['events'] = [review(id='prior-halt', start_session='2025-10-31',
                                                    resumption_session='2025-11-03')]
        source['closes'] = [r for r in source['closes'] if r['session'] != '2025-10-31']
        case = p.generate_labels(manifest, reference)['cases'][0]
        self.assertEqual(case['base_session'], '2025-10-30')
        self.assertEqual(case['base_skipped_sessions'], [dict(session='2025-10-31', suspension_id='prior-halt')])

    def test_suspension_contradiction_and_unknown_resumption_block(self):
        for resume in ('2025-11-07', None, '2026-01-01'):
            manifest, reference = fixture()
            reference['companies']['005930']['trading_status']['events'] = [review(
                id='halt', start_session='2025-11-05', resumption_session=resume)]
            self.assertEqual(p.generate_labels(manifest, reference)['status'], 'blocked')

    def test_artifact_recomputation_tamper_and_no_input_mutation(self):
        manifest, reference = fixture()
        before = deepcopy((manifest, reference))
        labels = p.generate_labels(manifest, reference)
        self.assertEqual((manifest, reference), before)
        score_labels(labels, predictions(manifest))
        self.assertEqual(score_run(list(reversed(labels['cases'])), [], manifest['conditions'])['cases'], 2)
        for change in [lambda v: v['cases'].pop(),
                       lambda v: v['cases'][0]['targets']['7'].update(gold='NON_UP'),
                       lambda v: v['reference']['companies']['005930'].update(currency='USD'),
                       lambda v: v.update(status='blocked'), lambda v: v.update(version='unknown')]:
            mutated = deepcopy(labels)
            change(mutated)
            with self.assertRaises(ValueError):
                score_labels(mutated, [])
        with self.assertRaises(ValueError):
            score_labels(dict(conditions=labels['conditions'], cases=labels['cases']), [])

    def test_common_metrics_keep_missing_response_and_gold_denominator(self):
        manifest, reference = fixture()
        results = predictions(manifest)
        results.pop()  # Missing always_up for SK Hynix, keep N=2.
        report = score_labels(p.generate_labels(manifest, reference), results)
        self.assertEqual(report['price_labels']['validation'], 'recomputed')
        metric = report['horizons']['7']['conditions']['always_up']
        self.assertEqual((metric['n'], metric['accuracy_all'], metric['coverage']), (2, .5, .5))
        self.assertEqual(metric['mcc_all'], .5)
        self.assertEqual(report['horizons']['30']['conditions']['hold_price']['accuracy_all'], 1)
        self.assertIsNone(report['horizons']['30']['conditions']['hold_price']['mcc_all'])

    def test_insufficient_calendar_cannot_reuse_earlier_close(self):
        manifest, reference = fixture()
        source = reference['companies']['005930']
        source['calendar']['coverage_end'] = '2025-11-20'
        source['calendar']['sessions'] = [s for s in source['calendar']['sessions'] if s <= '2025-11-20']
        source['closes'] = [r for r in source['closes'] if r['session'] <= '2025-11-20']
        labels = p.generate_labels(manifest, reference)
        self.assertEqual(labels['status'], 'blocked')
        self.assertIn('30-day endpoint', labels['errors'][0]['error'])

    def test_arima_actual_adapter_endpoint_binding_and_packet_separation(self):
        from benchmarks import arima, contribution as c
        from test_arima import fixture as arima_fixture, fake_fit
        packet, calendar = arima_fixture()
        before = deepcopy(packet)
        _, reference = fixture()
        source = reference['companies'][packet['company_code']]
        source['actions']['events'] = []
        set_close(reference, '2025-10-31', str(packet['evidence'][0]['payload']['rows'][-1]['close']))
        manifest = dict(conditions=['arima'], cases=[dict(id=packet['id'], company_code=packet['company_code'],
            as_of=packet['as_of'], input_sha256=c.sha(packet))])
        labels = p.generate_labels(manifest, reference)
        with patch.object(arima, 'fit', return_value=fake_fit()):
            result = c.run_condition(packet, 'arima', lambda *args: self.fail('No LLM calls'), calendar=calendar)
        score_labels(labels, [result])
        self.assertEqual(packet, before)
        changed = deepcopy(result)
        changed['forecasts']['1']['target_session'] = '2025-11-06'
        with self.assertRaisesRegex(ValueError, 'endpoint differs'):
            score_labels(labels, [changed])
        leaked = dict(packet, targets=labels['cases'][0]['targets'])
        with self.assertRaises(ValueError):
            c.run_condition(leaked, 'hold_price', lambda *args: None)

    def test_manifest_duplicate_hash_timezone_and_empty_validation(self):
        for change in [lambda m: m['cases'].append(deepcopy(m['cases'][0])),
                       lambda m: m['cases'][0].update(input_sha256='bad'),
                       lambda m: m['cases'][0].update(as_of='2025-11-03T09:00:00'),
                       lambda m: m['cases'][0].update(as_of='2025-11-03T10:00:00+09:00'),
                       lambda m: m.update(cases=[]), lambda m: m.update(conditions=[])]:
            manifest, reference = fixture()
            change(manifest)
            with self.assertRaises(ValueError):
                p.generate_labels(manifest, reference)

    def test_cli_success_blocked_scoring_rejection_and_no_overwrite(self):
        manifest, reference = fixture()
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name, value in [('manifest', manifest), ('reference', reference), ('predictions', predictions(manifest))]:
                (folder / f'{name}.json').write_text(json.dumps(value), encoding='utf-8')
            command = [sys.executable, '-B', '-m', 'benchmarks.price_labels', '--manifest', str(folder / 'manifest.json'),
                       '--reference', str(folder / 'reference.json'), '--output', str(folder / 'labels.json')]
            completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            original = (folder / 'labels.json').read_bytes()
            self.assertNotEqual(subprocess.run(command, cwd=ROOT, capture_output=True).returncode, 0)
            self.assertEqual((folder / 'labels.json').read_bytes(), original)
            score_cmd = [sys.executable, '-B', '-m', 'benchmarks.score_forecasts', '--labels', str(folder / 'labels.json'),
                         '--results', str(folder / 'predictions.json'), '--output', str(folder / 'scores.json')]
            self.assertEqual(subprocess.run(score_cmd, cwd=ROOT, capture_output=True).returncode, 0)
            set_close(reference, '2025-11-10', '0')
            (folder / 'reference.json').write_text(json.dumps(reference), encoding='utf-8')
            command[-1] = str(folder / 'blocked.json')
            self.assertEqual(subprocess.run(command, cwd=ROOT, capture_output=True).returncode, 1)
            score_cmd[score_cmd.index('--labels') + 1] = command[-1]
            score_cmd[-1] = str(folder / 'blocked-scores.json')
            self.assertNotEqual(subprocess.run(score_cmd, cwd=ROOT, capture_output=True).returncode, 0)
            self.assertFalse((folder / 'blocked-scores.json').exists())
            bad = folder / 'duplicate.json'
            bad.write_text('{"cases": [], "cases": []}', encoding='utf-8')
            with self.assertRaises(ValueError):
                p.read_json(bad)


if __name__ == '__main__':
    unittest.main()
