"""Manual continuation of the 2026-10-23 disk interruption; never retries a paid request.

The original lock/results stay untouched. Prepare replays only durable responses;
continue spends the original remaining allowance on the unattempted schedule suffix.
"""
import argparse
import asyncio
from collections import Counter
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil
import socket
import time
from unittest.mock import patch
from zoneinfo import ZoneInfo

from benchmarks import final80 as f, contribution as c
from benchmarks.final80_wire import CompactRequestRunner
from scripts import run_final80 as run
from scripts.prepare_historical_development import ROOT, read, sha_file
from scripts.rehearse_final80 import local_only_connect

MIN_FREE = 2 * 1024**3


def space_guard(path):
    free = shutil.disk_usage(path).free
    if free < MIN_FREE:
        raise OSError('Free disk below 2 GiB; stopping before new paid work')
    return free


def save_atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('x', encoding='utf8', newline='') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write('\n'); handle.flush(); os.fsync(handle.fileno())
    temporary.rename(path)  # Windows refuses an existing destination; preserve tmp on failure.


def frozen(plan):
    for source in plan['code'] + plan['input_files'] + [plan[k] for k in
            ('protocol', 'input_manifest', 'gold', 'rate_review', 'wire_codec')]:
        run.checked(source)  # Gold bytes are hashed, never decoded here.
    protocol = read(run.checked(plan['protocol']))
    assert plan['generation'] == protocol['generation']
    assert plan['run_budget_usd'] == '200.00' and plan['max_requests'] == 1760


def ledger(path):
    requests, pending, last = {}, None, None
    with path.open(encoding='utf8') as handle:
        for line in handle:
            event = json.loads(line)
            kind = event['event']
            if kind == 'lossless_wire_encoding':
                assert pending is None
                pending = event
            elif kind == 'reserved':
                n = event['request_number']
                assert pending and n not in requests
                assert event['request_sha256'] == pending['encoded_request_sha256'] == c.sha(event['request'])
                requests[n] = dict(original_hash=pending['original_request_sha256'],
                    phase=event['request']['response_format']['json_schema']['name'],
                    started_at=pending['recorded_at'])
                pending = None
            elif kind == 'settled':
                row = requests[event['request_number']]
                assert 'response' not in row
                row.update(response=event['response'], ended_at=event['recorded_at'])
            elif kind in ('unknown', 'blocked'):
                raise ValueError('Manual accounting required for unknown/blocked original request')
            last = event
    assert pending is None and last['event'] == 'run_closed'
    assert set(requests) == set(range(1, 1147))
    assert all('response' in row for row in requests.values())
    total = sum((Decimal(row['response']['transport']['cost_usd']) for row in requests.values()), Decimal(0))
    assert str(total) == '62.2626925' and str(total) == last['ledger']['known_usage_cost_usd']
    assert not last['ledger']['halted_reason'] and not last['ledger']['unknown_cost_requests']
    return requests, last['ledger']


class ReplayMismatch(BaseException):
    """Do not let the product's normal failure collector swallow a replay mismatch."""


