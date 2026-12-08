"""Offline checks of historical feature parity, calendar drafts and leakage boundaries."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from datetime import date, timedelta

import pandas as pd
from benchmarks import contribution as c
from integration_tools import market_indicator_sources
from market_agent.market_agent import MarketFeatureBuilder
from scripts.prepare_historical_development import calendar_draft


class HistoricalDevelopmentTests(unittest.TestCase):
    def test_shared_market_features_and_missing_flows(self):
        packet = json.loads(Path('benchmarks/contribution_fixture.json').read_text(encoding='utf8'))
        c.validate_packet(packet)
        original = deepcopy(packet)
        with patch.object(Path, 'write_text', side_effect=AssertionError('No feature cache writes')):
            sources, _ = c.domain_sources(packet)
        prices = next(s for s in sources if s['kind'] == 'price')
        df = pd.DataFrame(json.loads(prices['text']))
        live = market_indicator_sources(MarketFeatureBuilder().add_price_features(df))
        historical = [s for s in sources if ':indicator:' in s['id']]
        self.assertEqual([s['text'] for s in historical], [s['text'] for s in live])
        self.assertEqual(len(historical), 14)
        self.assertEqual(sum(json.loads(s['text'])['value'] is not None for s in historical), 10)
        self.assertTrue(all(s['metadata']['parent_source_id'] == prices['id'] for s in historical))
        self.assertTrue(all(s['metadata']['as_of'] == df.Date.iloc[-1] for s in historical))
        self.assertEqual(packet, original)

    def test_future_input_rejected_before_feature_calculation_or_model(self):
        packet = json.loads(Path('benchmarks/contribution_fixture.json').read_text(encoding='utf8'))
        price = next(s for s in packet['evidence'] if s['kind'] == 'price')
        price['payload']['rows'][-1]['trade_date'] = packet['as_of'][:10]
        with patch.object(MarketFeatureBuilder, 'add_price_features', side_effect=AssertionError('Future inputs reached feature builder')):
            with self.assertRaises(ValueError):
                asyncio.run(c.run_domain_condition(packet, 'specialist_panel', lambda _: self.fail('API call')))

    def test_calendar_uses_saved_holidays_and_keeps_unknown_availability(self):
        case = dict(company_code='005930', as_of='2025-11-03T09:00:00+09:00')
        cal = calendar_draft(case, '2025-10-27', {2025:dict(block1=[dict(calnd_dd='2025-11-04')])})
        self.assertNotIn('2025-11-04', cal['sessions'])
        self.assertNotIn('2025-11-01', cal['sessions'])
        self.assertEqual(next(d for d in cal['sessions'] if d >= '2025-11-04'), '2025-11-05')
        self.assertIsNone(cal['available_at'])
        self.assertFalse(cal['eligible'])
        with self.assertRaises(ValueError):
            calendar_draft(case, '2024-10-27', {2025:dict(block1=[])})

    def test_provisional_scoring_freezes_inputs_before_reading_endpoints(self):
        from scripts.check_historical_development import provisional_score, CONDITIONS
        from scripts.prepare_historical_development import save, sha_file
        with TemporaryDirectory() as folder:
            root = Path(folder)
            packet = dict(id='synthetic', company_code='005930', as_of='2025-11-03T09:00:00+09:00',
                evidence=[dict(kind='price', payload=dict(rows=[dict(trade_date='2025-10-31',close=100)]))],
                limitations=['SYNTHETIC_ONLY','NOT_EVALUATION_ELIGIBLE'])
            sessions = [(date(2025,10,31)+timedelta(days=i)).isoformat() for i in range(34)
                        if (date(2025,10,31)+timedelta(days=i)).weekday()<5]
            save(root/'input.json',packet)
            save(root/'calendar.json',dict(sessions=sessions))
            save(root/'plan.json',dict(input_sha256=c.sha(packet),calendar_sha256=sha_file(root/'calendar.json')))
            prices=root/'raw.csv'
            prices.write_text('일자,종가\n2025/10/31,100\n2025/11/04,101\n2025/11/10,99\n2025/12/03,110\n',encoding='cp949')
            with self.assertRaises(FileNotFoundError):
                provisional_score(root,prices,sha_file(prices))
            results=[dict(case_id=packet['id'],original_input_sha256=c.sha(packet),condition=cond,
                predictions={str(h):dict(prediction='UP',reason='valid',expected_return_pct=1.0)
                             for h in (1,7,30)}) for cond in CONDITIONS]
            save(root/'predictions.json',results)
            save(root/'generation_complete.json',dict(predictions_sha256=sha_file(root/'predictions.json')))
            scored=provisional_score(root,prices,sha_file(prices))
            self.assertFalse(scored['eligible'])
            self.assertFalse(scored['main_gold_released'])
            self.assertAlmostEqual(scored['observed']['7']['raw_return_pct'],-1)
            self.assertAlmostEqual(scored['scores']['specialist_panel']['7']['magnitude']['mae_percentage_points'],2)
            self.assertIsNone(scored['scores']['specialist_panel']['7']['direction']['mcc_all'])
            save(root/'changed.json',{})
            (root/'predictions.json').write_text('[]',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'Predictions changed'):
                provisional_score(root,prices,'bad')


if __name__ == '__main__':
    unittest.main()
