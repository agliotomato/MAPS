import json
from pathlib import Path
import unittest

from benchmarks.contribution import domain_sources
from domain_reasoning import (prepare,volatility_reference,volatility_claim_issues,rsi_interpretation_issues,field_payload,
    joint_payload,field_prompt,SEMANTIC_POLICY,HorizonForecast,forecast_semantic_issues)


class VolatilityReferenceTests(unittest.TestCase):
    def test_same_frozen_history_reproduces_indicator_and_excludes_current_baseline_endpoint(self):
        manifest=json.loads(Path('outputs/retrospective_evaluation_inputs_20261019_v3/manifest.json').read_text(encoding='utf-8'))
        entry=next(r for r in manifest['cases'] if r['id']=='MAPS-V2-20260105-005930')
        packet=json.loads(Path(entry['packet']['path']).read_text(encoding='utf-8'))
        sources,_=domain_sources(packet)
        context,items,excluded=prepare(sources,'005930 기준일: 2026-01-05, 1/7/30달력일')
        ref=context['volatility_reference']
        self.assertEqual((ref['status'],ref['comparison'],ref['prior_windows']),('available','above',231))
        self.assertEqual(ref['as_of'],'2026-01-02');self.assertEqual(ref['prior_last_endpoint'],'2025-12-30')
        self.assertAlmostEqual(ref['current_fraction'],0.026719039105941252)
        self.assertAlmostEqual(ref['prior_median_fraction'],0.020612425072384307)
        for role in ('news','economy','market','semiconductor'):
            self.assertEqual(field_payload(context,items,excluded,role)['context']['volatility_reference'],ref)
        self.assertEqual(joint_payload(context,items,[])['context']['volatility_reference'],ref)
        self.assertNotIn('위험이 커질 수 있다',field_prompt('market'))
        prices=json.loads(next(s['text'] for s in sources if s['kind']=='price'))
        self.assertEqual(volatility_reference(prices[:40],items)['status'],'unavailable')
        changed=dict(items);key=next(k for k,v in items.items() if v['source_id'].endswith(':Volatility_20D'))
        changed[key]=dict(items[key],quote=json.dumps(dict(indicator='Volatility_20D',value=0.01)))
        self.assertEqual(volatility_reference(prices,changed)['reason'],'volatility_indicator_date_or_value_mismatch')

    def test_high_low_requires_a_matching_explicit_comparison(self):
        above=dict(status='available',comparison='above');below=dict(status='available',comparison='below')
        for text in ('변동성이 높아 위험이 존재한다.','변동성이 낮아 변동폭이 작다.',
                     '높은 변동성을 고려한다.','낮은 변동성을 고려한다.'):
            self.assertTrue(volatility_claim_issues(text,above))
        self.assertFalse(volatility_claim_issues('변동성은 과거 중앙값보다 높다.',above))
        self.assertFalse(volatility_claim_issues('변동성은 과거 중앙값보다 낮다.',below))
        self.assertIn('volatility_level_contradicts_reference',volatility_claim_issues('변동성은 과거 중앙값보다 낮다.',above))
        self.assertTrue(volatility_claim_issues('변동성은 과거 중앙값보다 높다.',dict(status='unavailable')))
        self.assertIn('volatility_level_does_not_establish_return_direction',volatility_claim_issues(
            '변동성이 과거 중앙값보다 높아 주가 하락이 예상된다.',above))
        for text in ('변동성의 높고 낮음을 판단할 수 없다.','변동성이 높아지면 변동폭이 커질 수 있다.',
                     '변동성이 유지된다면 손익 변동폭이 이어질 수 있다.'):
            self.assertFalse(volatility_claim_issues(text,above),text)
        self.assertIn('unchanged_volatility_does_not_establish_increased_risk',volatility_claim_issues(
            '만약 현재의 변동성이 지속된다면, 이는 투자자들에게 가격 변동 위험을 증가시킬 수 있다.',above))
        self.assertFalse(volatility_claim_issues('변동성이 가격 조정의 가능성을 높인다고 가정한다.',above))
        self.assertFalse(rsi_interpretation_issues('RSI와 MACD는 각각 과매수 상태와 상승 모멘텀을 나타낸다.'))

    def test_saved_b_c_same_metric_opposite_adjectives_are_both_rejected(self):
        rows=json.loads(Path('benchmarks/runs/samsung_consensus_rsi_repair_20261020_v3/predictions.json').read_text(encoding='utf-8'))
        for result in rows:
            if result['condition']=='single_llm':continue
            call=next(c for c in result['calls'] if c['phase']=='final');payload=json.loads(call['request']['messages'][1]['content'])
            row=HorizonForecast(**result['report']['forecasts']['d1'])
            # Saved v3 policy remains readable; the extra check is versioned.
            self.assertFalse(forecast_semantic_issues(row,payload))
            payload['semantic_policy']=SEMANTIC_POLICY
            payload['context']['volatility_reference']=dict(status='available',comparison='above')
            self.assertIn('volatility_level_requires_explicit_reference',forecast_semantic_issues(row,payload))
            # Both signs are still allowed with a descriptive observation and explicit assumption.
            clean=row.model_copy(update=dict(rationale='변동성은 과거 중앙값보다 높다. MACD는 시그널 위이며 RSI는 과매수다.',
                magnitude_assumption='변동성은 크기의 기준일 뿐이며 현재 방향과 배수는 미검증 가정이다.'))
            self.assertFalse(forecast_semantic_issues(clean,payload))
            if result['condition']=='specialist_panel':
                wrong=clean.model_copy(update=dict(counter_condition='MACD가 시그널 아래로 내려가면 하락 가설은 약해질 수 있다.'))
                self.assertIn('counter_condition_macd_supports_forecast',forecast_semantic_issues(wrong,payload))


if __name__=='__main__': unittest.main()
