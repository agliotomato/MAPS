"""Synthetic inference checks; no historical labels, model calls or performance evidence."""
from copy import deepcopy
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from benchmarks import score_forecasts as s

ROOT = Path(__file__).resolve().parents[1]
CONTRASTS = ('specialist_panel-single_llm', 'specialist_panel-generic_panel')


def prediction(label):
    return dict(prediction=label, reason='abstained' if label == 'INVALID' else 'valid')


def fixture():
    """Frozen date/stock shape with entirely fabricated labels and predictions."""
    protocol = json.loads(s.PROTOCOL.read_text(encoding='utf-8'))
    conditions = protocol['primary_condition_ids']
    cases, results = [], []
    for day in protocol['cases']['analysis_dates']:
        for code in protocol['companies']:
            case_id = f'SYNTHETIC-{day}-{code}'
            gold = 'UP' if code == '005930' else 'NON_UP'
            opposite = 'NON_UP' if gold == 'UP' else 'UP'
            cases.append(dict(id=case_id, company_code=code, as_of=f'{day}T09:00:00+09:00',
                              input_sha256='a'*64, targets={h: {'gold': gold} for h in s.HORIZONS}))
            for condition in conditions:
                label = opposite if condition in ('single_llm', 'generic_panel') else gold
                if condition in ('always_up', 'hold_price'):
                    label = 'UP' if condition == 'always_up' else 'NON_UP'
                results.append(dict(case_id=case_id, condition=condition, original_input_sha256='a'*64,
                    failure=None, predictions={h: prediction(label) for h in s.HORIZONS}))
    return cases, results, conditions


def groups():
    cases, results, conditions = fixture()
    aligned = s.align(cases, results, conditions)
    return [[(c['targets']['7']['gold'], {v: aligned[c['id'], v]['7'] for v in conditions})
             for c in cases[i:i+2]] for i in range(0, len(cases), 2)]


