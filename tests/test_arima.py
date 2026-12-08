"""Synthetic ARIMA/calendar/scorer controls; no market-performance assertions."""
from copy import deepcopy
from datetime import date, timedelta
import json
import math
import random
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from benchmarks import arima, contribution as c
from benchmarks.score_forecasts import score_run


def fixture(analysis_date='2025-11-03'):
    packet = json.loads((c.ROOT / 'benchmarks/contribution_fixture.json').read_text(encoding='utf-8'))
    packet.update(id='ARIMA-SYNTHETIC-' + analysis_date, as_of=analysis_date + 'T09:00:00+09:00',
                  limitations=['SYNTHETIC_ONLY', 'NOT_EVALUATION_ELIGIBLE'])
    days = [date(2024, 8, 1) + timedelta(days=i) for i in range(530)]
    sessions = [d.isoformat() for d in days if d.weekday() < 5 and d.isoformat() != '2025-11-04']
    calendar = dict(version='maps_calendar_v1', company_code=packet['company_code'],
        source_ref='synthetic weekdays with a fictional closure, not KRX', version_ref='synthetic-v1',
        available_at='2024-07-01T00:00:00+09:00', coverage_start=days[0].isoformat(),
        coverage_end=days[-1].isoformat(), sessions=sessions)
    rng, close, change = random.Random(20261016), 100.0, 0.0
    rows = []
    for session in sessions:
        if session >= analysis_date:
            break
        change = .65 * change + rng.gauss(0, .4)
        close += change
        rows.append(dict(trade_date=session, close=close, volume=1000,
                         available_at=session + 'T16:00:00+09:00'))
    price = packet['evidence'][0]
    price['available_at'] = rows[-1]['available_at']
    price['payload'].update(rows=rows, expected_sessions=[r['trade_date'] for r in rows],
                            calendar_ref='synthetic-v1')
    packet['evidence'] = [price]
    return packet, calendar


def fake_fit(aicc=10, converged=True, params=None):
    return SimpleNamespace(aicc=aicc, mle_retvals={'converged': converged},
        params=np.array([.1] if params is None else params), llf=-1., param_names=['sigma2'],
        forecast=lambda steps: np.ones(steps))


def run(packet, calendar):
    def forbidden(*args):
        raise AssertionError('ARIMA must not call a model transport')
    return c.run_condition(packet, 'arima', forbidden, calendar=calendar)


def labels(packet):
    _, calendar = fixture(packet['as_of'][:10])
    context = arima.prepare(packet, calendar, arima.POLICY, {})
    return [dict(id=packet['id'], company_code=packet['company_code'], as_of=packet['as_of'],
                 input_sha256=c.sha(packet), base_session=context['base_session'],
                 targets={str(h): dict(gold='UP', nominal_date=arima.target(context, h)['nominal_date'],
                          session=arima.target(context, h)['target_session']) for h in c.HORIZONS})]


