"""One Samsung case through real production tools, existing DBs, and checked integration.

Uses the archived HTTP meter; copies local writable data, never credentials.
Without --execute, only prepares snapshots and reads database inventories.
"""
import argparse
import asyncio
import functools
import hashlib
import importlib.util
import json
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT.parent / 'All_Agent'
sys.path.insert(0, str(ROOT))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(output):
    from dotenv import dotenv_values
    values = dotenv_values(ARCHIVE / '.env')
    os.environ.update({k: v for k, v in values.items() if v is not None})
    os.environ.update(PGCONNECT_TIMEOUT='10', PGOPTIONS='-c statement_timeout=30000 -c default_transaction_read_only=on',
                      AGENT_LLM_PROVIDER='openai', AGENT_LLM_MODEL='gpt-4o-mini', AGENT_LLM_CALL_BUDGET='6',
                      ANONYMIZED_TELEMETRY='False')
    originals = [ARCHIVE / 'news_data.db']
    original_chroma = Path(values['CHROMA_PERSIST_DIR'])
    if not original_chroma.is_absolute():
        original_chroma = ARCHIVE / original_chroma
    originals.extend(p for p in original_chroma.rglob('*') if p.is_file())
    with sqlite3.connect((ARCHIVE / 'news_data.db').as_uri() + '?mode=ro', uri=True) as src:
        with sqlite3.connect(output / 'news_data.db') as dst:
            src.backup(dst)
    shutil.copytree(original_chroma, output / 'chroma_db')
    os.environ['CHROMA_PERSIST_DIR'] = str(output / 'chroma_db')
    (output / 'market').mkdir()
    for name in ('market_price_data.csv', 'market_flow_data.csv'):
        active = ROOT / 'market_agent/market_agent_data' / name
        src = active if active.exists() else ARCHIVE / 'market_agent/market_agent_data' / name
        originals.append(src)
        shutil.copy2(src, output / 'market' / name)
        assert sha(src) == sha(output / 'market' / name)
    inventory = {'configuration_presence': {k: bool(v) for k, v in values.items()},
                 'original_hashes': {str(p): sha(p) for p in originals}, 'postgres': {}}
    import psycopg2
    from psycopg2 import sql
    # Both configured services currently point at the same service, but verify
    # each configuration independently. Never serialize credentials or endpoints.
    for key in ('TIMESCALE_DSN', 'POSTGRES_DSN'):
        info = inventory['postgres'][key] = {}
        try:
            conn = psycopg2.connect(values[key], connect_timeout=10,
                options='-c statement_timeout=30000 -c default_transaction_read_only=on')
            with conn, conn.cursor() as cur:
                info['connected'] = True
                for schema, table, column in [('economy', 'macro_metrics', 'time'),
                        ('public', 'tech_documents', 'published_at'), ('public', 'tech_document_chunks', 'created_at'),
                        ('public', 'price_daily', 'trade_date')]:
                    cur.execute(sql.SQL('SELECT COUNT(*), MIN({}), MAX({}) FROM {}.{}').format(
                        sql.Identifier(column), sql.Identifier(column), sql.Identifier(schema), sql.Identifier(table)))
                    info[schema + '.' + table] = dict(zip(('count', 'earliest', 'latest'), cur.fetchone()))
            conn.close()
        except Exception as exc:
            info['error_type'] = type(exc).__name__
    save(output / 'inventory.json', inventory)
    return inventory


