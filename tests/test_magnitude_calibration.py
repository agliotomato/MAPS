from copy import deepcopy
import math
import unittest

from benchmarks.magnitude_calibration import (PROTOCOL, read, training_rows,
    fit_factor, calibrate_row, fit_models)


class MagnitudeCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.p = read(PROTOCOL)
        self.small = deepcopy(self.p)
        self.small['fit'].update(min_cases=1, min_dates=1)

    def rows(self, pairs):
        return [dict(case_id=str(i), condition='single_llm', horizon='7',
                     as_of='2025-11-03T09:00:00+09:00',
                     label_available_at='2025-11-10T15:30:00+09:00', raw=x, actual=y)
                for i, (x, y) in enumerate(pairs)]

    def test_exact_mae_optimizer_ties_and_bounds(self):
        for pairs in [[(2, 3), (-1, 2), (0, 7)], [(2, 1), (2, 3)],
                      [(1, -2), (-2, 4)], [(1, 10), (2, 30)]]:
            rows = self.rows(pairs)
            model = fit_factor(rows, self.p['evaluation_start'], self.small)
            f = model['factor']
            error = sum(abs(x*f-y) for x, y in pairs)
            for k in range(100, 2001):
                self.assertLessEqual(error, sum(abs(x*k/1000-y) for x, y in pairs)+1e-10)
        self.assertEqual(fit_factor(self.rows([(2,1),(2,3)]), self.p['evaluation_start'], self.small)['factor'], 1)
        self.assertEqual(fit_factor(self.rows([(1,-1)]), self.p['evaluation_start'], self.small)['factor'], .1)

    def test_direction_validity_and_raw_preserved(self):
        for x in [-100, -50, -0.0001, 0, .0001, 3, 900]:
            raw = dict(prediction='UP' if x > 0 else 'NON_UP', reason='valid', expected_return_pct=x)
            copy = deepcopy(raw)
            for factor in [.1, 1, 2]:
                got = calibrate_row(raw, factor)
                self.assertEqual(got['prediction'], raw['prediction'])
                self.assertEqual((got['expected_return_pct'] > 0), x > 0)
                self.assertGreaterEqual(got['expected_return_pct'], -100)
                if x != 0:
                    self.assertNotEqual(got['expected_return_pct'], 0)
            self.assertEqual(copy, raw)
        for reason in ['abstained','validation_failed','missing_response']:
            row = dict(prediction='INVALID', reason=reason, expected_return_pct=None)
            self.assertEqual(calibrate_row(row, .5), row)
        for factor in [0,-1,math.inf,math.nan,True]:
            with self.assertRaises(ValueError):
                calibrate_row(copy, factor)
        with self.assertRaises(ValueError):
            calibrate_row(dict(prediction='UP', reason='valid', expected_return_pct=-1), 1)

    def test_insufficient_training_never_learns_from_three_examples(self):
        model = fit_factor(self.rows([(2,8)]*3), self.p['evaluation_start'], self.p)
        self.assertEqual(model['factor'], 1)
        self.assertEqual(model['status'], 'identity_insufficient_training')

    def test_fit_rejects_leakage_duplicates_and_bad_values(self):
        row = self.rows([(1, 2)])[0]
        for change in [dict(as_of=self.p['evaluation_start']),
                       dict(label_available_at=self.p['evaluation_start']),
                       dict(as_of='2026-01-05T09:00:00+09:00'), dict(actual=math.nan)]:
            with self.assertRaises(ValueError):
                fit_factor([dict(row, **change)], self.p['evaluation_start'], self.small)
        with self.assertRaises(ValueError):
            fit_factor([row, row], self.p['evaluation_start'], self.small)
        with self.assertRaises(ValueError):
            fit_factor([row], '2026-03-10T09:00:00', self.small)

    def fixture(self):
        cases, results = [], []
        for i, (day, session) in enumerate([('2025-11-03','2025-12-03'),
                ('2026-01-05','2026-02-04'), ('2026-02-12','2026-03-16'),
                ('2026-03-10','2026-03-11'), ('2026-02-26','2026-03-10')]):
            for company in ['005930','000660']:
                cid = f'{i}-{company}'
                cases.append(dict(id=cid, as_of=day+'T09:00:00+09:00',
                    targets={h:dict(session=session, price_return=dict(numerator='1',denominator='10'))
                             for h in self.p['horizons']}))
                for condition in self.p['conditions']:
                    results.append(dict(case_id=cid, condition=condition,
                        predictions={h:dict(prediction='UP',reason='valid',expected_return_pct=2)
                                     for h in self.p['horizons']}))
        return cases, results

    def test_quarantine_entire_dates_and_purge_before_reading_gold(self):
        cases, results = self.fixture()
        rows = training_rows(cases, results, self.p['evaluation_start'], self.p, '30')
        self.assertEqual({r['case_id'] for r in rows}, {'0-005930','0-000660'})
        baseline = fit_models(cases, results, self.p)
        # Even malformed evaluation/quarantined/immature target VALUES cannot enter fitting.
        for case in cases[2:]:
            for t in case['targets'].values():
                t['price_return'] = {'never': 'read this label'}
        self.assertEqual(baseline, fit_models(cases, results, self.p))
        broken = deepcopy(results)
        broken[0]['predictions']['30'] = dict(prediction='INVALID',reason='abstained',expected_return_pct=None)
        paired = training_rows(cases, broken, self.p['evaluation_start'], self.p, '30')
        self.assertEqual({r['case_id'] for r in paired}, {'0-000660'})

    def test_same_day_target_close_is_not_available_at_morning_cutoff(self):
        cases, results = self.fixture()
        cases[0]['targets']['30']['session'] = '2026-03-10'
        rows = training_rows(cases, results, self.p['evaluation_start'], self.p, '30')
        self.assertNotIn('0-005930', {r['case_id'] for r in rows})


if __name__ == '__main__':
    unittest.main()
