import copy
import asyncio
import json
from pathlib import Path
import unittest

from domain_reasoning import (SEMANTIC_POLICY, HorizonForecast, forecast_semantic_issues,
    finding_review_issues, joint_payload, normalize_forecasts, prepare, market_psychology_issues,
    repair_forecast_explanations)
from evidence_contract import text_source
from independent_reasoning import counter_condition_issues
from test_domain_reasoning import sources, TASK, fake_value


class DomainSemanticTests(unittest.TestCase):
    def repair_case(self):
        rows=json.loads(Path('benchmarks/runs/samsung_semantic_news_20261020_v1/predictions.json').read_text(encoding='utf-8'))
        result=next(r for r in rows if r['condition']=='specialist_panel')
        call=result['calls'][-1]
        return result,json.loads(call['request']['messages'][1]['content']),json.loads(call['response']['content'])

    def good_patch(self, raw):
        patch={k:raw['d1'][k] for k in ('rationale','counter_condition','limitations','magnitude_assumption')}
        patch['counter_condition']='주가가 이동평균 위에서 더 상승하면 하락 가설이 약화될 수 있다.'
        patch['rationale']='RSI의 조정 가능성을 이동평균 상회의 상승 추세보다 우세하게 가정한다.'
        return {'d1':patch}

    def test_one_patch_freezes_numbers_ids_and_other_periods(self):
        _,payload,raw=self.repair_case()
        original=copy.deepcopy(raw)
        before,_=normalize_forecasts(raw,payload)
        calls=[]
        async def ask(phase,system,request,schema):
            calls.append(phase)
            self.assertLess(request['invalid_forecasts']['d1']['expected_return_pct'],0)
            self.assertIn('하락 예측',request['counter_corrections']['d1']['required_change'])
            return schema.model_validate(self.good_patch(raw)).model_dump()
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,payload,ask))
        self.assertEqual(calls,['final_semantic_repair'])
        self.assertFalse(errors)
        self.assertEqual(audit['accepted_horizons'],['d1'])
        self.assertEqual(rows.d1.scale_multiple,raw['d1']['scale_multiple'])
        self.assertEqual(rows.d1.basis_ids,raw['d1']['basis_ids'])
        self.assertLess(rows.d1.expected_return_pct,0)
        self.assertEqual(rows.d7,before.d7)
        self.assertEqual(rows.d30,before.d30)
        self.assertEqual(raw,original)

    def test_failed_or_malicious_patch_never_retries_or_erases_other_periods(self):
        _,payload,raw=self.repair_case()
        before,old_errors=normalize_forecasts(raw,payload)
        for mode in ('still_wrong','bad_schema','transport','change_number'):
            calls=[]
            async def ask(*args):
                calls.append(args[0])
                if mode=='transport':
                    raise RuntimeError('simulated transport failure')
                patch=self.good_patch(raw)
                if mode=='still_wrong': patch['d1']['counter_condition']=raw['d1']['counter_condition']
                if mode=='bad_schema': del patch['d1']['rationale']
                if mode=='change_number': patch['d1']['scale_multiple']=1.0
                return patch
            rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,payload,ask))
            self.assertEqual(calls,['final_semantic_repair'])
            self.assertEqual(rows,before)
            self.assertEqual(errors,old_errors)
            self.assertFalse(audit['accepted_horizons'])

    def test_structural_failure_is_not_repairable_and_benchmark_opt_in_is_explicit(self):
        old,payload,raw=self.repair_case()
        async def never(*args): self.fail('Unexpected repair request')
        broken=copy.deepcopy(raw)
        broken['d1']['basis_ids']=['invented:0']
        rows,errors,audit=asyncio.run(repair_forecast_explanations(broken,payload,never))
        self.assertIsNone(audit)
        self.assertEqual(set(errors),{'1'})
        fixed=copy.deepcopy(raw)
        fixed['d1'].update(self.good_patch(raw)['d1'])
        self.assertIsNone(asyncio.run(repair_forecast_explanations(fixed,payload,never))[2])
        from benchmarks import contribution as c
        from scripts.prepare_historical_development import ROOT,read
        plan=read(ROOT/'benchmarks/runs/samsung_semantic_news_20261020_v1/plan.json')
        packet=read(ROOT/plan['packet']['path'])
        for attempts in (0,1):
            phases=[]
            originals={call['phase']:call['response'] for call in old['calls']}
            def generate(request):
                phase=request['response_format']['json_schema']['name']
                phases.append(phase)
                if phase!='final_semantic_repair':
                    return copy.deepcopy(originals[phase])
                patch=self.good_patch(raw)
                invalid=json.loads(request['messages'][1]['content'])['invalid_forecasts']
                for key in invalid:
                    if key not in patch:
                        patch[key]={k:raw[key][k] for k in ('rationale','counter_condition','limitations','magnitude_assumption')}
                        patch[key]['counter_condition']='제품 수요가 감소하면 상승 가설이 약화될 수 있다.'
                return dict(content=json.dumps(patch),finish_reason='stop')
            result=asyncio.run(c.run_domain_condition(packet,'specialist_panel',generate,development=True,
                mock=True,generation=dict(plan['generation'],semantic_repair_attempts=attempts,
                                          forecast_policy='signed_scalar_partial_v2')))
            self.assertIsNone(result['failure'])
            self.assertEqual(len(phases),5+attempts)
            self.assertEqual(result['final_validation']['status'],'complete' if attempts else 'partial_failure')

    def test_repair_transport_requires_explicit_budgeted_phase_and_obeys_request_cap(self):
        from tempfile import TemporaryDirectory
        import httpx
        from benchmarks.request_runner import RequestRunner
        from scripts.prepare_historical_development import read,save
        root=Path('benchmarks/runs/samsung_semantic_repair_20261020_v1')
        plan=read(root/'plan.json')
        result=next(r for r in read(root/'predictions.json') if r['condition']=='specialist_panel')
        request=next(c['request'] for c in result['calls'] if c['phase']=='final_semantic_repair')
        _,_,raw=self.repair_case()
        with TemporaryDirectory() as tmp:
            for allowed in (0,1):
                path=Path(tmp)/str(allowed)
                save(path/'plan.json',dict(generation=dict(plan['generation'],semantic_repair_attempts=allowed)))
                sent=[]
                def handler(req):
                    sent.append(req)
                    return httpx.Response(200,json=dict(id='mock-repair',object='chat.completion',created=0,
                        model=plan['generation']['model_snapshot'],choices=[dict(index=0,finish_reason='stop',
                            message=dict(role='assistant',content=json.dumps(self.good_patch(raw))))],
                        usage=dict(prompt_tokens=100,completion_tokens=100,total_tokens=200,
                            prompt_tokens_details=dict(cached_tokens=0))))
                runner=RequestRunner(path/'transport',max_requests=1,max_cost_usd='1',opening_accounted_usd='0',
                    protocol_path=path/'plan.json',mock_handler=handler)
                try:
                    response=runner(request)
                    self.assertEqual(response['transport']['attempted'],bool(allowed))
                    self.assertEqual(len(sent),allowed)
                    self.assertFalse(runner(request)['transport']['attempted'])
                    self.assertEqual(len(sent),allowed)
                    if allowed: self.assertEqual(response['finish_reason'],'stop')
                finally:
                    runner.close()

    def test_psychology_repair_explains_the_error_and_accepts_periods_independently(self):
        results=json.loads(Path('benchmarks/runs/samsung_semantic_news_20261020_v1/predictions.json').read_text(encoding='utf-8'))
        call=next(r for r in results if r['condition']=='single_llm')['calls'][0]
        raw=json.loads(call['response']['content'])
        payload=json.loads(call['request']['messages'][1]['content'])
        async def ask(phase,system,request,schema):
            self.assertIn('매수세가 강하다',request['correction_instructions'])
            patches={key:{k:v for k,v in row.items() if k not in ('basis_ids','scale_multiple')}
                     for key,row in raw.items()}
            for key in ('d1','d30'):
                patches[key]['rationale']='MACD가 시그널 위라는 관측에 추세 지속을 가정하며 RSI 과매수에 따른 조정 위험도 남아 있다.'
            return patches
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,payload,ask))
        self.assertEqual(set(errors),{'7'})
        self.assertEqual(audit['accepted_horizons'],['d1','d30'])
        self.assertEqual(rows.d1.scale_multiple,raw['d1']['scale_multiple'])
        self.assertIsNone(rows.d7)

    def test_news_condition_cannot_invent_confidence_without_a_measured_observation(self):
        _,payload,raw=self.repair_case()
        fixed=copy.deepcopy(raw)
        fixed['d1']['counter_condition']=self.good_patch(raw)['d1']['counter_condition']
        # The old market-only policy stays readable; the new policy closes this gap.
        self.assertFalse(normalize_forecasts(fixed,payload)[1])
        payload['semantic_policy']=SEMANTIC_POLICY
        self.assertIn('investor_psychology_not_observed_in_cited_inputs',normalize_forecasts(fixed,payload)[1]['1'][0])
        finding=dict(impact_channel='만약 실적이 기대치를 넘으면 투자자 신뢰를 높일 수 있다.',
            counter_condition='기대치에 미달하면 영향은 제한될 수 있다.',uncertainty='시장 기대치 비교는 미확인이다.')
        self.assertTrue(finding_review_issues('news',finding,[dict(quote='삼성전자 매출은 33.1조원이다.')]))
        finding['impact_channel']='만약 설문의 낙관 응답 비율이 유지된다면 조사된 투자 심리가 이어질 수 있다.'
        self.assertFalse(finding_review_issues('news',finding,[dict(quote='투자자 설문 조사에서 낙관 응답 비율은 60%다.')]))

    def test_news_body_context_preserves_business_quotes_without_rewriting(self):
        body='삼성전자는 분기 실적을 발표했다. DS 부문 매출은 증가했다. 회사는 HBM3E 판매 확대와 서버 SSD 수요를 설명했다. HBM4는 고객에게 샘플을 공급 중이다. 내년 HBM4 양산 계획은 당시 전망이다.'
        source=text_source('search:issuer',body,metadata={'published_at':'2026-10-15'})
        _,items,blocked=prepare([source],TASK)
        self.assertEqual(len(items),5)
        self.assertFalse(blocked['blocked_evidence'])
        self.assertTrue(all(v['quote'] in body for v in items.values()))

    def test_context_never_bypasses_anecdotes_foreign_sources_or_materiality(self):
        cases=[('삼성전자 개인 투자자 손실 경험담이다. 개인 투자자는 매출 증가를 기대했다.',0),
            ('삼성전자 개인 투자자 손실 경험담이다. 그는 매출 증가를 기대했다.',0),
            ('SK하이닉스가 실적을 발표했다. 회사의 매출이 증가했다.',0),
            ('삼성전자와 TSMC가 경쟁한다. TSMC 매출이 증가했다. 회사는 양산을 시작했다.',0),
            ('삼성전자가 제품을 소개했다. SK하이닉스가 실적을 발표했다. 회사의 매출이 증가했다.',0),
            ('삼성전자는 회의를 열었다. 임직원 수는 늘었다.',0),
            ('회사의 매출이 증가했다.',0),
            ('삼성전자는 매출 증가를 발표했다. 개인 투자자는 투자 손실 경험담을 말했다.',1)]
        for text,count in cases:
            with self.subTest(text=text):
                source=text_source('search:issuer',text,metadata={'published_at':'2026-10-15','title':'삼성전자 실적'})
                _,items,_=prepare([source],TASK)
                self.assertEqual(len(items),count)
        future=text_source('search:future','삼성전자는 매출 증가를 발표했다. 회사는 양산을 시작했다.',
            metadata={'published_at':'2026-10-20'})
        self.assertFalse(prepare([future],TASK)[1])

    def test_psychology_is_withheld_but_price_risk_and_explicit_unknowns_survive(self):
        for text in ['만약 변동성이 유지된다면 투자자의 경계심을 높일 수 있다.',
                     '만약 거래량이 증가한다면 시장 관심이 증가할 수 있다.',
                     '거래량 비율이 평균 이상으로 매수세가 지속되고 있다.',
                     '시장 심리는 미확인이다. 그러나 변동성으로 경계심이 증가한다.']:
            self.assertTrue(market_psychology_issues(text))
        for text in ['만약 변동성이 이어진다면 손익 변동 위험이 커질 수 있다.',
                     '투자자 심리는 관측되지 않았으므로 단정하지 않는다.',
                     '거래량 증가로 투자자 관심을 추론하지 않는다.']:
            self.assertFalse(market_psychology_issues(text))
        context,items,_=prepare(sources(),TASK)
        key=next(k for k in items if k.startswith('market:'))
        finding=fake_value('analysis_market',{'evidence':{key:items[key]}})
        finding['findings'][0]['counter_condition']='변동성이 감소하면 투자자 경계심이 완화될 수 있다.'
        self.assertTrue(finding_review_issues('market',finding['findings'][0]))
        payload=joint_payload(context,items,[dict(role='market',analysis=finding)])
        self.assertEqual(payload['basis']['market:0']['analysis_status'],'observation_only')
        self.assertEqual(payload['basis']['market:0']['observations'][0]['quote'],items[key]['quote'])

    def test_counter_polarity_is_symmetric_and_does_not_invert_macro_rates(self):
        for direction,text in [('Bearish','주가가 이동평균선 아래로 하락하면, 상승 추세가 약화될 수 있다.'),
                               ('Bearish','MACD가 시그널 라인 아래로 하락하면 상승 모멘텀이 약화될 수 있다.'),
                               ('Bullish','MACD가 시그널 라인 위로 상승하면 하락 모멘텀이 약화될 수 있다.'),
                               ('Bullish','주가가 이동평균선 위로 상승하면, 하락 압력이 약화될 수 있다.')]:
            self.assertIn('counter_condition_weakens_opposite_direction',counter_condition_issues(direction,'조건부 전망이다.',text))
        for direction,text in [('Bearish','주가가 평균선을 상회하면 하락 가설이 약화될 수 있다.'),
                               ('Bullish','수요가 감소하면 주가 상승 가설이 약화될 수 있다.'),
                               ('Bearish','금리가 하락하면 기업 비용이 감소할 수 있다.')]:
            self.assertFalse(counter_condition_issues(direction,'조건부 전망이다.',text))

    def test_preserved_actual_failures_are_detected_locally_without_rescoring_history(self):
        rows=json.loads(Path('benchmarks/runs/samsung_market_reading_20261020_v1/predictions.json').read_text(encoding='utf-8'))
        old=next(r for r in rows if r['condition']=='specialist_panel')
        payload=json.loads(old['calls'][-1]['request']['messages'][1]['content'])
        raw=json.loads(old['calls'][-1]['response']['content'])
        original=copy.deepcopy(raw)
        self.assertFalse(normalize_forecasts(raw,payload)[1])  # Legacy policy remains readable.
        payload['semantic_policy']=SEMANTIC_POLICY
        forecasts,errors=normalize_forecasts(raw,payload)
        self.assertEqual(set(errors),{'1','7','30'})
        self.assertIn('counter_condition_weakens_opposite_direction',errors['1'][0])
        self.assertIn('volatility_level_requires_explicit_reference',errors['30'][0])
        self.assertIsNone(forecasts.d30)
        self.assertEqual(raw,original)
        repaired=copy.deepcopy(raw)
        repaired['d1']['rationale']='RSI의 조정 가능성을 이동평균 상회의 상승 추세보다 우세하게 가정한다.'
        repaired['d1']['counter_condition']='주가가 이동평균 위에서 더 상승하면 하락 가설이 약화될 수 있다.'
        repaired['d1']['magnitude_assumption']='과매수 조정 위험을 근거로 음수 배수를 가정하며 통계적 보정은 없다.'
        payload_mixed=copy.deepcopy(payload)
        repaired['d1']['basis_ids'].append('news:0')
        self.assertFalse(forecast_semantic_issues(HorizonForecast.model_validate(dict(repaired['d1'],
            direction='NON_UP',expected_return_pct=old['report']['forecasts']['d1']['expected_return_pct'])),payload_mixed))
        repaired['d1']['rationale']='변동성이 높아 투자자 경계심이 커지고 가격이 하락할 수 있다.'
        self.assertIsNone(normalize_forecasts(repaired,payload_mixed)[0].d1)


if __name__=='__main__':
    unittest.main()
