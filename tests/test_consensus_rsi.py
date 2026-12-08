import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest

from financial_claims import consensus_claim_issues
from domain_reasoning import (SEMANTIC_POLICY, HorizonForecast, finding_review_issues, forecast_semantic_issues,
    normalize_forecasts, repair_forecast_explanations, rsi_interpretation_issues, prepare, joint_payload)
from test_domain_reasoning import sources, TASK, fake_value


class ConsensusRSITests(unittest.TestCase):
    def test_consensus_requires_observed_same_subject_and_comparison_not_growth(self):
        claim='삼성전자의 3분기 실적이 시장 기대치를 초과했다.'
        for quote in ['삼성전자의 3분기 실적은 증가했다.',
                      '만약 삼성전자의 3분기 실적이 시장 기대치를 초과한다면 영향이 있을 수 있다.',
                      '삼성전자의 3분기 실적이 시장 기대치를 초과했는지는 미확인이다.',
                      'SK하이닉스의 3분기 실적이 시장 기대치를 초과했다.',
                      '삼성전자의 2분기 실적이 시장 기대치를 초과했다.',
                      '삼성전자의 DS 매출이 시장 기대치를 초과했다.']:
            self.assertTrue(consensus_claim_issues(claim,[dict(kind='document',quote=quote)]),quote)
        self.assertFalse(consensus_claim_issues(claim,[dict(kind='document',quote=claim)]))
        self.assertTrue(consensus_claim_issues(claim,[dict(kind='metric',quote=claim)]))
        self.assertTrue(consensus_claim_issues('삼성전자의 3분기 실적이 시장 기대치를 초과하고 수요가 성장할 수 있다.',[]))
        self.assertTrue(consensus_claim_issues(claim+' 그러나 기대치 비교는 미확인이다.',[]))

    def test_unknown_conditional_denied_and_other_business_facts_survive(self):
        for text in ['만약 실적이 시장 기대치를 초과한다면 긍정적인 영향이 있을 수 있다.',
                     '실적이 시장 기대치를 초과할 경우 매출 기대가 달라질 수 있다.',
                     '실적이 시장 기대치를 초과했는지는 미확인이다.',
                     '실적이 시장 기대치를 초과하지 않았다.',
                     '컨센서스 비교는 미확인이며 HBM 판매 확대는 관측됐다.']:
            self.assertFalse(consensus_claim_issues(text,[]),text)

    def test_rsi_guards_do_not_force_a_return_sign_or_reject_state_descriptions(self):
        for text in ['RSI와 MACD의 강한 상승 신호를 고려하여 상승을 예상한다.',
                     'RSI와 MACD가 하락 모멘텀을 시사한다.',
                     'RSI가 과매수이므로 가격 반전이 확정됐다.']:
            self.assertTrue(rsi_interpretation_issues(text),text)
        for text in ['RSI는 과매수이고 MACD는 시그널 위에 있다. 추세 지속을 가정한다.',
                     '과매수에서도 추세는 지속될 수 있다. 반전은 관측되지 않았다.',
                     'RSI 조정 위험을 우세하게 보는 역추세 가정으로 음수 배수를 선택한다.',
                     'RSI 조정 위험보다 MACD 상승 모멘텀을 우세하게 보는 가정으로 양수 배수를 선택한다.',
                     'RSI와 MACD를 동일한 상승 신호로 취급하지 않는다.']:
            self.assertFalse(rsi_interpretation_issues(text),text)
        for text in ['RSI가 70 이하로 하락하거나 MACD가 시그널 아래로 하락하면 상승 모멘텀이 약화될 수 있다.',
                     'RSI가 과매수 구간에서 하락하거나 MACD가 시그널 라인 아래로 내려가면 상승 모멘텀이 약화될 수 있습니다.',
                     'RSI가 70 이하로 내려가면 상승 전망이 약해질 수 있다.']:
            self.assertTrue(rsi_interpretation_issues(text,counter=True),text)
        for text in ['RSI가 70 이하로 내려가면 과매수 상태가 해소될 수 있다.',
                     'MACD가 시그널 위에 머물면 하락 가설은 약화될 수 있다.']:
            self.assertFalse(rsi_interpretation_issues(text,counter=True),text)
        self.assertIn('rsi_volatility_does_not_establish_return_direction',rsi_interpretation_issues(
            '과매수 상태와 상승 모멘텀이 지속되더라도 변동성이 높아 단기 조정 가능성을 고려하여 -0.5배로 설정했다.'))
        self.assertFalse(rsi_interpretation_issues(
            'RSI 조정 위험을 우세하게 놓는 미검증 역추세 가정이다. 변동성은 크기의 기준일 뿐이다.'))

    def test_bad_analysis_is_withheld_without_losing_its_quote(self):
        context,items,_=prepare(sources(),TASK)
        key=next(k for k in items if k.startswith('search:'))
        finding=fake_value('analysis_news',{'evidence':{key:items[key]}})
        finding['findings'][0]['uncertainty']='삼성전자의 실적이 시장 기대치를 초과했다. 시차는 미확인이다.'
        result=joint_payload(context,items,[dict(role='news',analysis=finding)])
        self.assertEqual(result['basis']['news:0']['analysis_status'],'observation_only')
        self.assertEqual(result['basis']['news:0']['observations'][0]['quote'],items[key]['quote'])

    def test_actual_saved_reports_and_local_repair_preserve_initial_forecast_numbers(self):
        rows=json.loads(Path('benchmarks/runs/samsung_semantic_repair_20261020_v5/predictions.json').read_text(encoding='utf-8'))
        for result in rows:
            call=next(c for c in result['calls'] if c['phase']=='final')
            payload=json.loads(call['request']['messages'][1]['content'])
            final=result['report']['forecasts']
            # Legacy v2 reports remain readable; checks are opt-in via v3.
            self.assertTrue(all(not forecast_semantic_issues(HorizonForecast(**row),payload) for row in final.values()))
            payload['semantic_policy']=SEMANTIC_POLICY
            errors={key:forecast_semantic_issues(HorizonForecast(**row),payload) for key,row in final.items()}
            self.assertTrue(all(errors.values()))
            if result['condition']=='generic_panel':
                self.assertIn('consensus_comparison_not_observed',errors['d30'])
            if result['condition']=='specialist_panel':
                self.assertNotIn('consensus_comparison_not_observed',errors['d1'])
                wire={k:{f:v for f,v in row.items() if f not in ('direction','expected_return_pct')} for k,row in final.items()}
                async def ask(phase,system,data,schema):
                    self.assertIn('claim_corrections',data)
                    return {k:dict(rationale='RSI는 과매수이며 MACD는 시그널 위다. 추세와 조정 위험을 비교한 미검증 가정이다.',
                        counter_condition=('MACD가 시그널 위에 머물면 하락 가설은 약화될 수 있다.' if k=='d1' else
                                           'MACD가 시그널 아래로 내려가면 상승 가설은 약화될 수 있다.'),
                        limitations='반전 발생과 시장 기대치 비교는 관측되지 않았다.',
                        magnitude_assumption='현재 배수는 검증 전 가정이며 크기와 방향의 통계적 타당성은 확인되지 않았다.') for k in data['invalid_forecasts']}
                corrected,remaining,audit=asyncio.run(repair_forecast_explanations(wire,payload,ask))
                self.assertFalse(remaining)
                self.assertEqual(corrected.d1.expected_return_pct,final['d1']['expected_return_pct'])
                self.assertEqual(corrected.d1.basis_ids,final['d1']['basis_ids'])


if __name__=='__main__': unittest.main()
