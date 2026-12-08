"""Saved v31 failures and paired negative controls, without API or gold labels."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest

from domain_reasoning import (
    atomic_counter_issues, bounded_explanation_corrections, forecast_field_issues,
    normalize_forecasts, repair_forecast_explanations, rsi_role_claim_issues,
)
from tests.test_negation_citation import local_patch


def saved(version, name):
    path = Path(f'benchmarks/runs/negation_citation_fixed_live_20261021_v{version}/results/MAPS-V2-{name}.json')
    result = json.loads(path.read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase'] == 'final')
    payload = json.loads(call['request']['messages'][1]['content'])
    payload['forecast_policy'] = 'evidence_roles_v32'
    raw = json.loads(call['response']['content'])
    audit = result['report'].get('semantic_repair') or {}
    for key, patch in audit.get('patches', {}).items():
        raw[key].update(patch)
    for key, changes in audit.get('code_explanation_corrections', {}).items():
        for field, change in changes.items():
            raw[key][field] = change['original']
    return payload, raw, result


class ConflictCounterTests(unittest.TestCase):
    def test_five_normal_conflict_explanations_survive_other_repairs(self):
        count = 0
        for version, name, keys in (
            (1, '20251103-000660__generic_panel', ('d1',)),
            (2, '20251103-000660__generic_panel', ('d1',)),
            (2, '20251103-000660__single_llm', ('d1', 'd7', 'd30')),
        ):
            payload, raw, _ = saved(version, name)
            structural, _ = normalize_forecasts(raw, dict(payload, semantic_policy=None))
            async def ask(phase, system, request, schema):
                return local_patch(request, schema)
            rows, errors, _ = asyncio.run(repair_forecast_explanations(raw, payload, ask))
            self.assertFalse(errors)
            for key in keys:
                before = getattr(structural, key)
                self.assertFalse(rsi_role_claim_issues(before.limitations, before, payload))
                self.assertEqual(getattr(rows, key).limitations, before.limitations)
                count += 1
        self.assertEqual(count, 5)

    def test_short_conflict_requires_opposing_observations_and_no_joint_direction(self):
        p, raw, _ = saved(2, '20251103-000660__single_llm')
        row = normalize_forecasts(raw, dict(p, semantic_policy=None))[0].d1
        good = 'MACD와 RSI의 상충된 신호로 인해 예측의 확신이 낮다.'
        self.assertFalse(rsi_role_claim_issues(good, row, p))
        for text in ('RSI와 MACD의 상충된 신호가 모두 상승을 지지한다.',
                     'RSI와 MACD의 상승 모멘텀이 주가에 긍정적이다.'):
            self.assertTrue(rsi_role_claim_issues(text, row, p), text)
        for name in ('20251112-005930__single_llm', '20251121-000660__generic_panel'):
            neutral, value, _ = saved(2, name)
            neutral_row = normalize_forecasts(value, dict(neutral, semantic_policy=None))[0].d1
            self.assertTrue(rsi_role_claim_issues(good, neutral_row, neutral))
        # Change only the delivered MACD relation to make effects agree.
        altered = deepcopy(p)
        def reverse_hist(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    if key == 'quote' and isinstance(child, str) and child.startswith('{'):
                        metric = json.loads(child)
                        if metric.get('indicator') == 'MACD_Hist':
                            metric['value'] = -abs(metric['value'])
                            value[key] = json.dumps(metric)
                    else:
                        reverse_hist(child)
            elif isinstance(value, list):
                for child in value:
                    reverse_hist(child)
        reverse_hist(altered)
        self.assertTrue(rsi_role_claim_issues(good, row, altered))

    def test_zero_counter_checks_each_or_event_and_sentence_owns_its_outcome(self):
        p, raw, _ = saved(2, '20251112-005930__single_llm')
        rows, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
        for _, row in rows:
            self.assertEqual(row.expected_return_pct, 0)
            self.assertIn('counter_condition_event_contradicts_stated_outcome',
                          forecast_field_issues(row, p)['counter_condition'])
        check = lambda s: atomic_counter_issues(s, 0, strict=True, expanded=True, zero_outcome=True)
        for text in (
            '주가가 20일 이동평균선 아래로 하락하거나 MACD가 시그널선을 상향 돌파하면, 상승 추세가 강화될 수 있습니다.',
            'MACD가 시그널 위에 머물면 하락 추세가 강화될 수 있다.',
        ):
            self.assertIn('counter_condition_event_contradicts_stated_outcome', check(text))
        for text in (
            '주가가 20일 이동평균선 아래로 하락하거나 MACD가 시그널선을 상향 돌파하면, 0% 보합 가정은 약해질 수 있다.',
            '주가가 20일 이동평균선 아래로 하락하면 하방 압력이 지속될 수 있다. MACD가 시그널 위에 머물면 상방 압력이 지속될 수 있다.',
            'MACD가 시그널 아래에 머물면 하락 추세가 강화될 수 있다.',
        ):
            self.assertFalse(check(text), text)

    def test_volatility_repair_anchors_and_preserves_disclaimer_without_new_reason(self):
        p, raw, _ = saved(1, '20251121-000660__generic_panel')
        rows, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
        for _, row in rows:
            errors = forecast_field_issues(row, p)
            self.assertIn('volatility_joint_directional_attribution', errors['magnitude_assumption'])
            change = bounded_explanation_corrections(row, p)['magnitude_assumption']
            self.assertIn('이는 과거 변동성 기준의 미검증 추정이다.', change['revised'])
            self.assertTrue(change['revised'].startswith(f'코드 제공 한계: 선택 배수 {row.scale_multiple}'))
            self.assertIn('새로운 우선 이유를 만들어내지 않았습니다.', change['revised'])
            self.assertFalse(forecast_field_issues(row.model_copy(update={'magnitude_assumption':change['revised']}),p).get('magnitude_assumption'))
        for text in (
            'MACD의 하락 모멘텀 지속과 높은 변동성이 주가에 부정적인 영향을 준다.',
            '높은 시장 변동성과 MACD의 하락 모멘텀이 주가 하락을 지지한다.',
        ):
            self.assertIn('volatility_joint_directional_attribution',
                          forecast_field_issues(rows.d1.model_copy(update={'priority_reason':text}),p)['priority_reason'])
        for text in (
            'MACD의 하락 모멘텀 지속과 시장 변동성을 구분하여 검토했다.',
            'MACD의 하락 모멘텀과 시장 변동성이 주가 하락을 지지하는 것은 아니다.',
            'MACD의 하락 모멘텀은 하방 요인이다. 시장 변동성은 양방향 변동폭 설명이다.',
        ):
            self.assertNotIn('volatility_joint_directional_attribution',
                             forecast_field_issues(rows.d1.model_copy(update={'priority_reason':text}),p).get('priority_reason',[]))

    def test_saved_pair_repairs_preserve_clean_fields_numbers_and_original_input(self):
        count = 0
        for version in (1, 2):
            for path in sorted(Path(f'benchmarks/runs/negation_citation_fixed_live_20261021_v{version}/results').glob('*.json')):
                p, raw, _ = saved(version, path.stem.removeprefix('MAPS-V2-'))
                original = deepcopy(raw)
                structural, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
                async def ask(phase, system, request, schema):
                    return local_patch(request, schema)
                rows, errors, audit = asyncio.run(repair_forecast_explanations(raw, p, ask))
                self.assertFalse(errors, (path, errors))
                self.assertEqual(raw, original)
                for key, row in rows:
                    count += 1
                    before = getattr(structural, key)
                    self.assertEqual((row.expected_return_pct,row.scale_multiple),
                                     (before.expected_return_pct,before.scale_multiple))
                    for field in ('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','opposition_review'):
                        if not forecast_field_issues(before,p).get(field):
                            self.assertEqual(getattr(row,field),getattr(before,field),(path,key,field))
                if version == 2 and path.stem.endswith('20251112-005930__single_llm'):
                    self.assertEqual(set(audit['constrained_counter_options']), {'d1','d7','d30'})
                    self.assertFalse(audit['preserved_counter_conditions'])
        self.assertEqual(count, 54)
