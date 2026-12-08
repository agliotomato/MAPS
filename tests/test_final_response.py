"""Common evaluation outcomes and failure injection; no model or network calls."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from benchmarks import contribution as c
from benchmarks.score_forecasts import score_run


def final_value():
    return {'predictions': {str(h): dict(direction='UP', source_ids=['disclosure-1'], selected_hypotheses=[],
        observation='합성 공시의 관측 내용이다.', hypothesis='공시의 수요 가정이 실현된다면 상승 가설을 검토한다.',
        counter_condition='주문이 취소된다면 상승 가설이 약화된다.', limitations='실제 주가 예측력은 검증하지 않았다.')
        for h in c.HORIZONS}}


class FinalResponseTests(unittest.TestCase):
    def setUp(self):
        self.packet = json.loads((c.ROOT/'benchmarks/contribution_fixture.json').read_text(encoding='utf-8'))

    def run_final(self, value, condition='single_llm'):
        raw = value if isinstance(value, str) else c.canonical(value)

        def generate(request):
            if request['response_format']['json_schema']['name'] == 'final':
                return dict(content=raw, finish_reason='stop', usage=None)
            return c.mock_generate(request)

        return c.run_condition(self.packet, condition, generate, mock=True)

    def score(self, result):
        case = dict(id=self.packet['id'], company_code=self.packet['company_code'], as_of=self.packet['as_of'],
                    input_sha256=c.sha(self.packet), targets={str(h): {'gold': 'UP'} for h in c.HORIZONS})
        return score_run([case], [result], [result['condition']])

    def test_one_malformed_horizon_preserves_other_predictions_and_denominators(self):
        value = final_value()
        value['predictions']['7']['direction'] = 'Neutral'
        result = self.run_final(value)
        self.assertEqual(result['raw_final'], c.canonical(value))
        self.assertEqual(result['final_validation']['status'], 'partial_failure')
        self.assertEqual(result['final_validation']['failed_horizons'], ['7'])
        self.assertIsNone(result['failure'])
        self.assertEqual(set(result['final']['predictions']), {'1', '30'})
        scores = self.score(result)
        for h in ('1', '7', '30'):
            metrics = scores['horizons'][h]['conditions']['single_llm']
            self.assertEqual(metrics['n'], 1)
            self.assertEqual(metrics['coverage'], 0 if h == '7' else 1)
            self.assertEqual(metrics['accuracy_all'], 0 if h == '7' else 1)
        self.assertEqual(result['predictions']['7']['reason'], 'malformed_report')

    def test_missing_period_is_local_but_ambiguous_envelope_fails_all(self):
        missing = final_value()
        missing['predictions'].pop('7')
        result = self.run_final(missing)
        self.assertEqual(result['final_validation']['failed_horizons'], ['7'])
        extra = final_value()
        extra['predictions']['14'] = extra['predictions']['7']
        duplicate = c.canonical(final_value()).replace('"direction":"UP"', '"direction":"UP","direction":"NON_UP"', 1)
        invalid = [extra, '{}', '[]', '{"predictions":', duplicate,
                   '{"predictions":{"7":NaN}}', '```json\n' + c.canonical(final_value()) + '\n```']
        for raw in invalid:
            with self.subTest(raw=str(raw)[:50]):
                failed = self.run_final(raw)
                self.assertEqual(failed['final_validation']['status'], 'failed')
                self.assertIsNotNone(failed['failure'])
                self.assertEqual({p['reason'] for p in failed['predictions'].values()}, {'malformed_report'})
                self.score(failed)

    def test_schema_semantic_and_abstention_states_are_distinct(self):
        mutations = [({'source_ids': 'disclosure-1'}, 'malformed_report'),
                     ({'source_ids': [42]}, 'malformed_report'),
                     ({'unexpected': True}, 'malformed_report'),
                     ({'source_ids': ['unknown']}, 'validation_failed'),
                     ({'source_ids': []}, 'validation_failed'),
                     ({'selected_hypotheses': ['news:d7']}, 'validation_failed'),
                     ({'limitations': '/'}, 'validation_failed'),
                     ({'observation': '   '}, 'validation_failed'),
                     ({'direction': 'ABSTAIN', 'source_ids': []}, 'abstained'),
                     ({'direction': 'ABSTAIN', 'limitations': '없음'}, 'validation_failed')]
        for changes, reason in mutations:
            with self.subTest(changes=changes):
                value = final_value()
                value['predictions']['7'].update(changes)
                result = self.run_final(value)
                self.assertEqual(result['predictions']['7']['reason'], reason)
                self.assertEqual(result['predictions']['1']['prediction'], 'UP')
                self.assertIsNone(result['failure'])
                self.score(result)

    def test_same_final_contract_applies_to_single_generic_and_specialist(self):
        value = final_value()
        value['predictions']['7']['source_ids'] = ['unknown']
        results = [self.run_final(value, condition) for condition in ('single_llm', 'generic_panel', 'specialist_panel')]
        self.assertEqual([len(r['calls']) for r in results], [1, 5, 5])
        for result in results:
            self.assertEqual(result['predictions'], results[0]['predictions'])
            self.assertEqual(result['final_validation'], results[0]['final_validation'])
            self.assertEqual(result['retry_policy']['max_retries'], 0)
            self.assertTrue(all(call['attempt'] == 1 for call in result['calls']))
            self.score(result)

    def test_binding_is_audited_without_rewriting_direction_or_prose(self):
        value = final_value()
        notes = [dict(role='semiconductor', analysis={f'd{h}': dict(primary_evidence_id='tech-1',
            supporting_evidence_ids=[], direction='Bullish', mechanism='수요가 실현된다면 상승을 가정한다.',
            counter_condition='주문이 취소된다면 상승 가설이 약화된다.', missing='실제 예측력은 검증하지 않았다.')
            for h in c.HORIZONS})]
        for h, row in value['predictions'].items():
            row['source_ids'] = []
            row['selected_hypotheses'] = [f'semiconductor:d{h}']*2
        original = deepcopy(value)
        result = c.normalize_final(c.canonical(value), {s['id'] for s in self.packet['evidence']}, notes, self.packet)
        self.assertEqual(result['final_validation']['status'], 'complete')
        self.assertEqual(len(result['binding_adjustments']), 3)
        for h, row in result['final']['predictions'].items():
            self.assertEqual(row['source_ids'], ['tech-1'])
            for field in ('direction', 'observation', 'hypothesis', 'counter_condition', 'limitations'):
                self.assertEqual(row[field], value['predictions'][h][field])
        self.assertEqual(value, original)

    def test_grounding_rejection_and_excluded_hypotheses_remain_local(self):
        value = final_value()
        value['predictions']['7']['source_ids'] = ['price-1']
        result = self.run_final(value)
        self.assertEqual(result['final_validation']['failed_horizons'], ['7'])
        self.assertIn('price_only_forward_horizon_not_established', result['final_validation']['errors']['7'][0])
        # A structurally bound hypothesis carrying a rejected limitation is not selectable.
        notes = [dict(role='semiconductor', analysis={f'd{h}': dict(primary_evidence_id='tech-1',
            supporting_evidence_ids=[], direction='Bullish', mechanism='수요가 실현된다면 상승을 가정한다.',
            counter_condition='주문이 취소된다면 상승 가설이 약화된다.', missing='/') for h in c.HORIZONS})]
        value = final_value()
        value['predictions']['7'].update(source_ids=['tech-1'], selected_hypotheses=['semiconductor:d7'])
        result = c.normalize_final(c.canonical(value), {s['id'] for s in self.packet['evidence']}, notes, self.packet)
        self.assertEqual(result['final_validation']['failed_horizons'], ['7'])
        self.assertIn('semiconductor:d7:unspecified_limitations', result['final_validation']['errors']['7'][0])

    def test_transport_failure_refusal_and_truncation_never_salvage_or_retry(self):
        raw = c.canonical(final_value())
        responses = [dict(content=raw, finish_reason='length'), dict(content=raw, finish_reason='stop', refusal='refused'),
                     dict(content='', finish_reason='stop'), dict(content=None, finish_reason='stop'), [], None]
        for response in responses:
            with self.subTest(response=response):
                generate = Mock(return_value=response)
                result = c.run_condition(self.packet, 'single_llm', generate)  # Fake transport; no real API.
                generate.assert_called_once()
                self.assertEqual({r['reason'] for r in result['predictions'].values()}, {'generation_failed'})
                self.assertEqual(result['calls'][0]['response'], response)
                self.assertIsNone(result['accounting']['cost_usd'])
                self.assertFalse(result['retry_policy']['transport_retries_verified'])
                if isinstance(response, dict):
                    self.assertEqual(result['raw_final'], response.get('content'))
                self.score(result)
        generate = Mock(side_effect=TimeoutError('synthetic timeout'))
        result = c.run_condition(self.packet, 'single_llm', generate, mock=True)
        generate.assert_called_once()
        self.assertEqual(result['failure'], 'TimeoutError')
        self.assertEqual(result['accounting']['model_calls'], 0)

    def test_initial_analysis_failure_stops_panel_and_preserves_successful_prefix(self):
        calls = []

        def generate(request):
            calls.append(request['response_format']['json_schema']['name'])
            if len(calls) == 2:
                return dict(content='{}', finish_reason='stop', usage={'total_tokens': 2}, cost_usd=.001)
            return c.mock_generate(request)

        result = c.run_condition(self.packet, 'specialist_panel', generate, mock=True)
        self.assertEqual(calls, ['analysis_news', 'analysis_economy'])
        self.assertEqual(len(result['analyses']), 1)
        self.assertEqual(result['calls'][1]['response']['content'], '{}')
        self.assertEqual(result['calls'][1]['validation']['reason'], 'malformed_report')
        self.assertIsNone(result['raw_final'])
        self.assertEqual({r['reason'] for r in result['predictions'].values()}, {'malformed_report'})
        self.score(result)

    def test_retry_configuration_cannot_silently_change_frozen_policy(self):
        protocol = json.loads(c.PROTOCOL.read_text(encoding='utf-8'))
        with TemporaryDirectory() as folder:
            path = Path(folder)/'protocol.json'
            for retries, version, error in [(1, c.FINAL_POLICY, 'zero retries'), (0, 'unknown', 'policy version')]:
                protocol['generation']['retries'] = retries
                protocol['final_response_policy']['version'] = version
                path.write_text(json.dumps(protocol), encoding='utf-8')
                generate = Mock()
                with patch.object(c, 'PROTOCOL', path), self.assertRaisesRegex(ValueError, error):
                    c.run_condition(self.packet, 'single_llm', generate, mock=True)
                generate.assert_not_called()

    def test_computed_forecasts_use_same_period_failure_boundary_and_finite_sign_check(self):
        actual = c.deterministic_row

        def fail(packet, condition, h):
            if h == 7:
                raise ValueError('synthetic missing history')
            return actual(packet, condition, h)

        with patch.object(c, 'deterministic_row', side_effect=fail):
            result = c.run_condition(self.packet, 'hold_price', Mock(), mock=True)
        self.assertEqual(result['final_validation']['failed_horizons'], ['7'])
        self.assertEqual(result['predictions']['7']['reason'], 'generation_failed')
        self.assertEqual(result['predictions']['1']['prediction'], 'NON_UP')
        self.assertEqual(len(result['calls']), 0)
        self.score(result)
        for expected in (float('nan'), float('inf'), True, .2, None):
            with self.subTest(expected=expected):
                with patch.object(c, 'deterministic_row', return_value=(
                        dict(prediction='NON_UP', reason='valid', expected_return=expected), None)):
                    result = c.run_condition(self.packet, 'hold_price', Mock(), mock=True)
                self.assertEqual({p['reason'] for p in result['predictions'].values()}, {'validation_failed'})
                self.score(result)

    def test_scoring_rejects_status_trace_disagreement_and_keeps_legacy_compatibility(self):
        value = final_value()
        value['predictions'].pop('7')
        result = self.run_final(value)
        for key, replacement in [('status', 'complete'), ('failed_horizons', []), ('errors', {}),
                                  ('policy_version', 'unknown')]:
            changed = deepcopy(result)
            changed['final_validation'][key] = replacement
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.score(changed)
        legacy = deepcopy(result)
        legacy.pop('final_validation')
        self.score(legacy)  # Historical normalized records are not silently relabeled or overwritten.


if __name__ == '__main__':
    unittest.main()
