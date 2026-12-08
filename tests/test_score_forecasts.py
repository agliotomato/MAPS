"""Synthetic metric/denominator contracts, not stock prediction performance."""
from copy import deepcopy
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from benchmarks.score_forecasts import HORIZONS, INVALID_REASONS, align, metrics, score_run

ROOT = Path(__file__).resolve().parents[1]


def rows(*predictions):
    return [dict(prediction=p, reason='abstained' if p == 'INVALID' else 'valid') for p in predictions]


def fixture():
    cases, results = [], []
    for day in (12, 13):
        for code in ('005930', '000660'):
            case_id = f'synthetic-{day}-{code}'
            gold = 'UP' if code == '005930' else 'NON_UP'
            targets = {h: {'gold': ('NON_UP' if gold == 'UP' else 'UP') if h == '1' else gold}
                       for h in HORIZONS}
            cases.append(dict(id=case_id, company_code=code, as_of=f'2026-10-{day}T09:00:00+09:00',
                              input_sha256='a'*64, targets=targets))
            for condition in ('single_llm', 'specialist_panel'):
                results.append(dict(case_id=case_id, condition=condition, original_input_sha256='a'*64,
                    failure=None, predictions={h: rows(targets[h]['gold'])[0] for h in HORIZONS}))
    return cases, results, ['single_llm', 'specialist_panel']


