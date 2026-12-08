import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest

from domain_reasoning import (FORECAST_POLICY, normalize_forecasts, bound_forecasts, basis_observations,
    repair_forecast_explanations, run_pipeline, report_issues)
from test_domain_reasoning import sources, TASK, fake_value


SAVED = Path('benchmarks/runs/evidence_balance_three_cases_20261020_v4/predictions.json')


def fixture():
    result = next(r for r in json.loads(SAVED.read_text(encoding='utf8'))
                  if r['case_id']=='MAPS-V2-20260226-000660' and r['condition']=='generic_panel')
    call = next(c for c in result['calls'] if c['phase']=='final')
    p = json.loads(call['request']['messages'][1]['content'])
    p['forecast_policy'] = 'evidence_roles_v11'
    raw = json.loads(call['response']['content'])
    for row in raw.values():
        row.pop('supporting_basis_ids');row.pop('opposing_basis_ids')
        down = row['scale_multiple'] < 0
        row.update(evidence_roles=[
            dict(basis_id='market:0',observation_ids=list(basis_observations(p,'market:0')),
                 role='supporting' if down else 'opposing',interpretation='reversal_risk',
                 reason='과매수에서 조정할 가능성은 미검증 역추세 가정이며 반전 발생을 관측한 것은 아니다.'),
            dict(basis_id='market:2',observation_ids=list(basis_observations(p,'market:2')),
                 role='opposing' if down else 'supporting',interpretation='trend_continuation',
                 reason='MACD가 시그널 위에 있다는 관측에서 상승 모멘텀 지속을 가정한다.')],
            rationale='관측된 추세 지속과 RSI 조정 위험 중 해당 기간의 효과를 비교한 미검증 점추정이다.',
            priority_reason='해당 기간에서 추세 지속과 조정 위험을 비교한 모델의 미검증 가정이다.',
            counter_condition=('MACD가 시그널 위에 머물면 하락 가설이 약해질 수 있다.' if down else
                               'MACD가 시그널 아래로 내려가면 상승 가설이 약해질 수 있다.'),
            magnitude_assumption='선택한 배수는 관측의 인과 효과를 보정하지 않은 합성 점추정 가정이다.',
            limitations='미래 반전 시점과 기업별 수급은 미확인이고 배수는 통계적으로 보정하지 않았다.',
            no_opposing_reason=None)
    return p, raw


