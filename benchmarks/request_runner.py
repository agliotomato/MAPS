"""Serial bounded OpenAI transport. Mock HTTP uses the same SDK path, without a network.

One new output directory per run, durable reservation before sending, no resume/replay.
The cap covers this runner's declared ledger, not unrelated account activity or tax.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path
import threading

import httpx
import openai
from openai import OpenAI, APIStatusError

from benchmarks import contribution as c

VERSION = 'maps_request_runner_v1'
PRICING = dict(model='gpt-4o-mini-2024-07-18', input_per_million='0.15',
    cached_input_per_million='0.075', output_per_million='0.60', context_window=128000,
    max_output_tokens=16384, checked_on='2026-10-16', service_tier='default',
    source='https://developers.openai.com/api/docs/models/gpt-4o-mini')
PRICING_4O = dict(PRICING, model='gpt-4o-2024-08-06', input_per_million='2.50',
    cached_input_per_million='1.25', output_per_million='10.00', checked_on='2026-10-19',
    source='https://developers.openai.com/api/docs/models/gpt-4o')


def money(value):
    if not isinstance(value, str):
        raise ValueError('USD limits must be explicit decimal strings')
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError('Invalid decimal USD limit') from exc
    if not amount.is_finite() or amount < 0:
        raise ValueError('USD limits must be finite and nonnegative')
    return amount


def reservation(output_tokens, pricing=PRICING):
    # Never treat a local prompt-token estimate as an enforceable provider input cap.
    return (Decimal(pricing['context_window']) * money(pricing['input_per_million'])
            + Decimal(output_tokens) * money(pricing['output_per_million'])) / 1000000


def usage_cost(usage, output_limit, pricing=PRICING):
    if not isinstance(usage, dict):
        raise ValueError('Missing usage receipt')
    prompt, completion, total = (usage.get(k) for k in ('prompt_tokens', 'completion_tokens', 'total_tokens'))
    if any(type(x) is not int or x < 0 for x in (prompt, completion, total)):
        raise ValueError('Usage counts must be nonnegative integers')
    if prompt > pricing['context_window'] or completion > output_limit or total != prompt + completion:
        raise ValueError('Usage contradicts the request/model bound')
    details = usage.get('prompt_tokens_details')
    cached = details.get('cached_tokens') if isinstance(details, dict) else None
    if cached is None:
        # Unknown cache discount: full input rate is a conservative estimate, not a zero charge.
        cached = 0
    if type(cached) is not int or not 0 <= cached <= prompt:
        raise ValueError('Invalid cached-token receipt')
    return (Decimal(prompt - cached) * money(pricing['input_per_million'])
            + Decimal(cached) * money(pricing['cached_input_per_million'])
            + Decimal(completion) * money(pricing['output_per_million'])) / 1000000


class RequestRunner:
    def __init__(self, output, *, max_requests, max_cost_usd, opening_accounted_usd,
                 timeout_seconds=60, mock_handler=None, protocol_path=None):
        if type(max_requests) is not int or max_requests < 1:
            raise ValueError('Positive integer request cap required')
        if type(timeout_seconds) not in (int, float) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError('Positive finite timeout required')
        self.cap, self.opening = money(max_cost_usd), money(opening_accounted_usd)
        if self.cap <= 0 or self.opening > self.cap:
            raise ValueError('Opening accounted balance exceeds the positive cap')
        self.protocol_bytes = Path(protocol_path or c.PROTOCOL).read_bytes()
        self.protocol = json.loads(self.protocol_bytes)
        self.settings = self.protocol['generation']
        self.pricing = {p['model']: p for p in (PRICING, PRICING_4O)}.get(self.settings['model_snapshot'])
        if (self.pricing is None or type(self.settings['retries']) is not int
                or self.settings['retries'] != 0):
            raise ValueError('Unsupported model or retry policy')
        self.mock = mock_handler is not None
        # Existing evaluation gates remain closed. Building a transport does not release data or funds.
        if not self.mock and (self.protocol.get('execution_enabled') is not True
                or self.protocol['cases']['eligible_packets'] != self.protocol['cases']['company_date_packets']
                or self.settings.get('monetary_budget') is None):
            raise ValueError('Live evaluation is disabled: eligible inputs, model and budget must be frozen first')
        if not self.mock and self.cap > money(str(self.settings['monetary_budget'])):
            raise ValueError('Requested cap exceeds frozen protocol monetary budget')
        if not self.mock and not os.environ.get('OPENAI_API_KEY'):
            raise ValueError('OPENAI_API_KEY is required for live transport')
        self.max_requests = max_requests
        self.sent, self.blocked, self.unknown = 0, 0, 0
        self.known, self.held = Decimal(0), Decimal(0)
        self.halted, self.closed = None, False
        self.lock = threading.Lock()
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=False)
        self.journal = (self.output/'requests.jsonl').open('x', encoding='utf-8')
        transport = httpx.MockTransport(mock_handler) if self.mock else httpx.HTTPTransport(retries=0, trust_env=False)
        self.client = OpenAI(api_key='mock-no-credentials' if self.mock else os.environ['OPENAI_API_KEY'],
            base_url='https://api.openai.com/v1', max_retries=0, timeout=timeout_seconds,
            http_client=httpx.Client(transport=transport, follow_redirects=False, trust_env=False,
                                     timeout=timeout_seconds))
        self._append(dict(event='run_started', policy_version=VERSION, pricing=self.pricing,
            mode='mock_http' if self.mock else 'live', max_requests=max_requests,
            max_cost_usd=str(self.cap), opening_accounted_usd=str(self.opening), timeout_seconds=timeout_seconds,
            sdk_max_retries=0, http_retries=0, follow_redirects=False,
            runtime=dict(openai=openai.__version__, httpx=httpx.__version__),
            code_sha256={str(p.relative_to(c.ROOT)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in (Path(__file__), c.ROOT/'benchmarks/contribution.py',
                                   c.ROOT/'benchmarks/score_forecasts.py', c.ROOT/'benchmarks/arima.py')},
            protocol_sha256=hashlib.sha256(self.protocol_bytes).hexdigest()))
        (self.output/'protocol.json').write_bytes(self.protocol_bytes)

    def _append(self, event):
        event = dict(event, recorded_at=datetime.now(timezone.utc).isoformat())
        try:
            self.journal.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + '\n')
            self.journal.flush()
            os.fsync(self.journal.fileno())
        except Exception:
            self.halted = 'journal_write_failed'
            raise

    def snapshot(self):
        return dict(policy_version=VERSION, mode='mock_http' if self.mock else 'live',
            attempted_requests=self.sent, blocked_requests=self.blocked, max_requests=self.max_requests,
            reused_requests=0, unknown_cost_requests=self.unknown, opening_accounted_usd=str(self.opening),
            known_usage_cost_usd=str(self.known), unknown_reserved_usd=str(self.held),
            accounted_usd=str(self.opening + self.known + self.held), max_cost_usd=str(self.cap),
            remaining_usd=str(self.cap - self.opening - self.known - self.held), halted_reason=self.halted,
            actual_api_calls=0 if self.mock else self.sent,
            actual_api_cost_usd='0' if self.mock else (str(self.known) if self.unknown == 0 else None),
            cost_basis='usage_times_frozen_rates_not_provider_invoice', final_evaluation_eligible=False)

    def _response(self, *, attempted, reason=None, **fields):
        return dict(content=None, finish_reason=None, usage=None, cost_usd=0 if not attempted else None,
            reused=False, transport=dict(policy_version=VERSION, mode='mock_http' if self.mock else 'live',
                attempted=attempted, blocked_reason=reason, retries_verified=True,
                sdk_max_retries=0, http_retries=0, request_number=self.sent if attempted else None), **fields)

    def _preflight(self, request):
        if self.halted:
            raise ValueError('runner_halted:' + self.halted)
        if self.sent >= self.max_requests:
            raise ValueError('request_cap')
        if (self.client.max_retries != 0 or self.client.base_url != httpx.URL('https://api.openai.com/v1/')
                or self.client._client.follow_redirects):
            raise ValueError('transport_configuration_changed')
        fields = {'model', 'temperature', 'seed', 'max_tokens', 'messages', 'response_format'}
        if not isinstance(request, dict) or set(request) != fields:
            raise ValueError('Only the frozen text-only single-choice request is supported')
        if (request['model'] != self.pricing['model'] or request['temperature'] != self.settings['temperature']
                or request['seed'] != self.settings['seed']):
            raise ValueError('Frozen generation settings differ')
        fmt = request['response_format']
        if not isinstance(fmt, dict) or fmt.get('type') != 'json_schema':
            raise ValueError('Strict JSON schema required')
        spec = fmt.get('json_schema', {})
        phase = spec.get('name')
        allowed_phases = ('final', *('analysis_' + role for role in c.ROLES))
        if type(self.settings.get('semantic_repair_attempts')) is int and self.settings['semantic_repair_attempts'] == 1:
            allowed_phases += ('final_semantic_repair',)
        if spec.get('strict') is not True or phase not in allowed_phases:
            raise ValueError('Unknown phase or non-strict response schema')
        limit = self.settings['final_token_limit' if phase.startswith('final') else 'initial_token_limit']
        tokens = request['max_tokens']
        if type(tokens) is not int or not 1 <= tokens <= min(limit, self.pricing['max_output_tokens']):
            raise ValueError('Output token cap violated')
        messages = request['messages']
        if (not isinstance(messages, list) or len(messages) != 2
                or any(not isinstance(m, dict) or set(m) != {'role', 'content'} or m['role'] != role
                       or not isinstance(m['content'], str) for m, role in zip(messages, ('system', 'user')))):
            raise ValueError('Only two text messages allowed; no tools, images, audio or streaming')
        json.dumps(request, allow_nan=False)
        amount = reservation(tokens, self.pricing)
        if self.opening + self.known + self.held + amount > self.cap:
            raise ValueError('cost_cap')
        return amount

    def __call__(self, request):
        if self.closed:
            raise RuntimeError('Runner is closed; no implicit resume')
        # ponytail: serial ownership; add a shared transactional ledger only if parallel runs are needed.
        with self.lock:
            try:
                amount = self._preflight(request)
            except (ValueError, TypeError, KeyError) as exc:
                self.blocked += 1
                response = self._response(attempted=False, reason=str(exc))
                if self.halted != 'journal_write_failed':
                    self._append(dict(event='blocked', request_sha256=c.sha(request), response=response))
                return response
            wire = dict(deepcopy(request), n=1, stream=False, store=False, service_tier='default')
            self.held += amount
            try:
                self._append(dict(event='reserved', request_number=self.sent + 1, request=request,
                    request_sha256=c.sha(request), wire_request=wire, wire_sha256=c.sha(wire), reserved_usd=str(amount)))
            except Exception:
                # No network operation occurs if the reservation cannot be persisted.
                self.blocked += 1
                response = self._response(attempted=False, reason='journal_write_failed')
                return response
            self.sent += 1
            response = self._response(attempted=True)
            cost = None
            try:
                raw = self.client.chat.completions.with_raw_response.create(**wire)
                response.update(provider_response_text=raw.text, http_status=raw.status_code,
                                provider_request_id=raw.headers.get('x-request-id'))
                body = c.decode_json(raw.text)
                response['usage'] = body.get('usage')
                if body.get('model') != self.pricing['model'] or body.get('service_tier', 'default') != 'default':
                    raise ValueError('Unexpected response model or service tier; pricing is not established')
                try:
                    cost = usage_cost(body.get('usage'), request['max_tokens'], self.pricing)
                except ValueError as exc:
                    response['usage_error'] = str(exc)
                choices = body.get('choices')
                if not isinstance(choices, list) or len(choices) != 1 or choices[0].get('index') != 0:
                    raise ValueError('Expected exactly one completion choice')
                choice = choices[0]
                message = choice.get('message', {})
                response.update(content=message.get('content'), refusal=message.get('refusal'),
                                finish_reason=choice.get('finish_reason'))
            except APIStatusError as exc:
                response.update(http_status=exc.status_code, provider_request_id=exc.request_id,
                                provider_response_text=exc.response.text, error_type=type(exc).__name__)
            except Exception as exc:
                # Do not persist arbitrary exception messages containing credentials or request headers.
                response['error_type'] = type(exc).__name__
            if cost is None:
                self.unknown += 1
                self.halted = 'unknown_cost'
                response['transport']['cost_status'] = 'unknown_reserved'
            else:
                self.held -= amount
                self.known += cost
                response['cost_usd'] = float(cost)  # Legacy adapter field; ledger math remains Decimal.
                response['transport']['cost_status'] = 'known_usage_estimate'
            response['transport'].update(reserved_usd=str(amount), cost_usd=str(cost) if cost is not None else None)
            try:
                self._append(dict(event='settled' if cost is not None else 'unknown', request_number=self.sent,
                                  response=response, ledger=self.snapshot()))
            except Exception:
                response['transport']['journal_error'] = 'journal_write_failed'
                response['finish_reason'] = None  # Preserve content, but cannot certify a durable completion.
            return response

    def close(self):
        if not self.closed:
            try:
                if not self.halted == 'journal_write_failed':
                    self._append(dict(event='run_closed', ledger=self.snapshot()))
            finally:
                self.closed = True
                self.journal.close()
                self.client.close()


def mock_response(request, *, scenario='success'):
    """No network: emulate provider HTTP, exercising the installed SDK and budget path."""
    if scenario == 'timeout':
        raise httpx.ReadTimeout('synthetic timeout', request=request)
    if scenario in ('429', '500'):
        return httpx.Response(int(scenario), json={'error': {'message': 'synthetic error', 'type': 'test'}},
                              headers={'x-request-id': 'mock-error', 'retry-after': '0', 'x-should-retry': 'true'})
    wire = json.loads(request.content)
    generated = c.mock_generate(wire)
    usage = dict(prompt_tokens=1000, completion_tokens=100, total_tokens=1100,
                 prompt_tokens_details={'cached_tokens': 200})
    return httpx.Response(200, headers={'x-request-id': 'mock-success'}, json=dict(
        id='chatcmpl-mock', object='chat.completion', created=0, model=PRICING['model'], service_tier='default',
        choices=[dict(index=0, finish_reason='stop', message=dict(role='assistant', content=generated['content']))],
        usage=None if scenario == 'missing_usage' else usage))


def run_packets(packets, runner, *, conditions=None, calendars=None):
    if not isinstance(packets, list) or not packets:
        raise ValueError('Expected a nonempty packet list')
    identities = set()
    for packet in packets:
        c.validate_packet(packet)
        key = packet['company_code'], c.timestamp(packet['as_of']).astimezone(c.KST).isoformat()
        if key in identities:
            raise ValueError('Duplicate company/cutoff packet')
        identities.add(key)
    if len({p['id'] for p in packets}) != len(packets):
        raise ValueError('Duplicate case ID')
    conditions = list(conditions) if conditions is not None else runner.protocol['primary_condition_ids']
    allowed = {x['id'] for x in runner.protocol['conditions']}
    if not conditions or len(set(conditions)) != len(conditions) or not set(conditions) <= allowed:
        raise ValueError('Unknown or duplicate conditions')
    if not runner.mock:
        expected = {(code, day) for code in runner.protocol['companies'] for day in runner.protocol['cases']['analysis_dates']}
        actual = {(p['company_code'], c.timestamp(p['as_of']).astimezone(c.KST).date().isoformat()) for p in packets}
        if actual != expected or set(conditions) != set(runner.protocol['primary_condition_ids']):
            raise ValueError('Live run requires the entire frozen cohort and primary conditions')
    if 'arima' in conditions and (not isinstance(calendars, dict) or set(calendars) != {p['id'] for p in packets}):
        raise ValueError('Every ARIMA case needs its explicit calendar')
    results = []
    for i, packet in enumerate(packets):
        if c.PROTOCOL.read_bytes() != runner.protocol_bytes:
            raise ValueError('Protocol changed after runner initialization')
        report = c.run_comparison(packet, runner, mock=runner.mock, conditions=conditions,
                                  calendar=(calendars or {}).get(packet['id']))
        with (runner.output/f'case-{i:04d}.json').open('x', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
        results.extend(report['results'])
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='One common packet or a list of packets')
    parser.add_argument('--calendars', type=Path, help='Mapping of case ID to maps_calendar_v1')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--conditions', nargs='+')
    parser.add_argument('--max-requests', type=int, required=True)
    parser.add_argument('--max-cost-usd', required=True)
    parser.add_argument('--opening-accounted-usd', required=True, help='Explicit prior charged plus unresolved reservations')
    parser.add_argument('--timeout-seconds', type=float, default=60)
    parser.add_argument('--mode', choices=('mock', 'live'), default='mock')
    parser.add_argument('--mock-scenario', choices=('success', 'timeout', '429', '500', 'missing_usage'), default='success')
    args = parser.parse_args()
    packets = json.loads(args.input.read_text(encoding='utf-8'))
    packets = [packets] if isinstance(packets, dict) else packets
    calendars = json.loads(args.calendars.read_text(encoding='utf-8')) if args.calendars else None
    runner = RequestRunner(args.output, max_requests=args.max_requests, max_cost_usd=args.max_cost_usd,
        opening_accounted_usd=args.opening_accounted_usd, timeout_seconds=args.timeout_seconds,
        mock_handler=(lambda request: mock_response(request, scenario=args.mock_scenario)) if args.mode == 'mock' else None)
    try:
        (args.output/'inputs.json').write_text(c.canonical(packets), encoding='utf-8')
        if calendars is not None:
            (args.output/'calendars.json').write_text(c.canonical(calendars), encoding='utf-8')
        results = run_packets(packets, runner, conditions=args.conditions, calendars=calendars)
        with (args.output/'predictions.json').open('x', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2, allow_nan=False)
    finally:
        runner.close()
        with (args.output/'budget.json').open('x', encoding='utf-8') as f:
            json.dump(runner.snapshot(), f, ensure_ascii=False, indent=2)
    print(c.canonical(runner.snapshot()))
    if runner.halted or runner.blocked or any(r['failure'] or r['final_validation']['status'] != 'complete' for r in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
