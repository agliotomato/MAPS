"""Saved v29 failures and normal sentences; no API calls or price labels."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest

from domain_reasoning import (
    normalize_forecasts, repair_forecast_explanations, forecast_field_issues,
    cited_market_claim_issues, rsi_role_claim_issues, role_citation_issues,
    bound_forecasts, isolated_role_reason_issues,
)
from tests.test_reference_role_contract import bounded_patch


def saved(version, name):
    path = Path(f'benchmarks/runs/citation_scope_final_live_20261021_v{version}/results/MAPS-V2-{name}.json')
    result = json.loads(path.read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase'] == 'final')
    payload = json.loads(call['request']['messages'][1]['content'])
    payload['forecast_policy'] = 'evidence_roles_v31'
    raw = json.loads(call['response']['content'])
    audit = result['report'].get('semantic_repair') or {}
    for key, patch in audit.get('patches', {}).items():
        raw[key].update(patch)
    for key, changes in audit.get('code_explanation_corrections', {}).items():
        for field, change in changes.items():
            raw[key][field] = change['original']
    return payload, raw, result


def local_patch(request, schema):
    """A feasible, explicitly authored repair; not proof of model compliance."""
    patch = bounded_patch(request)
    for key, value in patch.items():
        if options := request.get('constrained_counter_options', {}).get(key):
            value['counter_condition'] = options[0]
        for correction in request.get('role_citation_corrections', {}).get(key, []):
            quotes = ' '.join(o['quote'] for o in correction['selected_observations'])
            # This saved case selected a price window, not MA. Leave citations,
            # effect and interpretation fixed and use its actual observation.
            assert '2025-10-14 → 2025-11-11) 12.991%' in quotes
            value['evidence_roles'][correction['role_index']]['reason'] = (
                '2025-10-14부터 2025-11-11까지 20관측 구간 등락은 12.991%다. '
                '과거 상승의 지속을 상방 효과로 가정하며 미래 지속 여부는 미검증이다.')
        for role in value['evidence_roles']:
            role.pop('role', None)
            role.pop('effect_source', None)
    return schema.model_validate(patch).model_dump()


class NegationCitationTests(unittest.TestCase):
    def test_scoped_negative_rsi_state_does_not_hide_real_claims(self):
        p, raw, _ = saved(2, '20251112-005930__single_llm')
        row = normalize_forecasts(raw, dict(p, semantic_policy=None))[0].d1
        for text in (
            'RSI가 중립 구간에 있어 과매수나 과매도 상태가 아님을 나타낸다.',
            'RSI는 과매수 상태가 아닌 중립 구간이다.',
            'RSI는 과매수나 과매도 상태가 없다.',
        ):
            self.assertFalse(cited_market_claim_issues(text, row, p), text)
            self.assertFalse(rsi_role_claim_issues(text, row, p), text)
        for text in (
            'RSI는 과매수 상태이며 조정 위험이 있다.',
            'RSI가 과매수 상태가 아님을 확인했다. RSI는 과매도 상태다.',
            'RSI는 과매수 상태가 아님과 동시에 과매도 상태다.',
        ):
            self.assertTrue(cited_market_claim_issues(text, row, p), text)
        for text in (
            '중립 RSI가 MACD의 하락을 상쇄할 수 있다.',
            'MACD의 하락 모멘텀은 반대 요인이지만, 중립 RSI가 이를 상쇄할 수 있다.',
            '중립 RSI와 이동평균선 위의 주가 위치가 이를 상쇄할 수 있다.',
            'RSI는 중립 구간이다. 이는 주가가 안정적인 흐름을 보일 가능성을 시사한다.',
        ):
            self.assertTrue(rsi_role_claim_issues(text, row, p), text)
        for text in (
            '중립 RSI가 하락을 상쇄하는 것은 아니다.',
            '중립 RSI는 방향을 제시하지 않는다. 이동평균 위의 주가 위치가 하락 압력을 상쇄할 수 있다.',
            '중립 RSI와 비교해 MACD의 하락 모멘텀을 우선했다.',
        ):
            self.assertFalse(rsi_role_claim_issues(text, row, p), text)

    def test_modified_joint_volatility_claims_and_independent_predicates(self):
        p, raw, _ = saved(1, '20251121-000660__specialist_panel')
        rows, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
        for key, row in rows:
            errors = forecast_field_issues(row, p)
            for field in ('priority_reason','magnitude_assumption','opposition_review'):
                self.assertIn('volatility_joint_directional_attribution', errors.get(field, []), (key, field))
        for text in (
            'MACD의 하락 모멘텀과 시장 변동성을 구분하여 검토했다.',
            'MACD의 하락 모멘텀과 시장 변동성이 주가 하락을 지지하는 것은 아니다.',
            'MACD의 하락 모멘텀은 하방 요인이다. 시장 변동성은 양방향 변동폭 설명이다.',
        ):
            errors = forecast_field_issues(rows.d1.model_copy(update={'priority_reason':text}), p)
            self.assertNotIn('volatility_joint_directional_attribution', errors.get('priority_reason', []), text)

    def test_selected_citation_guidance_and_repair_keep_original_refs(self):
        p, raw, _ = saved(2, '20251112-005930__generic_panel')
        rows, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
        self.assertTrue(role_citation_issues(rows.d1.evidence_roles[0], p))
        schema = bound_forecasts(p).model_json_schema()
        descriptions = [d.get('properties', {}).get('reason', {}).get('description', '')
                        for d in schema['$defs'].values()]
        self.assertFalse(any('5/20관측 구간' in text for text in descriptions))
        async def ask(phase, system, request, schema):
            for key, corrections in request['role_citation_corrections'].items():
                self.assertEqual(len(corrections), 1)
                self.assertEqual(corrections[0]['role_index'], 0)
                self.assertIn('observed_returns', corrections[0]['selected_observations'][0]['evidence_id'])
            return local_patch(request, schema)
        final, errors, _ = asyncio.run(repair_forecast_explanations(raw, p, ask))
        self.assertFalse(errors)
        for key, row in final:
            before = getattr(rows, key)
            self.assertEqual(row.expected_return_pct, before.expected_return_pct)
            for a, b in zip(before.evidence_roles, row.evidence_roles):
                self.assertEqual((a.basis_id,a.observation_ids,a.interpretation,a.effect_direction),
                                 (b.basis_id,b.observation_ids,b.interpretation,b.effect_direction))
                self.assertFalse(role_citation_issues(b,p))
                if not isolated_role_reason_issues(a,before,p):
                    self.assertEqual(a.reason,b.reason)

    def test_saved_pair_keeps_normal_fields_and_invalid_original_is_not_mutated(self):
        count = 0
        for version in (1,2):
            for path in sorted(Path(f'benchmarks/runs/citation_scope_final_live_20261021_v{version}/results').glob('*.json')):
                p,raw,_=saved(version,path.stem.removeprefix('MAPS-V2-'))
                original=deepcopy(raw)
                structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                async def ask(phase,system,request,schema):
                    return local_patch(request,schema)
                rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                self.assertFalse(errors,(path,errors))
                self.assertEqual(raw,original)
                for key,row in rows:
                    count+=1
                    before=getattr(structural,key)
                    self.assertEqual((row.expected_return_pct,row.scale_multiple),
                                     (before.expected_return_pct,before.scale_multiple))
                    for field in ('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','opposition_review'):
                        if not forecast_field_issues(before,p).get(field):
                            self.assertEqual(getattr(row,field),getattr(before,field),(path,key,field))
                if version==2 and path.stem.endswith('20251112-005930__single_llm'):
                    for key,row in rows:
                        self.assertIn('과매수나 과매도 상태가 아님을 나타낸다.',row.rationale)
                        self.assertNotIn('안정적인 흐름',row.rationale)
                        self.assertNotIn('중립 RSI가 이를 상쇄',row.priority_reason)
        self.assertEqual(count,54)

    def test_live_instruction_echoes_are_not_analyses_or_clean_reasons(self):
        periods=roles=0
        for path in Path('benchmarks/runs/negation_citation_live_20261021_v1/results').glob('*.json'):
            result=json.loads(path.read_text(encoding='utf8'))
            call=next(c for c in result['calls'] if c['phase']=='final')
            p=json.loads(call['request']['messages'][1]['content'])
            p['forecast_policy']='evidence_roles_v31'
            raw=json.loads(call['response']['content'])
            structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
            rows,errors=normalize_forecasts(raw,p)
            self.assertEqual(set(errors),{'1','7','30'})
            for key,row in structural:
                periods+=1
                for role in row.evidence_roles:
                    if 'role_reason_copies_scope_instruction' in role_citation_issues(role,p):
                        roles+=1
                        self.assertTrue(isolated_role_reason_issues(role,row,p))
        self.assertEqual((periods,roles),(27,77))


if __name__ == '__main__':
    unittest.main()