async def execute(output, inventory, opening_accounted_usd, run_budget_usd=1.0):
    # Reuse the existing real HTTP recorder, without importing archived production code.
    meter_path = ARCHIVE / 'benchmarks/run_real_production.py'
    before = list(sys.path)
    spec = importlib.util.spec_from_file_location('archived_production_meter', meter_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.path[:] = before
    meter = module.Meter(output, max_calls=30, budget_usd=min(run_budget_usd, 15.48615315 - opening_accounted_usd))
    meter.install()
    # The economy pool supplies its own options, so enforce read-only after
    # connecting too. Production uses these same drivers for actual queries.
    import psycopg2
    drivers = [psycopg2]
    try:
        import psycopg
        drivers.append(psycopg)
    except ImportError:
        pass  # Production already supports psycopg2 without psycopg3.
    for driver in drivers:
        original = driver.connect
        def connect(*args, _original=original, **kwargs):
            kwargs['options'] = kwargs.get('options', '') + ' -c default_transaction_read_only=on -c statement_timeout=30000'
            kwargs.setdefault('connect_timeout', 10)
            return _original(*args, **kwargs)
        driver.connect = connect
    logging.disable(logging.WARNING)  # Avoid external exception strings containing connection details.
    os.chdir(output)  # Search's relative SQLite writes go to the independent snapshot.
    import main
    await main.model_client.close()
    from autogen_ext.models.openai import OpenAIChatCompletionClient
    class BoundedClient(OpenAIChatCompletionClient):
        async def create(self, messages, *, tools=(), extra_create_args=None, **kwargs):
            extra = dict(extra_create_args or {})
            if tools:
                extra['parallel_tool_calls'] = False
            return await super().create(messages, tools=tools, extra_create_args=extra, **kwargs)
    client = BoundedClient(model='gpt-4o', api_key=os.environ['OPENAI_API_KEY'],
                          temperature=0, seed=20260929, max_tokens=2200)
    from market_agent import market_agent as market
    market.OUT_DIR = output / 'market'
    for name, value in list(vars(market).items()):
        if name.endswith('_FILE') and isinstance(value, Path) and name != 'KEY_FILE':
            setattr(market, name, market.OUT_DIR / value.name)
    import integration_tools
    from agent_team import TOOL_NAMES, build_team
    from evidence_contract import ProductionReport, PRODUCTION_REPORT_RULES, check_report
    from domain_reasoning import records_from_messages
    receipts = {}
    def record(function):
        @functools.wraps(function)
        def wrapped(*args, **kwargs):
            name = function.__name__
            if name in receipts:
                raise RuntimeError('Only one real collection per role is allowed in this case')
            print('[TOOL]', name, 'started', flush=True)
            receipts[name] = {'args': args, 'kwargs': kwargs}
            result = function(*args, **kwargs)
            payload = json.loads(result)
            save(output / (name + '.json'), payload)
            print('[TOOL]', name, payload.get('analysis_status'), flush=True)
            return result
        return wrapped
    main.team = build_team(client, {name: record(getattr(integration_tools, name)) for name in TOOL_NAMES},
        final_output_type=ProductionReport, independent_reasoning=True, domain_reasoning=True,
        max_turns=8)
    main.BASE_DIR = str(output)
    messages = []
    async def capture(stream):
        from autogen_agentchat.base import TaskResult
        async for item in stream:
            if isinstance(item, TaskResult):
                return item
            messages.append(item)
            save(output / 'messages.json', [m.model_dump(mode='json') for m in messages])
            print('[TEAM]', item.source, item.type, flush=True)
    main.Console = capture
    task = ('삼성전자(005930)의 반도체 사업과 1/7/30달력일 주가 전망을 분석해줘. 기준일: 2026-10-19. '
            '이번 요청은 수정 후 최신화한 자료와 네 분야의 실제 분석 점검이다. Search는 query="삼성전자", news_count=3으로 한 번, '
            '경제는 삼성전자와 금리·환율·반도체 수요에 관한 질문으로 한 번, '
            '시장은 collect_data=False, asset_code="005930"으로 한 번, '
            '기술은 query="Samsung HBM 삼성전자"로 한 번 호출한다. '
            '각 자료의 실제 날짜를 유지한다. 오래된 가격·문서를 현재 관측으로 쓰지 말고, '
            '담당 분야 자료와 원문 근거를 분석하되 전망 근거가 부족하면 판단 유보한다.')
    save(output / 'manifest.json', {'task': task, 'mode': 'real production tools and fresh models',
        'created_at': datetime.now(ZoneInfo('Asia/Seoul')).isoformat(), 'local_data': 'copies of actual archived SQLite/Chroma/CSV',
        'remote_postgres_read_only': True, 'market_refresh': False, 'market_delivery': 'Samsung latest at most 253 rows; full cache for indicator computation',
        'opening_accounted_usd': str(opening_accounted_usd), 'shared_cap_usd': '15.48615315',
        'run_limit_usd': run_budget_usd, 'max_api_calls': 30, 'sdk_retries': 0,
        'authorization': 'User requested one Samsung case through existing DBs, all four agents and final integration.',
        'source_hashes': {str(p): sha(p) for p in [Path(__file__), meter_path, ROOT/'main.py',
            ROOT/'agent_team.py', ROOT/'integration_tools.py', ROOT/'independent_reasoning.py', ROOT/'domain_reasoning.py']}})
    status = {}
    try:
        await main.main(task)
        check, final = check_report(messages)
        save(output / 'check.json', check)
        save(output / 'final.json', final.model_dump(mode='json') if final else None)
        save(output / 'independent_analyses.json', records_from_messages(messages))
        status.update(completed=True, check_status=check.get('status'), issues=check.get('issues'))
    except Exception as exc:
        # Details are limited to validation summaries; never serialize arbitrary SDK errors.
        status.update(completed=False, error_type=type(exc).__name__)
        if type(exc).__name__ == 'ValidationError':
            status['validation_errors'] = [{'loc': e['loc'], 'type': e['type']} for e in exc.errors()]
        save(output / 'failure.json', status)
    finally:
        await client.close()
        status.update(tool_invocations=receipts, actual_api_calls=len(meter.rows),
            cost_usd=sum(r.get('cost_usd', 0) for r in meter.rows),
            unresolved_reserved_usd=sum(r['reserved_usd'] for r in meter.rows if 'cost_usd' not in r),
            original_files_unchanged=all(sha(Path(p)) == h for p, h in inventory['original_hashes'].items()))
        save(output / 'summary.json', status)
        print('SUMMARY', json.dumps(status, ensure_ascii=False), flush=True)
    return status


async def resume_saved(output, previous, run_budget_usd=1.0, opening_accounted_usd=None, rebuild_market=False, reuse_analyses=False):
    """Continue the real pipeline from immutable tool receipts, with fresh analyses.

    No routing or tool output is fabricated; the original tool events are carried
    forward verbatim and the actual production integrator is called directly.
    """
    from dotenv import dotenv_values
    os.environ.update({k: v for k, v in dotenv_values(ARCHIVE/'.env').items() if v is not None})
    read = lambda p: json.loads(p.read_text(encoding='utf-8'))
    prior_manifest, inventory = read(previous/'manifest.json'), read(previous/'inventory.json')
    prior_journal = read(previous/'api_journal.json')
    held = sum(r.get('cost_usd', r['reserved_usd']) for r in prior_journal)
    before = list(sys.path)
    meter_path = ARCHIVE/'benchmarks/run_real_production.py'
    spec = importlib.util.spec_from_file_location('archived_production_meter', meter_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.path[:] = before
    opening = opening_accounted_usd if opening_accounted_usd is not None else float(prior_manifest['opening_accounted_usd'])+held
    meter = module.Meter(output, max_calls=30-len(prior_journal), budget_usd=min(run_budget_usd, 1-held, 15.48615315-opening))
    meter.install()
    from autogen_ext.models.openai import OpenAIChatCompletionClient
    from autogen_agentchat import messages as message_types
    from autogen_agentchat.base import Response
    from autogen_core import CancellationToken
    from agent_team import TOOL_NAMES
    from evidence_contract import check_report
    from domain_reasoning import make_integrator, records_from_messages
    from integration_tools import report_markdown
    client = OpenAIChatCompletionClient(model='gpt-4o', api_key=os.environ['OPENAI_API_KEY'],
                                       temperature=0, seed=20260929, max_tokens=2200)
    raw = [m for m in read(previous/'messages.json')
           if not m['source'].startswith(('Independent', 'DomainAnalyst_')) and m['source'] != 'Integrator']
    messages = [getattr(message_types, m['type']).model_validate(m) for m in raw]
    sources, received = [], set()
    for message in messages:
        if message.type != 'ToolCallExecutionEvent':
            continue
        for event in message.content:
            assert not event.is_error and event.name in TOOL_NAMES
            payload = read(previous/(event.name+'.json'))
            assert json.loads(event.content) == payload
            if rebuild_market and event.name == 'analyze_market_technicals':
                # Recompute only local market data in a new folder; no network or model.
                from market_agent import market_agent as market
                from integration_tools import analyze_market_technicals
                shutil.copytree(previous/'market', output/'market')
                market.OUT_DIR = output/'market'
                for name, value in list(vars(market).items()):
                    if name.endswith('_FILE') and isinstance(value, Path) and name != 'KEY_FILE':
                        setattr(market, name, market.OUT_DIR/value.name)
                payload = json.loads(analyze_market_technicals(collect_data=False, asset_code='005930'))
                if payload['analysis_status'] in ('error', 'no_data'):
                    raise ValueError('Local market reconstruction failed')
                event.content = json.dumps(payload, ensure_ascii=False)
            save(output/(event.name+'.json'), payload)
            sources.extend(payload['evidence_handoff']['sources'])
            received.add(event.name)
    assert received == set(TOOL_NAMES)
    task = prior_manifest['task']
    prior_records = read(previous/'independent_analyses.json') if reuse_analyses else None
    manifest = dict(prior_manifest, mode='resume from preserved receipts; explicit local rebuild/reuse recorded below',
                    previous_run=str(previous), prior_accounted_in_this_case_usd=held,
                    created_at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(), run_limit_usd=run_budget_usd,
                    opening_accounted_usd=str(opening),
                    reused_tools=sorted(received - ({'analyze_market_technicals'} if rebuild_market else set())),
                    locally_rebuilt_tools=['analyze_market_technicals'] if rebuild_market else [],
                    reused_model_analyses=len(prior_records or []),
                    regenerated_prior_analyses=sum(m['source'].startswith('IndependentAnalyst_') for m in read(previous/'messages.json')),
                    source_hashes={str(p):sha(p) for p in [previous/'messages.json', previous/'api_journal.json',
                        *[previous/(n+'.json') for n in TOOL_NAMES], ROOT/'domain_reasoning.py', Path(__file__)]})
    save(output/'manifest.json', manifest)
    save(output/'inventory.json', inventory)
    status = {}
    integrator = make_integrator(client, lambda:sources, lambda:task, prior_records=prior_records)
    try:
        async for item in integrator.on_messages_stream([], CancellationToken()):
            message = item.chat_message if isinstance(item, Response) else item
            messages.append(message)
            save(output/'messages.json', [m.model_dump(mode='json') for m in messages])
            print('[RESUME]', message.source, message.type, flush=True)
        check, final = check_report(messages)
        save(output/'check.json', check)
        save(output/'final.json', final.model_dump(mode='json') if final else None)
        save(output/'independent_analyses.json', records_from_messages(messages))
        (output/'report.md').write_text(report_markdown(task, messages,
            datetime.now(ZoneInfo('Asia/Seoul')).isoformat(), validate_final=True), encoding='utf-8')
        status.update(completed=True, check_status=check['status'], issues=check['issues'])
    except Exception as exc:
        status.update(completed=False, error_type=type(exc).__name__)
        if type(exc).__name__ == 'ValidationError':
            status['validation_errors'] = [{'loc':e['loc'], 'type':e['type']} for e in exc.errors()]
        save(output/'failure.json', status)
    finally:
        await client.close()
        status.update(actual_api_calls=len(meter.rows), cost_usd=sum(r.get('cost_usd',0) for r in meter.rows),
            unresolved_reserved_usd=sum(r['reserved_usd'] for r in meter.rows if 'cost_usd' not in r),
            prior_case_accounted_usd=held, reused_real_tools=len(received)-int(rebuild_market),
            locally_rebuilt_tools=int(rebuild_market),
            reused_model_analyses=len(prior_records or []),
            original_files_unchanged=all(sha(Path(p)) == h for p,h in inventory['original_hashes'].items()))
        save(output/'summary.json', status)
        print('SUMMARY', json.dumps(status,ensure_ascii=False), flush=True)
    return status


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--resume-from', type=Path, help='Continue from saved real tool receipts; requires --execute')
    parser.add_argument('--rebuild-market', action='store_true', help='Recompute market receipt from saved CSVs during resume; no data download')
    parser.add_argument('--reuse-domain-analyses', action='store_true', help='Reuse all four matching saved domain analyses; regenerate final only')
    parser.add_argument('--opening-accounted-usd', type=float, help='Latest cumulative ledger including unresolved reservations')
    parser.add_argument('--run-budget-usd', type=float, default=1.0, help='Remaining authorized case allocation, at most one USD')
    args = parser.parse_args()
    if (args.rebuild_market or args.reuse_domain_analyses) and not args.resume_from:
        parser.error('Rebuild/reuse requires --resume-from')
    if args.rebuild_market and args.reuse_domain_analyses:
        parser.error('Changed market receipt requires fresh analyses')
    if args.execute and not args.resume_from and (args.opening_accounted_usd is None or not 0 <= args.opening_accounted_usd < 15.48615315):
        parser.error('--execute requires a valid --opening-accounted-usd from the latest ledger')
    if not 0 < args.run_budget_usd <= 1:
        parser.error('--run-budget-usd must be positive and at most one USD')
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    if args.resume_from and not args.execute:
        parser.error('--resume-from requires --execute')
    if not args.resume_from:
        inventory = prepare(folder)
        print('PREPARED', folder, flush=True)
    if args.execute:
        try:
            result = asyncio.run(resume_saved(folder,args.resume_from.resolve(), args.run_budget_usd, args.opening_accounted_usd, args.rebuild_market, args.reuse_domain_analyses) if args.resume_from else execute(folder, inventory, args.opening_accounted_usd, args.run_budget_usd))
        except Exception as exc:
            save(folder / 'startup_failure.json', {'error_type': type(exc).__name__})
            raise
        raise SystemExit(0 if result['completed'] else 1)
