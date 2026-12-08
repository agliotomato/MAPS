"""Refresh official Samsung bodies and market caches, preserving prior snapshots."""
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'semiconductor_agent_design')]


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')


def document_snapshot():
    from app.db.postgres import get_pg_conn
    with get_pg_conn() as conn, conn.cursor() as cursor:
        cursor.execute('SELECT doc_uid, md5(row_to_json(d)::text) FROM tech_documents d')
        docs = dict(cursor.fetchall())
        cursor.execute('SELECT doc_uid, chunk_index, md5(row_to_json(c)::text) FROM tech_document_chunks c')
        chunks = {f'{uid}:{idx}': digest for uid, idx, digest in cursor.fetchall()}
    return dict(documents=docs, chunks=chunks)


def sync_price_cache(output, source):
    """Append newer domestic observations; preserve every existing DB row."""
    from dotenv import dotenv_values
    os.environ.update({k: v for k, v in dotenv_values(ROOT.parent / 'All_Agent/.env').items() if v is not None})
    os.environ.update(PGCONNECT_TIMEOUT='10', PGOPTIONS='-c statement_timeout=30000')
    import pandas as pd
    import math
    from app.db.postgres import get_pg_conn
    output.mkdir(parents=True, exist_ok=False)
    prices = pd.read_csv(source, dtype={'AssetCode': str}, parse_dates=['Date'])
    today = datetime.now(ZoneInfo('Asia/Seoul')).date()
    def snapshot(cur):
        cur.execute('SELECT company_code, trade_date, md5(row_to_json(p)::text) FROM price_daily p')
        return {f'{code}:{day}': digest for code, day, digest in cur.fetchall()}
    with get_pg_conn() as conn, conn.cursor() as cur:
        before = snapshot(cur)
        save(output / 'before.json', before)
        cur.execute('SELECT company_code, MAX(trade_date) FROM price_daily WHERE company_code = ANY(%s) GROUP BY company_code',
                    (['005930', '000660', '042700'],))
        latest = dict(cur.fetchall())
        assert set(latest) == {'005930', '000660', '042700'}, 'Domestic company history must already exist'
        rows = []
        for row in prices.itertuples():
            day = row.Date.date()
            if row.AssetCode not in latest or not latest[row.AssetCode] < day < today:
                continue
            values = [float(getattr(row, key)) for key in ['Open', 'High', 'Low', 'Close', 'Volume']]
            assert all(math.isfinite(v) for v in values) and all(v > 0 for v in values[:4]) and values[4] >= 0
            assert values[2] <= min(values[0], values[3]) <= max(values[0], values[3]) <= values[1]
            rows.append((row.AssetCode, day, *values[:4], int(values[4])))
        assert len(rows) == len({(r[0], r[1]) for r in rows}), 'Duplicate price keys'
        save(output / 'new_rows.json', dict(columns=['company_code', 'trade_date', 'open', 'high', 'low', 'close', 'volume'], rows=rows))
        cur.executemany('INSERT INTO price_daily(company_code,trade_date,open,high,low,close,volume) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (company_code,trade_date) DO NOTHING', rows)
        after = snapshot(cur)
        assert all(after.get(k) == v for k, v in before.items()), 'Existing price row changed'
        assert len(after) - len(before) == len(rows), 'Append count mismatch'
    save(output / 'after.json', after)
    result = dict(created_at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(), source=str(source),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), prior_latest=latest,
        latest={code: str(prices.loc[prices.AssetCode == code, 'Date'].max().date()) for code in latest},
        before_count=len(before), after_count=len(after), inserted=len(rows), existing_unchanged=True,
        scope='Only three domestic companies, dates newer than their recorded maximum. Global stocks not refreshed here.', model_api_calls=0)
    save(output / 'summary.json', result)
    print('PRICE_DB', json.dumps(result, ensure_ascii=False, default=str), flush=True)