def prepare(source, output):
    space_guard(ROOT)
    plan = read(source/'plan.json'); frozen(plan)
    lock = read(ROOT/'benchmarks/runs/final80_experiment_lock.json')
    assert Path(lock['output']).resolve() == source.resolve()
    assert run.checked(lock['plan']).read_bytes() == (source/'plan.json').read_bytes()
    requests, old = ledger(source/'transport/requests.jsonl')
    assert read(source/'summary.json')['actual_api_calls'] == old['actual_api_calls']
    manifest = read(run.checked(plan['input_manifest']))
    cases = {case['id']: case for case in manifest['cases']}
    records, files, used = [], [], set()
    for cid, condition in plan['execution_order'][:616]:
        path = source/'results'/f'{cid}__{condition}.json'
        result = read(path)
        assert (result['case_id'], result['condition']) == (cid, condition)
        assert result['original_input_sha256'] == cases[cid]['input_audit']['input_sha256']
        for call in result.get('calls', []):
            n = call['response']['transport']['request_number']
            assert n not in used and call['response'] == requests[n]['response']
            assert call['request_sha256'] == requests[n]['original_hash'] == c.sha(call['request'])
            used.add(n)
        records.append(result); files.append(run.ref(path))
    assert used == set(range(1, 1141))
    cid, condition = plan['execution_order'][616]
    assert (cid, condition) == ('MAPS-F80-20260814-005930', 'generic_panel')
    partial = source/'results'/f'{cid}__{condition}.json'
    assert set((source/'results').glob('*.json')) == {Path(x['path']) for x in files} | {partial}
    consumed, guards, local = [], [], []
    def replay(request):
        n = 1141 + len(consumed)
        if n > 1146 or c.sha(request) != requests[n]['original_hash']:
            raise ReplayMismatch('Stored response does not match the exact reconstructed request')
        consumed.append(n)
        return deepcopy(requests[n]['response'])
    original_loads = json.loads
    def no_gold(value, *args, **kwargs):
        text = value.decode('utf8') if isinstance(value, (bytes, bytearray)) else value
        if '"maps_price_labels_v1"' in text and '"price_return"' in text:
            guards.append('gold_decode'); raise ReplayMismatch('Gold must remain sealed')
        return original_loads(value, *args, **kwargs)
    with patch('socket.socket.connect', local_only_connect(socket.socket.connect, guards, local)), patch('json.loads', no_gold):
        recovered = asyncio.run(f.run_llm(read(run.checked(cases[cid]['packet'])), condition,
            replay, plan['generation'], mock=False))
    assert consumed == list(range(1141, 1147)) and not guards
    assert recovered['input_audit'] == cases[cid]['input_audit']
    prefix = partial.read_bytes().replace(b'\r\n', b'\n')
    encoded = (json.dumps(recovered, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode('utf8')
    assert encoded.startswith(prefix), 'Recovered result differs from surviving partial bytes'
    # Original elapsed_seconds was never written. Preserve a labelled lower bound, not replay latency.
    recovered['elapsed_seconds'] = (datetime.fromisoformat(requests[1146]['ended_at']) -
        datetime.fromisoformat(requests[1141]['started_at'])).total_seconds()
    recovered['recovery_timing_note'] = 'Original elapsed unavailable; first encoded request to last settlement, lower bound. Offline replay latency excluded.'
    output.mkdir(parents=True, exist_ok=False)
    save_atomic(output/'plan.json', plan)
    for item in files:
        path = run.checked(item)
        target = output/'results'/path.name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(path, target)
        assert sha_file(target) == item['sha256']
    save_atomic(output/'results'/partial.name, recovered)
    inventory = files + [run.ref(p) for p in (partial, source/'plan.json', source/'summary.json',
        source/'transport/requests.jsonl', ROOT/'benchmarks/runs/final80_experiment_lock.json')]
    audit = dict(status='passed_offline_recovery', checked_at_kst=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        source=str(source), original_files=inventory, controller=run.ref(Path(__file__)),
        preserved_workflows=616, recovered_workflows=1, completed_workflows=617, remaining_workflows=263,
        original_paid_calls=1146, replayed_paid_response_numbers=consumed, duplicate_paid_calls=0,
        opening_accounted_usd=old['accounted_usd'], remaining_request_cap=1760-1146,
        total_experiment_cap_usd='200.00', remaining_usd=old['remaining_usd'],
        old_ledger=old, original_summary=read(source/'summary.json'),
        preserved_failure_counts=dict(Counter(str(r['failure']) for r in records)),
        recovered_failure=recovered['failure'], partial_prefix_exact=True, gold_decoded=False,
        external_network_attempts=guards, actual_model_calls_during_recovery=0,
        recovered_result=run.ref(output/'results'/partial.name), free_disk_bytes=space_guard(ROOT),
        cause='Original process exited OSError errno 28 at result json.dump; durable journal ended normally.',
        deviation='Explicit manual continuation after disk failure; no automatic retry, outcome inspection or protocol change. Original lock retained.',
        next_execution=plan['execution_order'][617],
        timing_limit=recovered['recovery_timing_note'])
    save_atomic(output/'recovery_audit.json', audit)
    print(json.dumps({k:audit[k] for k in ('status','preserved_workflows','recovered_workflows',
        'remaining_workflows','opening_accounted_usd','recovered_failure','partial_prefix_exact')}, ensure_ascii=False), flush=True)


def combined_summary(old, runner, count, seconds):
    new = runner.snapshot()
    value = dict(new)
    value.update(attempted_requests=old['attempted_requests']+new['attempted_requests'],
        actual_api_calls=old['actual_api_calls']+new['actual_api_calls'], max_requests=1760,
        known_usage_cost_usd=str(Decimal(old['known_usage_cost_usd'])+Decimal(new['known_usage_cost_usd'])),
        opening_accounted_usd='0', stages=dict(original=old, continuation=new),
        workflows_finished=count, full_evaluation_completed=False, elapsed_seconds=seconds)
    value['actual_api_cost_usd'] = value['known_usage_cost_usd'] if not new['unknown_cost_requests'] else None
    assert Decimal(value['accounted_usd']) <= Decimal('200') and value['actual_api_calls'] <= 1760
    return value


def continue_run(output, report):
    audit = read(output/'recovery_audit.json')
    assert audit['status'] == 'passed_offline_recovery'
    run.checked(audit['controller'])
    for source in audit['original_files'] + [audit['recovered_result']]: run.checked(source)
    plan = read(output/'plan.json'); frozen(plan)
    assert not report.exists()
    manifest = read(run.checked(plan['input_manifest']))
    cases = {case['id']:case for case in manifest['cases']}
    results, parents = [], {}
    for cid, condition in plan['execution_order'][:617]:
        path = output/'results'/f'{cid}__{condition}.json'
        if len(results) < 616:
            assert sha_file(path) == audit['original_files'][len(results)]['sha256']
        result = read(path); results.append(result)
        if condition in f.PRIMARY: parents.setdefault(cid, {})[condition] = result
    from dotenv import dotenv_values
    credential = dotenv_values(Path('C:/Users/skht0/All_Agent/.env')).get('OPENAI_API_KEY')
    if not credential: raise ValueError('Updated key missing')
    os.environ['OPENAI_API_KEY'] = credential
    space_guard(ROOT)
    save_atomic(output/'continuation_started.json', dict(started_at_kst=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        pid=os.getpid(), audit=run.ref(output/'recovery_audit.json'), minimum_free_disk_bytes=MIN_FREE,
        opening_accounted_usd=audit['opening_accounted_usd'], new_request_cap=audit['remaining_request_cap'],
        unchanged_global_lock=run.ref(ROOT/'benchmarks/runs/final80_experiment_lock.json')))
    runner = CompactRequestRunner(output/'transport', max_requests=audit['remaining_request_cap'],
        max_cost_usd='200.00', opening_accounted_usd=audit['opening_accounted_usd'],
        timeout_seconds=90, protocol_path=output/'plan.json')
    started = time.perf_counter()
    try:
        for cid, condition in plan['execution_order'][617:]:
            space_guard(ROOT)
            packet = read(run.checked(cases[cid]['packet']))
            if condition in f.BASELINES:
                result = run.baseline_record(packet, read(run.checked(cases[cid]['calendar'])), condition)
            else:
                result = asyncio.run(f.run_llm(packet, condition, runner, plan['generation'], parents=parents.get(cid), mock=False))
                assert result['input_audit'] == cases[cid]['input_audit']
                if condition in f.PRIMARY: parents.setdefault(cid, {})[condition] = result
            save_atomic(output/'results'/f'{cid}__{condition}.json', result)
            results.append(result)
            print(f'[{len(results)}/880] {cid} {condition}: {result["failure"]}', flush=True)
            if runner.halted or runner.blocked:
                raise RuntimeError('Transport halted/blocked; preserve partial run without further conditions')
    finally:
        runner.close()
        save_atomic(output/'summary.json', combined_summary(audit['old_ledger'], runner, len(results),
            audit['original_summary']['elapsed_seconds']+time.perf_counter()-started))
    assert len(results) == 880
    space_guard(ROOT)
    save_atomic(output/'predictions.json', results)
    save_atomic(output/'initial_predictions.json', [run.initial_numbers(r) if r['condition'] not in f.BASELINES else r for r in results])
    save_atomic(output/'condition_costs.json', run.cost_summary(results))
    frozen(plan)
    for source in audit['original_files']: run.checked(source)
    files = [run.ref(p) for p in sorted(output.rglob('*.json'))] + [run.ref(output/'transport/requests.jsonl')]
    save_atomic(output/'generation_complete.json', dict(mock=False, plan_sha256=sha_file(output/'plan.json'),
        files=files+audit['original_files'], workflows=880, generation_frozen=True, full_evaluation_completed=False,
        execution_complete_without_budget_halt=not runner.halted and not runner.blocked,
        note='616 original records, one exact-response offline reconstruction, 263 previously unattempted workflows. No gold decoding before freeze.'))
    print('All 880 predictions frozen; now opening separate golds for scoring.', flush=True)
    run.score(output)
    from scripts.summarize_final80 import export
    export(output, report)
    print('Complete: generation, scoring and report export.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('prepare'); p.add_argument('--source', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    p = sub.add_parser('continue'); p.add_argument('--output', type=Path, required=True); p.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'prepare': prepare(args.source.resolve(), args.output.resolve())
    else: continue_run(args.output.resolve(), args.report.resolve())
