"""Label-free regressions for real v10 response/contract failures."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest

from domain_reasoning import (FORECAST_POLICY, basis_observations, bound_forecasts, raw_forecast_basis,
                              normalize_forecasts, repair_forecast_explanations)

BASE = Path('benchmarks/runs/latest_full40_live_20261020_v1/results')

EFFECT_REPLAY_BASE = Path('benchmarks/runs/role_consistency_repeat_live_20261020_v5/results')
# AI annotations of the stored reason, not labels, forecasts or inferred old roles.
# Empty entries mean every selected effect is constrained by cited arithmetic.
EFFECT_ANNOTATIONS = {
    '20251103-000660__generic_panel': {'d1': {0:'up'}, 'd7': {0:'up'}, 'd30': {0:'up'}},
    '20251103-000660__single_llm': {},
    '20251103-000660__specialist_panel': {'d7': {1:'up'}, 'd30': {1:'up'}},
    '20251112-005930__generic_panel': {'d1': {0:'up',1:'up'}, 'd7': {0:'up',1:'up'}, 'd30': {0:'up',1:'up',2:'up'}},
    '20251112-005930__single_llm': {h: {0:'up',2:'up',3:'down'} for h in ('d1','d7','d30')},
    '20251112-005930__specialist_panel': {h: {0:'up',1:'up',3:'up'} for h in ('d1','d7','d30')},
    '20251121-000660__generic_panel': {'d1': {0:'up',2:'up'}, 'd7': {0:'up',1:'up'}, 'd30': {0:'up',1:'up'}},
    '20251121-000660__single_llm': {h: {0:'down'} for h in ('d1','d7','d30')},
    '20251121-000660__specialist_panel': {'d1': {0:'up',2:'up'}, 'd7': {0:'up',1:'up'}, 'd30': {0:'up',1:'up'}},
}


def effect_replay(name):
    """Explicitly annotated migration of a saved envelope; never call this live."""
    from domain_reasoning import arithmetic_effect
    result = json.loads((EFFECT_REPLAY_BASE/f'MAPS-V2-{name}.json').read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase']=='final')
    payload = json.loads(call['request']['messages'][1]['content'])
    raw = json.loads(call['response']['content'])
    repair = result['report'].get('semantic_repair')
    if repair:
        for key in repair['accepted_horizons']:
            raw[key].update(repair['patches'][key])
    migrated = deepcopy(raw)
    annotations = []
    for key, row in migrated.items():
        for index, role in enumerate(row['evidence_roles']):
            effect = arithmetic_effect(payload, role['basis_id'], role['observation_ids'], role['interpretation'])
            if effect is None:
                effect = EFFECT_ANNOTATIONS[name][key][index]
                annotations.append(dict(horizon=key, index=index, reason=role['reason'], effect_direction=effect,
                                        provenance='AI annotation of stored reason; no target labels consulted'))
            role.pop('role')
            role['effect_direction'] = effect
    payload['forecast_policy'] = 'evidence_roles_v19'
    return payload, raw, migrated, result, annotations


class ExplicitEffectTests(unittest.TestCase):
    def test_saved_nine_flows_replay_preserves_numbers_references_and_normal_periods(self):
        from domain_reasoning import relative_role
        total = kept = changed = 0
        for name in EFFECT_ANNOTATIONS:
            payload, old, new, result, annotations = effect_replay(name)
            snapshot = deepcopy(new)
            forecasts, errors = normalize_forecasts(new, payload)
            total += len([r for r in forecasts.model_dump().values() if r is not None])
            self.assertEqual(snapshot, new)
            for key, row in forecasts.model_dump().items():
                if result['report']['forecasts'][key] is not None:
                    self.assertIsNotNone(row, (name, key, errors))
                    kept += 1
                if row is None:
                    continue
                self.assertEqual(row['scale_multiple'], old[key]['scale_multiple'])
                self.assertEqual([(r['basis_id'], r['observation_ids']) for r in row['evidence_roles']],
                                 [(r['basis_id'], r['observation_ids']) for r in old[key]['evidence_roles']])
                for before, after in zip(old[key]['evidence_roles'], row['evidence_roles']):
                    self.assertEqual(after['role'], relative_role(after['effect_direction'], row['expected_return_pct']))
                    changed += before['role'] != after['role']
        self.assertEqual((total, kept, changed), (24, 24, 3))

    def test_relative_roles_are_symmetric_and_zero_is_not_down(self):
        from domain_reasoning import relative_role
        for effect, expected in [('up',('supporting','opposing')),('down',('opposing','supporting'))]:
            self.assertEqual(tuple(relative_role(effect,n) for n in (1,-1)),expected)
            self.assertEqual(relative_role(effect,0),'opposing')
            self.assertEqual(relative_role(effect,None),'context_only')
        for number in (1,-1,0,None):
            self.assertEqual(relative_role('non_directional',number),'context_only')

    def test_wire_has_no_relative_role_and_rejects_missing_effect_and_neutral_rsi_direction(self):
        p, _, new, _, _ = effect_replay('20251112-005930__specialist_panel')
        schema = bound_forecasts(p).model_fields['d1'].annotation
        schema.model_validate(new['d1'])
        for update in ({'role':'supporting'}, {'effect_direction':None}):
            bad = deepcopy(new['d1']);bad['evidence_roles'][0].update(update)
            with self.assertRaises(ValueError):schema.model_validate(bad)
        bad = deepcopy(new);bad['d7']['evidence_roles'][0].pop('effect_direction')
        rows, errors = normalize_forecasts(bad,p)
        self.assertEqual(set(errors),{'7'})
        self.assertIsNotNone(rows.d1);self.assertIsNotNone(rows.d30)
        p, _, new, _, _ = effect_replay('20251121-000660__single_llm')
        rsi = next(r for r in new['d1']['evidence_roles'] if 'RSI14' in str(r['observation_ids']))
        self.assertEqual(rsi['effect_direction'],'non_directional')
        rsi['effect_direction']='up'
        with self.assertRaises(ValueError):
            bound_forecasts(p).model_fields['d1'].annotation.model_validate(new['d1'])

    def test_repair_cannot_flip_effect_interpretation_or_change_other_horizons(self):
        p, _, new, _, _ = effect_replay('20251112-005930__specialist_panel')
        good, errors = normalize_forecasts(new,p)
        self.assertFalse(errors)
        new['d1']['rationale']='변동성이 높아서 주가가 하락할 가능성이 높다.'
        fields=('rationale','counter_condition','limitations','magnitude_assumption',
                'priority_reason','opposition_review','evidence_roles')
        async def bad_patch(phase,system,request,schema):
            self.assertEqual(set(request['invalid_forecasts']),{'d1'})
            patch={f:deepcopy(new['d1'][f]) for f in fields}
            patch['rationale']=good.d1.rationale
            patch['evidence_roles'][1]['effect_direction']='down'
            return {'d1':patch}
        rows,errors,audit=asyncio.run(repair_forecast_explanations(new,p,bad_patch))
        self.assertEqual(set(errors),{'1'})
        self.assertEqual(rows.d7,good.d7);self.assertEqual(rows.d30,good.d30)
        self.assertIn('d1',audit['rejected_patch_errors'])
        async def good_patch(phase,system,request,schema):
            patch={f:deepcopy(new['d1'][f]) for f in fields}
            patch['rationale']=good.d1.rationale
            return {'d1':patch}
        rows,errors,audit=asyncio.run(repair_forecast_explanations(new,p,good_patch))
        self.assertFalse(errors)
        self.assertEqual(rows,good)
        self.assertEqual(audit['policy'],'one_frozen_explicit_effect_patch_v1')


def saved_effect_response(version, name):
    """Replay actual v19 wire + accepted patches; no labels or effect annotations."""
    path = Path(f'benchmarks/runs/explicit_effect_live_20261020_v{version}/results/MAPS-V2-{name}.json')
    result = json.loads(path.read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase'] == 'final')
    payload = json.loads(call['request']['messages'][1]['content'])
    raw = json.loads(call['response']['content'])
    repair = result['report'].get('semantic_repair') or {}
    for key in repair.get('accepted_horizons', []):
        raw[key].update(repair['patches'][key])
    payload['forecast_policy'] = 'evidence_roles_v20'
    return payload, raw, result


def preserved_counter_replay(version, name):
    """AI-authored local correction fixture, NOT an actual v20 model response."""
    from domain_reasoning import forecast_field_issues
    payload, raw, result = saved_effect_response(version, name)
    structural, structural_errors = normalize_forecasts(raw, dict(payload, semantic_policy=None))
    assert not structural_errors
    changes = []

    async def fixture_patch(phase, system, request, schema):
        patches = {}
        for key in request['invalid_forecasts']:
            row = getattr(structural, key)
            patch = {field: deepcopy(raw[key][field]) for field in
                     ('rationale', 'counter_condition', 'limitations', 'magnitude_assumption',
                      'priority_reason', 'opposition_review', 'evidence_roles')}
            for field, issues in forecast_field_issues(row, payload).items():
                original = patch[field]
                if field == 'counter_condition':
                    patch[field] = request['constrained_counter_options'][key][0]
                elif version == 2 and name == '20251112-005930__generic_panel' and key == 'd7':
                    patch[field] = result['report']['semantic_repair']['patches'][key][field]
                elif name == '20251112-005930__single_llm':
                    patch[field] = (
                        '주가의 이동평균선 위 위치를 상승 지속 가정의 근거로 선택했다. '
                        'RSI는 중립 구간으로 방향을 지지하거나 반대하지 않는다. '
                        'MACD의 하방 모멘텀은 반대 근거다. 상승 지속을 더 우선한 판단은 미검증이다.')
                elif name == '20251121-000660__single_llm':
                    patch[field] = ('RSI는 중립 구간으로 방향을 지지하거나 반대하지 않는다. '
                                    '선택한 관측에 방향성 반대 근거가 없지만 반대 가능성이 없다는 뜻은 아니다.')
                elif name == '20251103-000660__specialist_panel':
                    patch[field] = ('MACD의 상방 모멘텀을 상승 지속 가정의 근거로 선택했다. '
                                    'RSI는 과매수 상태다. 조정 위험보다 추세 지속을 우선한 판단은 미검증이다.')
                else:
                    raise AssertionError((version, name, key, field, issues))
                changes.append(dict(horizon=key, field=field, issues=issues,
                                    original=original, fixture=patch[field]))
            patches[key] = patch
        return patches
    rows, errors, audit = asyncio.run(repair_forecast_explanations(raw, payload, fixture_patch))
    return payload, raw, rows, errors, audit, changes


class PreservedCounterTests(unittest.TestCase):
    def test_saved_18_flows_target_errors_repaired_without_changing_numbers_or_normal_counters(self):
        from domain_reasoning import forecast_field_issues
        periods = numeric = abstain = target_failures = preserved = 0
        for version in (1, 2):
            folder = Path(f'benchmarks/runs/explicit_effect_live_20261020_v{version}/results')
            for path in sorted(folder.glob('*.json')):
                name = path.stem.removeprefix('MAPS-V2-')
                p, raw, rows, errors, audit, changes = preserved_counter_replay(version, name)
                self.assertFalse(errors, (version, name, errors, audit))
                target_failures += len({c['horizon'] for c in changes if any(
                    'rsi_' in issue or 'counter_condition_' in issue for issue in c['issues'])})
                structural, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
                for key, row in rows:
                    periods += 1
                    numeric += row.expected_return_pct is not None
                    abstain += row.expected_return_pct is None
                    old = getattr(structural, key)
                    self.assertEqual(row.expected_return_pct, old.expected_return_pct)
                    self.assertEqual(row.scale_multiple, old.scale_multiple)
                    self.assertEqual(row.evidence_roles, old.evidence_roles)
                    if not forecast_field_issues(old, p).get('counter_condition'):
                        self.assertEqual(row.counter_condition, raw[key]['counter_condition'])
                        preserved += 1
        self.assertEqual((periods, numeric, abstain, target_failures, preserved), (54, 51, 3, 15, 48))

    def test_normal_samsung_negative_counter_is_literal_frozen_and_bad_patch_isolated(self):
        p, raw, result = saved_effect_response(2, '20251112-005930__generic_panel')
        before, errors = normalize_forecasts(raw, p)
        self.assertEqual(set(errors), {'7'})
        original = deepcopy(raw)
        for keep in (False, True):
            async def patch(phase, system, request, schema):
                self.assertEqual(request['preserved_counter_conditions'], {'d7': raw['d7']['counter_condition']})
                self.assertNotIn('d7', request['counter_corrections'])
                self.assertNotIn('d7', request['constrained_counter_options'])
                answer = deepcopy(result['report']['semantic_repair']['patches']['d7'])
                if keep:
                    answer['counter_condition'] = raw['d7']['counter_condition']
                    schema.model_validate({'d7': answer})
                else:
                    with self.assertRaises(ValueError): schema.model_validate({'d7': answer})
                return {'d7': answer}
            rows, errors, audit = asyncio.run(repair_forecast_explanations(raw, p, patch))
            self.assertEqual(raw, original)
            self.assertEqual(rows.d1, before.d1)
            self.assertEqual(rows.d30, before.d30)
            if keep:
                self.assertFalse(errors)
                self.assertEqual(rows.d7.counter_condition, raw['d7']['counter_condition'])
                self.assertEqual(rows.d7.expected_return_pct, -2.3892)
            else:
                self.assertEqual(set(errors), {'7'})
                self.assertIn('d7', audit['rejected_patch_errors'])

    def test_atomic_counter_checks_each_alternative_and_ignores_outcome_and_negated_events(self):
        from domain_reasoning import atomic_counter_issues
        for sentence, number in [
            ('MACD 히스토그램이 양수로 전환되거나 실적이 시장 기대에 미치지 못할 경우 상승 가능성이 제한된다.', 1),
            ('HBM4 샘플 공급이 지연되거나 MACD가 시그널선을 상향 돌파하면 하락 예측이 약해진다.', -1),
            ('수요가 감소하거나 MACD가 시그널선을 상향 돌파하면 하락 예측이 약해진다.', -1)]:
            self.assertIn('counter_condition_alternative_supports_forecast', atomic_counter_issues(sentence, number))
        self.assertIn('counter_condition_rsi_boundary_is_not_independent_invalidation',
                      atomic_counter_issues('MACD가 시그널선을 상향 돌파하거나 RSI가 과매수 구간으로 진입하면 상승세가 강화된다.', -1))
        for sentence, number in [
            ('HBM4 출하가 지연되거나 AI 서버용 제품 수요가 감소하면 매출 증가에 부정적인 영향을 줄 수 있다.', 1),
            ('주가가 20일 이동평균선을 상향 돌파하거나 MACD가 시그널을 상향 돌파하면 하락 추세가 약화될 수 있다.', -1),
            ('MACD가 시그널선을 상향 돌파하지 못하면 상승 가설이 약해질 수 있다.', 1),
            ('실적이 시장 기대에 미치지 못하면 상승 가설이 약해질 수 있다.', 1),
            ('판매가 증가하지 않으면 상승 가설이 약해질 수 있다.', 1)]:
            self.assertFalse(atomic_counter_issues(sentence, number), sentence)

    def test_rsi_reference_check_preserves_neutral_disclaimers_and_separate_indicator_subjects(self):
        from domain_reasoning import rsi_role_claim_issues
        p, raw, _ = saved_effect_response(1, '20251121-000660__single_llm')
        rows, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
        for sentence in (
            'RSI는 중립 구간으로 방향을 지지하거나 반대하는 근거가 아닙니다.',
            'RSI가 중립 구간에 있어 방향성에 대한 명확한 신호는 없으나, 이는 하락 추세를 반박할 강력한 근거로 보지 않았다.',
            'RSI는 중립 구간이다. MACD의 하방 모멘텀을 하락 지지 근거로 해석했다.'):
            self.assertFalse(rsi_role_claim_issues(sentence, rows.d1, p), sentence)
        self.assertTrue(rsi_role_claim_issues(raw['d1']['opposition_review'], rows.d1, p))
        p, raw, _ = saved_effect_response(1, '20251103-000660__specialist_panel')
        rows, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
        for sentence in ('MACD와 RSI 지표가 상승 모멘텀을 지지한다.', 'RSI와 MACD가 상승 모멘텀을 지지한다.'):
            self.assertTrue(rsi_role_claim_issues(sentence, rows.d1, p))
        self.assertFalse(rsi_role_claim_issues('RSI는 과매수 상태이며, MACD는 상승 모멘텀을 시사한다.', rows.d1, p))


def saved_scope_response(version, name):
    path = Path(f'benchmarks/runs/preserved_counter_live_20261020_v{version}/results/MAPS-V2-{name}.json')
    result = json.loads(path.read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase'] == 'final')
    payload = json.loads(call['request']['messages'][1]['content'])
    raw = json.loads(call['response']['content'])
    repair = result['report'].get('semantic_repair') or {}
    for key in repair.get('accepted_horizons', []):
        raw[key].update(repair['patches'][key])
    payload['forecast_policy'] = 'evidence_roles_v21'
    return payload, raw, result


def semantic_scope_replay(version, name):
    """Explicit AI-authored text fixtures; preserves actual numbers/references."""
    from domain_reasoning import forecast_field_issues
    p, raw, result = saved_scope_response(version, name)
    structural, structural_errors = normalize_forecasts(raw, dict(p, semantic_policy=None))
    assert not structural_errors
    changes = []
    async def local_patch(phase, system, request, schema):
        patches = {}
        for key in request['invalid_forecasts']:
            row = getattr(structural, key)
            patch = {f:deepcopy(raw[key][f]) for f in ('rationale','counter_condition','limitations',
                'magnitude_assumption','priority_reason','opposition_review','evidence_roles')}
            for field, issues in forecast_field_issues(row,p).items():
                original = patch[field]
                if field == 'counter_condition':
                    patch[field] = request['constrained_counter_options'][key][0]
                elif any('rsi' in x for x in issues):
                    if field == 'limitations':
                        patch[field] = 'RSI는 중립 구간으로 방향성 근거가 아니다. 과거 지표는 미래 가격 변화를 보장하지 않는다.'
                    elif field == 'opposition_review':
                        patch[field] = 'RSI는 중립 구간으로 방향을 지지하거나 반대하지 않는다. 선택한 관측에 반대 해석이 없지만 반대 가능성이 없다는 뜻은 아니다.'
                    elif name == '20251112-005930__single_llm':
                        patch[field] = original.replace('MACD의 하락 모멘텀과 RSI의 중립 구간은 조정 가능성을 시사한다.',
                            'MACD의 하락 모멘텀은 상승의 반대 근거다. RSI는 중립 구간으로 방향성 근거가 아니다.')
                    elif name == '20251103-000660__generic_panel':
                        patch[field] = (original.replace('RSI 과매수 상태와 MACD의 상승 모멘텀 지속으로 인해',
                                                        'MACD의 상승 모멘텀 지속을 가정하여') if field == 'rationale' else
                            'MACD의 상방 모멘텀 지속을 우선하는 미검증 가정이다. RSI는 과매수 상태이며 조정 위험을 함께 고려했다.')
                    else:
                        raise AssertionError((name,key,field,issues))
                elif any('volatility' in x for x in issues):
                    if field == 'magnitude_assumption':
                        patch[field] = (f'선택한 배수 {row.scale_multiple}는 추세와 사업 영향에 대한 미검증 가정이다. '
                                        '과거 표준편차는 수익률 계산 단위이며 이 배수의 정당성을 입증하지 않는다.')
                    else:
                        patch[field] = original
                        patch[field] = patch[field].replace('변동성이 높아', '변동성이 과거 중앙값보다 높아')
                        patch[field] = patch[field].replace('변동성이 크기 때문에', '과거 변동폭이 미래에 반복될지는 미확인이다. 따라서')
                        if field == 'opposition_review' and name == '20251112-005930__specialist_panel':
                            patch[field] = 'MACD의 하방 모멘텀이 상승 가정의 반대 근거다. 변동성 수준은 방향 근거로 사용하지 않는다.'
                else:
                    raise AssertionError((name,key,field,issues))
                assert patch[field] != original, (name,key,field,issues)
                changes.append(dict(horizon=key,field=field,issues=issues,original=original,fixture=patch[field]))
            patches[key] = patch
        return patches
    rows, errors, audit = asyncio.run(repair_forecast_explanations(raw,p,local_patch))
    return p,raw,rows,errors,audit,changes


class SemanticScopeTests(unittest.TestCase):
    def test_macd_subject_object_and_symmetric_current_states(self):
        from domain_reasoning import cited_market_claim_issues
        for name, current, opposite in (
            ('20251112-005930__single_llm','하락','상승'),('20251103-000660__single_llm','상승','하락')):
            p,raw,_=saved_scope_response(2,name)
            rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
            for sentence in (f'MACD의 {current} 모멘텀이 {opposite} 추세를 방해할 수 있다.',
                             f'MACD는 {opposite} 추세를 억제할 수 있다.',
                             f'MACD의 {current} 모멘텀이 지속될 가능성이 있다.'):
                self.assertFalse(cited_market_claim_issues(sentence,rows.d1,p),sentence)
            self.assertTrue(cited_market_claim_issues(f'MACD는 {opposite} 모멘텀을 나타낸다.',rows.d1,p))
            self.assertTrue(cited_market_claim_issues(
                f'MACD의 {current} 모멘텀이 {opposite} 추세를 지지한다.',rows.d1,p))
        p,raw,result=saved_scope_response(2,'20251112-005930__single_llm')
        for key, patch in result['report']['semantic_repair']['patches'].items(): raw[key].update(patch)
        self.assertFalse(normalize_forecasts(raw,p)[1])  # Saved rejected patch; zero new prose.

    def test_omitted_rsi_role_cannot_bypass_prose_check_and_joint_predicate_is_rejected(self):
        from domain_reasoning import rsi_role_claim_issues
        for version,name,field in (
            (1,'20251112-005930__single_llm','limitations'),
            (2,'20251103-000660__generic_panel','priority_reason')):
            p,raw,_=saved_scope_response(version,name)
            rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
            for key,row in rows:
                self.assertTrue(rsi_role_claim_issues(raw[key][field],row,p))
                if version==1:
                    self.assertFalse(any('RSI' in str(r.observation_ids) for r in row.evidence_roles))
            self.assertFalse(rsi_role_claim_issues(
                ('RSI는 중립 구간이다. MACD의 하락 모멘텀은 상승의 반대 근거다.' if version==1 else
                 'RSI는 과매수 상태다. MACD의 상승 모멘텀은 상승 가정의 근거다.'),rows.d1,p))

    def test_unverified_or_supporting_counter_never_frozen_and_valid_alternatives_preserved(self):
        from domain_reasoning import atomic_counter_issues
        self.assertIn('counter_condition_event_effect_unverified',
                      atomic_counter_issues('상황이 달라진다면 전망이 약화된다.',1,strict=True))
        for number in (-1,1):
            same='상회' if number>0 else '하회'
            other='하회' if number>0 else '상회'
            self.assertTrue(atomic_counter_issues(f'MACD가 시그널을 {same}하면 전망이 약화된다.',number,strict=True))
            self.assertFalse(atomic_counter_issues(f'MACD가 시그널을 {other}하면 전망이 약화된다.',number,strict=True))
        p,raw,result=saved_scope_response(1,'20251112-005930__specialist_panel')
        async def inspect(phase,system,request,schema):
            self.assertFalse(request['preserved_counter_conditions'])
            self.assertEqual(set(request['constrained_counter_options']),{'d1','d7','d30'})
            for key in request['invalid_forecasts']:
                self.assertIn('counter_condition_alternative_supports_forecast',request['field_errors'][key]['counter_condition'])
            return result['report']['semantic_repair']['patches']  # Deliberately keep bad counters.
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,inspect))
        self.assertEqual(len(errors),3)
        self.assertEqual(audit['accepted_horizons'],[])

    def test_saved_18_flows_local_fixtures_pass_and_preserve_known_good_counters_and_numbers(self):
        from domain_reasoning import forecast_field_issues
        total=normal=0
        for version in (1,2):
            for path in sorted(Path(f'benchmarks/runs/preserved_counter_live_20261020_v{version}/results').glob('*.json')):
                p,raw,rows,errors,audit,changes=semantic_scope_replay(version,path.stem.removeprefix('MAPS-V2-'))
                self.assertFalse(errors,(version,path.stem,errors,audit))
                old,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                for key,row in rows:
                    total+=1
                    self.assertEqual(row.expected_return_pct,getattr(old,key).expected_return_pct)
                    self.assertEqual(row.evidence_roles,getattr(old,key).evidence_roles)
                    if not forecast_field_issues(getattr(old,key),p).get('counter_condition'):
                        self.assertEqual(row.counter_condition,raw[key]['counter_condition'])
                        normal+=1
        self.assertEqual(total,54)
        self.assertGreaterEqual(normal,43)


def saved_conflict_response(version, name):
    """Only stored model text, including the rejected but coherent d1 patch."""
    path = Path(f'benchmarks/runs/semantic_scope_live_20261020_v{version}/results/MAPS-V2-{name}.json')
    result = json.loads(path.read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase'] == 'final')
    p = json.loads(call['request']['messages'][1]['content'])
    raw = json.loads(call['response']['content'])
    repair = result['report'].get('semantic_repair') or {}
    for key in repair.get('accepted_horizons', []):
        raw[key].update(repair['patches'][key])
    if version == 2:
        if name == '20251103-000660__specialist_panel':
            raw['d1'].update(repair['patches']['d1'])
        horizons = {
            '20251121-000660__single_llm': ('d1','d7'),
            '20251121-000660__specialist_panel': ('d30',),
            '20251112-005930__specialist_panel': ('d30',),
        }.get(name, ())
        for key in horizons:
            raw[key]['counter_condition'] = repair['initial_forecasts'][key]['counter_condition']
    p['forecast_policy'] = 'evidence_roles_v22'
    return p, raw, result


class ObservedConflictTests(unittest.TestCase):
    def test_observed_conflict_not_joint_support_or_neutral_conflict(self):
        from domain_reasoning import rsi_role_claim_issues
        p,raw,_=saved_conflict_response(2,'20251103-000660__specialist_panel')
        rows,errors=normalize_forecasts(raw,p)
        self.assertFalse(errors)
        sentence=raw['d1']['magnitude_assumption']
        self.assertFalse(rsi_role_claim_issues(sentence,rows.d1,p))
        self.assertTrue(rsi_role_claim_issues(sentence,rows.d1,dict(p,forecast_policy='evidence_roles_v21')))
        for bad in (
            'RSI의 과매수 상태와 MACD의 상승 모멘텀이 모두 상승을 지지한다.',
            'RSI의 과매수 상태와 MACD의 상승 모멘텀이 상충하면서 함께 상승 추세를 지지한다.',
            'RSI의 과매도 상태와 MACD의 상승 모멘텀이 상충하므로 상승 가능성을 제한한다.'):
            self.assertTrue(rsi_role_claim_issues(bad,rows.d1,p),bad)
        neutral,raw_neutral,_=saved_conflict_response(2,'20251112-005930__single_llm')
        neutral_rows,_=normalize_forecasts(raw_neutral,neutral)
        self.assertTrue(rsi_role_claim_issues(
            'RSI의 중립 상태와 MACD의 하락 모멘텀이 상충하므로 조정을 예상한다.',neutral_rows.d1,neutral))
        # Opposite synthetic state, no price label: oversold RSI vs negative MACD.
        symmetric=deepcopy(p)
        for basis in symmetric['basis'].values():
            for obs in basis.get('observations',[]):
                if obs.get('kind')=='metric':
                    value=json.loads(obs['quote'])
                    if value['indicator'] in ('RSI14','MACD_Hist'):
                        value['value']=20 if value['indicator']=='RSI14' else -5
                        obs['quote']=json.dumps(value)
        self.assertFalse(rsi_role_claim_issues(
            'RSI의 과매도 상태와 MACD의 하락 모멘텀이 상충하므로 하락 가능성을 제한한다.',rows.d1,symmetric))
        self.assertTrue(rsi_role_claim_issues(sentence,rows.d1,symmetric))

    def test_counter_alternatives_comparisons_and_business_ellipsis(self):
        from domain_reasoning import atomic_counter_issues
        examples=[
            (-1,'주가가 20일 이동평균을 상회하거나 MACD가 시그널을 상회하는 경우, 하락 압력이 약화될 수 있다.'),
            (1,'주가가 MA20을 하회하거나 MACD가 시그널을 하회하면 상승 전망이 약화된다.'),
            (-1,'HBM4 출하가 예상보다 빠르게 진행되거나, MACD가 시그널을 상향 돌파하면 하락 추세가 약화될 수 있다.'),
            (1,'HBM4 양산이 지연되거나 실패할 경우, 상승 전망이 약화될 수 있다.'),
        ]
        for number,text in examples:
            self.assertFalse(atomic_counter_issues(text,number,strict=True,expanded=True),text)
            self.assertTrue(atomic_counter_issues(text,-number,strict=True,expanded=True),text)
        for text in (
            'HBM4 양산이 지연되거나 성공하면 상승 전망이 약화된다.',
            'HBM4 양산이 성공하거나 실패하면 상승 전망이 약화된다.',
            'HBM4 양산이 지연되지 않거나 출하가 빨라지면 상승 전망이 약화된다.',
            'HBM4 양산이 지연되거나 상황이 바뀌면 상승 전망이 약화된다.',
            'MACD가 시그널을 상회하거나 HBM 수요가 감소하면 상승 전망이 약화된다.'):
            self.assertTrue(atomic_counter_issues(text,1,strict=True,expanded=True),text)

    def test_four_original_counters_frozen_even_when_other_field_requires_repair(self):
        for name,keys in (
            ('20251121-000660__single_llm',('d1','d7')),
            ('20251121-000660__specialist_panel',('d30',)),
            ('20251112-005930__specialist_panel',('d30',))):
            p,raw,_=saved_conflict_response(2,name)
            clean=deepcopy(raw)
            for key in keys:raw[key]['rationale']='변동성이 매우 높아 상승할 가능성이 크다.'
            for corrupt in (False,True):
                async def ask(phase,system,request,schema):
                    self.assertEqual(set(request['preserved_counter_conditions']),set(keys))
                    patches={}
                    for key in request['invalid_forecasts']:
                        patches[key]={f:deepcopy(clean[key][f]) for f in (
                            'rationale','counter_condition','limitations','magnitude_assumption',
                            'priority_reason','opposition_review','evidence_roles')}
                        if corrupt:patches[key]['counter_condition']='잘못 바뀐 반박 조건이다.'
                    return patches
                rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                if corrupt:
                    self.assertEqual(set(errors),{key[1:] for key in keys})
                else:
                    self.assertFalse(errors)
                    for key in keys:self.assertEqual(getattr(rows,key).counter_condition,clean[key]['counter_condition'])

    def test_saved_18_flows_preserve_all_46_accepted_periods_and_recover_one(self):
        accepted=numeric=0
        for version in (1,2):
            for path in sorted(Path(f'benchmarks/runs/semantic_scope_live_20261020_v{version}/results').glob('*.json')):
                p,raw,result=saved_conflict_response(version,path.stem.removeprefix('MAPS-V2-'))
                rows,errors=normalize_forecasts(raw,p)
                for key,row in rows:
                    previous=result['report']['forecasts'][key]
                    if previous is not None:
                        self.assertIsNotNone(row,(version,path.name,key,errors))
                        self.assertEqual(row.expected_return_pct,previous['expected_return_pct'])
                        self.assertEqual(row.evidence_roles,[type(role).model_validate(old) for role,old in zip(row.evidence_roles,previous['evidence_roles'])])
                    if row is not None:
                        accepted+=1
                        numeric+=row.expected_return_pct is not None
                if version==2:self.assertFalse(errors,(path.name,errors))
        self.assertEqual((accepted,numeric),(47,46))


def saved_attribution_response(version, name):
    path = Path(f'benchmarks/runs/observed_conflict_live_20261021_v{version}/results/MAPS-V2-{name}.json')
    result = json.loads(path.read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase'] == 'final')
    payload = json.loads(call['request']['messages'][1]['content'])
    raw = json.loads(call['response']['content'])
    # Include rejected Samsung A explanations, not just successful final rows.
    for key, patch in (result['report'].get('semantic_repair') or {}).get('patches', {}).items():
        raw[key].update(patch)
    payload['forecast_policy'] = 'evidence_roles_v23'
    return payload, raw, result


def attribution_review_fixture(raw, version, name):
    """AI-authored text-only fixes of stored failures; no price labels or API."""
    fixed = deepcopy(raw)
    if version == 2 and name == '20251112-005930__single_llm':
        for key in fixed:
            fixed[key]['rationale'] = (
                '주가가 20일, 30일, 60일 이동평균선 위에 있는 관측에서 추세 지속을 가정한다. '
                'MACD의 하락 모멘텀은 상승 전망에 반대하는 영향이다. '
                '현재 가격과 이동평균의 관계를 우선한 미검증 상승 가정이다. '
                'RSI는 중립 구간으로 방향성을 제공하지 않는다.')
    if version == 1 and name == '20251112-005930__specialist_panel':
        fixed['d1']['opposition_review'] = (
            'MACD가 시그널 아래인 현재 관측은 하방 모멘텀이므로 상승 전망의 반대 근거다. '
            '사업 관측의 상방 영향 가정을 우선했지만 이 하방 모멘텀을 검토했다.')
    if version == 2 and name == '20251103-000660__specialist_panel':
        for key in ('d7','d30'):
            fixed[key]['opposition_review'] = (
                'RSI의 과매수 상태에서 하방 조정 위험을 검토했다. '
                '출하 계획의 지연 가능성은 확인된 지연 사실이 아닌 미검증 실행 위험이다. '
                '두 하방 위험은 같은 방향이며 상승 전망을 약화시킬 수 있다.')
    return fixed


class AttributionReviewTests(unittest.TestCase):
    def test_neutral_attribution_distinguishes_normal_ambiguous_and_wrong(self):
        from domain_reasoning import rsi_role_claim_issues
        p,raw,_=saved_attribution_response(2,'20251112-005930__single_llm')
        rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
        for text in (
            'RSI는 중립 구간으로 방향성을 제공하지 않는다. MACD의 하락 모멘텀이 상승 추세를 약화한다.',
            'RSI는 중립이므로 상승을 지지하지 않으며 MACD는 하락 모멘텀이다.',
            'RSI는 방향성을 제공하지 않는다. 이러한 중립 상태는 상승을 지지하지 않는다.',
            'RSI는 중립 구간이다. 이동평균선 위의 가격이 상승 추세를 지지한다.'):
            self.assertFalse(rsi_role_claim_issues(text,rows.d1,p),text)
        self.assertEqual(rsi_role_claim_issues(raw['d1']['rationale'],rows.d1,p),
                         ['rsi_collective_direction_attribution_ambiguous'])
        for key in ('d7','d30'):
            self.assertIn('neutral_rsi_cannot_support_or_oppose_direction',
                          rsi_role_claim_issues(raw[key]['rationale'],getattr(rows,key),p))
        for text in (
            'RSI는 중립 구간이다. 이는 상승 추세를 지지한다.',
            'RSI는 중립이지만 상승 추세의 강도를 약화한다.',
            'MACD의 하락 모멘텀과 중립 RSI는 상승 추세를 약화한다.',
            'RSI는 중립이다. 이러한 지표들은 조정 가능성을 시사한다.'):
            self.assertTrue(rsi_role_claim_issues(text,rows.d1,p),text)

    def test_opposition_review_checks_effects_without_rejecting_normal_comparisons(self):
        from domain_reasoning import opposition_review_issues
        p,raw,_=saved_attribution_response(1,'20251112-005930__specialist_panel')
        rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
        bad=raw['d1']['opposition_review']
        self.assertEqual(opposition_review_issues(bad,rows.d1,p),['opposition_review_only_supports_forecast'])
        normal=attribution_review_fixture(raw,1,'20251112-005930__specialist_panel')['d1']['opposition_review']
        for text in (normal, bad+' 그러나 현재 MACD는 시그널 아래로 하방 모멘텀을 나타낸다.',
                     'MACD가 시그널 아래에 머물면 상승 가정이 약해질 수 있다.'):
            self.assertFalse(opposition_review_issues(text,rows.d1,p),text)
        self.assertFalse(opposition_review_issues(bad,rows.d1.model_copy(update={'expected_return_pct':-1}),p))
        p,raw,_=saved_attribution_response(2,'20251103-000660__specialist_panel')
        rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
        self.assertFalse(opposition_review_issues(raw['d1']['opposition_review'],rows.d1,p))
        self.assertEqual(opposition_review_issues(raw['d7']['opposition_review'],rows.d7,p),
                         ['same_direction_risks_are_not_conflicting'])
        for text in (
            'HBM4 출하 지연과 RSI의 과매수 상태가 상충하는 것은 아니다.',
            'HBM4 출하 지연과 RSI의 과매수 상태는 하방 위험이다. MACD의 상승 모멘텀과 상충한다.',
            'HBM4 출하 계획의 상방 영향과 RSI의 과매수 조정 위험이 상충한다.'):
            self.assertFalse(opposition_review_issues(text,rows.d1,p),text)

    def test_saved_54_periods_gate_and_text_only_repair_preserve_clean_fields(self):
        accepted_before=accepted_after=corrected=preserved=0
        for version in (1,2):
            folder=Path(f'benchmarks/runs/observed_conflict_live_20261021_v{version}/results')
            for path in sorted(folder.glob('*.json')):
                name=path.stem.removeprefix('MAPS-V2-')
                p,raw,result=saved_attribution_response(version,name)
                original=deepcopy(raw)
                first,errors=normalize_forecasts(raw,p)
                accepted_before+=3-len(errors)
                fixed=attribution_review_fixture(raw,version,name)
                changed={key for key in raw if raw[key]!=fixed[key]}
                self.assertEqual(changed,{'d'+h for h in errors})
                async def ask(phase,system,request,schema):
                    self.assertIn('opposing_observations',request)
                    self.assertEqual(set(request['preserved_counter_conditions']),changed)
                    return {key:{field:deepcopy(fixed[key][field]) for field in (
                        'rationale','counter_condition','limitations','magnitude_assumption',
                        'priority_reason','opposition_review','evidence_roles')} for key in changed}
                rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                self.assertFalse(errors,(version,name,errors))
                self.assertEqual(raw,original)
                structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                for key,row in rows:
                    before=getattr(structural,key)
                    self.assertEqual(row.expected_return_pct,before.expected_return_pct)
                    self.assertEqual(row.scale_multiple,before.scale_multiple)
                    self.assertEqual(row.evidence_roles,before.evidence_roles)
                    self.assertEqual(row.counter_condition,raw[key]['counter_condition'])
                    accepted_after+=1
                    if key in changed:corrected+=1
                    else:
                        self.assertEqual(row,getattr(first,key))
                        preserved+=1
        self.assertEqual((accepted_before,accepted_after,corrected,preserved),(48,54,6,48))

    def test_v23_preserves_original_four_counters_and_rejects_corruption(self):
        # Reuse the previous preservation regression with the new policy.
        original=saved_conflict_response
        def migrated(*args):
            p,raw,r=original(*args)
            p['forecast_policy']='evidence_roles_v23'
            return p,raw,r
        from unittest.mock import patch
        with patch(__name__+'.saved_conflict_response',side_effect=migrated):
            ObservedConflictTests().test_four_original_counters_frozen_even_when_other_field_requires_repair()


def saved_bounded_response(version, name):
    path = Path(f'benchmarks/runs/attribution_review_live_20261021_v{version}/results/MAPS-V2-{name}.json')
    result = json.loads(path.read_text(encoding='utf8'))
    call = next(c for c in result['calls'] if c['phase'] == 'final')
    p = json.loads(call['request']['messages'][1]['content'])
    p['forecast_policy'] = 'evidence_roles_v24'
    raw = json.loads(call['response']['content'])
    for key, patch in (result['report'].get('semantic_repair') or {}).get('patches', {}).items():
        raw[key].update(patch)
    return p, raw, result


def bounded_patch(request):
    """Local schema response, not model-generated reasoning."""
    return {key:{field:(request['code_explanation_corrections'][key][field]['revised']
                        if field in request['code_explanation_corrections'][key] else
                        request['preserved_fields'][key].get(field, row[field]))
                 for field in ('rationale','counter_condition','limitations','magnitude_assumption',
                               'priority_reason','opposition_review','evidence_roles')}
            for key,row in request['invalid_forecasts'].items()}


class BoundedExplanationTests(unittest.TestCase):
    def test_saved_54_periods_repair_without_new_authored_fixtures_and_keep_clean_sentences(self):
        old_valid=clean=corrected=total=0
        for version in (1,2):
            for path in sorted(Path(f'benchmarks/runs/attribution_review_live_20261021_v{version}/results').glob('*.json')):
                p,raw,result=saved_bounded_response(version,path.stem.removeprefix('MAPS-V2-'))
                original=deepcopy(raw)
                initial,errors=normalize_forecasts(raw,p)
                structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                async def ask(phase,system,request,schema):
                    patch=bounded_patch(request)
                    # Strip code-derived role fields from the local wire response.
                    for value in patch.values():
                        for role in value['evidence_roles']:
                            role.pop('role',None);role.pop('effect_source',None)
                    return schema.model_validate(patch).model_dump()
                rows,remaining,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                self.assertFalse(remaining,(version,path.name,remaining))
                self.assertEqual(raw,original)
                for key,row in rows:
                    total+=1
                    old_valid+=result['report']['forecasts'][key] is not None
                    before=getattr(structural,key)
                    self.assertEqual(row.expected_return_pct,before.expected_return_pct)
                    self.assertEqual(row.evidence_roles,before.evidence_roles)
                    self.assertEqual(row.counter_condition,before.counter_condition)
                    if key[1:] not in errors:
                        self.assertEqual(row,getattr(initial,key));clean+=1
                    else:
                        corrected+=1
                        self.assertTrue(row.explanation_normalization)
                        for field,text in audit['preserved_fields'][key].items():
                            self.assertEqual(getattr(row,field),text)
                        for change in row.explanation_normalization:
                            self.assertIn('코드',change['revised'])
                            for sentence in change['preserved_sentences']:
                                self.assertIn(sentence.strip(),getattr(row,change['field']))
        self.assertEqual((old_valid,clean,corrected,total),(42,40,14,54))

    def test_repair_schema_rejects_changes_to_clean_or_code_corrected_fields(self):
        p,raw,_=saved_bounded_response(2,'20251112-005930__single_llm')
        for field in ('rationale','counter_condition','limitations','priority_reason'):
            async def ask(phase,system,request,schema):
                patch=bounded_patch(request)
                for value in patch.values():
                    for role in value['evidence_roles']:
                        role.pop('role',None);role.pop('effect_source',None)
                patch['d1'][field]='교정해야 할 오류를 숨기거나 정상 문장을 바꾼 잘못된 응답이다.'
                return patch
            rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
            self.assertEqual(set(errors),{'1'})
            self.assertEqual(audit['accepted_horizons'],[])
            self.assertIsNotNone(rows.d7)
            self.assertIsNotNone(rows.d30)

    def test_normal_review_and_volatility_survive_but_unknown_claims_are_not_erased(self):
        from domain_reasoning import bounded_explanation_corrections, forecast_field_issues
        p,raw,_=saved_bounded_response(2,'20251121-000660__specialist_panel')
        rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
        row=rows.d1
        clean=row.model_copy(update={'rationale':
            '변동성은 과거 중앙값보다 높다. MACD 히스토그램은 하락 모멘텀을 나타낸다.'})
        self.assertFalse(bounded_explanation_corrections(clean,p))
        self.assertFalse(forecast_field_issues(clean,p))
        bad=clean.model_copy(update={'rationale':
            '변동성과 기술적 지표의 하락 모멘텀이 주가에 부정적인 영향을 줄 수 있다.'})
        self.assertIn('rationale',bounded_explanation_corrections(bad,p))
        unknown=clean.model_copy(update={'rationale':
            '거래량이 증가하여 투자자의 매수세가 강하게 유지되고 있다.'})
        self.assertTrue(forecast_field_issues(unknown,p).get('rationale'))
        self.assertNotIn('rationale',bounded_explanation_corrections(unknown,p))
        # No guessed reference or unsupported level even when the reference is absent.
        for reference in ({'status':'unavailable'}, {'status':'available','comparison':'below'},
                          {'status':'available','comparison':'equal'}):
            changed=deepcopy(p);changed['context']['volatility_reference']=reference
            bad=clean.model_copy(update={'limitations':'변동성이 높은 상태라 주의가 필요하다.'})
            correction=bounded_explanation_corrections(bad,changed)['limitations']
            self.assertFalse(forecast_field_issues(
                bad.model_copy(update={'limitations':correction['revised']}),changed).get('limitations'))

    def test_collective_rsi_summary_preserves_observations_and_does_not_pass_direct_error(self):
        from domain_reasoning import bounded_explanation_corrections, rsi_role_claim_issues
        p,raw,_=saved_bounded_response(2,'20251112-005930__single_llm')
        rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
        correction=bounded_explanation_corrections(rows.d1,p)['rationale']
        self.assertEqual(len(correction['removed_sentences']),1)
        self.assertTrue(correction['removed_sentences'][0].strip().startswith('이러한 지표들은'))
        self.assertEqual(len(correction['preserved_sentences']),3)
        for invalid in ('RSI는 중립이다. 이는 상승 추세를 지지한다.',
                        'MACD의 하락 모멘텀과 중립 RSI가 상승 추세를 약화한다.'):
            self.assertTrue(rsi_role_claim_issues(invalid,rows.d1,p))
        normal='RSI는 중립 구간이다. 가격이 이동평균선 위여서 상승 지속을 가정한다.'
        self.assertFalse(bounded_explanation_corrections(rows.d1.model_copy(update={'rationale':normal}),p))

    def test_delivery_audit_recomputes_code_disclosure_and_rejects_tampering(self):
        from scripts.compare_retrospective_evaluations import delivery_audit
        p,raw,result=saved_bounded_response(2,'20251112-005930__single_llm')
        async def ask(phase,system,request,schema):
            patch=bounded_patch(request)
            for value in patch.values():
                for role in value['evidence_roles']:
                    role.pop('role',None);role.pop('effect_source',None)
            return schema.model_validate(patch).model_dump()
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
        self.assertFalse(errors)
        result=deepcopy(result)
        call=next(c for c in result['calls'] if c['phase']=='final')
        call['request']['messages'][1]['content']=json.dumps(p,ensure_ascii=False)
        call['response']['content']=json.dumps(raw,ensure_ascii=False)
        result['report'].update(forecast_policy='evidence_roles_v24',forecasts=rows.model_dump(),
                                forecast_errors=errors,semantic_repair=audit)
        result['failure']=None
        result['predictions']={key[1:]:dict(prediction=row.direction,reason='valid',
                                          expected_return_pct=row.expected_return_pct) for key,row in rows}
        delivery_audit([result])
        corrupted=deepcopy(result)
        corrupted['report']['semantic_repair']['code_explanation_corrections']['d1']['rationale']['original']='changed'
        with self.assertRaises(ValueError):
            delivery_audit([corrupted])


def saved_subject_response(name):
    path=Path(f'benchmarks/runs/bounded_explanation_live_20261021_v1/results/MAPS-V2-{name}.json')
    result=json.loads(path.read_text(encoding='utf8'))
    call=next(c for c in result['calls'] if c['phase']=='final')
    p=json.loads(call['request']['messages'][1]['content']);p['forecast_policy']='evidence_roles_v25'
    raw=json.loads(call['response']['content']);audit=result['report'].get('semantic_repair') or {}
    for key,patch in audit.get('patches',{}).items():raw[key].update(patch)
    # Restore pre-code sentences, including the falsely removed normal priority.
    for key,changes in audit.get('code_explanation_corrections',{}).items():
        for field,change in changes.items():raw[key][field]=change['original']
    return p,raw,result


class SubjectScopeTests(unittest.TestCase):
    def test_previous_54_periods_remain_repairable_and_named_reference_is_disclosed(self):
        from unittest.mock import patch
        original=saved_bounded_response
        def migrated(*args):
            p,raw,result=original(*args);p['forecast_policy']='evidence_roles_v25'
            return p,raw,result
        with patch(__name__+'.saved_bounded_response',side_effect=migrated):
            BoundedExplanationTests().test_saved_54_periods_repair_without_new_authored_fixtures_and_keep_clean_sentences()
        from domain_reasoning import bounded_explanation_corrections
        p,raw,_=migrated(2,'20251121-000660__generic_panel')
        row=normalize_forecasts(raw,dict(p,semantic_policy=None))[0].d1
        change=bounded_explanation_corrections(row,p)['limitations']
        self.assertTrue(change['clarified_sentences'])
        self.assertTrue(change['revised'].startswith('MACD·이동평균 지표는'))

    def test_other_subject_and_explicit_absence_not_rsi_direction(self):
        from domain_reasoning import forecast_field_issues, rsi_role_claim_issues
        p,raw,_=saved_subject_response('20251121-000660__single_llm')
        row=normalize_forecasts(raw,dict(p,semantic_policy=None))[0].d1
        normal=raw['d1']['priority_reason']
        self.assertTrue(rsi_role_claim_issues(normal,row,dict(p,forecast_policy='evidence_roles_v24')))
        self.assertFalse(rsi_role_claim_issues(normal,row,p))
        neutral='MACD가 시그널 라인보다 낮아 하락 모멘텀이 있지만, RSI가 중립 구간에 있어 과매수나 과매도 신호가 없는 상태이다.'
        self.assertFalse(forecast_field_issues(row.model_copy(update={'rationale':neutral}),p).get('rationale'))
        for bad in ('중립 RSI와 MACD의 상승 모멘텀이 상승 추세를 지지한다.',
                    'MACD의 하락 모멘텀과 중립 RSI는 상승 추세의 지속 가능성을 약화한다.',
                    '중립 RSI는 MACD의 하락 모멘텀을 지지한다.'):
            self.assertTrue(rsi_role_claim_issues(bad,row,p),bad)

    def test_all_27_live_diagnostic_periods_replayed_without_orphan_or_normal_priority_loss(self):
        from domain_reasoning import forecast_field_issues
        count=0
        for path in sorted(Path('benchmarks/runs/bounded_explanation_live_20261021_v1/results').glob('*.json')):
            p,raw,_=saved_subject_response(path.stem.removeprefix('MAPS-V2-'))
            structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
            async def ask(phase,system,request,schema):
                patch=bounded_patch(request)
                for key,value in patch.items():
                    if options:=request.get('constrained_counter_options',{}).get(key):
                        value['counter_condition']=options[0]
                    for role in value['evidence_roles']:
                        role.pop('role',None);role.pop('effect_source',None)
                return schema.model_validate(patch).model_dump()
            rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
            self.assertFalse(errors,(path.name,errors))
            for key,row in rows:
                count+=1
                before=getattr(structural,key)
                self.assertEqual(row.expected_return_pct,before.expected_return_pct)
                self.assertEqual(row.evidence_roles,before.evidence_roles)
                for field in ('rationale','counter_condition','limitations','priority_reason','opposition_review','magnitude_assumption'):
                    if not forecast_field_issues(before,p).get(field):
                        self.assertEqual(getattr(row,field),getattr(before,field))
                self.assertFalse(row.rationale.startswith('이러한'))
                if '20251121-000660__single_llm' in path.stem:
                    self.assertEqual(row.priority_reason,raw[key]['priority_reason'])
                if '20251112-005930__single_llm' in path.stem and key in ('d7','d30'):
                    self.assertTrue(row.rationale.startswith(raw[key]['rationale'].split('. ')[0]+'.'))
        self.assertEqual(count,27)

    def test_business_counter_requires_selected_plan_and_correct_sign(self):
        from domain_reasoning import counter_options, atomic_counter_issues
        p,raw,_=saved_subject_response('20251112-005930__generic_panel')
        row=normalize_forecasts(raw,dict(p,semantic_policy=None))[0].d30
        options=counter_options(row,p)
        self.assertTrue(options)
        for text in options:
            self.assertFalse(atomic_counter_issues(text,row.expected_return_pct,strict=True,expanded=True))
            self.assertTrue(atomic_counter_issues(text,-row.expected_return_pct,strict=True,expanded=True))
        empty=deepcopy(p)
        for basis in empty['basis'].values():
            for obs in basis.get('observations',[]):
                obs['quote']=obs['quote'].replace('계획','미확인').replace('예정','미확인')
        self.assertFalse(counter_options(row,empty))


def saved_zero_rsi_response(version, name):
    path=Path(f'benchmarks/runs/subject_scope_live_20261021_v{version}/results/MAPS-V2-{name}.json')
    result=json.loads(path.read_text(encoding='utf8'))
    call=next(c for c in result['calls'] if c['phase']=='final')
    payload=json.loads(call['request']['messages'][1]['content'])
    payload['forecast_policy']='evidence_roles_v26'
    raw=json.loads(call['response']['content'])
    audit=result['report'].get('semantic_repair') or {}
    for key,patch in audit.get('patches',{}).items():
        raw[key].update(patch)
    for key,changes in audit.get('code_explanation_corrections',{}).items():
        for field,change in changes.items():
            raw[key][field]=change['original']
    return payload,raw,result


class ZeroRsiTests(unittest.TestCase):
    def test_neutral_rsi_magnitude_attribution_vs_other_subject_and_negation(self):
        from domain_reasoning import rsi_role_claim_issues, forecast_field_issues
        p,raw,_=saved_zero_rsi_response(2,'20251112-005930__single_llm')
        row=normalize_forecasts(raw,dict(p,semantic_policy=None))[0].d7
        normal=[
            'MACD의 하락 모멘텀이 중립 RSI보다 우세하여 상승폭을 제한할 수 있다.',
            '중립 RSI는 방향성을 제공하지 않고 MACD는 상승폭을 제한할 수 있다.',
            '중립 RSI와 달리 MACD의 하락 모멘텀은 상승폭을 제한할 수 있다.',
            '중립 RSI가 상승폭을 제한한다고 단정하지 않는다.',
            'MACD의 하락 모멘텀과 중립 RSI를 구분한다. MACD는 상승폭을 제한할 수 있다.',
        ]
        bad=[
            raw['d7']['rationale'], raw['d30']['rationale'],
            '중립 RSI는 하락폭을 제한할 수 있다.',
            '중립 RSI와 MACD는 상승폭을 제한할 수 있다.',
            'MACD와 중립 RSI가 상승 여력을 약화한다.',
            '중립 RSI가 상승폭을 제한한다. MACD는 방향성이 없다고 단정하지 않는다.',
        ]
        for text in normal:
            self.assertFalse(rsi_role_claim_issues(text,row,p),text)
        for text in bad:
            self.assertTrue(rsi_role_claim_issues(text,row,p),text)
        for field in ('rationale','limitations','priority_reason','magnitude_assumption','opposition_review'):
            changed=row.model_copy(update={field:bad[0]})
            self.assertIn(field,forecast_field_issues(changed,p))

    def test_zero_counter_options_are_symmetric_cited_and_leave_number_and_clean_counter(self):
        from domain_reasoning import counter_options, atomic_counter_issues, forecast_field_issues
        p,raw,_=saved_zero_rsi_response(1,'20251103-000660__generic_panel')
        row=normalize_forecasts(raw,dict(p,semantic_policy=None))[0].d7
        self.assertEqual(row.expected_return_pct,0)
        self.assertTrue(forecast_field_issues(row,p).get('counter_condition'))
        options=counter_options(row,p)
        self.assertEqual(len(options),2)
        self.assertTrue(any('상방' in t for t in options))
        self.assertTrue(any('하방' in t for t in options))
        self.assertFalse(counter_options(row,dict(p,forecast_policy='evidence_roles_v25')))
        self.assertFalse(counter_options(row.model_copy(update={'expected_return_pct':None}),p))
        self.assertFalse(counter_options(row.model_copy(update={'evidence_roles':[]}),p))
        for text in options:
            self.assertIn('0% 보합(횡보)',text)
            self.assertFalse(atomic_counter_issues(text,0,strict=True,expanded=True))
            candidate=row.model_copy(update={'counter_condition':text})
            self.assertFalse(forecast_field_issues(candidate,p).get('counter_condition'))
        broken=options[0].replace('약해질','강해질')
        self.assertTrue(forecast_field_issues(row.model_copy(update={'counter_condition':broken}),p).get('counter_condition'))
        self.assertEqual(row.expected_return_pct,0)

    def test_saved_pair_repair_keeps_clean_fields_and_known_normal_comparisons(self):
        from domain_reasoning import forecast_field_issues
        count=0
        for version in (1,2):
            for path in sorted(Path(f'benchmarks/runs/subject_scope_live_20261021_v{version}/results').glob('*.json')):
                p,raw,_=saved_zero_rsi_response(version,path.stem.removeprefix('MAPS-V2-'))
                original=deepcopy(raw)
                structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                async def ask(phase,system,request,schema):
                    patch=bounded_patch(request)
                    for key,value in patch.items():
                        if options:=request.get('constrained_counter_options',{}).get(key):
                            value['counter_condition']=options[0]
                        for role in value['evidence_roles']:
                            role.pop('role',None);role.pop('effect_source',None)
                    return schema.model_validate(patch).model_dump()
                rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                self.assertFalse(errors,(version,path.name,errors))
                self.assertEqual(raw,original)
                for key,row in rows:
                    count+=1
                    before=getattr(structural,key)
                    self.assertEqual((row.expected_return_pct,row.scale_multiple,row.evidence_roles),
                                     (before.expected_return_pct,before.scale_multiple,before.evidence_roles))
                    for field in ('rationale','counter_condition','limitations','magnitude_assumption','priority_reason','opposition_review'):
                        if not forecast_field_issues(before,p).get(field):
                            self.assertEqual(getattr(row,field),getattr(before,field))
                    for change in row.explanation_normalization or []:
                        for sentence in change['preserved_sentences']:
                            self.assertIn(sentence.strip(),getattr(row,change['field']))
                if version==2 and '20251112-005930__single_llm' in path.stem:
                    for key in ('d7','d30'):
                        self.assertNotIn('rationale',audit['preserved_fields'][key])
                        self.assertTrue(getattr(rows,key).rationale.startswith(raw[key]['rationale'].split('. ')[0]+'.'))
        self.assertEqual(count,54)

    def test_valid_zero_counter_is_locked_during_another_field_repair(self):
        from domain_reasoning import counter_options
        p,raw,_=saved_zero_rsi_response(1,'20251103-000660__generic_panel')
        row=normalize_forecasts(raw,dict(p,semantic_policy=None))[0].d7
        normal=counter_options(row,p)[1]
        raw['d7']['counter_condition']=normal
        raw['d7']['limitations']='현재 변동성이 높은 상태이다.'
        for corrupt in (False,True):
            async def ask(phase,system,request,schema):
                self.assertEqual(request['preserved_fields']['d7']['counter_condition'],normal)
                self.assertNotIn('d7',request.get('constrained_counter_options',{}))
                patch=bounded_patch(request)
                for value in patch.values():
                    for role in value['evidence_roles']:
                        role.pop('role',None);role.pop('effect_source',None)
                if corrupt:
                    patch['d7']['counter_condition']='RSI가 70 이하로 내려가면 과매수 해소로 반전이 발생한다.'
                return patch
            rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
            if corrupt:
                self.assertIn('7',errors)
            else:
                self.assertFalse(errors)
                self.assertEqual(rows.d7.expected_return_pct,0)
                self.assertEqual(rows.d7.counter_condition,normal)


def saved(case, condition):
    result=json.loads((BASE/f'MAPS-V2-{case}__{condition}.json').read_text(encoding='utf8'))
    call=next(c for c in result['calls'] if c['phase']=='final')
    return json.loads(call['request']['messages'][1]['content']),json.loads(call['response']['content'])


class ReferenceContractTests(unittest.TestCase):
    def test_raw_A_grouping_retains_every_original_observation_and_bounds_parent_ids(self):
        p,raw=saved('20251112-005930','single_llm')
        self.assertIn('inside its basis',normalize_forecasts(raw,p)[1]['1'][0])
        original=deepcopy(p['basis'])
        p.update(forecast_policy='evidence_roles_v11',basis=raw_forecast_basis(original))
        restored={oid:{k:v for k,v in obs.items() if k!='evidence_id'}
                  for key in p['basis'] for oid,obs in basis_observations(p,key).items()}
        self.assertEqual(restored,original)
        migrated=deepcopy(raw)
        for row in migrated.values():
            for role in row['evidence_roles']:
                if role['basis_id'].startswith('market:'):
                    role['basis_id']='market:observations'
        schema=bound_forecasts(p).model_fields['d1'].annotation
        schema.model_validate(migrated['d1'])
        bad=deepcopy(migrated['d1'])
        bad['evidence_roles'][0]['basis_id']=next(k for k in p['basis'] if not k.startswith('market:'))
        with self.assertRaises(ValueError):schema.model_validate(bad)
        bad=deepcopy(migrated['d1'])
        bad['evidence_roles'][0]['observation_ids']=['forged']
        with self.assertRaises(ValueError):schema.model_validate(bad)
        self.assertEqual([r['scale_multiple'] for r in raw.values()],
                         [r['scale_multiple'] for r in migrated.values()])

    def test_midrange_RSI_can_be_repaired_as_context_without_changing_number_or_references(self):
        p,raw=saved('20251121-000660','generic_panel')
        self.assertIn('Mid-range RSI',normalize_forecasts(raw,p)[1]['1'][0])
        p['forecast_policy']='evidence_roles_v11'
        fields=('rationale','counter_condition','limitations','magnitude_assumption',
                'priority_reason','no_opposing_reason','evidence_roles')
        before=deepcopy(raw)
        async def ask(phase,system,request,schema):
            patches={}
            for key in request['invalid_forecasts']:
                patch={f:deepcopy(raw[key][f]) for f in fields}
                for role in patch['evidence_roles']:
                    if any('RSI14' in oid for oid in role['observation_ids']):
                        role.update(role='context_only',
                            reason='중립 구간 RSI는 방향을 지지하거나 반대하는 근거가 아니다.')
                if not any(r['role']=='opposing' for r in patch['evidence_roles']):
                    patch['no_opposing_reason']='선택된 MACD 하락 추세와 중립 RSI 중 직접 반대 방향의 관측은 선택되지 않았으며 반전 시점은 미확인이다.'
                patches[key]=patch
            return patches
        rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
        self.assertNotIn('1',errors)
        self.assertEqual(rows.d1.scale_multiple,raw['d1']['scale_multiple'])
        self.assertEqual(raw,before)
        self.assertEqual([(r.basis_id,r.observation_ids) for r in rows.d1.evidence_roles],
                         [(r['basis_id'],r['observation_ids']) for r in raw['d1']['evidence_roles']])
        self.assertEqual(rows.d1.evidence_roles[-1].role,'context_only')
        self.assertIn('d1',audit['accepted_horizons'])
        # The intentionally uncorrected invalid d30 patch cannot erase the valid d1 repair.
        self.assertIn('30',errors)
        self.assertIn('d30',audit['rejected_patch_errors'])
        # Absence of an opposing role still requires a reason. Context is not a bypass.
        patch=asyncio.run(ask(None,None,dict(invalid_forecasts={'d1':{}}),None))['d1']
        changed=deepcopy(raw);changed['d1'].update(patch,no_opposing_reason=None)
        self.assertIn('Empty opposing',normalize_forecasts(changed,p)[1]['1'][0])
        changed['d1'].update(patch)
        changed['d1']['evidence_roles'][-1]['reason']='RSI가 중립 구간이므로 상승을 지지할 수 있다.'
        self.assertIn('disclaim directional',normalize_forecasts(changed,p)[1]['1'][0])

    def test_missing_opposing_reason_is_corrected_without_inventing_a_reversal(self):
        p,raw=saved('20251103-000660','generic_panel')
        p['forecast_policy']='evidence_roles_v11'
        before=deepcopy(raw)
        raw['d7']['no_opposing_reason']='선택한 사업 수요와 MACD 관측은 상승을 지지하며 이 묶음에서는 반대 효과를 선택하지 않았다. 다른 관측의 반대 가능성은 배제하지 않는다.'
        rows,errors=normalize_forecasts(raw,p)
        self.assertNotIn('7',errors)
        self.assertEqual(rows.d7.scale_multiple,before['d7']['scale_multiple'])
        self.assertEqual(raw['d7']['evidence_roles'],before['d7']['evidence_roles'])

    def test_v12_derives_nullable_field_and_reports_independent_errors_together(self):
        from test_observation_roles import fixture
        p,raw=fixture()
        p['forecast_policy']='evidence_roles_v18'
        for row in raw.values():
            row.pop('no_opposing_reason')
            row['opposition_review']='추세 지속과 RSI 극단 구간의 조정 위험은 서로 반대되는 미검증 조건부 해석으로 비교했다.'
        rows,errors=normalize_forecasts(raw,p)
        self.assertFalse(errors)
        self.assertIsNone(rows.d1.no_opposing_reason)
        self.assertEqual(rows.d1.opposition_review,raw['d1']['opposition_review'])
        schema=bound_forecasts(p).model_fields['d1'].annotation
        self.assertNotIn('no_opposing_reason',schema.model_fields)
        bad=deepcopy(raw['d1']);bad['opposition_review']=None
        with self.assertRaises(ValueError):schema.model_validate(bad)
        raw['d7']['evidence_roles'][0]['role']='supporting'
        raw['d7']['counter_condition']='MACD가 시그널 위에 머물면 상승 가설이 약해질 수 있다.'
        raw['d7']['rationale']='높은 변동성 때문에 주가가 하락할 가능성이 있다.'
        _,errors=normalize_forecasts(raw,p)
        self.assertIn('contradicts assigned role',errors['7'][0])
        self.assertIn('volatility',errors['7'][0])
        raw['d7']['counter_condition']='MACD가 시그널선을 상향 돌파하면 상승 가설이 약해질 수 있다.'
        self.assertIn('counter_condition_macd_supports_forecast',normalize_forecasts(raw,p)[1]['7'][0])

    def test_v12_schema_separates_conflicting_averages_and_midrange_RSI_before_generation(self):
        p,raw=saved('20251121-000660','single_llm')
        p.update(forecast_policy='evidence_roles_v18',basis=raw_forecast_basis(p['basis']))
        row=deepcopy(raw['d1'])
        row.pop('no_opposing_reason')
        row['opposition_review']='관측된 평균선 위치가 서로 달라서 양방향의 조건부 해석을 함께 검토한다.'
        role=dict(basis_id='market:observations',role='supporting',interpretation='trend_continuation',
            reason='가격과 평균선의 위치에서 추세 지속을 가정하는 합성 검사다.',
            observation_ids=['market:indicator:000660:MA30@0','market:indicator:000660:MA60@0'])
        row['evidence_roles']=[role]
        schema=bound_forecasts(p).model_fields['d1'].annotation
        schema.model_validate(row)
        role['observation_ids']=['market:indicator:000660:MA20@0','market:indicator:000660:MA30@0']
        with self.assertRaises(ValueError):schema.model_validate(row)
        role['observation_ids']=['market:indicator:000660:RSI14@0']
        with self.assertRaises(ValueError):schema.model_validate(row)
        role.update(role='context_only',interpretation='reversal_risk',
            reason=__import__('domain_reasoning').MIDRANGE_RSI_REASON)
        schema.model_validate(row)

    def test_limiting_an_outcome_weakens_it_but_negating_the_limit_does_not(self):
        from independent_reasoning import counter_condition_issues
        for direction,outcome in [('Bullish','상승'),('Bearish','하락')]:
            text=f'제품 수요가 달라지면 주가 {outcome}이 제한될 수 있다.'
            self.assertFalse(counter_condition_issues(direction,'조건부 전망이다.',text))
            self.assertIn('counter_condition_supports_forecast',
                counter_condition_issues(direction,'조건부 전망이다.',text,limited_outcomes=False))
            opposite='Bearish' if direction=='Bullish' else 'Bullish'
            self.assertIn('counter_condition_weakens_opposite_direction',
                counter_condition_issues(opposite,'조건부 전망이다.',text))
            text=f'제품 수요가 달라져도 주가 {outcome}이 제한되지 않을 수 있다.'
            self.assertIn('counter_condition_supports_forecast',
                counter_condition_issues(direction,'조건부 전망이다.',text))

    def test_live_SK_counters_repair_against_final_sign_and_preserve_valid_periods(self):
        folder=Path('benchmarks/runs/reference_role_smoke_live_20261020_v2/results')
        fields=('rationale','counter_condition','limitations','magnitude_assumption',
                'priority_reason','opposition_review','evidence_roles')
        for condition in ('generic_panel','specialist_panel'):
            result=json.loads((folder/f'MAPS-V2-20251121-000660__{condition}.json').read_text(encoding='utf8'))
            call=next(c for c in result['calls'] if c['phase']=='final')
            p=json.loads(call['request']['messages'][1]['content']);p['forecast_policy']='evidence_roles_v14'
            raw=json.loads(call['response']['content'])
            before,errors=normalize_forecasts(raw,p)
            self.assertEqual(set(errors),{'1'})
            original=deepcopy(raw)
            for correct in (False,True):
                async def ask(phase,system,request,schema):
                    description=schema.model_fields['d1'].annotation.model_fields['counter_condition'].description
                    self.assertIn('1.6815',description)
                    self.assertIn('반박 대상 상승',description)
                    self.assertIn('그대로 복사하지 않는다',system)
                    patch={f:deepcopy(raw['d1'][f]) for f in fields}
                    if correct:
                        patch['counter_condition']='인용된 MACD가 시그널 아래에 계속 머물면 하방 추세가 지속되어 상승 가설이 약해질 수 있다.'
                    return {'d1':patch}
                after,remaining,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                self.assertEqual(after.d7,before.d7)
                self.assertEqual(after.d30,before.d30)
                self.assertEqual(raw,original)
                if correct:
                    self.assertFalse(remaining)
                    self.assertEqual(after.d1.expected_return_pct,1.6815)
                    self.assertEqual(after.d1.scale_multiple,raw['d1']['scale_multiple'])
                    self.assertEqual([r.model_dump() for r in after.d1.evidence_roles],raw['d1']['evidence_roles'])
                    self.assertEqual(audit['accepted_horizons'],['d1'])
                else:
                    self.assertIn('counter_condition_macd_supports_forecast',remaining['1'][0])
                    self.assertEqual(audit['accepted_horizons'],[])

    def test_v15_counter_choices_require_cited_metrics_and_preserve_sign_and_other_periods(self):
        from domain_reasoning import counter_options
        folder=Path('benchmarks/runs/reference_role_smoke_live_20261020_v2/results')
        fields=('rationale','counter_condition','limitations','magnitude_assumption',
                'priority_reason','opposition_review','evidence_roles')
        for condition in ('generic_panel','specialist_panel'):
            result=json.loads((folder/f'MAPS-V2-20251121-000660__{condition}.json').read_text(encoding='utf8'))
            call=next(c for c in result['calls'] if c['phase']=='final')
            p=json.loads(call['request']['messages'][1]['content']);p['forecast_policy']='evidence_roles_v15'
            raw=json.loads(call['response']['content'])
            before,_=normalize_forecasts(raw,p)
            for valid in (False,True):
                async def ask(phase,system,request,schema):
                    options=request['constrained_counter_options']['d1']
                    self.assertTrue(all('상승 가설이 약해' in s and '아래' in s for s in options))
                    patch={f:deepcopy(raw['d1'][f]) for f in fields}
                    if valid:patch['counter_condition']=options[0]
                    return {'d1':patch}
                after,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
                self.assertEqual(after.d7,before.d7)
                self.assertEqual(after.d30,before.d30)
                if valid:
                    self.assertFalse(errors)
                    self.assertEqual(after.d1.expected_return_pct,1.6815)
                    self.assertEqual([r.model_dump() for r in after.d1.evidence_roles],raw['d1']['evidence_roles'])
                    self.assertIn(after.d1.counter_condition,audit['constrained_counter_options']['d1'])
                    bearish=after.d1.model_copy(update={'expected_return_pct':-1.6815})
                    self.assertTrue(all('하락 가설이 약해' in s and '위' in s for s in counter_options(bearish,p)))
                    no_metrics=after.d1.model_copy(update={'evidence_roles':[]})
                    self.assertEqual(counter_options(no_metrics,p),[])
                else:
                    self.assertIn('1',errors)
                    self.assertEqual(audit['accepted_horizons'],[])

    def test_v15_repair_schema_keeps_RSI_context_and_requires_countertrend_disclosure(self):
        from domain_reasoning import frozen_role_schema
        from pydantic import TypeAdapter
        result=json.loads(Path('benchmarks/runs/counter_condition_smoke_live_20261020_v1/results/MAPS-V2-20251121-000660__single_llm.json').read_text(encoding='utf8'))
        call=next(c for c in result['calls'] if c['phase']=='final')
        p=json.loads(call['request']['messages'][1]['content']);p['forecast_policy']='evidence_roles_v15'
        raw=json.loads(call['response']['content'])
        rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
        schema=TypeAdapter(frozen_role_schema(rows.d7,p))
        for variant in schema.json_schema()['$defs'].values():
            props=variant.get('properties',{})
            if 'interpretation' not in props:continue
            ids=props['observation_ids']['items']
            if 'RSI14' in str(ids):self.assertEqual(props['interpretation']['const'],'reversal_risk')
            if props['interpretation']['const']=='reversal_risk' and any(k in str(ids) for k in ('MACD','MA20','MA30','MA60')):
                self.assertEqual(props['reason']['pattern'],'^미검증 가정:')
    def test_v16_samsung_repair_cannot_relabel_trend_as_reversal(self):
        from domain_reasoning import market_role_reason, MIDRANGE_RSI_REASON
        result=json.loads(Path('benchmarks/runs/counter_condition_full40_live_20261020_v1/results/MAPS-V2-20251112-005930__specialist_panel.json').read_text(encoding='utf8'))
        call=next(c for c in result['calls'] if c['phase']=='final')
        p=json.loads(call['request']['messages'][1]['content'])
        raw=json.loads(call['response']['content'])
        # Migration of stored prose is a local synthetic replay, not a fresh model response.
        p['forecast_policy']='evidence_roles_v16'
        for row in raw.values():
            row['evidence_roles'][-1]['reason']=MIDRANGE_RSI_REASON
        original=deepcopy(raw)
        for wrong_interpretation in (True,False):
            async def ask(phase,system,request,schema):
                patches=deepcopy(result['report']['semantic_repair']['patches'])
                for row in patches.values():
                    tech=row['evidence_roles'][1]
                    tech.update(role='supporting' if wrong_interpretation else 'opposing',
                                interpretation='reversal_risk' if wrong_interpretation else 'trend_continuation')
                    tech['reason']=market_role_reason(p,tech['basis_id'],tech['observation_ids'],tech['interpretation'])
                    row['evidence_roles'][-1]['reason']=MIDRANGE_RSI_REASON
                    row['rationale']='MACD는 하방 모멘텀으로 상승의 반대 근거지만, 조건부 사업 개선을 더 우선하는 미검증 판단이다.'
                    row['priority_reason']='현재 하방 모멘텀보다 사업 개선 효과를 더 우선하는 가정이며 가중은 검증하지 않았다.'
                return patches
            rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
            self.assertEqual(raw,original)
            if wrong_interpretation:
                self.assertEqual(len(errors),3)
                self.assertEqual(audit['accepted_horizons'],[])
            else:
                self.assertFalse(errors)
                self.assertEqual(len(audit['accepted_horizons']),3)
                for key,row in rows:
                    self.assertEqual(row.scale_multiple,original[key]['scale_multiple'])
                    self.assertEqual(row.evidence_roles[1].role,'opposing')
                    self.assertEqual([(r.basis_id,r.observation_ids) for r in row.evidence_roles],
                                     [(r['basis_id'],r['observation_ids']) for r in original[key]['evidence_roles']])

    def test_v16_neutral_RSI_schema_rejects_directional_and_boilerplate_bypasses(self):
        from domain_reasoning import MIDRANGE_RSI_REASON, frozen_role_schema
        from pydantic import TypeAdapter
        result=json.loads(Path('benchmarks/runs/counter_condition_full40_live_20261020_v1/results/MAPS-V2-20251112-005930__specialist_panel.json').read_text(encoding='utf8'))
        call=next(c for c in result['calls'] if c['phase']=='final')
        p=json.loads(call['request']['messages'][1]['content']);raw=json.loads(call['response']['content'])
        structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
        p['forecast_policy']='evidence_roles_v16'
        schema=TypeAdapter(frozen_role_schema(structural.d1,p))
        neutral=deepcopy(raw['d1']['evidence_roles'][-1]);neutral['reason']=MIDRANGE_RSI_REASON
        schema.validate_python([neutral])
        for bad in ('RSI가 과매도 상태에 있어 매수 기회로 해석될 수 있다.',
                    MIDRANGE_RSI_REASON+' 하지만 상승을 지지한다.'):
            neutral['reason']=bad
            with self.assertRaises(ValueError):schema.validate_python([neutral])
        initial=bound_forecasts(p).model_fields['d1'].annotation
        for row in raw.values():row['evidence_roles'][-1]['reason']=MIDRANGE_RSI_REASON
        initial.model_validate(raw['d1'])
        raw['d1']['evidence_roles'][-1]['reason']='RSI가 중립이지만 상승을 지지한다.'
        with self.assertRaises(ValueError):initial.model_validate(raw['d1'])

    def test_v16_stored_21_RSI_failures_all_receive_a_nondirectional_schema_option(self):
        from domain_reasoning import frozen_role_schema, MIDRANGE_RSI_REASON
        from pydantic import TypeAdapter
        checked=0
        for path in Path('benchmarks/runs/counter_condition_full40_live_20261020_v1/results').glob('*.json'):
            result=json.loads(path.read_text(encoding='utf8'));report=result.get('report',{})
            for h,errors in report.get('forecast_errors',{}).items():
                if not any('Mid-range RSI context' in e for e in errors):continue
                call=next(c for c in result['calls'] if c['phase']=='final')
                p=json.loads(call['request']['messages'][1]['content']);raw=json.loads(call['response']['content'])
                rows,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                row=getattr(rows,'d'+h);self.assertIsNotNone(row)
                p['forecast_policy']='evidence_roles_v16'
                schema=TypeAdapter(frozen_role_schema(row,p))
                roles=[r.model_dump() for r in row.evidence_roles if any('RSI14' in x for x in r.observation_ids)]
                self.assertTrue(roles)
                for role in roles:
                    role.update(role='context_only',interpretation='reversal_risk',reason=MIDRANGE_RSI_REASON)
                    schema.validate_python([role])
                checked+=1
        self.assertEqual(checked,21)

    def test_v16_current_momentum_prose_is_separate_from_conditional_reversal(self):
        from domain_reasoning import cited_market_claim_issues
        result=json.loads(Path('benchmarks/runs/counter_condition_full40_live_20261020_v1/results/MAPS-V2-20251112-005930__specialist_panel.json').read_text(encoding='utf8'))
        call=next(c for c in result['calls'] if c['phase']=='final')
        p=json.loads(call['request']['messages'][1]['content'])
        rows,_=normalize_forecasts(json.loads(call['response']['content']),dict(p,semantic_policy=None))
        self.assertIn('macd_prose_contradicts_cited_current_momentum',
                      cited_market_claim_issues('MACD 지표가 시그널보다 낮지만 상승 추세를 유지하고 있습니다.',rows.d1,p))
        self.assertIn('midrange_rsi_prose_claims_extreme_directional_state',
                      cited_market_claim_issues('RSI가 과매수 구간에 있어 조정 위험이 존재한다.',rows.d1,p))
        self.assertFalse(cited_market_claim_issues('MACD의 반전이 발생한다면 상승 모멘텀을 가정할 수 있으나 미검증이다.',rows.d1,p))
        self.assertFalse(cited_market_claim_issues('MACD는 하락 모멘텀이며 RSI는 중립 구간이다.',rows.d1,p))

    def test_v17_actual_repeat_failure_repairs_business_roles_and_exact_duplicates(self):
        result=json.loads(Path('benchmarks/runs/role_consistency_repeat_live_20261020_v2/results/MAPS-V2-20251112-005930__specialist_panel.json').read_text(encoding='utf8'))
        call=next(c for c in result['calls'] if c['phase']=='final')
        p=json.loads(call['request']['messages'][1]['content']);p['forecast_policy']='evidence_roles_v17'
        raw=json.loads(call['response']['content']);original=deepcopy(raw)
        for correct in (False,True):
            async def ask(phase,system,request,schema):
                patches=deepcopy(result['report']['semantic_repair']['patches'])
                if correct:
                    for row in patches.values():
                        for role in row['evidence_roles']:
                            if role['interpretation']=='business_scenario':role['role']='opposing'
                return patches
            rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
            self.assertEqual(raw,original)
            if correct:
                self.assertFalse(errors)
                for key,row in rows:
                    self.assertEqual(row.scale_multiple,-.5)
                    self.assertEqual(len(row.evidence_roles),3)
                    self.assertEqual([r.role for r in row.evidence_roles],['opposing','opposing','supporting'])
                    self.assertEqual(row.explanation_normalization[0]['rule'],'exact_duplicate_role_removed')
                    self.assertEqual({(r.basis_id,tuple(r.observation_ids)) for r in row.evidence_roles},
                        {(r['basis_id'],tuple(r['observation_ids'])) for r in original[key]['evidence_roles']})
                # Merely similar text is not silently merged.
                changed=deepcopy(raw);changed['d1'].update(audit['patches']['d1'])
                changed['d1']['evidence_roles'][-1]['reason']+=' 별도 설명이다.'
                self.assertIn('Duplicate observation',normalize_forecasts(changed,p)[1]['1'][0])
            else:
                self.assertEqual(len(errors),3)
                self.assertEqual(audit['accepted_horizons'],[])

    def test_v17_explicit_business_effect_is_not_forecast_relative_support(self):
        from domain_reasoning import explicit_business_effect, validate_evidence_roles, EvidenceRole
        from test_observation_roles import fixture
        p,raw=fixture();rows,_=normalize_forecasts(raw,p);p['forecast_policy']='evidence_roles_v17'
        # Use the saved business observation, independently of any price label.
        result=json.loads(Path('benchmarks/runs/role_consistency_repeat_live_20261020_v2/results/MAPS-V2-20251112-005930__specialist_panel.json').read_text(encoding='utf8'))
        call=next(c for c in result['calls'] if c['phase']=='final')
        p=json.loads(call['request']['messages'][1]['content']);p['forecast_policy']='evidence_roles_v17'
        row=rows.d1
        for effect,reason in [(1,'제품 수요의 지속은 기업 실적에 긍정적인 영향을 미칠 수 있다.'),
                              (-1,'제품 수요의 감소는 기업 실적에 부정적인 영향을 미칠 수 있다.')]:
            self.assertEqual(explicit_business_effect(reason),effect)
            for number in (-1,1):
                expected='supporting' if number==effect else 'opposing'
                for side in ('supporting','opposing','context_only'):
                    role=EvidenceRole(basis_id='news:0',observation_ids=['search:samsung_q3:news@0'],
                        role=side,interpretation='business_scenario',reason=reason)
                    test=row.model_copy(update=dict(expected_return_pct=number,evidence_roles=[role],
                        supporting_basis_ids=['news:0'] if side=='supporting' else [],
                        opposing_basis_ids=['news:0'] if side=='opposing' else []))
                    if side==expected:validate_evidence_roles(test,p)
                    else:
                        with self.assertRaises(ValueError):validate_evidence_roles(test,p)
        for unclear in ('긍정적인 영향을 미치지 않는다.','긍정과 부정 효과가 동시에 존재한다.',
                        '사업 효과는 현재 자료에서 미확인이다.'):
            self.assertIsNone(explicit_business_effect(unclear))

    def test_v18_current_momentum_guard_respects_other_subjects_and_opposing_effects(self):
        from domain_reasoning import cited_market_claim_issues
        path=Path('benchmarks/runs/role_consistency_repeat_live_20261020_v3/results/MAPS-V2-20251112-005930__single_llm.json')
        result=json.loads(path.read_text(encoding='utf8'));call=next(c for c in result['calls'] if c['phase']=='final')
        p=json.loads(call['request']['messages'][1]['content'])
        rows,_=normalize_forecasts(json.loads(call['response']['content']),dict(p,semantic_policy=None))
        valid=[
            'MACD가 시그널선 아래에 있어 모멘텀 약화를 나타내지만, 이동평균선 위의 주가 위치가 상승 추세를 지지합니다.',
            'MACD 히스토그램이 음수로 하락 모멘텀을 나타내고 있어 상승 추세에 반대할 수 있다.',
            'MACD 히스토그램이 음수여서 상승 모멘텀을 약화할 수 있다.']
        for sentence in valid:
            self.assertTrue(cited_market_claim_issues(sentence,rows.d1,p))
            self.assertFalse(cited_market_claim_issues(sentence,rows.d1,dict(p,forecast_policy='evidence_roles_v18')))
        self.assertTrue(cited_market_claim_issues(
            'MACD 지표가 시그널보다 낮지만 상승 추세를 유지하고 있습니다.',
            rows.d1,dict(p,forecast_policy='evidence_roles_v18')))

    def test_v18_stored_false_positives_and_business_context_schema(self):
        from domain_reasoning import frozen_role_schema
        from pydantic import TypeAdapter
        folder=Path('benchmarks/runs/role_consistency_repeat_live_20261020_v3/results')
        for name in ('MAPS-V2-20251112-005930__single_llm','MAPS-V2-20251112-005930__specialist_panel',
                     'MAPS-V2-20251103-000660__specialist_panel'):
            result=json.loads((folder/(name+'.json')).read_text(encoding='utf8'))
            call=next(c for c in result['calls'] if c['phase']=='final')
            p=json.loads(call['request']['messages'][1]['content']);p['forecast_policy']='evidence_roles_v18'
            raw=json.loads(call['response']['content']);before=deepcopy(raw)
            first,_=normalize_forecasts(raw,p)
            async def ask(phase,system,request,schema):
                patches=deepcopy(result['report']['semantic_repair']['patches'])
                if '20251103' in name:
                    structural,_=normalize_forecasts(raw,dict(p,semantic_policy=None))
                    adapter=TypeAdapter(frozen_role_schema(structural.d1,p))
                    with self.assertRaises(ValueError):
                        adapter.validate_python(patches['d1']['evidence_roles'])
                    patches['d1']['evidence_roles']=patches['d1']['evidence_roles'][:3]
                return {key:patches[key] for key in request['invalid_forecasts']}
            rows,errors,audit=asyncio.run(repair_forecast_explanations(raw,p,ask))
            self.assertFalse(errors)
            self.assertEqual(raw,before)
            for key,row in rows:
                self.assertEqual(row.scale_multiple,raw[key]['scale_multiple'])
                if getattr(first,key) is not None:self.assertEqual(row,getattr(first,key))

if __name__=='__main__':unittest.main()