class ObservationRoleTests(unittest.TestCase):
    def test_opposite_signs_have_consistent_individual_roles_and_isolate_bad_period(self):
        p, raw = fixture()
        good, errors = normalize_forecasts(raw, p)
        self.assertFalse(errors)
        self.assertEqual(good.d1.supporting_basis_ids,['market:0'])
        self.assertEqual(good.d7.supporting_basis_ids,['market:2'])
        changes = [dict(role='supporting'),dict(interpretation='trend_continuation'),
                   dict(observation_ids=['market:indicator:000660:Volume@0']),
                   dict(observation_ids=['market:indicator:000660:MA20@0'])]
        for update in changes:
            bad = deepcopy(raw);bad['d7']['evidence_roles'][0].update(update)
            rows, failures = normalize_forecasts(bad,p)
            self.assertEqual(set(failures),{'7'},update)
            self.assertEqual((rows.d1,rows.d30),(good.d1,good.d30))
        bad=deepcopy(raw)
        bad['d7']['evidence_roles'].append(dict(bad['d7']['evidence_roles'][0],role='supporting'))
        self.assertIn('contradicts assigned role',normalize_forecasts(bad,p)[1]['7'][0])

    def test_mixed_bundle_cannot_hide_volume_or_assign_upward_ma_to_down_without_scenario(self):
        p,raw=fixture()
        role=raw['d7']['evidence_roles'][0]
        role.update(basis_id='market:observations',observation_ids=['market:indicator:000660:MA20@0'],
                    interpretation='trend_continuation')
        self.assertIn('contradicts assigned role',normalize_forecasts(raw,p)[1]['7'][0])
        role.update(interpretation='reversal_risk',reason='가격이 평균 위에 있어 하방 조정을 택하는 미검증 역추세 가정이다.')
        self.assertFalse(normalize_forecasts(raw,p)[1])
        role['observation_ids'].append('market:indicator:000660:Volume@0')
        self.assertEqual(set(normalize_forecasts(raw,p)[1]),{'7'})
        self.assertNotIn('market:indicator:000660:Volume@0',json.dumps(bound_forecasts(p).model_json_schema()))

    def test_rsi_counter_error_gets_negative_sign_guidance_and_freezes_roles(self):
        p,raw=fixture(); original=deepcopy(raw)
        raw['d1']['counter_condition']='RSI가 70 이하로 내려가거나 변동성이 과거 중앙값 이하로 낮아지면 조정 가능성이 줄어들 수 있다.'
        raw['d7']['priority_reason']='높은 변동성은 주가 조정의 가능성을 높인다.'
        self.assertEqual(set(normalize_forecasts(raw,p)[1]),{'1','7'})
        async def ask(phase,system,request,schema):
            self.assertLess(request['counter_corrections']['d1']['frozen_return_pct'],0)
            self.assertIn('시그널 위',request['counter_corrections']['d1']['macd_example'])
            fields=('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','no_opposing_reason','evidence_roles')
            return {key:{f:original[key][f] for f in fields} for key in ('d1','d7')}
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
        self.assertFalse(errors);self.assertEqual(audit['accepted_horizons'],['d1','d7'])
        self.assertEqual([r.model_dump() for r in rows.d1.evidence_roles],raw['d1']['evidence_roles'])
        self.assertEqual(rows.d30,normalize_forecasts(original,p)[0].d30)

    def test_role_patch_freezes_observations_and_preserves_scale_only_explanation(self):
        p,raw=fixture(); original=deepcopy(raw)
        raw['d7']['evidence_roles'][0]['role']='supporting'
        async def repair(phase,system,request,schema):
            fields=('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','no_opposing_reason','evidence_roles')
            patch={f:original['d7'][f] for f in fields}
            patch['magnitude_assumption']='과거 변동성은 크기의 단위로만 사용하고 0.5배는 미검증 판단이다.'
            return {'d7':patch}
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,repair))
        self.assertFalse(errors);self.assertEqual(audit['accepted_horizons'],['d7'])
        self.assertEqual(rows.d7.scale_multiple,original['d7']['scale_multiple'])
        async def forged(*args):
            patch=await repair(*args)
            patch['d7']['evidence_roles'][0]['observation_ids']=['market:indicator:000660:MA20@0']
            return patch
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,forged))
        self.assertEqual(set(errors),{'7'});self.assertIsNotNone(rows.d1);self.assertIsNotNone(rows.d30)
        self.assertTrue(audit.get('failure') or audit.get('rejected_patch_errors'))

    def test_repair_schema_rejects_bad_role_and_allows_deduplicating_wrong_interpretation(self):
        p,raw=fixture()
        original=deepcopy(raw)
        raw['d7']['evidence_roles'].append(dict(raw['d7']['evidence_roles'][0],
            role='supporting',interpretation='trend_continuation'))
        async def repair(phase,system,request,schema):
            fields=('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','no_opposing_reason','evidence_roles')
            bad={'d7':{f:raw['d7'][f] for f in fields}}
            with self.assertRaises(ValueError):schema.model_validate(bad)
            return {'d7':{f:original['d7'][f] for f in fields}}
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,repair))
        self.assertFalse(errors);self.assertEqual(audit['accepted_horizons'],['d7'])
        self.assertEqual(len(rows.d7.evidence_roles),2)

    def test_separate_volatility_limitation_is_not_directional_but_role_text_must_agree(self):
        p,raw=fixture()
        raw['d7']['rationale']='주가 상승 가능성이 있지만, 변동성은 과거 중앙값보다 높아 예측의 불확실성이 크다.'
        self.assertFalse(normalize_forecasts(raw,p)[1])
        raw['d7']['priority_reason']='RSI 과매수와 MACD 상승 모멘텀이 중기 상승을 지지한다고 판단했다.'
        self.assertIn('rsi_adjustment_risk',normalize_forecasts(raw,dict(p,forecast_policy='evidence_roles_v9'))[1]['7'][0])
        original=deepcopy(raw)
        rows,errors=normalize_forecasts(raw,p)
        self.assertFalse(errors);self.assertEqual(raw,original)
        self.assertEqual(rows.d7.scale_multiple,raw['d7']['scale_multiple'])
        self.assertIn('코드 생성',rows.d7.priority_reason)
        self.assertEqual(rows.d7.explanation_normalization[0]['original'],raw['d7']['priority_reason'])

    def test_current_shared_pipeline_and_old_saved_reports_remain_readable(self):
        async def ask(phase,system,payload,schema):return fake_value(phase,payload)
        report=asyncio.run(run_pipeline(sources(),TASK,ask))
        self.assertFalse(report.forecast_errors)
        self.assertFalse(report_issues(report,sources(),TASK,report.analyses))
        for result in json.loads(SAVED.read_text(encoding='utf8')):
            from domain_reasoning import DomainReport
            self.assertEqual(DomainReport.model_validate(result['report']).model_dump(),result['report'])

    def test_uncertainty_becomes_context_without_inventing_an_adverse_event(self):
        p,raw=fixture()
        raw['d30']['evidence_roles'].append(dict(basis_id='news:0',
            observation_ids=list(basis_observations(p,'news:0')),role='opposing',
            interpretation='business_scenario',reason='실적의 기대 대비 차이와 경쟁 상황은 불확실하다.'))
        before=deepcopy(raw)
        rows,errors=normalize_forecasts(raw,p)
        self.assertFalse(errors);self.assertEqual(raw,before)
        self.assertEqual(rows.d30.evidence_roles[-1].role,'context_only')
        self.assertNotIn('news:0',rows.d30.opposing_basis_ids)
        self.assertEqual(rows.d30.scale_multiple,raw['d30']['scale_multiple'])
        self.assertEqual(rows.d30.explanation_normalization[0]['original']['role'],'opposing')


if __name__=='__main__':unittest.main()