class ArimaTests(unittest.TestCase):
    def test_calendar_days_count_sessions_from_prior_close(self):
        for day, nominal, endpoint in [('2025-11-03', '2025-11-04', '2025-11-05'),
                                      ('2025-11-21', '2025-11-22', '2025-11-24')]:
            packet, calendar = fixture(day)
            audit = {}
            context = arima.prepare(packet, calendar, arima.POLICY, audit)
            self.assertEqual(audit['training']['n'], 252)
            first = arima.target(context, 1)
            self.assertEqual((first['nominal_date'], first['target_session'], first['steps']),
                             (nominal, endpoint, 2))
            for h in (7, 30):
                target = arima.target(context, h)
                self.assertEqual(target['steps'], len([s for s in calendar['sessions']
                                 if context['base_session'] < s <= target['target_session']]))

    def test_training_window_not_engine_short_window_and_no_imputation(self):
        packet, calendar = fixture()
        context = arima.prepare(packet, calendar, arima.POLICY, {})
        rows = packet['evidence'][0]['payload']['rows']
        self.assertEqual(context['closes'], [r['close'] for r in rows[-252:]])
        # An older observation cannot influence fitting or its effective input hash.
        audit1, audit2 = {}, {}
        arima.prepare(packet, calendar, arima.POLICY, audit1)
        packet['evidence'][0]['payload']['rows'][0]['close'] *= 10
        arima.prepare(packet, calendar, arima.POLICY, audit2)
        self.assertEqual(audit1['effective_input_sha256'], audit2['effective_input_sha256'])
        for which in ('short', 'gap', 'stale'):
            broken = deepcopy(packet)
            price = broken['evidence'][0]['payload']
            if which == 'short':
                price['rows'] = price['rows'][-251:]
            else:
                price['rows'].pop(-8 if which == 'gap' else -1)
            price['expected_sessions'] = [r['trade_date'] for r in price['rows']]
            with self.subTest(which=which), patch.object(arima, 'fit') as fit:
                result = run(broken, calendar)
                self.assertEqual(result['final_validation']['status'], 'failed')
                self.assertEqual(result['predictions']['1']['reason'], 'validation_failed')
                fit.assert_not_called()

    def test_calendar_provenance_and_schema_no_gold_or_future_vintage(self):
        packet, calendar = fixture()
        for mutation in (lambda v: v.update(gold='UP'), lambda v: v.update(company_code='000660'),
                         lambda v: v.update(available_at=packet['as_of']),
                         lambda v: v.update(available_at='2024-07-01'),
                         lambda v: v['sessions'].append(v['sessions'][-1])):
            broken = deepcopy(calendar)
            mutation(broken)
            with self.subTest(mutation=mutation), patch.object(arima, 'fit') as fit:
                result = run(packet, broken)
                self.assertEqual(result['predictions']['30']['reason'], 'validation_failed')
                fit.assert_not_called()
        self.assertEqual(run(packet, None)['final_validation']['status'], 'failed')
        packet['evidence'][0]['payload']['rows'][-1]['available_at'] = packet['as_of']
        with self.assertRaises(ValueError):
            run(packet, calendar)  # Common packet rejection happens before any condition.

    def test_aicc_selection_excludes_bad_candidates_and_ties_use_simpler_order(self):
        packet, calendar = fixture()
        # Lowest score nonconverged, NaN parameter and raised fit must all be rejected.
        def build(values, *, order, **kwargs):
            p, _, q = order
            self.assertEqual(len(values), 252)
            if (p, q) == (2, 2):
                raise RuntimeError('synthetic candidate failure')
            fitted = fake_fit(0 if (p, q) == (0, 0) else 10, (p, q) != (0, 0),
                             [math.nan] if (p, q) == (0, 2) else None)
            return SimpleNamespace(fit=lambda **kw: fitted)
        with patch('statsmodels.tsa.arima.model.ARIMA', side_effect=build) as constructor:
            result = run(packet, calendar)
        self.assertEqual(constructor.call_count, 9)
        self.assertEqual(result['arima_audit']['selected']['order'], [0, 1, 1])
        self.assertEqual(sum(r['status'] == 'failed' for r in result['arima_audit']['candidates']), 3)
        self.assertEqual(result['accounting']['model_calls'], 0)
        self.assertEqual(result['accounting']['cost_usd'], 0)
        self.assertTrue(all(r['prediction'] == 'NON_UP' and r['expected_return'] == 0
                            for r in result['predictions'].values()))

    def test_all_candidates_fail_stay_in_common_denominator(self):
        packet, calendar = fixture()
        with patch('statsmodels.tsa.arima.model.ARIMA', side_effect=RuntimeError('synthetic failure')) as build:
            result = run(packet, calendar)
        self.assertEqual(build.call_count, 9)
        self.assertEqual(len(result['arima_audit']['candidates']), 9)
        score = score_run(labels(packet), [result], ['arima'])
        for h in ('1', '7', '30'):
            row = score['horizons'][h]['conditions']['arima']
            self.assertEqual((row['n'], row['accuracy_all'], row['coverage']), (1, 0, 0))
            self.assertIsNone(row['mcc_all'])

    def test_missing_long_calendar_keeps_shorter_horizons_and_no_fit_retry(self):
        packet, calendar = fixture()
        calendar['coverage_end'] = '2025-11-20'
        calendar['sessions'] = [s for s in calendar['sessions'] if s <= calendar['coverage_end']]
        with patch.object(arima, 'fit', return_value=fake_fit()) as fit:
            result = run(packet, calendar)
        fit.assert_called_once()
        self.assertIsNone(result['failure'])
        self.assertEqual(result['final_validation']['failed_horizons'], ['30'])
        self.assertEqual(result['predictions']['1']['reason'], 'valid')
        self.assertEqual(result['predictions']['7']['reason'], 'valid')
        score = score_run(labels(packet), [result], ['arima'])
        self.assertEqual(score['horizons']['30']['conditions']['arima']['n'], 1)

    def test_bad_numeric_forecast_fails_only_its_horizon(self):
        packet, calendar = fixture()
        context = arima.prepare(packet, calendar, arima.POLICY, {})
        bad_step = arima.target(context, 7)['steps']
        for value in (float('nan'), float('inf'), -1, 0):
            fitted = fake_fit()
            fitted.forecast = lambda steps: np.full(steps, value if steps == bad_step else 1.01)
            with self.subTest(value=value), patch.object(arima, 'fit', return_value=fitted):
                result = run(packet, calendar)
            self.assertEqual(result['final_validation']['failed_horizons'], ['7'])
            self.assertEqual(result['predictions']['7']['reason'], 'validation_failed')
            self.assertEqual(result['predictions']['1']['prediction'], 'UP')
            json.dumps(result, allow_nan=False)

    def test_policy_cannot_change_silently_and_primary_comparison_accepts_arima(self):
        packet, calendar = fixture()
        policy = dict(arima.POLICY, training_sessions=126)
        with self.assertRaises(ValueError):
            arima.prepare(packet, calendar, policy, {})
        with patch.object(arima, 'fit', return_value=fake_fit()):
            report = c.run_comparison(packet, c.mock_generate, mock=True,
                conditions=['arima', 'hold_price', 'always_up', 'momentum_20'], calendar=calendar)
        score = score_run(labels(packet), report['results'], ['arima', 'hold_price', 'always_up', 'momentum_20'])
        self.assertEqual(score['horizons']['7']['conditions']['arima']['coverage'], 1)
        with self.assertRaises(ValueError):
            c.deterministic_row(packet, 'arima', 7)

    def test_real_statsmodels_fit_synthetic_data_and_common_scorer(self):
        packet, calendar = fixture()
        result = run(packet, calendar)
        self.assertIsNone(result['failure'])
        self.assertEqual(result['final_validation']['status'], 'complete')
        audit = result['arima_audit']
        scores = [r['aicc'] for r in audit['candidates'] if r['status'] == 'valid']
        self.assertEqual(audit['selected']['aicc'], min(scores))
        for h, forecast in result['forecasts'].items():
            self.assertTrue(math.isfinite(forecast['predicted_close']))
            self.assertEqual(result['predictions'][h]['prediction'],
                             'UP' if forecast['predicted_close'] > forecast['base_close'] else 'NON_UP')
        scored = score_run(labels(packet), [result], ['arima'])
        self.assertEqual(scored['horizons']['7']['conditions']['arima']['n'], 1)
        self.assertFalse(scored['final_evaluation_eligible'])

    def test_scorer_rejects_wrong_or_missing_arima_endpoint_metadata(self):
        packet, calendar = fixture()
        with patch.object(arima, 'fit', return_value=fake_fit()):
            result = run(packet, calendar)
        for mutate in (lambda cases: cases[0]['targets']['7'].update(session='2025-11-11'),
                       lambda cases: cases[0].pop('base_session'),
                       lambda cases: cases[0]['targets']['1'].pop('nominal_date')):
            cases = labels(packet)
            mutate(cases)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                score_run(cases, [result], ['arima'])


if __name__ == '__main__':
    unittest.main()