class ScoreForecastsTests(unittest.TestCase):
    def test_known_generalized_mcc_values_and_invalid_column(self):
        gold = ['UP', 'NON_UP', 'UP', 'NON_UP']
        for predictions, expected in [
            (('UP', 'NON_UP', 'UP', 'NON_UP'), 1),
            (('NON_UP', 'UP', 'NON_UP', 'UP'), -1),
            (('UP', 'NON_UP', 'NON_UP', 'UP'), 0),
            (('UP', 'NON_UP', 'INVALID', 'INVALID'), 1/math.sqrt(5))]:
            with self.subTest(predictions=predictions):
                result = metrics(gold, rows(*predictions))
                self.assertAlmostEqual(result['mcc_all'], expected)
                self.assertEqual(result['mcc_na_reasons'], [])
        self.assertEqual(result['accuracy_all'], .5)
        self.assertEqual(result['accuracy_valid'], 1)
        self.assertEqual(result['coverage'], .5)
        self.assertEqual(result['confusion']['UP']['INVALID'], 1)
        self.assertEqual(sum(result['confusion']['INVALID'].values()), 0)

    def test_na_reasons_do_not_turn_into_zero_or_nan(self):
        gold = ['UP', 'NON_UP']
        for pred, reason in [('UP', 'constant_prediction'), ('INVALID', 'all_invalid')]:
            result = metrics(gold, rows(pred, pred))
            self.assertIsNone(result['mcc_all'])
            self.assertIn(reason, result['mcc_na_reasons'])
            json.dumps(result, allow_nan=False)
        self.assertEqual((result['accuracy_all'], result['coverage']), (0, 0))
        self.assertIsNone(result['accuracy_valid'])
        single_class = metrics(['UP', 'UP'], rows('UP', 'NON_UP'))
        self.assertEqual(single_class['mcc_na_reasons'], ['single_gold_class'])
        constant = metrics(['UP']*9 + ['NON_UP'], rows(*(['UP']*10)))
        self.assertEqual(constant['accuracy_all'], .9)
        self.assertEqual(constant['coverage'], 1)
        self.assertIsNone(constant['mcc_all'])

    def test_empty_evaluation_is_not_zero_performance(self):
        result = metrics([], [])
        self.assertEqual(result['n'], 0)
        self.assertEqual(result['mcc_na_reasons'], ['no_cases'])
        for name in ('mcc_all', 'accuracy_all', 'accuracy_valid', 'coverage', 'failure_rate', 'abstention_rate'):
            self.assertIsNone(result[name])
        report = score_run([], [], ['single_llm'])
        self.assertEqual(report['horizons']['7']['conditions']['single_llm']['n'], 0)

    def test_failures_have_one_invalid_class_and_distinct_reasons(self):
        gold = ['UP']*len(INVALID_REASONS) + ['NON_UP', 'UP']
        predictions = [dict(prediction='INVALID', reason=r) for r in INVALID_REASONS] + rows('NON_UP', 'NON_UP')
        result = metrics(gold, predictions)
        self.assertEqual(result['n'], 8)
        self.assertEqual(result['correct_n'], 1)
        self.assertEqual(result['coverage'], 2/8)
        self.assertEqual(result['accuracy_all'], 1/8)
        self.assertEqual(result['accuracy_valid'], 1/2)
        self.assertEqual(result['invalid_counts'], dict.fromkeys(INVALID_REASONS, 1))
        self.assertEqual(result['coverage'] + result['abstention_rate'] + result['failure_rate'], 1)
        self.assertEqual(result['accuracy_all'], result['coverage']*result['accuracy_valid'])

    def test_invalid_gold_and_ambiguous_or_inconsistent_predictions_rejected(self):
        invalid = [dict(prediction='UP', reason='abstained'), dict(prediction='INVALID', reason='valid'),
                   dict(prediction='INVALID', reason='made_up'), dict(prediction='ABSTAIN', reason='abstained'),
                   dict(prediction='Neutral', reason='valid'), dict(prediction='UP'), {}]
        for row in invalid:
            with self.subTest(row=row), self.assertRaises(ValueError):
                metrics(['UP'], [row])
        for gold in (['INVALID'], [None], []):
            with self.subTest(gold=gold), self.assertRaises(ValueError):
                metrics(gold, rows('UP'))

    def test_frozen_denominator_missing_workflows_period_and_company_groups(self):
        cases, results, conditions = fixture()
        saved = deepcopy((cases, results))
        results[0]['predictions']['1'] = rows('UP')[0]  # Only 1-day becomes incorrect.
        report = score_run(cases, list(reversed(results[:-1])), conditions)
        self.assertEqual(report['missing_workflows'], 1)
        primary = report['horizons']['7']['conditions']
        self.assertEqual(primary['single_llm']['accuracy_all'], 1)
        self.assertEqual(primary['specialist_panel']['n'], 4)
        self.assertEqual(primary['specialist_panel']['accuracy_all'], .75)
        self.assertEqual(primary['specialist_panel']['invalid_counts']['missing_response'], 1)
        self.assertEqual(report['horizons']['1']['conditions']['single_llm']['accuracy_all'], .75)
        self.assertEqual(report['horizons']['7']['per_company']['000660']['specialist_panel']['coverage'], .5)
        self.assertEqual(cases, saved[0])
        all_missing = score_run(cases, [], conditions)
        for horizon in HORIZONS:
            for value in all_missing['horizons'][horizon]['conditions'].values():
                self.assertEqual((value['n'], value['accuracy_all'], value['coverage']), (4, 0, 0))
                self.assertIsNone(value['mcc_all'])

    def test_mixed_versions_duplicates_unknown_ids_and_missing_horizons_rejected(self):
        cases, results, conditions = fixture()
        mutations = [lambda r: r.append(deepcopy(r[0])), lambda r: r[0].update(case_id='foreign'),
                     lambda r: r[0].update(condition='foreign'),
                     lambda r: r[0].update(original_input_sha256='b'*64),
                     lambda r: r[0]['predictions'].pop('1'),
                     lambda r: r[0]['predictions'].update({'14': rows('UP')[0]}),
                     lambda r: r[0].update(failure='TimeoutError')]
        for mutate in mutations:
            changed = deepcopy(results); mutate(changed)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                align(cases, changed, conditions)
        for chosen in ([], ['single_llm', 'single_llm']):
            with self.assertRaises(ValueError):
                align(cases, [], chosen)
        duplicate = deepcopy(cases[0]); duplicate['id'] = 'alias'
        duplicate['as_of'] = '2026-10-12T00:00:00Z'
        with self.assertRaises(ValueError):
            align([*cases, duplicate], [], conditions)
        broken = deepcopy(cases); broken[0]['targets']['7']['gold'] = None
        with self.assertRaises(ValueError):
            align(broken, [], conditions)

    def test_current_adapter_output_is_accepted_without_relabeling(self):
        from benchmarks import contribution as c
        packet = json.loads((ROOT/'benchmarks/contribution_fixture.json').read_text(encoding='utf-8'))
        run = c.run_comparison(packet, c.mock_generate, mock=True,
                               conditions=['hold_price', 'always_up', 'single_llm'])
        case = dict(id=packet['id'], company_code=packet['company_code'], as_of=packet['as_of'],
                    input_sha256=c.sha(packet), targets={h: {'gold': 'NON_UP'} for h in HORIZONS})
        report = score_run([case], run['results'], run['execution_order'])
        scores = report['horizons']['7']['conditions']
        self.assertEqual(scores['hold_price']['accuracy_all'], 1)
        self.assertEqual(scores['always_up']['accuracy_all'], 0)
        self.assertEqual(scores['single_llm']['invalid_counts']['abstained'], 1)
        self.assertIsNone(scores['hold_price']['mcc_all'])  # Constant, one-class synthetic case.
        failed = c.run_condition(packet, 'single_llm', lambda request: (_ for _ in ()).throw(TimeoutError()), mock=True)
        score = score_run([case], [failed], ['single_llm'])['horizons']['7']['conditions']['single_llm']
        self.assertEqual(score['invalid_counts']['generation_failed'], 1)

    def test_cli_json_null_and_no_overwrite(self):
        cases, _, conditions = fixture()
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            labels, results, output = (folder/name for name in ('labels.json', 'results.json', 'scores.json'))
            labels.write_text(json.dumps(dict(cases=cases, conditions=conditions)), encoding='utf-8')
            results.write_text('[]', encoding='utf-8')
            command = [sys.executable, '-B', '-X', 'utf8', '-m', 'benchmarks.score_forecasts',
                       '--labels', str(labels), '--results', str(results), '--output', str(output)]
            first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            data = json.loads(output.read_text(encoding='utf-8'))
            self.assertIsNone(data['horizons']['7']['conditions']['single_llm']['mcc_all'])
            original = output.read_bytes()
            second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(output.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