def refresh(output, publish_cache=False):
    from dotenv import dotenv_values
    values = dotenv_values(ROOT.parent / 'All_Agent/.env')
    os.environ.update({key: value for key, value in values.items() if value is not None})
    os.environ.update(PGCONNECT_TIMEOUT='10', PGOPTIONS='-c statement_timeout=30000', OFFICIAL_FORCE_REFRESH='0')
    logging.disable(logging.WARNING)
    output.mkdir(parents=True, exist_ok=False)
    before = document_snapshot()
    save(output / 'postgres_before.json', before)
    from app.collectors.company_official_collector import OFFICIAL_RSS_SOURCES, _collect_rss_source
    cfg = next(c for c in OFFICIAL_RSS_SOURCES if c['source'] == 'samsung_global_newsroom')
    inserted = _collect_rss_source(dict(cfg, max_entries=12, raw_dir=str(output / 'official')))
    after = document_snapshot()
    save(output / 'postgres_after.json', after)
    unchanged = all(after[table].get(key) == value for table, rows in before.items() for key, value in rows.items())
    assert unchanged, 'Existing documents or chunks changed'
    new_ids = sorted(after['documents'].keys() - before['documents'].keys())
    from app.db.postgres import get_pg_conn
    with get_pg_conn() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT doc_uid, title, url, published_at, content, extra FROM tech_documents WHERE doc_uid = ANY(%s)", (new_ids,))
        documents = [dict(zip([d[0] for d in cursor.description], row)) for row in cursor.fetchall()]
    save(output / 'official_documents.json', documents)
    print('OFFICIAL', json.dumps({'inserted': inserted, 'existing_unchanged': unchanged}), flush=True)

    from market_agent import market_agent as market
    market.OUT_DIR = output / 'market'
    market.OUT_DIR.mkdir()
    sources = {}
    active = ROOT / 'market_agent/market_agent_data'
    archive = ROOT.parent / 'All_Agent/market_agent/market_agent_data'
    for name in ('market_price_data.csv', 'market_flow_data.csv'):
        source = active / name if (active / name).exists() else archive / name
        sources[str(source)] = hashlib.sha256(source.read_bytes()).hexdigest()
        shutil.copy2(source, market.OUT_DIR / name)
        shutil.copy2(source, output / ('before_' + name))
    for name, value in list(vars(market).items()):
        if name.endswith('_FILE') and isinstance(value, Path) and name != 'KEY_FILE':
            setattr(market, name, market.OUT_DIR / value.name)
    prices, flows = market.MarketAgent(use_gpt=False).collect(max_pages=3)
    summary = dict(created_at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        official_inserted=inserted, original_db_documents_unchanged=unchanged,
        before_counts={k: len(v) for k, v in before.items()}, after_counts={k: len(v) for k, v in after.items()},
        source_file_hashes=sources, price_rows=len(prices), flow_rows=len(flows),
        price_latest=prices.groupby('AssetCode')['Date'].max().astype(str).to_dict(),
        flow_latest=flows.groupby('AssetCode')['Date'].max().astype(str).to_dict(),
        model_api_calls=0, model_cost_usd=0, published_cache=publish_cache)
    # Never publish an empty/regressed Samsung refresh. Other assets retain their
    # recorded dates even when a provider is unavailable.
    import pandas as pd
    old = pd.read_csv(output / 'before_market_price_data.csv', dtype={'AssetCode': str})
    assert prices.loc[prices.AssetCode == '005930', 'Date'].max() >= pd.to_datetime(old.loc[old.AssetCode == '005930', 'Date']).max()
    assert all(hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest for path, digest in sources.items())
    save(output / 'summary.json', summary)
    if publish_cache:
        active.mkdir(parents=True, exist_ok=True)
        for name in ('market_price_data.csv', 'market_flow_data.csv'):
            shutil.copy2(market.OUT_DIR / name, active / name)
        save(active / 'refresh_manifest.json', dict(summary, preserved_run=str(output)))
        sync_price_cache(output / 'price_db', active / 'market_price_data.csv')
    print('SUMMARY', json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-cache', action='store_true')
    parser.add_argument('--sync-price-db-only', action='store_true', help='Append newer domestic prices from the active cache without refetching data')
    args = parser.parse_args()
    if args.sync_price_db_only:
        sync_price_cache(args.output.resolve(), ROOT / 'market_agent/market_agent_data/market_price_data.csv')
    else:
        refresh(args.output.resolve(), args.publish_cache)
