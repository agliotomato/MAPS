import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest

from domain_reasoning import (FORECAST_POLICY, SEMANTIC_POLICY, HorizonForecast, DomainReport,
    prepare, joint_payload, normalize_forecasts, repair_forecast_explanations, report_markdown, bound_forecasts)
from test_domain_reasoning import sources, TASK, fake_value


class EvidenceBalanceTests(unittest.TestCase):
    def fixture(self):
        context, items, _ = prepare(sources(), TASK)
        p = joint_payload(context, items, [])
        p.update(forecast_policy='evidence_balance_v5', semantic_policy=SEMANTIC_POLICY)
        raw = fake_value('final', p)
        return p, raw

    def test_reference_union_overlap_and_horizon_isolation(self):
        p, raw = self.fixture()
        key = next(iter(p['basis']))
        raw['d1']['opposing_basis_ids'] = [key]
        raw['d1']['no_opposing_reason'] = None
        raw['d1']['priority_reason'] = '같은 관측의 추세 지속과 반전 해석을 구분하고 지속을 우선하는 합성 가정이다.'
        good, errors = normalize_forecasts(raw, p)
        self.assertFalse(errors)
        self.assertEqual(good.d1.basis_ids, [key])
        for change in ({'opposing_basis_ids':['invented:0']},
                       {'supporting_basis_ids':[key,key]}, {'supporting_basis_ids':[]},
                       {'opposing_basis_ids':[], 'no_opposing_reason':None},
                       {'no_opposing_reason':'반대 근거가 있지만 없다고 표시한 잘못된 합성 입력이다.'},
                       {'priority_reason':' '*20}):
            broken=deepcopy(raw); broken['d1'].update(change)
            rows, errors=normalize_forecasts(broken,p)
            self.assertEqual(set(errors),{'1'}, change)
            self.assertIsNone(rows.d1)
            self.assertEqual((rows.d7,rows.d30),(good.d7,good.d30))
        for sign in (-0.5,0.0,0.5,None):
            raw['d1']['scale_multiple']=sign
            self.assertFalse(normalize_forecasts(raw,p)[1])

    def test_semantic_patch_checks_priority_and_freezes_both_lists(self):
        p, raw=self.fixture(); original=deepcopy(raw)
        raw['d1']['priority_reason']='변동성이 높아 주가 하락을 예상한다는 잘못된 가정이다.'
        before, errors=normalize_forecasts(raw,p)
        self.assertEqual(set(errors),{'1'})
        calls=[]
        async def ask(phase,system,request,schema):
            calls.append(phase)
            self.assertEqual(request['invalid_forecasts']['d1']['supporting_basis_ids'],raw['d1']['supporting_basis_ids'])
            fields=('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','no_opposing_reason')
            patch={k:original['d1'][k] for k in fields}
            return schema.model_validate({'d1':patch}).model_dump()
        rows, errors, audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
        self.assertEqual(calls,['final_semantic_repair']); self.assertFalse(errors)
        self.assertEqual(audit['accepted_horizons'],['d1'])
        for key in ('scale_multiple','supporting_basis_ids','opposing_basis_ids'):
            self.assertEqual(getattr(rows.d1,key),raw['d1'][key])
        self.assertEqual((rows.d7,rows.d30),(before.d7,before.d30))
        broken=deepcopy(original);broken['d1']['opposing_basis_ids']=['invented:0']
        async def never(*args): self.fail('Reference failure must not call explanation repair')
        self.assertIsNone(asyncio.run(repair_forecast_explanations(broken,p,never))[2])

    def test_patch_cannot_change_support_or_opposition(self):
        p, raw=self.fixture()
        raw['d1']['priority_reason']='변동성이 높아 주가 하락을 예상한다는 잘못된 가정이다.'
        before, initial=normalize_forecasts(raw,p)
        async def malicious(*args):
            patch={k:v for k,v in raw['d1'].items() if k!='scale_multiple'}
            patch['supporting_basis_ids']=[]
            return {'d1':patch}
        rows, errors, audit=asyncio.run(repair_forecast_explanations(raw,p,malicious))
        self.assertEqual(rows,before);self.assertEqual(errors,initial)
        self.assertFalse(audit['accepted_horizons']);self.assertIn('failure',audit)

    def test_dispersion_only_reference_is_not_a_directional_side(self):
        p,raw=self.fixture()
        p['basis']['market:vol']=dict(observations=[dict(kind='metric',source_id='market:indicator:Volatility_20D',
            quote='{"indicator":"Volatility_20D","value":0.03}')])
        raw['d7']['opposing_basis_ids']=['market:vol'];raw['d7']['no_opposing_reason']=None
        rows,errors=normalize_forecasts(raw,dict(p,forecast_policy='evidence_balance_v4'))
        self.assertEqual(set(errors),{'7'})
        self.assertIn('Dispersion/volume-only',errors['7'][0])
        self.assertIsNotNone(rows.d1);self.assertIsNotNone(rows.d30)
        # The first balanced wire version remains readable under its original rule.
        self.assertFalse(normalize_forecasts(raw,dict(p,forecast_policy='evidence_balance_v3'))[1])
        # Current generation cannot select an ID that its local role validator rejects.
        schema=bound_forecasts(p).model_json_schema()
        field=schema['$defs']['SignedForecast']['properties']['opposing_basis_ids']
        self.assertNotIn('market:vol',field['items'].get('enum',[field['items'].get('const')]))
        self.assertEqual(set(normalize_forecasts(raw,p)[1]),{'7'})

    def test_old_reports_keep_their_shape_and_new_reports_render_balance(self):
        saved=json.loads(Path('benchmarks/runs/samsung_volatility_repair_20261020_v2/predictions.json').read_text(encoding='utf8'))
        for result in saved:
            report=DomainReport.model_validate(result['report'])
            self.assertEqual(report.model_dump(),result['report'])
        p,raw=self.fixture();rows,errors=normalize_forecasts(raw,p)
        report=DomainReport(contract_version='domain_impact_v1',context=p['context'],analyses=[],
                            forecasts=rows,forecast_policy=FORECAST_POLICY,forecast_errors=errors)
        rendered=report_markdown({'status':'valid','issues':[]},report)
        for label in ('지지 근거:', '반대 근거:', '우선 선택 이유:', '반대 근거 없음의 이유:'):
            self.assertIn(label,rendered)


if __name__=='__main__': unittest.main()
