import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'semiconductor_agent_design')]
import independent_reasoning as ir
from app.rag import lexical
from market_agent import market_agent as market
import pandas as pd
from test_live_evidence import load_file


class ProductionRefreshTests(unittest.TestCase):
    def test_official_collection_uses_body_and_preserves_publication_date(self):
        from app.collectors import company_official_collector as collector
        response = Mock(text='feed', content=b'feed')
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.get.return_value = response
        import feedparser
        entry = feedparser.FeedParserDict(title='Samsung HBM samples', link='https://example.invalid/article',
            published='Fri, 29 May 2026 08:01:00 +0000', summary='Short snippet',
            content=[{'value': '<p>' + 'Samsung Electronics announced sample shipments. ' * 5 + '</p>'}])
        with patch.object(collector.httpx, 'Client', return_value=client), \
             patch.object(collector.feedparser, 'parse', return_value=SimpleNamespace(entries=[entry, dict(entry, content=[])])), \
             patch.object(collector, '_upsert_doc_and_chunks', return_value=True) as insert:
            count = collector._collect_rss_source(dict(source='samsung_global_newsroom', company_code='005930',
                url='https://example.invalid/feed', require_body=True))
        self.assertEqual(count, 1)
        saved = insert.call_args.kwargs
        self.assertEqual(saved['published_at'].isoformat(), '2026-05-29T08:01:00+00:00')
        self.assertGreater(len(saved['summary']), 100)
        self.assertNotIn('<p>', saved['summary'])
        self.assertEqual(saved['extra']['content_basis'], 'rss_content')

    def test_company_and_nonempty_filters_precede_selection(self):
        rows = [dict(id='empty', doc_uid='empty', title='Samsung HBM', text='', score=100),
                dict(id='other', doc_uid='other', title='SK hynix HBM', text='SK hynix ships memory.', company='000660', score=99),
                dict(id='good', doc_uid='good', title='Samsung HBM', text='Samsung Electronics ships HBM samples.', company='005930', score=1)]
        with patch.object(lexical, '_search_qdrant_payload', return_value=[]), \
             patch.object(lexical, '_search_postgres_chunks', return_value=rows):
            found = lexical.search_lexical_payload('Samsung HBM', top_k=1, company='005930')
        self.assertEqual([row['id'] for row in found], ['good'])
        self.assertEqual(lexical.requested_company('Samsung HBM 삼성전자'), '005930')
        self.assertIsNone(lexical.requested_company('삼성전자와 SK하이닉스 비교'))
        self.assertIsNone(lexical.requested_company('memory communication'))
        self.assertFalse(lexical.company_matches(dict(title='Memory paper', text='Bibliography: Samsung.'), '005930'))
        self.assertFalse(lexical.company_matches(dict(title='Samsung comparison', text='Samsung', company='000660'), '005930'))
        self.assertFalse(lexical.usable_body(dict(title='HBM standard', text='HBM standard')))
        clause, params = lexical._company_sql('005930', 'c.chunk_text')
        self.assertIn('c.chunk_text', clause)
        self.assertIn('%s', clause)
        self.assertIn('%samsung%', params)

    def test_pipeline_preserves_company_or_stops_without_llm(self):
        steps = SimpleNamespace(**{name: Mock() for name in (
            'calc_expected_value', 'competitive_map', 'context_collect', 'market_check', 'tech_evaluate')})
        pipeline = load_file('semiconductor_agent_design/app/agent/pipeline.py', {
            'app.agent.steps': steps, 'app.agent.reporter': SimpleNamespace(build_report=Mock())})
        source = dict(title='Samsung HBM', text='Samsung Electronics ships memory.', company='005930',
                      doc_uid='official', published_at='2026-05-29', url='https://example.invalid/official')
        search = Mock(return_value=[source])
        with patch.dict(sys.modules, {'app.rag.retriever': SimpleNamespace(search=search)}), \
             patch.object(pipeline, 'run', side_effect=lambda event, **kw: event) as run:
            event = pipeline.run_from_rag('Samsung HBM')
            self.assertEqual(event.company_hint, '005930')
            search.assert_called_once_with('Samsung HBM', top_k=24, filter_company='005930')
            search.return_value = [dict(source, text='')]
            with self.assertRaises(LookupError):
                pipeline.run_from_rag('Samsung HBM')
            self.assertEqual(run.call_count, 1)

    def test_weak_news_cannot_become_direction_even_with_confident_mechanism(self):
        from evidence_contract import text_source
        task = '삼성전자 기준일: 2026-10-19 1/7/30달력일 분석'
        for body in ['개인 투자자가 삼성전자 투자 손실 경험을 밝혔다.', '삼성전자 임원 수가 1118명으로 집계됐다.']:
            source = text_source('search:weak', body, metadata={'published_at': '2026-10-18'})
            items, _ = ir.catalog([source], task)
            primary = next(iter(items))
            row = ir.Hypothesis(primary_evidence_id=primary, supporting_evidence_ids=[], direction='Bearish',
                mechanism='투자심리 약화가 매도 주문 증가로 이어진다면 하락할 수 있다.',
                counter_condition='매수 수요가 늘면 하락 가설은 약화된다.', missing='대표성과 실제 주문 변화를 확인하지 못했다.')
            self.assertIn('news_material_company_event_not_supported', ir.admission_issues('news', row, items, [source], task, 30))
            schema = ir.bind_analysis(items, 'news', task).model_json_schema()
            self.assertEqual(schema['$defs']['Hypothesis']['properties']['direction']['enum'], ['판단 유보'])
            records = [dict(role=role, context=ir.context_for([source], task), analysis={f'd{d}':
                (row.model_dump() if role == 'news' else dict(row.model_dump(), primary_evidence_id=None, direction='판단 유보'))
                for d in (1, 7, 30)}) for role in ir.ROLES]
            self.assertEqual(ir.inference_candidates([source], task, records), [])
        self.assertEqual(ir.news_support_issues(task, [dict(kind='document', quote='삼성전자는 신규 제품 출하를 시작했다고 발표했다.')]), [])

    def test_flow_gaps_do_not_create_twenty_day_statistics(self):
        days = pd.bdate_range('2026-09-01', periods=30)
        prices = pd.DataFrame([dict(Date=day, AssetCode='005930', AssetName='Samsung', Market='KR_STOCK',
            Source='test', Open=100+i, High=101+i, Low=99+i, Close=100+i, Volume=100) for i, day in enumerate(days)])
        flows = pd.DataFrame([dict(Date=day, AssetCode='005930', AssetName='Samsung', Market='KR_STOCK',
            Source='test', InvestorType=kind, NetBuyVolume=1) for day in list(days[:20])+list(days[-5:])
            for kind in ['Foreign', 'Institution']])
        with TemporaryDirectory() as temp, patch.object(market, 'OUT_DIR', Path(temp)), \
             patch.object(market, 'FEATURE_FILE', Path(temp)/'features.csv'):
            features = market.MarketFeatureBuilder().build(prices, flows)
        last = features.iloc[-1]
        self.assertTrue(pd.isna(last['Foreign_20D']))
        self.assertEqual(last['Foreign_5D'], 5)
        report = market.MarketReporter().generate_report_for_asset(last)
        self.assertEqual(report['data_sources'][1]['as_of_date'], str(days[-1].date()))
        self.assertIn('연속 20개', ' '.join(report['limitations']))

    def test_document_abstention_binds_original_quote_and_rejects_unsupported_direction(self):
        from evidence_contract import text_source
        task = '삼성전자 기준일: 2026-10-19 1/7/30달력일 분석'
        for role, prefix, body in [('news', 'search', '개인 투자자가 삼성전자 투자 손실 경험을 밝혔다.'),
                ('semiconductor', 'technology', '삼성전자는 연간 HBM 매출 확대를 예상한다고 발표했다.')]:
            source = text_source(prefix+':old', body, metadata={'published_at': '2026-02-12'})
            items, _ = ir.catalog([source], task)
            primary = next(iter(items))
            bound = ir.bind_analysis(items, role, task)
            fields = bound.model_json_schema()['$defs']['Hypothesis']['properties']
            self.assertEqual(fields['direction']['enum'], ['판단 유보'])
            self.assertNotIn('mechanism', fields)
            self.assertIn('evidence_assessment', fields)
            wire = dict(primary_evidence_id=primary, supporting_evidence_ids=[], direction='판단 유보',
                **{k: fields[k]['enum'][0] for k in ('evidence_assessment', 'required_validation', 'unverified_limits')})
            result = bound.model_validate({f'd{d}': copy.deepcopy(wire) for d in (1, 7, 30)})
            from evidence_claims import readable_excerpt
            self.assertIn(readable_excerpt(items[primary]['quote']), result.d1.mechanism)
            self.assertIn('2026-02-12', result.d1.mechanism)
            invalid = {f'd{d}': dict(wire, direction='Bullish') for d in (1, 7, 30)}
            with self.assertRaises(ValueError):
                bound.model_validate(invalid)
            invalid = {f'd{d}': dict(wire, evidence_assessment='개인 손실 때문에 삼성전자 주가가 하락할 수 있다.') for d in (1, 7, 30)}
            with self.assertRaises(ValueError):
                bound.model_validate(invalid)
            if role == 'semiconductor':
                row = result.d1.model_copy(update={'direction': 'Bullish'})
                self.assertIn('technical_forecast_timing_not_supported', ir.admission_issues(role, row, items, [source], task, 1))
        scheduled = [dict(kind='document', quote='삼성전자는 2026-10-25에 실적 발표를 할 예정이다.')]
        self.assertTrue(ir.technical_support_issues(task, scheduled, 1))
        self.assertEqual(ir.technical_support_issues(task, scheduled, 7), [])

    def test_material_support_cannot_promote_personal_primary(self):
        from evidence_contract import text_source
        task = '삼성전자 기준일: 2026-10-19 1/7/30달력일 분석'
        sources = [text_source('search:weak', '개인 투자자가 삼성전자 투자 손실 경험을 밝혔다.', metadata={'published_at': '2026-10-18'}),
            text_source('search:strong', '삼성전자는 신규 제품 출하를 시작했다고 발표했다.', metadata={'published_at': '2026-10-18'})]
        items, _ = ir.catalog(sources, task)
        weak, strong = list(items)
        row = ir.Hypothesis(primary_evidence_id=weak, supporting_evidence_ids=[strong], direction='Bearish',
            mechanism='매도 주문이 확대된다면 하락할 수 있다.', counter_condition='신규 매수 수요가 늘면 하락 가설은 약화된다.',
            missing='대표성과 실제 주문 변화를 확인하지 못했다.')
        self.assertIn('personal_anecdote_not_forecast_evidence', ir.admission_issues('news', row, items, sources, task, 7))

    def test_mobile_flow_ignores_intraday_and_missing_values(self):
        response = Mock()
        response.json.return_value = [dict(itemCode='005930', bizdate='20261019', foreignerPureBuyQuant='+5', organPureBuyQuant='+4'),
            dict(itemCode='005930', bizdate='20261016', foreignerPureBuyQuant='+1,000', organPureBuyQuant='-'),
            dict(itemCode='000660', bizdate='20261016', foreignerPureBuyQuant='8')]
        collector = market.MarketDataCollector('2026-10-01', '2026-10-18', {}, {}, {})
        with TemporaryDirectory() as temp, patch.object(market, 'OUT_DIR', Path(temp)), \
             patch.object(market.requests, 'get', return_value=response):
            found = collector.fetch_naver_mobile_flow('005930', 'Samsung')
        self.assertEqual(len(found), 1)
        self.assertEqual(found.iloc[0].NetBuyVolume, 1000)
        self.assertEqual(found.iloc[0].InvestorType, 'Foreign')


if __name__ == '__main__':
    unittest.main()