class ForecastStatisticsTests(unittest.TestCase):
    def test_circular_wrap_duplicate_starts_and_final_truncation(self):
        rng = Mock()
        rng.randrange.side_effect = [19, 19, 4, 8]
        actual = s.circular_date_indices(20, 6, rng)
        self.assertEqual(actual, [19, 0, 1, 2, 3, 4, 19, 0, 1, 2, 3, 4, 4, 5, 6, 7, 8, 9, 8, 9])
        self.assertEqual([call.args for call in rng.randrange.call_args_list], [(20,)]*4)
        for block in (0, 20, -1, 1.5, True):
            with self.subTest(block=block), self.assertRaises(ValueError):
                s.circular_date_indices(20, block, random.Random(1))

    def test_linear_percentiles_and_no_undefined_draw_deletion(self):
        intervals = s.delta_intervals([30, 0, 20, 10], 4)
        for actual, expected in zip(intervals['ci_975'] + intervals['ci_95'], [.375, 29.625, .75, 29.25]):
            self.assertAlmostEqual(actual, expected)
        for values, observed, reasons in [
            ([0, None, 2, 3], 1, ['undefined_replicate']),
            ([0, 1, 2, 3], None, ['full_sample_undefined']),
            ([None]*4, None, ['full_sample_undefined', 'undefined_replicate'])]:
            with self.subTest(values=values):
                result = s.delta_intervals(values, observed)
                self.assertIsNone(result['ci_975'])
                self.assertIsNone(result['ci_95'])
                self.assertEqual(result['na_replicates'], values.count(None))
                self.assertEqual(result['na_rate'], values.count(None)/4)
                self.assertEqual(result['na_reasons'], reasons)

    def test_paired_rows_keep_both_stocks_conditions_and_duplicate_weight(self):
        data = groups()
        # One distinct date contains abstention/failure, and is sampled 19 times.
        data[0][0][1]['specialist_panel'] = prediction('INVALID')
        data[0][1][1]['single_llm'] = dict(prediction='INVALID', reason='missing_response')
        selected = [0]*19 + [1]
        frozen = deepcopy(data)
        with patch.object(s, 'circular_date_indices', return_value=selected) as sampler, \
                patch.object(s, 'metrics', wraps=s.metrics) as metric:
            result = s.paired_bootstrap(data, 4, 2, 123, CONTRASTS)
        self.assertEqual(sampler.call_count, 2)  # No replacement draws per condition/metric.
        self.assertEqual(len(metric.call_args_list), 9)  # Full sample + 2 draws, 3 conditions each.
        variants = sorted({v for pair in CONTRASTS for v in pair.split('-')})
        for draw in range(2):
            for offset, variant in enumerate(variants):
                golds, rows = metric.call_args_list[3 + draw*3 + offset].args
                self.assertEqual(golds, ['UP', 'NON_UP']*20)
                self.assertEqual(rows, [data[index][stock][1][variant] for index in selected for stock in (0, 1)])
        # M1 has 21/40 correct vs M0 0/40; valid M1 21/40 vs M0 40/40.
        pair = result['contrasts'][CONTRASTS[1]]
        self.assertEqual(pair['accuracy_all']['ci_95'], [21/40]*2)
        self.assertEqual(pair['coverage']['ci_95'], [-19/40]*2)
        self.assertEqual(data, frozen)

    def test_full_sample_na_retains_accuracy_and_coverage_intervals(self):
        data = groups()
        for group in data:
            for _, row in group:
                row['single_llm'] = prediction('INVALID')
        result = s.paired_bootstrap(data, 4, 17, 123, CONTRASTS)['contrasts'][CONTRASTS[0]]
        self.assertIsNone(result['mcc_all']['observed'])
        self.assertIsNone(result['mcc_all']['ci_975'])
        self.assertEqual(result['mcc_all']['na_replicates'], 17)
        self.assertEqual(result['mcc_all']['na_rate'], 1)
        self.assertEqual(result['accuracy_all']['ci_975'], [1, 1])
        self.assertEqual(result['coverage']['ci_975'], [1, 1])

    def test_one_undefined_draw_invalidates_only_affected_contrast(self):
        data = groups()
        for _, row in data[0]:
            row['single_llm'] = prediction('UP')
        with patch.object(s, 'circular_date_indices', side_effect=[[0]*20, [1]*20]) as sampler:
            result = s.paired_bootstrap(data, 2, 2, 123, CONTRASTS)['contrasts']
        self.assertEqual(sampler.call_count, 2)
        mcc = result[CONTRASTS[0]]['mcc_all']
        self.assertIsNotNone(mcc['observed'])
        self.assertEqual((mcc['na_replicates'], mcc['na_rate']), (1, .5))
        self.assertEqual(mcc['na_reasons'], ['undefined_replicate'])
        self.assertIsNone(mcc['ci_975'])
        self.assertIsNotNone(result[CONTRASTS[0]]['accuracy_all']['ci_975'])
        self.assertEqual(result[CONTRASTS[1]]['mcc_all']['ci_975'], [2, 2])

    def test_decision_requires_each_block_and_exact_practical_thresholds(self):
        point = dict(mcc_all=.05, accuracy_all=0, coverage=0)
        intervals = {b: [.001, .1] for b in ('4', '2', '6')}
        decision = s.superiority_decision(point, intervals)
        self.assertTrue(decision['statistical_superiority'])
        self.assertTrue(decision['better_overall_in_cohort'])
        for block in intervals:
            for interval in (None, [0, .1], [-.001, .1]):
                changed = {**intervals, block: interval}
                self.assertFalse(s.superiority_decision(point, changed)['statistical_superiority'])
        for field, value in [('mcc_all', .049999), ('accuracy_all', -.000001), ('coverage', -.000001)]:
            decision = s.superiority_decision({**point, field: value}, intervals)
            self.assertTrue(decision['statistical_superiority'])
            self.assertFalse(decision['better_overall_in_cohort'])
        decision = s.superiority_decision({**point, 'mcc_all': None}, intervals)
        self.assertFalse(decision['statistical_superiority'])
        with self.assertRaises(ValueError):
            s.superiority_decision(point, {'4': [.001, .1]})

    def test_frozen_cohort_and_primary_conditions_cannot_be_silently_reduced(self):
        cases, _, conditions = fixture()
        changed = deepcopy(cases)
        for case in changed[:2]:
            case['as_of'] = '2025-11-04T09:00:00+09:00'
        for selected, chosen in [(cases[:-1], conditions), (cases[2:], conditions),
                                  (changed, conditions), ([], conditions),
                                  (cases, ['single_llm', 'specialist_panel'])]:
            with self.subTest(cases=len(selected), conditions=chosen), self.assertRaises(ValueError):
                s.score_run(selected, [], chosen, with_statistics=True)
        self.assertEqual(s.score_run(cases[:-1], [], conditions)['cases'], 39)  # Basic diagnostic remains usable.

    def test_primary_statistics_full_defaults_and_cli_preserve_existing_output(self):
        cases, results, conditions = fixture()
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            labels, predictions, output = (folder / name for name in ('labels.json', 'predictions.json', 'scores.json'))
            labels.write_text(json.dumps(dict(cases=cases, conditions=conditions)), encoding='utf-8')
            predictions.write_text(json.dumps(results), encoding='utf-8')
            command = [sys.executable, '-B', '-X', 'utf8', '-m', 'benchmarks.score_forecasts',
                       '--labels', str(labels), '--results', str(predictions), '--output', str(output), '--statistics']
            run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(output.read_text(encoding='utf-8'))
            stats = report['statistics']
            self.assertEqual(report['scope'], 'basic_metrics_and_primary_statistics')
            self.assertFalse(report['superiority_claim_allowed'])
            self.assertFalse(report['final_evaluation_eligible'])
            self.assertEqual((stats['primary_horizon'], stats['replicates'], stats['seed']), ('7', 10000, 20261016))
            self.assertEqual(set(stats['blocks']), {'4', '2', '6'})
            self.assertTrue(stats['statistical_superiority_over_both'])
            self.assertTrue(stats['better_than_both_in_cohort'])
            for block in stats['blocks'].values():
                self.assertEqual(block['replicates'], 10000)
                for pair in CONTRASTS:
                    self.assertEqual(block['contrasts'][pair]['mcc_all']['ci_975'], [2, 2])
                    self.assertEqual(block['contrasts'][pair]['accuracy_all']['ci_95'], [1, 1])
                    self.assertEqual(block['contrasts'][pair]['coverage']['ci_975'], [0, 0])
            # Existing output must survive even a second invocation with invalid input.
            original = output.read_bytes()
            labels.write_text(json.dumps(dict(cases=[], conditions=conditions)), encoding='utf-8')
            again = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(again.returncode, 0)
            self.assertEqual(original, output.read_bytes())

    def test_reproducible_pairing_under_input_order_and_timezone_changes(self):
        cases, results, conditions = fixture()
        # M0 identical to M1: only one contrast can pass, never the combined claim.
        for row in results:
            if row['condition'] == 'generic_panel':
                match = next(c for c in cases if c['id'] == row['case_id'])
                row['predictions'] = {h: prediction(match['targets'][h]['gold']) for h in s.HORIZONS}
        # Include a genuine difference across dates and a missing workflow.
        results = [row for row in results
                   if not (row['case_id'] == cases[0]['id'] and row['condition'] == 'single_llm')]
        baseline = s.score_run(cases, results, conditions, with_statistics=True)['statistics']
        before = deepcopy((cases, results))
        equivalent = deepcopy(cases)
        for case in equivalent:
            case['as_of'] = case['as_of'][:10] + 'T00:00:00Z'
        reordered = s.score_run(list(reversed(equivalent)), list(reversed(results)),
                                conditions, with_statistics=True)['statistics']
        self.assertEqual(baseline, reordered)
        self.assertTrue(baseline['decisions'][CONTRASTS[0]]['statistical_superiority'])
        self.assertFalse(baseline['decisions'][CONTRASTS[1]]['statistical_superiority'])
        self.assertFalse(baseline['statistical_superiority_over_both'])
        self.assertFalse(baseline['better_than_both_in_cohort'])
        self.assertEqual((cases, results), before)


if __name__ == '__main__':
    unittest.main()
