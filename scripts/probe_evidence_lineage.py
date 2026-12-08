"""Small, bounded live delivery probe; frozen DB inputs, no labels or scoring."""
import argparse
import asyncio
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import time
from zoneinfo import ZoneInfo

import httpx

from benchmarks import db_abc as abc
from benchmarks.db_transport import DBRunner
from benchmarks.request_runner import PRICING_4O
from retrieval_time import digest
from scripts.rehearse_evidence_lineage import synthetic_response

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT/'outputs/db_evaluation_plan_20261023_v1'
PREVIOUS = ROOT/'benchmarks/runs/db54_live_20261023_v1/summary.json'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n')


def ref(path):
    return dict(path=str(Path(path).resolve()), sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())


def checked(item):
    assert ref(item['path']) == item, item['path']
    return Path(item['path'])


def freeze(output):
    old = read(PLAN/'protocol.json')
    manifest = read(PLAN/'candidate_manifest.json')
    dates = sorted({c['as_of'][:10] for c in manifest['cases']})
    cases = [c for c in manifest['cases'] if c['as_of'][:10] in (dates[0], dates[-1])]
    assert len(cases) == 4 and {c['company_code'] for c in cases} == {'005930', '000660'}
    for case in cases:
        source = read(checked(case['source']))
        assert digest(source['sources']) == source['source_sha256'] == case['input_sha256']
        checked(case['canonical_price_input'])
    previous = read(PREVIOUS)
    assert previous['unknown_cost_requests'] == 0 and Decimal(previous['unknown_reserved_usd']) == 0
    opening = previous['accounted_usd']
    cap = str(min(Decimal('200'), Decimal(opening)+Decimal('5')))
    mock = ROOT/'outputs/rag_lineage_mock_20261024_v1/rehearsal_v2/validation.json'
    for name, sha in read(mock)['code_sha256'].items():
        assert ref(ROOT/name)['sha256'] == sha, name
    paths = {item['path'] for item in old['code']} | {str(Path(__file__).resolve()),
        str(ROOT/'evidence_lineage.py'), str(ROOT/'scripts/rehearse_evidence_lineage.py')}
    protocol = dict(version='maps_evidence_lineage_live_probe_v1', execution_enabled=True,
        created_at_kst=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        scope='Four development cases, specialist production reasoning core on frozen real DB sources. No new retrieval, native tool summaries, labels or accuracy scoring.',
        selection='Earliest and latest date of existing DB54 manifest, both companies, selected without outcomes',
        companies=['005930', '000660'], conditions=['specialist_panel'],
        cases=dict(eligible_packets=4, company_date_packets=4, analysis_dates=[dates[0], dates[-1]]),
        selected_cases=cases, generation=dict(old['generation'], monetary_budget=cap),
        max_requests=24, additional_budget_usd=str(Decimal(cap)-Decimal(opening)),
        opening_accounted_usd=opening, max_cost_usd=cap, overall_authorized_cap_usd='200',
        pricing=dict(PRICING_4O, checked_on='2026-10-24'),
        references=[ref(PLAN/'candidate_manifest.json'), ref(PREVIOUS), ref(mock)],
        code=[ref(path) for path in sorted(paths)],
        labels_loaded=False, untouched_holdout=False, new_retrieval_calls=0,
        analyst_response_reuse=0, sdk_retries=0,
        stop_rule='Stop on transport failure/unknown cost/budget block. Preserve validation failures; no paid reruns or tuning.')
    output.mkdir(parents=True, exist_ok=False)
    save(output/'protocol.json', protocol)
    print('FROZEN', len(cases), 'cases; additional cap USD', protocol['additional_budget_usd'], flush=True)


