"""Boundaries of the retrospective adapter and the separated evaluation layers."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from benchmarks import arima, contribution as c
from scripts import compare_frozen_baselines_20261021 as run
from tests.test_arima import fixture, fake_fit


def reconstruction():
    packet, original = fixture()
    packet['limitations'] = ['NOT_EVALUATION_ELIGIBLE', 'VINTAGE_UNVERIFIED',
        'PRICE_AVAILABILITY_UNVERIFIED', 'PRICE_ADJUSTMENT_UNVERIFIED', 'CALENDAR_UNVERIFIED']
    price = packet['evidence'][0]
    price.update(available_at=None, precision='unknown')
    price['payload']['rows'] = price['payload']['rows'][-252:]
    for row in price['payload']['rows']:
        row['available_at'] = None
    price['payload']['expected_sessions'] = [r['trade_date'] for r in price['payload']['rows']]
    calendar = dict(version='maps_calendar_draft_v1', company_code=packet['company_code'],
        available_at=None, historical_version_verified=False, eligible=False,
        derivation='Synthetic reconstruction test', coverage_start=original['coverage_start'],
        coverage_end=original['coverage_end'], sessions=original['sessions'],
        excluded_holidays=['2025-11-04'], limitations=['Synthetic; unavailable vintage'])
    return packet, calendar


def labels(packet, calendar):
    context = run.retrospective_context(packet, calendar, {})
    return [dict(id=packet['id'], company_code=packet['company_code'], as_of=packet['as_of'],
        input_sha256=c.sha(packet), base_session=context['base_session'],
        targets={h:dict(gold='UP', nominal_date=arima.target(context, int(h))['nominal_date'],
            session=arima.target(context, int(h))['target_session'],
            price_return=dict(numerator='1', denominator='100')) for h in run.sf.HORIZONS})]


class FrozenBaselinesTests(unittest.TestCase):
    def test_reconstruction_does_not_certify_or_mutate_inputs(self):
        packet, calendar = reconstruction()
        original = deepcopy((packet, calendar))
        audit = {}
        context = run.retrospective_context(packet, calendar, audit)
        self.assertEqual(audit['unknown_price_availability_rows'], 252)
        self.assertFalse(audit['strict_point_in_time_eligible'])
        self.assertEqual((packet, calendar), original)
        with self.assertRaises(ValueError):
            arima.prepare(packet, calendar, arima.POLICY, {})
        self.assertEqual(arima.target(context, 1)['target_session'], '2025-11-05')

    def test_no_fill_for_missing_history_and_no_gold_in_calendar(self):
        packet, calendar = reconstruction()
        for defect in ('gap', 'gold', 'duplicates'):
            p, cal = deepcopy(packet), deepcopy(calendar)
            if defect == 'gap':
                price = p['evidence'][0]['payload']
                price['rows'].pop(-10)
                price['expected_sessions'] = [r['trade_date'] for r in price['rows']]
            elif defect == 'gold':
                cal['gold'] = 'UP'
            else:
                cal['sessions'].append(cal['sessions'][-1])
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                run.retrospective_context(p, cal, {})

    def test_all_fit_failure_stays_in_denominator_without_fallback(self):
        packet, calendar = reconstruction()
        with patch.object(arima, 'fit', side_effect=ValueError('All nine candidates failed')) as fitted:
            result = run.baseline_record(packet, calendar, 'arima')
        fitted.assert_called_once()
        scores = run.layer_scores(labels(packet, calendar), [result], ['arima'])
        for h in run.sf.HORIZONS:
            self.assertEqual(result['predictions'][h]['reason'], 'generation_failed')
            self.assertEqual(scores['arima'][h]['direction']['n'], 1)
            self.assertEqual(scores['arima'][h]['direction']['coverage'], 0)

    def test_single_fit_shared_targets_and_wrong_scoring_date_rejected(self):
        packet, calendar = reconstruction()
        with patch.object(arima, 'fit', return_value=fake_fit()) as fitted:
            result = run.baseline_record(packet, calendar, 'arima')
        fitted.assert_called_once()
        cases = labels(packet, calendar)
        score = run.layer_scores(cases, [result], ['arima'])
        self.assertEqual(score['arima']['7']['direction']['correct_n'], 0)
        self.assertEqual(score['arima']['7']['magnitude']['mae_percentage_points'], 1)
        cases[0]['targets']['7']['session'] = '2025-11-11'
        with self.assertRaises(ValueError):
            run.layer_scores(cases, [result], ['arima'])

    def test_direction_only_baseline_has_no_invented_magnitude(self):
        packet, calendar = reconstruction()
        records = [run.baseline_record(packet, calendar, name) for name in ('always_up', 'momentum_20')]
        scores = run.layer_scores(labels(packet, calendar), records, ['always_up', 'momentum_20'])
        for condition in scores:
            self.assertEqual(scores[condition]['7']['direction']['coverage'], 1)
            self.assertEqual(scores[condition]['7']['magnitude']['status'], 'not_applicable')
            self.assertIsNone(scores[condition]['7']['magnitude']['mae_percentage_points'])

    def test_initial_zero_abstention_and_invalid_numbers_are_distinct(self):
        record = dict(case_id='test', condition='single_llm', original_input_sha256='a'*64,
            calls=[dict(phase='final', response=dict(finish_reason='stop', refusal=None,
                content=json.dumps(dict(d1=dict(scale_multiple=0), d7=dict(scale_multiple=None),
                                        d30=dict(scale_multiple='bad')))))],
            report=dict(context=dict(magnitude_reference={h:dict(std_return_pct=2) for h in run.sf.HORIZONS})))
        rows = run.initial_record(record)['predictions']
        self.assertEqual((rows['1']['prediction'], rows['1']['expected_return_pct']), ('NON_UP', 0))
        self.assertEqual(rows['7']['reason'], 'abstained')
        self.assertEqual(rows['30']['reason'], 'malformed_report')


if __name__ == '__main__':
    unittest.main()
