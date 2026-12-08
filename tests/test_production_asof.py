"""Offline future-sentinel checks on the real production retrieval boundaries."""
import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'economy_agent/src'),str(ROOT/'semiconductor_agent_design')]
import retrieval_time as rt


class ProductionAsOfTests(unittest.TestCase):
    def test_lexical_backend_future_results_cannot_escape_merge(self):
        from app.rag import lexical
        rows = [dict(id='old',text='Samsung HBM original body '*8,published_at='2026-09-01T12:00:00+00:00',score=1),
                dict(id='future',text='Samsung HBM FUTURE_SENTINEL '*8,published_at='2026-09-04T12:00:00+00:00',score=100)]
        with rt.scope('2026-09-03'),patch.object(lexical,'_search_qdrant_payload',return_value=rows),patch.object(lexical,'_search_postgres_chunks',return_value=[]):
            result=lexical.search_lexical_payload('Samsung HBM',top_k=1)
        self.assertEqual([r['id'] for r in result],['old'])

    def test_time_boundaries_unknown_timezone_and_scope_restore(self):
        with rt.scope('2026-09-03'):
            self.assertTrue(rt.visible('2026-09-02T08:00:00+09:00'))
            self.assertFalse(rt.visible('2026-09-03T09:00:00+09:00'))
            self.assertFalse(rt.visible(None))
            self.assertFalse(rt.visible('2026-09-02'))
            self.assertFalse(rt.visible('2026-09-02',zone='America/Chicago'))
            self.assertTrue(rt.visible('2026-09-01',zone='America/Chicago'))
            with self.assertRaises(ValueError):
                with rt.scope('2026-09-04'):pass
        self.assertIsNone(rt.cutoff())

    def test_async_cutoff_is_carried_through_await(self):
        @rt.tool
        async def worker(as_of=''):
            await asyncio.sleep(0)
            return dict(seen=rt.cutoff().isoformat())
        value=asyncio.run(worker(as_of='2026-09-03'))
        self.assertTrue(value['seen'].startswith('2026-09-03T09:00:00'))
        self.assertIsNone(rt.cutoff())

    def test_chroma_filters_ids_before_vector_ranking_and_unknown_is_excluded(self):
        from macro_agent.db.vector import repository as repo
        collection=Mock();collection.count.return_value=102
        meta=lambda date:dict(published_date=date,url='https://www.bok.or.kr/a',source_type='news')
        collection.get.return_value=dict(ids=['old','unknown']+[f'future{i}' for i in range(100)],
            metadatas=[meta('2026-09-01'),meta(None)]+[meta('2026-09-04') for _ in range(100)])
        def query(**kwargs):
            self.assertEqual(kwargs['ids'],['old']);self.assertEqual(kwargs['n_results'],1)
            return dict(documents=[['Eligible original DB body '*5]],metadatas=[[meta('2026-09-01')]],distances=[[.1]])
        collection.query.side_effect=query
        with rt.scope('2026-09-03'),patch.object(repo,'get_collection',return_value=collection):
            found=repo.query_vector_db('금리',n_results=1)
        self.assertEqual(len(found),1)

    def test_technology_sql_filters_chunks_and_documents_before_limit(self):
        from app.rag import lexical
        cursor=Mock();cursor.fetchall.return_value=[];cursor.description=[]
        cursor.__enter__=Mock(return_value=cursor);cursor.__exit__=Mock(return_value=False)
        connection=Mock();connection.cursor.return_value=cursor
        connection.__enter__=Mock(return_value=connection);connection.__exit__=Mock(return_value=False)
        with rt.scope('2026-09-03'),patch('app.db.postgres.get_pg_conn',return_value=connection):
            self.assertEqual(lexical._search_postgres_chunks('Samsung HBM',company='005930'),[])
        self.assertEqual(cursor.execute.call_count,2)
        for call in cursor.execute.call_args_list:
            sql,params=call.args
            self.assertLess(sql.index('d.published_at < %s'),sql.index('LIMIT %s'))
            self.assertEqual(params[-2],rt.parse_cutoff('2026-09-03'))

    def test_technical_secondary_market_sql_uses_cutoff_not_today(self):
        from app.agent import steps
        cursor=Mock();cursor.fetchall.return_value=[]
        cursor.__enter__=Mock(return_value=cursor);cursor.__exit__=Mock(return_value=False)
        connection=Mock();connection.cursor.return_value=cursor
        connection.__enter__=Mock(return_value=connection);connection.__exit__=Mock(return_value=False)
        with rt.scope('2026-09-03'),patch('app.db.postgres.get_pg_conn',return_value=connection):
            self.assertEqual(steps._get_company_price_changes(['005930']),[])
        sql,params=cursor.execute.call_args.args
        self.assertNotIn('CURRENT_DATE',sql)
        self.assertIn('trade_date < %s::date',sql)
        self.assertEqual(str(params[1]),'2026-09-03')

    def test_market_future_sentinel_does_not_change_features_or_escape_in_raw_prices(self):
        import pandas as pd
        from market_agent import market_agent as market
        days=pd.bdate_range('2025-01-01',periods=300)
        prices=pd.DataFrame([dict(Date=d,AssetCode='005930',AssetName='Samsung',Market='KR',Source='fixture',
            Open=100+i,High=101+i,Low=99+i,Close=100+i,Volume=1000,Value=100000) for i,d in enumerate(days)])
        flows=pd.DataFrame(columns=['Date','AssetCode','AssetName','Market','Source','InvestorType','NetBuyVolume'])
        end=days[-2].strftime('%Y-%m-%d')
        poison=prices.copy();poison.loc[poison.Date>=days[-2],'Close']=1e12
        with TemporaryDirectory() as temp,patch.object(market,'OUT_DIR',Path(temp)),rt.scope(end):
            a=market.MarketFeatureBuilder().build(prices.copy(),flows.copy())
            b=market.MarketFeatureBuilder().build(poison.copy(),flows.copy())
            pd.testing.assert_frame_equal(a,b)
            self.assertLess(a.Date.max(),days[-2])
            with patch.object(market.pd,'read_csv',side_effect=[poison,flows]),patch.object(market.MarketAgent,'generate_report',return_value={}):
                result=market.MarketAgent(use_gpt=False).run(collect_data=False)
            self.assertTrue((result['price_df'].Date<days[-2]).all())
            with self.assertRaises(ValueError):market.MarketAgent(use_gpt=False).run(collect_data=True)

    def test_news_unknown_future_and_same_cutoff_are_removed_before_limit(self):
        from search_agent.db_retrieval import search_from_db
        with TemporaryDirectory() as temp:
            path=Path(temp)/'news.db'
            with sqlite3.connect(path) as con:
                con.execute('CREATE TABLE news(id INTEGER,title TEXT,url TEXT,content TEXT,description TEXT,pub_date TEXT)')
                con.executemany('INSERT INTO news VALUES(?,?,?,?,?,?)',[(1,'test old','u','Original body','','2026-09-01 12:00:00'),
                    (2,'test future','u','FUTURE_SENTINEL','','2026-09-04 12:00:00'),
                    (3,'test unknown','u','UNKNOWN_SENTINEL','',None)])
            con.close()
            with rt.scope('2026-09-03'),patch.dict('os.environ',NEWS_DB_PATH=str(path)):
                value=search_from_db('test',1)
            self.assertEqual(value['news_count'],1)
            self.assertEqual(value['evidence_metadata']['documents'][0]['content'],'Original body')
            self.assertNotIn('SENTINEL',json.dumps(value))

    def test_macro_unknown_release_is_filtered_in_sql_before_aggregation(self):
        from macro_agent.db.timescale import repository as repo
        cursor=Mock();cursor.fetchall.return_value=[]
        cursor.__enter__=Mock(return_value=cursor);cursor.__exit__=Mock(return_value=False)
        connection=Mock();connection.cursor.return_value=cursor
        @contextmanager
        def get_connection():yield connection
        with rt.scope('2026-09-03'),patch.object(repo,'get_connection',get_connection):
            self.assertEqual(repo.get_macro_ts_features(),{})
        sql,params=cursor.execute.call_args.args
        self.assertIn("metadata->>'published_at'",sql)
        self.assertIn('ELSE false END',sql)
        self.assertIn('FROM eligible_macro',sql)
        self.assertEqual(params['cutoff'],rt.parse_cutoff('2026-09-03'))


if __name__=='__main__':unittest.main()