def mock_http(request):
    wire = json.loads(request.content)
    content = json.dumps(synthetic_response(wire), ensure_ascii=False)
    return httpx.Response(200, headers={'x-request-id': 'mock-lineage-probe'}, json=dict(
        id='mock-lineage-probe', object='chat.completion', created=0,
        model=wire['model'], service_tier='default',
        choices=[dict(index=0, finish_reason='stop', message=dict(role='assistant', content=content))],
        usage=dict(prompt_tokens=1000, completion_tokens=100, total_tokens=1100,
                   prompt_tokens_details=dict(cached_tokens=0))))


def run(output, live):
    protocol = read(output/'protocol.json')
    for item in protocol['code']+protocol['references']:
        checked(item)
    if live:
        preflight = read(output/'preflight/summary.json')
        assert preflight['complete'] and preflight['actual_api_calls'] == 0
        assert preflight['protocol'] == ref(output/'protocol.json')
        from dotenv import dotenv_values
        key = dotenv_values(ROOT.parent/'All_Agent/.env').get('OPENAI_API_KEY')
        if key:
            os.environ['OPENAI_API_KEY'] = key
        if not os.environ.get('OPENAI_API_KEY'):
            raise ValueError('Configured API key is unavailable')
    destination = output/('live' if live else 'preflight')
    destination.mkdir(exist_ok=False)
    runner = DBRunner(destination/'transport', max_requests=protocol['max_requests'],
        max_cost_usd=protocol['max_cost_usd'], opening_accounted_usd=protocol['opening_accounted_usd'],
        timeout_seconds=120, mock_handler=None if live else mock_http, protocol_path=output/'protocol.json')
    records = []
    halted = None
    started = time.perf_counter()
    try:
        for case in protocol['selected_cases']:
            source = read(checked(case['source']))
            assert digest(source['sources']) == case['input_sha256']
            tick, before, sent = time.perf_counter(), runner.known, runner.sent
            def generate(wire):
                phase = wire['response_format']['json_schema']['name']
                response = runner(wire)
                print('REQUEST', case['id'], phase, 'sent', runner.sent,
                      'new_USD', str(runner.known), 'held_USD', str(runner.held), flush=True)
                return response
            result = asyncio.run(abc.run(source['sources'], source['task'], 'specialist_panel', generate))
            result.update(case_id=case['id'], mock=not live, actual_generation=live,
                elapsed_seconds=time.perf_counter()-tick, actual_api_calls=runner.sent-sent if live else 0,
                incremental_cost_usd=str(runner.known-before) if live else '0',
                reused_frozen_source=case['source'], analyst_response_reuse=0)
            save(destination/(case['id']+'.json'), result)
            report = result.get('report')
            if report and report.get('evidence_trace'):
                save(destination/(case['id']+'_trace.json'), report['evidence_trace'])
            records.append(result)
            print('CASE', len(records), '/4', case['id'], 'failure', result['failure'], flush=True)
            if runner.halted or runner.blocked:
                raise RuntimeError('Bounded transport halted')
            if not live:
                assert result['failure'] is None and report['evidence_trace']
        for item in protocol['code']+protocol['references']:
            checked(item)
        for case in protocol['selected_cases']:
            checked(case['source'])
    except Exception as exc:
        halted = type(exc).__name__
        raise
    finally:
        runner.close()
        save(destination/'summary.json', dict(**runner.snapshot(), complete=len(records)==4 and halted is None,
            stored_workflows=len(records), workflow_failures=sum(bool(r['failure']) for r in records),
            halt=halted, elapsed_seconds=time.perf_counter()-started, protocol=ref(output/'protocol.json'),
            labels_loaded=False, new_retrieval_calls=0, analyst_response_reuse=0,
            source_files_unchanged=all(ref(c['source']['path']) == c['source'] for c in protocol['selected_cases'])))
        save(destination/'generation_complete.json', dict(mock=not live, actual_generation=live,
            complete=len(records)==4 and halted is None,
            files=[ref(p) for p in destination.glob('*.json')], transport=ref(destination/'transport/requests.jsonl.gz')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['freeze', 'preflight', 'live'])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    freeze(output) if args.command == 'freeze' else run(output, args.command == 'live')
