"""Real SDK plus MockTransport: zero external calls and no paid model execution."""
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from benchmarks import contribution as c
from benchmarks.request_runner import RequestRunner, PRICING, mock_response, reservation, run_packets, usage_cost
from benchmarks.score_forecasts import score_run


class RequestRunnerTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.packet = json.loads((c.ROOT/'benchmarks/contribution_fixture.json').read_text(encoding='utf-8'))
        self.sent = []
        self.counter = 0

    def runner(self, *, handler=None, **limits):
        self.counter += 1
        def receive(request):
            self.sent.append(request)
            return (handler or mock_response)(request)
        runner = RequestRunner(Path(self.folder.name)/str(self.counter),
            max_requests=limits.pop('max_requests', 11), max_cost_usd=limits.pop('max_cost_usd', '1'),
            opening_accounted_usd=limits.pop('opening_accounted_usd', '0'), mock_handler=receive, **limits)
        self.addCleanup(runner.close)
        return runner

    def request(self):
        requests = []
        c.run_condition(self.packet, 'single_llm', lambda r: requests.append(r) or c.mock_generate(r), mock=True)
        return requests[0]

    def score(self, results):
        case = dict(id=self.packet['id'], company_code=self.packet['company_code'], as_of=self.packet['as_of'],
            input_sha256=c.sha(self.packet), targets={str(h): {'gold': 'UP'} for h in c.HORIZONS})
        return score_run([case], results, [r['condition'] for r in results])

    def test_same_sdk_path_full_panels_and_durable_reservation_before_each_send(self):
        def handler(request):
            event = json.loads((runner.output/'requests.jsonl').read_text(encoding='utf-8').splitlines()[-1])
            self.assertEqual(event['event'], 'reserved')
            wire = json.loads(request.content)
            self.assertEqual((wire['n'], wire['stream'], wire['store'], wire['service_tier']), (1, False, False, 'default'))
            self.assertEqual(request.headers['x-stainless-retry-count'], '0')
            return mock_response(request)
        runner = self.runner(handler=handler)
        results = run_packets([self.packet], runner, conditions=['single_llm', 'generic_panel', 'specialist_panel'])
        self.assertEqual(len(self.sent), 11)
        self.assertEqual(runner.snapshot()['known_usage_cost_usd'], '0.002145')
        self.assertEqual(runner.snapshot()['actual_api_calls'], 0)
        self.assertTrue(all(r['retry_policy']['transport_retries_verified'] for r in results))
        self.assertEqual(sum(r['accounting']['simulated_http_attempts'] for r in results), 11)
        self.assertEqual(sum(r['accounting']['model_calls'] for r in results), 0)
        self.assertFalse(any(r['failure'] for r in results))
        journal = (runner.output/'requests.jsonl').read_text(encoding='utf-8')
        self.assertNotIn('Bearer ', journal)
        self.assertNotIn('mock-no-credentials', journal)
        self.assertIn('provider_response_text', journal)

    def test_request_cap_is_shared_across_conditions_and_blocked_is_not_a_call(self):
        runner = self.runner(max_requests=2)
        first = c.run_condition(self.packet, 'specialist_panel', runner, mock=True)
        second = c.run_condition(self.packet, 'single_llm', runner, mock=True)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(first['accounting']['callback_attempts'], 3)
        self.assertEqual(first['accounting']['simulated_http_attempts'], 2)
        self.assertEqual(second['accounting']['simulated_http_attempts'], 0)
        self.assertEqual(second['accounting']['blocked_requests'], 1)
        self.assertEqual(runner.snapshot()['blocked_requests'], 2)
        scores = self.score([first, second])
        for condition in ('specialist_panel', 'single_llm'):
            row = scores['horizons']['7']['conditions'][condition]
            self.assertEqual((row['n'], row['accuracy_all'], row['coverage']), (1, 0, 0))
            self.assertIsNone(row['mcc_all'])

    def test_money_cap_before_send_boundary_and_opening_balance(self):
        request = self.request()
        self.assertEqual(reservation(10000), Decimal('0.0252'))
        runner = self.runner(max_cost_usd='0.0252')
        self.assertTrue(runner(request)['transport']['attempted'])
        self.assertFalse(runner(request)['transport']['attempted'])
        self.assertEqual(len(self.sent), 1)
        too_small = self.runner(max_cost_usd='0.025199999')
        self.assertEqual(too_small(request)['transport']['blocked_reason'], 'cost_cap')
        prior = self.runner(max_cost_usd='0.5', opening_accounted_usd='0.48615315')
        self.assertFalse(prior(request)['transport']['attempted'])
        self.assertEqual(prior.snapshot()['opening_accounted_usd'], '0.48615315')
        self.assertEqual(len(self.sent), 1)

    def test_timeouts_and_retryable_statuses_make_one_http_attempt_and_hold_reserve(self):
        request = self.request()
        for scenario in ('timeout', '429', '500'):
            with self.subTest(scenario=scenario):
                before = len(self.sent)
                runner = self.runner(handler=lambda req: mock_response(req, scenario=scenario))
                response = runner(request)
                self.assertTrue(response['transport']['attempted'])
                self.assertIsNone(response['cost_usd'])
                self.assertEqual(runner.snapshot()['unknown_reserved_usd'], '0.0252')
                self.assertEqual(runner.snapshot()['halted_reason'], 'unknown_cost')
                self.assertFalse(runner(request)['transport']['attempted'])
                self.assertEqual(len(self.sent) - before, 1)

    def test_redirect_and_connection_failure_are_not_followed_or_retried(self):
        request = self.request()
        def connection(req):
            raise httpx.ConnectError('synthetic connection error', request=req)
        for handler in (connection, lambda req: httpx.Response(307, headers={'location': 'https://other.invalid/'})):
            before = len(self.sent)
            runner = self.runner(handler=handler)
            self.assertIsNone(runner(request)['finish_reason'])
            self.assertEqual(len(self.sent) - before, 1)
            self.assertEqual(runner.unknown, 1)

    def test_missing_usage_keeps_raw_response_and_stops_later_requests(self):
        runner = self.runner(handler=lambda req: mock_response(req, scenario='missing_usage'))
        result = c.run_condition(self.packet, 'single_llm', runner, mock=True)
        self.assertIsNone(result['failure'])  # Valid abstention independent of missing cost receipt.
        self.assertIsNotNone(result['raw_final'])
        self.assertIsNone(result['calls'][0]['response']['cost_usd'])
        self.assertEqual(runner.snapshot()['unknown_cost_requests'], 1)
        self.assertEqual(runner.snapshot()['actual_api_cost_usd'], '0')  # Entire run is simulated.
        c.run_condition(self.packet, 'generic_panel', runner, mock=True)
        self.assertEqual(len(self.sent), 1)

    def test_malformed_truncated_and_refused_responses_are_billed_once_not_retried(self):
        for scenario in ('bad_json', 'length', 'refusal'):
            def handler(req):
                body = json.loads(mock_response(req).content)
                choice = body['choices'][0]
                if scenario == 'bad_json':
                    choice['message']['content'] = '{broken'
                elif scenario == 'length':
                    choice['finish_reason'] = 'length'
                else:
                    choice['message']['refusal'] = 'synthetic refusal'
                return httpx.Response(200, json=body)
            with self.subTest(scenario=scenario):
                before = len(self.sent)
                runner = self.runner(handler=handler)
                result = c.run_condition(self.packet, 'single_llm', runner, mock=True)
                self.assertIsNotNone(result['failure'])
                self.assertEqual(len(self.sent) - before, 1)
                self.assertEqual(runner.known, Decimal('0.000195'))
                self.assertEqual(runner.unknown, 0)
                self.assertIsNotNone(result['raw_final'])

    def test_usage_math_cache_and_invalid_receipts(self):
        usage = dict(prompt_tokens=1000, completion_tokens=100, total_tokens=1100,
                     prompt_tokens_details={'cached_tokens': 200})
        self.assertEqual(usage_cost(usage, 10000), Decimal('0.000195'))
        del usage['prompt_tokens_details']
        self.assertEqual(usage_cost(usage, 10000), Decimal('0.00021'))
        for change in (dict(prompt_tokens=True), dict(completion_tokens=-1), dict(total_tokens=1200),
                       dict(prompt_tokens_details={'cached_tokens': 1001}), dict(completion_tokens=10001)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                usage_cost(dict(usage, **change), 10000)

    def test_unknown_envelope_and_wrong_model_never_claim_zero_cost(self):
        def wrong_model(req):
            body = json.loads(mock_response(req).content)
            body['model'] = 'different-model'
            return httpx.Response(200, json=body)
        for handler in (wrong_model, lambda req: httpx.Response(200, text='not-json')):
            runner = self.runner(handler=handler)
            response = runner(self.request())
            self.assertIsNone(response['cost_usd'])
            self.assertEqual(runner.held, Decimal('0.0252'))
            self.assertIn('provider_response_text', response)

    def test_request_overrides_block_before_http_and_retry_settings_cannot_change(self):
        runner = self.runner()
        for change in (dict(max_tokens=10001), dict(max_tokens=True), dict(model='other'),
                       dict(n=2), dict(stream=True), dict(temperature=.8), dict(tools=[])):
            response = runner(dict(self.request(), **change))
            self.assertFalse(response['transport']['attempted'])
        runner.client.max_retries = 2
        self.assertFalse(runner(self.request())['transport']['attempted'])
        runner.client.max_retries = 0
        runner.client._client.follow_redirects = True
        self.assertFalse(runner(self.request())['transport']['attempted'])
        self.assertEqual(self.sent, [])

    def test_invalid_limits_live_gate_and_output_reuse_fail_before_http(self):
        for kwargs in (dict(max_requests=0), dict(max_requests=True), dict(max_cost_usd='NaN'),
                       dict(max_cost_usd='-1'), dict(max_cost_usd='oops'), dict(opening_accounted_usd='2'),
                       dict(timeout_seconds=float('inf'))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.runner(**kwargs)
        path = Path(self.folder.name)/'live'
        with patch.dict('os.environ', {'OPENAI_API_KEY': 'not-a-real-key'}), self.assertRaisesRegex(ValueError, 'disabled'):
            RequestRunner(path, max_requests=1, max_cost_usd='1', opening_accounted_usd='0')
        self.assertFalse(path.exists())
        runner = self.runner()
        with self.assertRaises(FileExistsError):
            RequestRunner(runner.output, max_requests=1, max_cost_usd='1', opening_accounted_usd='0', mock_handler=mock_response)
        self.assertEqual(self.sent, [])

    def test_persistence_failure_prevents_send_and_does_not_trigger_retry(self):
        runner = self.runner()
        with patch('benchmarks.request_runner.os.fsync', side_effect=OSError('synthetic disk failure')):
            response = runner(self.request())
        self.assertFalse(response['transport']['attempted'])
        self.assertEqual(runner.halted, 'journal_write_failed')
        self.assertEqual(runner.blocked, 1)
        self.assertEqual(self.sent, [])
        self.assertFalse(runner(self.request())['transport']['attempted'])

    def test_batch_duplicate_offsets_rejected_and_shared_state_survives_next_case(self):
        runner = self.runner(max_requests=1)
        duplicate = deepcopy(self.packet)
        duplicate.update(id='duplicate-offset', as_of='2026-04-01T09:00:00+09:00')
        with self.assertRaises(ValueError):
            run_packets([self.packet, duplicate], runner, conditions=['single_llm'])
        self.assertEqual(self.sent, [])
        second = deepcopy(self.packet)
        second.update(id='next-day', as_of='2026-04-02T09:00:00+09:00')
        results = run_packets([self.packet, second], runner, conditions=['single_llm'])
        self.assertEqual(len(results), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertIsNotNone(results[1]['failure'])


if __name__ == '__main__':
    unittest.main()
