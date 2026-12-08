import asyncio
import copy
import json
import unittest

from domain_reasoning import market_state, prepare, run_pipeline
from evidence_contract import text_source
from test_domain_reasoning import sources, fake_value, TASK


def with_metrics(values):
    return sources() + [text_source(f'market:indicator:005930:{name}',
        json.dumps(dict(indicator=name, value=value)), kind='metric',
        metadata=dict(as_of='2026-10-16', asset_code='005930')) for name,value in values.items()]


class MarketReadingTests(unittest.TestCase):
    def test_mixed_averages_and_rsi_are_not_collapsed_into_one_direction(self):
        context, items, _ = prepare(with_metrics(dict(MA20=120, MA30=115, MA60=100,
            MACD=5, MACD_Signal=3, MACD_Hist=2, RSI14=76.9)), TASK)
        result = market_state(context, items)
        self.assertEqual(result['price_vs_ma'], dict(MA20='below', MA30='below', MA60='above'))
        self.assertEqual(result['macd_vs_signal'], 'above')
        self.assertEqual(result['rsi_zone'], 'above_70')
        self.assertNotIn('direction', result)
        self.assertNotIn('crossover', result)

    def test_rsi_boundaries_missing_values_and_equal_macd(self):
        for rsi, expected in [(29.9,'below_30'), (30,'between_30_and_70'),
                (48.29,'between_30_and_70'), (70,'between_30_and_70'), (70.1,'above_70'), (None,None)]:
            context,items,_ = prepare(with_metrics(dict(RSI14=rsi,MACD=3,MACD_Signal=3,Foreign_5D=None)), TASK)
            result=market_state(context,items)
            self.assertEqual(result['rsi_zone'],expected)
            self.assertEqual(result['macd_vs_signal'],'equal')
            self.assertNotIn('Foreign_5D',result['metrics'])
        context,items,_=prepare(sources(),TASK)
        result=market_state(context,items)
        self.assertEqual(result['price_vs_ma'],{})
        self.assertIsNone(result['macd_vs_signal'])

    def test_future_indicator_cannot_override_snapshot(self):
        rows=with_metrics(dict(RSI14=48.29))
        future=copy.deepcopy(rows[-1])
        future['id']='market:indicator:005930:future'
        future['text']=json.dumps(dict(indicator='RSI14',value=99))
        future['metadata']['as_of']='2026-10-20'
        context,items,_=prepare(rows+[future],TASK)
        self.assertEqual(market_state(context,items)['metrics']['RSI14']['value'],48.29)

    def test_all_conditions_receive_same_arithmetic_without_losing_citations(self):
        states=[]
        for condition in ('single_llm','generic_panel','specialist_panel'):
            calls=[]
            async def ask(phase,system,payload,schema):
                calls.append((phase,payload))
                return fake_value(phase,payload)
            report=asyncio.run(run_pipeline(with_metrics(dict(MACD=5,MACD_Signal=3,RSI14=76.9)),
                TASK,ask,condition=condition))
            final=calls[-1][1]
            states.append(final['market_state'])
            self.assertFalse(report.forecast_errors)
            for phase,payload in calls[:-1]:
                if phase=='analysis_market':
                    self.assertEqual(payload['market_state'],final['market_state'])
                else:
                    self.assertNotIn('market_state',payload)
            from domain_reasoning import basis_observations
            available={oid for key in final['basis'] for oid in basis_observations(final,key)}
            self.assertTrue({v['evidence_id'] for v in final['market_state']['metrics'].values()} <= available)
        self.assertEqual(states[0],states[1])
        self.assertEqual(states[1],states[2])


if __name__=='__main__':
    unittest.main()
