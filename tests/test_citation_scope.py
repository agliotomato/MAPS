"""Stored, label-free positive/negative controls for v27 prose and citations."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest

from domain_reasoning import (
    normalize_forecasts, repair_forecast_explanations, forecast_field_issues,
    rsi_role_claim_issues, role_citation_issues, basis_observations,
    isolated_role_reason_issues,
)
from financial_claims import asserted_consensus
from tests.test_reference_role_contract import bounded_patch


def saved_citation_response(version, name):
    path = Path(f'benchmarks/runs/zero_rsi_live_20261021_v{version}/results/MAPS-V2-{name}.json')
    result = json.loads(path.read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase'] == 'final')
    payload = json.loads(call['request']['messages'][1]['content'])
    payload['forecast_policy'] = 'evidence_roles_v27'
    raw = json.loads(call['response']['content'])
    audit = result['report'].get('semantic_repair') or {}
    for key, patch in audit.get('patches', {}).items():
        raw[key].update(patch)
    for key, changes in audit.get('code_explanation_corrections', {}).items():
        for field, change in changes.items():
            raw[key][field] = change['original']
    return payload, raw, result


def local_patch(request, schema):
    patch = bounded_patch(request)
    for key, value in patch.items():
        if options := request.get('constrained_counter_options', {}).get(key):
            value['counter_condition'] = options[0]
        for role in value['evidence_roles']:
            role.pop('role', None)
            role.pop('effect_source', None)
    return schema.model_validate(patch).model_dump()


def saved_citation_fixed_response(version, name):
    path=Path(f'benchmarks/runs/citation_scope_fixed_live_20261021_v{version}/results/MAPS-V2-{name}.json')
    result=json.loads(path.read_text(encoding='utf8'))
    call=next(c for c in result['calls'] if c['phase']=='final')
    payload=json.loads(call['request']['messages'][1]['content'])
    payload['forecast_policy']='evidence_roles_v29'
    raw=json.loads(call['response']['content'])
    audit=result['report'].get('semantic_repair') or {}
    for key,patch in audit.get('patches',{}).items():
        raw[key].update(patch)
    for key,changes in audit.get('code_explanation_corrections',{}).items():
        for field,change in changes.items():
            raw[key][field]=change['original']
    return payload,raw,result


class CitationScopeTests(unittest.TestCase):
    def test_four_false_positives_are_kept_verbatim_and_real_joint_claims_fail(self):
        for name, keys, field in (
            ('20251103-000660__specialist_panel', ('d1','d7','d30'), 'magnitude_assumption'),
            ('20251112-005930__specialist_panel', ('d1',), 'limitations'),
        ):
            p, raw, _ = saved_citation_response(2, name)
            original = deepcopy(raw)
            async def ask(phase, system, request, schema):
                return local_patch(request, schema)
            rows, errors, audit = asyncio.run(repair_forecast_explanations(raw, p, ask))
            self.assertFalse(errors)
            self.assertEqual(raw, original)
            for key in keys:
                self.assertEqual(getattr(getattr(rows,key),field), raw[key][field])
        p, raw, _ = saved_citation_response(2, '20251103-000660__specialist_panel')
        row = normalize_forecasts(raw, dict(p, semantic_policy=None))[0].d1
        normal = raw['d1']['magnitude_assumption']
        self.assertFalse(rsi_role_claim_issues(normal,row,p))
        for text in (
            'RSI의 과매수 상태와 MACD의 상승 모멘텀이 모두 하락 신호를 시사한다.',
            'RSI의 과매수 상태와 MACD의 상승 모멘텀을 고려하여 둘 다 하락 신호로 해석했다.',
            'RSI의 과매도 상태와 MACD의 상승 모멘텀을 고려하여 조정 가능성을 반영했다.',
        ):
            self.assertTrue(rsi_role_claim_issues(text,row,p), text)

    def test_embedded_consensus_question_does_not_hide_real_assertions(self):
        for text in (
            '삼성전자의 실적 발표가 시장 기대를 초과했는지에 대한 정보가 부족하다.',
            '실적이 컨센서스를 상회했는지 알 수 없다.',
        ):
            self.assertFalse(list(asserted_consensus(text)), text)
        for text in (
            '삼성전자의 실적 발표가 시장 기대를 초과했다. MACD 자료가 부족하다.',
            '실적이 컨센서스를 상회했다; 다음 분기 자료는 부족하다.',
            '실적이 컨센서스를 상회했는지 정보가 부족하지만 매출은 시장 기대를 초과했다.',
        ):
            self.assertTrue(list(asserted_consensus(text)), text)

    def test_reversed_volatility_attribution_and_independent_or_negated_predicates(self):
        p, raw, _ = saved_citation_response(2, '20251121-000660__generic_panel')
        rows, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
        for key, row in rows:
            errors = forecast_field_issues(row, p)
            for field in ('magnitude_assumption','priority_reason'):
                self.assertIn('volatility_joint_directional_attribution', errors[field])
        row = rows.d1
        for text in (
            'MACD와 변동성 지표가 하락 모멘텀을 시사한다.',
            '변동성과 MACD가 상승 신호를 나타낸다.',
        ):
            self.assertIn('volatility_joint_directional_attribution',
                          forecast_field_issues(row.model_copy(update={'priority_reason':text}),p)['priority_reason'])
        for text in (
            'MACD와 변동성 지표가 하락 모멘텀을 시사하는 것은 아니다.',
            'MACD는 하락 모멘텀을 시사한다. 변동성은 과거 중앙값보다 높다.',
            'MACD의 하락 모멘텀과 변동성을 구분하여 검토했다.',
        ):
            self.assertNotIn('volatility_joint_directional_attribution',
                            forecast_field_issues(row.model_copy(update={'priority_reason':text}),p).get('priority_reason',[]))

    def test_ma_reason_requires_selected_metrics_not_an_old_single_close(self):
        p, raw, _ = saved_citation_response(2,'20251112-005930__single_llm')
        rows, _ = normalize_forecasts(raw,dict(p,semantic_policy=None))
        for key,row in rows:
            role=row.evidence_roles[0]
            self.assertEqual(role.observation_ids,['market:price:005930@0'])
            self.assertTrue(role_citation_issues(role,p))
            observations=basis_observations(p,role.basis_id)
            ids=[oid for oid,o in observations.items() if o.get('kind')=='metric'
                 and json.loads(o['quote'])['indicator'] in ('MA20','MA30','MA60')]
            self.assertEqual(len(ids),3)
            self.assertFalse(role_citation_issues(role.model_copy(update={'observation_ids':ids}),p))
            self.assertTrue(role_citation_issues(role.model_copy(update={'observation_ids':ids[:1]}),p))
            normal=role.model_copy(update={'reason':'이 종가 한 건으로 현재 이동평균 위에 있는지 판단할 수 없다.'})
            self.assertFalse(role_citation_issues(normal,p))
        _, errors=normalize_forecasts(raw,p)
        self.assertEqual(set(errors),{'1','7','30'})

    def test_saved_pair_repairs_prose_preserves_clean_fields_and_blocks_bad_citations(self):
        accepted=blocked=normal_roles=0
        for version in (1,2):
            for path in sorted(Path(f'benchmarks/runs/zero_rsi_live_20261021_v{version}/results').glob('*.json')):
                p,raw,_=saved_citation_response(version,path.stem.removeprefix('MAPS-V2-'))
                structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                async def ask(phase,system,request,schema):
                    return local_patch(request,schema)
                rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                expected_bad=path.stem.removeprefix('MAPS-V2-') in (
                    '20251103-000660__single_llm','20251112-005930__single_llm')
                self.assertEqual(bool(errors),expected_bad,(path,errors))
                for key,row in rows:
                    if row is None:
                        blocked+=1
                        self.assertTrue(any('ma_position_not_grounded_in_selected_observations' in e
                                            for e in errors[key[1:]]))
                        continue
                    accepted+=1
                    before=getattr(structural,key)
                    self.assertEqual((row.expected_return_pct,row.scale_multiple,row.evidence_roles),
                                     (before.expected_return_pct,before.scale_multiple,before.evidence_roles))
                    for field in ('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','opposition_review'):
                        if not forecast_field_issues(before,p).get(field):
                            self.assertEqual(getattr(row,field),getattr(before,field))
                    for role in row.evidence_roles:
                        normal_roles+=not isolated_role_reason_issues(role,row,p)
        self.assertEqual((accepted,blocked),(42,12))
        self.assertGreater(normal_roles,0)

    def test_clean_role_reasons_cannot_be_rewritten_during_other_repairs(self):
        p,raw,_=saved_citation_response(2,'20251103-000660__specialist_panel')
        raw['d1']['limitations']='현재 변동성이 높은 상태이다.'
        async def ask(phase,system,request,schema):
            patch=local_patch(request,schema)
            patch['d1']['evidence_roles'][0]['reason']='다른 정상 문장으로 바꾸려는 시도도 허용하지 않는다.'
            return patch
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
        self.assertIn('1',errors)
        self.assertIsNone(rows.d1)

    def test_v28_schema_uses_comparisons_and_keeps_raw_price_data_available(self):
        from domain_reasoning import bound_forecasts
        p,raw,_=saved_citation_response(2,'20251112-005930__single_llm')
        p['forecast_policy']='evidence_roles_v28'
        original=deepcopy(p['basis'])
        schema=bound_forecasts(p).model_json_schema()
        ids=set()
        for definition in schema['$defs'].values():
            obs=definition.get('properties',{}).get('observation_ids')
            if obs:
                item=obs['items']
                ids.update(item.get('enum',[]) or [item.get('const')])
        self.assertFalse(any(x and x.startswith('market:price:') and not x.endswith('@observed_returns') for x in ids))
        self.assertTrue(any(x and x.endswith('@observed_returns') for x in ids))
        self.assertTrue(any(x and ':MA20@' in x for x in ids))
        self.assertEqual(p['basis'],original)
        rows,errors=normalize_forecasts(raw,p)
        self.assertEqual(set(errors),{'1','7','30'})
        # Positive control changes only test input, never a stored response or
        # production repair. It proves the original schema has valid MA choices.
        for row in raw.values():
            role=row['evidence_roles'][0]
            role['observation_ids']=[oid for oid,o in basis_observations(p,role['basis_id']).items()
                if o.get('kind')=='metric' and json.loads(o['quote'])['indicator'] in ('MA20','MA30','MA60')]
        rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
        self.assertIsNotNone(rows.d1)
        self.assertFalse(role_citation_issues(rows.d1.evidence_roles[0],p))

    def test_v28_higher_lower_misses_and_saved_panel_prose_regression(self):
        p,raw,_=saved_citation_response(2,'20251112-005930__single_llm')
        p['forecast_policy']='evidence_roles_v28'
        from domain_reasoning import EvidenceRole
        role=EvidenceRole(basis_id=raw['d1']['evidence_roles'][0]['basis_id'],
                          observation_ids=['market:price:005930@0'],interpretation='trend_continuation',
                          role='supporting',reason='현재 주가는 20일 이동평균보다 낮습니다.')
        for text in ('현재 주가는 20일 이동평균보다 낮습니다.','현재 주가는 30일 및 60일 이동평균보다 높습니다.'):
            role.reason=text
            self.assertTrue(role_citation_issues(role,p))
        accepted=0
        for version in (1,2):
            for path in sorted(Path(f'benchmarks/runs/zero_rsi_live_20261021_v{version}/results').glob('*.json')):
                p,raw,_=saved_citation_response(version,path.stem.removeprefix('MAPS-V2-'))
                p['forecast_policy']='evidence_roles_v28'
                async def ask(phase,system,request,schema):
                    return local_patch(request,schema)
                rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                if path.stem.removeprefix('MAPS-V2-') in (
                        '20251103-000660__single_llm','20251112-005930__single_llm'):
                    self.assertEqual(set(errors),{'1','7','30'})
                else:
                    self.assertFalse(errors,(path,errors))
                    accepted+=3
        self.assertEqual(accepted,42)

    def test_v29_passive_macd_and_no_residual_joint_claim_vs_real_errors(self):
        from domain_reasoning import cited_market_claim_issues, atomic_counter_issues
        p,raw,_=saved_citation_fixed_response(2,'20251112-005930__specialist_panel')
        row=normalize_forecasts(raw,dict(p,semantic_policy=None))[0].d1
        self.assertFalse(cited_market_claim_issues('MACD가 시그널 아래에 있어 상승 모멘텀이 제한될 수 있다.',row,p))
        self.assertTrue(cited_market_claim_issues('MACD가 상승 모멘텀을 나타낸다.',row,p))
        self.assertTrue(rsi_role_claim_issues('MACD의 하향 모멘텀과 RSI의 중립 상태가 상승을 제한할 수 있다.',row,p))
        self.assertFalse(rsi_role_claim_issues('중립 RSI는 방향을 주지 않는다. MACD의 하향 모멘텀이 상승을 제한할 수 있다.',row,p))
        p,raw,_=saved_citation_fixed_response(2,'20251103-000660__specialist_panel')
        row=normalize_forecasts(raw,dict(p,semantic_policy=None))[0].d1
        self.assertFalse(rsi_role_claim_issues('이는 MACD의 상승 모멘텀과 RSI의 과매수 상태를 고려한 점추정이다.',row,p))
        for text in ('MACD의 상승 모멘텀과 RSI의 과매수 상태가 모두 하락 신호를 시사한다.',
                     'MACD의 상승 모멘텀과 RSI의 과매수 상태가 모두 하락 방향이다.'):
            self.assertTrue(rsi_role_claim_issues(text,row,p))
        for text in (
            '주가가 20일 이동평균선 아래로 하락하거나 MACD가 시그널선을 상향 돌파하면 상승 가능성이 높아질 수 있습니다.',
            '주가가 20일 이동평균선 위에 머물거나 MACD가 시그널선을 하향 돌파하면 하락 가능성이 높아질 수 있습니다.',
        ):
            self.assertIn('counter_condition_event_contradicts_stated_outcome',
                          atomic_counter_issues(text,0,strict=True,expanded=True,zero_outcome=True))
        self.assertFalse(atomic_counter_issues(
            '주가가 20일 이동평균선 아래로 내려가거나 MACD가 시그널선을 상향 돌파하면 0% 보합 가설이 약해질 수 있다.',
            0,strict=True,expanded=True,zero_outcome=True))

    def test_v29_saved_fixed_pair_keeps_normal_prose_and_repairs_only_actual_errors(self):
        periods=0
        for version in (1,2):
            for path in sorted(Path(f'benchmarks/runs/citation_scope_fixed_live_20261021_v{version}/results').glob('*.json')):
                p,raw,_=saved_citation_fixed_response(version,path.stem.removeprefix('MAPS-V2-'))
                structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                async def ask(phase,system,request,schema):
                    return local_patch(request,schema)
                rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                self.assertFalse(errors,(path,errors))
                for key,row in rows:
                    periods+=1
                    before=getattr(structural,key)
                    self.assertEqual((row.expected_return_pct,row.scale_multiple),
                                     (before.expected_return_pct,before.scale_multiple))
                    for index,(old_role,new_role) in enumerate(zip(before.evidence_roles,row.evidence_roles)):
                        self.assertEqual(old_role.model_dump(exclude={'reason'}),new_role.model_dump(exclude={'reason'}))
                        if old_role.reason != new_role.reason:
                            # This fixture also mislabeled an observed 28-day
                            # return as 30 days. It must no longer be frozen as
                            # normal merely because the old test missed it.
                            self.assertIn('30일 동안 주가가 12.991% 상승',old_role.reason)
                            self.assertIn('2025-10-14부터 2025-11-11까지 28일',new_role.reason)
                            self.assertTrue(any(c.get('field')==f'evidence_roles.{index}.reason'
                                and c.get('category')=='error'
                                and c.get('original')==old_role.reason and c.get('revised')==new_role.reason
                                for c in row.explanation_normalization or []))
                    for field in ('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','opposition_review'):
                        if not forecast_field_issues(before,p).get(field):
                            self.assertEqual(getattr(row,field),getattr(before,field))
                if version==2 and path.stem.endswith('20251103-000660__specialist_panel'):
                    self.assertEqual(rows.d1.magnitude_assumption,raw['d1']['magnitude_assumption'])
                if version==2 and path.stem.endswith('20251112-005930__specialist_panel'):
                    self.assertEqual(rows.d1.rationale,raw['d1']['rationale'])
                    self.assertNotEqual(rows.d7.rationale,raw['d7']['rationale'])
                if version==2 and path.stem.endswith('20251112-005930__single_llm'):
                    self.assertEqual(rows.d1.expected_return_pct,0)
                    self.assertNotEqual(rows.d1.counter_condition,raw['d1']['counter_condition'])
        self.assertEqual(periods,54)


if __name__ == '__main__':
    unittest.main()
