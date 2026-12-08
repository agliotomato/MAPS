"""Four human-reviewed explanations; only the outcome-excluded review packet.

Stored v15 text is checked directly under current semantic rules. Full envelope
replays preserve v15 unless explicitly marked as a v32 wire-shape adaptation.
No API client, benchmark runner, labels, or outcome metrics are imported.
"""
import asyncio
import copy
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

import domain_reasoning as d

PACKET = Path(__file__).resolve().parents[1] / 'outputs/explanation_human_review_20261021_v1/cases.json'


def saved_case(identifier, stage='original', policy=d.FORECAST_POLICY):
    packet = json.loads(PACKET.read_text(encoding='utf-8'))
    assert packet['future_outcomes_included'] is False
    case = next(c for c in packet['cases'] if c['review_id'] == identifier)
    payload = dict(case['delivered_context'], forecast_policy=policy, semantic_policy=d.SEMANTIC_POLICY)
    value = case['stages'][stage]
    roles = [d.EvidenceRole(**{k: v for k, v in r.items() if k != 'reason_id'}) for r in value['roles']]
    number = round(payload['context']['magnitude_reference'][case['horizon']]['std_return_pct'] * value['scale_multiple'], 4)
    sides = {s+'_basis_ids': list(dict.fromkeys(r.basis_id for r in roles if r.role == s))
             for s in ('supporting', 'opposing')}
    row = d.HorizonForecast(direction='UP' if number > 0 else 'NON_UP', expected_return_pct=number,
        basis_ids=list(dict.fromkeys(sides['supporting_basis_ids'] + sides['opposing_basis_ids'])),
        scale_multiple=value['scale_multiple'], evidence_roles=roles, **sides,
        **{k: v['text'] for k, v in value['fields'].items()})
    row.no_opposing_reason = None if row.opposing_basis_ids else row.opposition_review
    return case, row, payload


def wire(row, *, explicit=False):
    value = {f: getattr(row, f) for f in ('scale_multiple', 'rationale', 'counter_condition',
        'limitations', 'magnitude_assumption', 'priority_reason', 'opposition_review')}
    value['evidence_roles'] = [r.model_dump() for r in row.evidence_roles]
    if explicit:
        # Test-only shape adaptation of already reviewed relative effects. No
        # model output is generated or claimed, and legacy records stay intact.
        for role in value['evidence_roles']:
            side = role.pop('role')
            role['effect_direction'] = ('up' if (row.expected_return_pct > 0) == (side == 'supporting') else 'down')
    return value


class HumanReviewRegressions(unittest.TestCase):
    def setUp(self):
        # Windows asyncio uses loopback sockets internally for its wakeup pipe.
        connect = socket.socket.connect
        def local_only(sock, address):
            if isinstance(address, tuple) and address[0] in ('127.0.0.1', '::1'):
                return connect(sock, address)
            raise AssertionError('Offline regression: external network forbidden')
        self.network = patch.object(socket.socket, 'connect', local_only)
        self.network.start()
        self.addCleanup(self.network.stop)

    def test_added_downward_role_is_rejected_but_original_role_is_preserved(self):
        _, original, p = saved_case('review_0052')
        _, bad, _ = saved_case('review_0052', 'repair_attempt')
        self.assertFalse(d.role_prose_direction_issues(original.evidence_roles[2], original))
        self.assertIn('role_reason_effect_contradicts_forecast_role', d.forecast_semantic_issues(bad, p))
        fixed = d.grounded_explanation(original, p)
        self.assertEqual(fixed.evidence_roles[2].role, 'opposing')
        self.assertEqual(fixed.evidence_roles[2].reason, 'MACD가 시그널보다 낮은 상태는 하방 위험으로 해석할 수 있다.')
        self.assertEqual(len(fixed.evidence_roles), len(original.evidence_roles))
        self.assertEqual(fixed.counter_condition, original.counter_condition)

    def test_actual_added_role_patch_cannot_be_adopted(self):
        case, original, p = saved_case('review_0052', policy='evidence_roles_v15')
        _, bad, _ = saved_case('review_0052', 'repair_attempt')
        raw = {'d'+case['horizon']: wire(original)}
        snapshot = copy.deepcopy(raw)
        async def ask(*args):
            return {'d1': {k: v for k, v in wire(bad).items() if k != 'scale_multiple'}}
        rows, errors, audit = asyncio.run(d.repair_forecast_explanations(raw, p, ask))
        self.assertNotIn('d1', audit['accepted_horizons'])
        self.assertIn('counter_condition', str(audit['rejected_patch_errors']))
        # Isolate the added-role gate after preserving the already clean counter.
        bad.counter_condition = original.counter_condition
        rows, errors, audit = asyncio.run(d.repair_forecast_explanations(raw, p, ask))
        self.assertNotIn('d1', audit['accepted_horizons'])
        self.assertIn('too_long', str(audit['rejected_patch_errors']))
        self.assertEqual(raw, snapshot)

    def test_good_counter_preserved_and_bad_counter_detected(self):
        _, original, p = saved_case('review_0214')
        _, bad, _ = saved_case('review_0214', 'repair_attempt')
        self.assertNotIn('counter_condition', d.forecast_field_issues(original, p))
        self.assertIn('counter_condition_alternative_supports_forecast', d.forecast_field_issues(bad, p)['counter_condition'])
        self.assertEqual(d.grounded_explanation(original, p).counter_condition, original.counter_condition)

    def test_normal_counter_locked_during_unrelated_legacy_repair(self):
        case, original, p = saved_case('review_0214', policy='evidence_roles_v15')
        _, bad, _ = saved_case('review_0214', 'repair_attempt')
        raw = {'d'+case['horizon']: wire(original)}
        raw['d'+case['horizon']]['magnitude_assumption'] = '변동성이 높아서 주가가 하락할 가능성이 높다.'
        async def ask(phase, rules, request, schema):
            return {'d1': {k: v for k, v in wire(bad).items() if k != 'scale_multiple'}}
        _, _, audit = asyncio.run(d.repair_forecast_explanations(raw, p, ask))
        self.assertEqual(audit['preserved_counter_conditions']['d1'], original.counter_condition)
        self.assertNotIn('d1', audit['accepted_horizons'])

    def test_return_period_is_corrected_in_both_fields_without_number_changes(self):
        _, row, p = saved_case('review_0036')
        before = row.model_dump()
        self.assertIn('observed_return_calendar_period_mismatch', d.forecast_semantic_issues(row, p))
        result = d.grounded_explanation(row, p)
        self.assertIn('2025-11-03부터 2025-12-01까지 28일', result.rationale)
        self.assertIn('28일', result.evidence_roles[2].reason)
        self.assertEqual(result.expected_return_pct, row.expected_return_pct)
        self.assertEqual(result.scale_multiple, row.scale_multiple)
        self.assertEqual(result.counter_condition, row.counter_condition)
        self.assertEqual(row.model_dump(), before)
        self.assertFalse(d.explanation_grounding_review(result, p))

    def test_correct_calendar_period_is_preserved_even_with_five_observation_intervals(self):
        _, row, p = saved_case('review_0035')
        self.assertIn('7일 동안', row.rationale)
        self.assertEqual(d.grounded_explanation(row, p).rationale, row.rationale)
        self.assertFalse(d.explanation_grounding_review(row, p))

    def test_weekend_calendar_gap_is_detected(self):
        _, row, p = saved_case('review_0034')
        result = d.grounded_explanation(row, p)
        self.assertIn('2025-11-28부터 2025-12-01까지 3일', result.rationale)

    def test_future_horizon_and_ma_period_are_preserved(self):
        _, row, p = saved_case('review_0036')
        text = row.rationale + ' 향후 30일 동안 주가는 하락할 가능성이 있다. MA30은 별도 지표다.'
        result = d.grounded_explanation(row.model_copy(update={'rationale': text}), p)
        self.assertIn('향후 30일 동안 주가는 하락할 가능성이 있다.', result.rationale)
        self.assertIn('MA30은 별도 지표다.', result.rationale)

    def test_same_period_number_does_not_mix_different_return_intervals(self):
        _, row, p = saved_case('review_0036')
        text = '30일 동안 주가는 -9.271% 하락했다. 30일 동안 주가는 4.240% 상승했다.'
        result = d.grounded_explanation(row.model_copy(update={'rationale': text}), p)
        self.assertIn('2025-11-03부터 2025-12-01까지 28일 동안 주가는 -9.271%', result.rationale)
        self.assertIn('2025-11-24부터 2025-12-01까지 7일 동안 주가는 4.240%', result.rationale)
        # A bare role period cannot choose between those two different sources.
        self.assertEqual(result.evidence_roles[2].reason, row.evidence_roles[2].reason)

    def test_ambiguous_return_match_is_not_silently_corrected(self):
        _, row, p = saved_case('review_0036')
        p = copy.deepcopy(p)
        for basis in p['basis'].values():
            for observation in basis.get('observations', []):
                if observation.get('kind') == 'computed_price_observation':
                    observation['quote'] += ' 21구간 (2025-11-02 → 2025-12-01) -9.271%;'
        self.assertFalse([c for c in d.explanation_grounding_review(row, p)
                          if c['rule'] == 'observed_return_calendar_period_mismatch'])

    def test_snapshot_persistence_is_unknown_not_false_and_unrelated_clause_stays(self):
        _, row, p = saved_case('review_0008')
        result = d.grounded_explanation(row, p)
        changes = result.explanation_normalization
        self.assertEqual({c['category'] for c in changes}, {'unverifiable'})
        self.assertEqual({c['field'] for c in changes}, {'rationale','opposition_review','evidence_roles.1.reason'})
        self.assertIn('MACD가 시그널보다 높', result.evidence_roles[1].reason)
        self.assertIn('확인할 수 없다', result.evidence_roles[1].reason)
        self.assertIn('HBM3E 판매와 서버 SSD 수요 증가가 DS 부문 실적에 긍정적 영향을 미칠 수 있다.', result.rationale)
        self.assertEqual(result.counter_condition, row.counter_condition)
        self.assertEqual(result.limitations, row.limitations)
        self.assertFalse(d.explanation_grounding_review(result, p))

    def test_conditional_persistence_and_explicit_uncertainty_stay(self):
        _, row, p = saved_case('review_0008')
        for text in ('MACD가 시그널보다 높아 상승 모멘텀이 지속될 가능성이 있다.',
                     'MACD가 시그널보다 높은 상태가 지속되면 상승 가설을 지지할 수 있다.',
                     'MACD 상승 모멘텀의 지속 여부는 제공 자료로 확인되지 않았다.',
                     'MACD 상승 모멘텀이 지속되고 있다면 상승 가설이 유지될 수 있다.',
                     'MACD 상승 모멘텀이 지속되고 있다는 주장은 확인되지 않았다.',
                     '미검증 가정: MACD 상승 모멘텀이 지속되고 있다.'):
            with self.subTest(text=text):
                result = d.grounded_explanation(row.model_copy(update={'rationale': text}), p)
                self.assertEqual(result.rationale, text)

    def test_multiple_dates_do_not_trigger_snapshot_rule(self):
        _, row, p = saved_case('review_0008')
        p = copy.deepcopy(p)
        selected = p['basis']['market:0']['observations']
        prior = copy.deepcopy(next(o for o in selected if ':MACD@' in o['evidence_id']))
        prior['evidence_id'] += ':prior'
        prior['metadata']['as_of'] = '2026-01-21'
        selected.append(prior)
        row.evidence_roles[1].observation_ids.append(prior['evidence_id'])
        self.assertFalse(d.explanation_grounding_review(row, p))

    def test_counter_alternatives_and_role_sign_are_symmetric(self):
        _, row, p = saved_case('review_0052')
        role = row.evidence_roles[2].model_copy(deep=True)
        for number, side, wrong in ((1.,'opposing',False), (1.,'supporting',True),
                                    (-1.,'supporting',False), (-1.,'opposing',True)):
            role.role = side
            self.assertEqual(bool(d.role_prose_direction_issues(role, row.model_copy(update={'expected_return_pct': number}))), wrong)
        good = 'MACD가 시그널을 상향 돌파하거나 주가가 MA20 위로 상승하면 하락 가설은 약해질 수 있다.'
        mixed = 'MACD가 시그널을 하향 돌파하거나 주가가 MA20 위로 상승하면 하락 가설은 약해질 수 있다.'
        self.assertFalse(d.atomic_counter_issues(good, -1., strict=True, expanded=True))
        self.assertIn('counter_condition_alternative_supports_forecast', d.atomic_counter_issues(mixed, -1., strict=True, expanded=True))

    def test_current_momentum_and_opposite_reversal_are_distinct(self):
        _, row, _ = saved_case('review_0052')
        role = row.evidence_roles[2].model_copy(update={'role':'supporting',
            'reason':'MACD 히스토그램이 음수로 하락 모멘텀을 나타내고 있지만, 반전 가능성도 존재한다.'})
        self.assertFalse(d.role_prose_direction_issues(role,row))
        role.reason = 'MACD 반전 가능성도 있지만, 하락 압력이 강화될 수 있다.'
        self.assertIn('role_reason_effect_contradicts_forecast_role',d.role_prose_direction_issues(role,row))

    def test_current_pipeline_applies_local_correction_with_no_model_call(self):
        for identifier in ('review_0036', 'review_0008'):
            with self.subTest(case=identifier):
                case, row, p = saved_case(identifier)
                raw = {'d'+case['horizon']: wire(row, explicit=True)}
                snapshot = copy.deepcopy(raw)
                async def forbidden(*args):
                    self.fail('The focused local correction must not invoke a model')
                rows, errors, audit = asyncio.run(d.repair_forecast_explanations(raw, p, forbidden))
                result = getattr(rows, 'd'+case['horizon'])
                self.assertIsNotNone(result, errors)
                self.assertTrue(result.explanation_normalization)
                self.assertEqual(result.expected_return_pct, row.expected_return_pct)
                self.assertEqual(result.scale_multiple, row.scale_multiple)
                self.assertEqual(raw, snapshot)

    def test_report_discloses_unknown_history_and_preserves_original(self):
        from types import SimpleNamespace
        _, row, p = saved_case('review_0008')
        result = d.grounded_explanation(row, p)
        report = SimpleNamespace(context=p['context'], forecast_policy=d.FORECAST_POLICY,
            forecasts=d.Forecasts(d1=None,d7=result,d30=None), analyses=[],
            forecast_errors={'1':['Not part of this focused replay'], '30':['Not part of this focused replay']})
        rendered = d.report_markdown({'status':'partial','issues':[]}, report)
        self.assertIn('판정 불가: 지표의 과거 지속 여부', rendered)
        original = next(c['original'] for c in result.explanation_normalization if c['field']=='evidence_roles.1.reason')
        self.assertEqual(original, row.evidence_roles[1].reason)

    def test_legacy_counter_guard_does_not_freeze_thirteen_known_bad_or_unknown_counters(self):
        from pydantic import TypeAdapter, ValidationError
        from scripts.recheck_full_explanations import INPUT, decode
        packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
        texts = {r['id']: r['text'] for r in packet['texts']}
        targets = {29, 30, 82, 83, 84, 113, 114, 166, 167, 168, 286, 287, 288}
        checked = 0
        for case in packet['rows']:
            if int(case['review_id'].split('_')[1]) not in targets:
                continue
            with self.subTest(case=case['review_id']):
                h = 'd' + case['horizon']
                raw = {h: decode(case['original'], texts)}
                snapshot = copy.deepcopy(raw)
                payload = dict(packet['contexts'][case['context_key']],
                    forecast_policy='evidence_roles_v15', semantic_policy=d.SEMANTIC_POLICY)
                async def replay(phase, rules, request, schema):
                    self.assertNotIn(h, request['preserved_counter_conditions'])
                    self.assertTrue(request['field_errors'][h]['counter_condition'])
                    options = request['constrained_counter_options'][h]
                    counter = TypeAdapter(schema.model_fields[h].annotation.model_fields['counter_condition'].annotation)
                    self.assertEqual(counter.validate_python(options[0]), options[0])
                    with self.assertRaises(ValidationError):
                        counter.validate_python(raw[h]['counter_condition'])
                    return {h: {k: v for k, v in decode(case['repair_attempt'], texts).items() if k != 'scale_multiple'}}
                _, _, audit = asyncio.run(d.repair_forecast_explanations(raw, payload, replay))
                self.assertNotIn(h, audit['preserved_counter_conditions'])
                self.assertTrue(audit['field_errors'][h]['counter_condition'])
                self.assertEqual(raw, snapshot)
                checked += 1
        self.assertEqual(checked, 13)

    def test_legacy_normal_counter_stays_locked_and_prompt_agrees(self):
        from pydantic import TypeAdapter, ValidationError
        case, row, payload = saved_case('review_0214', policy='evidence_roles_v15')
        h = 'd' + case['horizon']
        async def replay(phase, rules, request, schema):
            self.assertEqual(request['preserved_counter_conditions'][h], row.counter_condition)
            self.assertNotIn(h, request['counter_corrections'])
            self.assertNotIn(h, request['constrained_counter_options'])
            counter = TypeAdapter(schema.model_fields[h].annotation.model_fields['counter_condition'].annotation)
            self.assertEqual(counter.validate_python(row.counter_condition), row.counter_condition)
            with self.assertRaises(ValidationError):
                counter.validate_python('MACD가 시그널 아래로 내려가면 하락 전망이 약해질 수 있다.')
            return {h: {k: v for k, v in wire(row).items() if k != 'scale_multiple'}}
        raw = {h: wire(row)}
        raw[h]['magnitude_assumption'] = '변동성이 높아서 주가가 하락할 가능성이 높다.'
        _, _, audit = asyncio.run(d.repair_forecast_explanations(raw, payload, replay))
        self.assertEqual(audit['preserved_counter_conditions'][h], row.counter_condition)

    def test_reviewed_counters_are_preserved_and_both_deferred_groups_stay_unverified(self):
        from pydantic import TypeAdapter, ValidationError
        from scripts.recheck_full_explanations import INPUT, decode, forecast
        review = json.loads((PACKET.parents[1] / 'explanation_counter_disagreements_20261021_v1/review/review.json').read_text(encoding='utf-8'))
        additional = json.loads((PACKET.parents[1] / 'explanation_counter_review14_20261021_v1/review_v2/review.json').read_text(encoding='utf-8'))
        new_ids = {r['review_id'] for r in additional['rows']}
        decisions = {r['review_id']: r['ai_review']['decision'] for r in review['rows'] + additional['rows']}
        packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
        texts = {r['id']: r['text'] for r in packet['texts']}
        checked = 0
        for case in packet['rows']:
            if case['review_id'] not in decisions:
                continue
            with self.subTest(case=case['review_id']):
                preserve = decisions[case['review_id']] == 'preserve_conditional_counter'
                h = 'd' + case['horizon']
                raw = {h: decode(case['original'], texts)}
                if case['review_id'] in new_ids and preserve:
                    # Exercise the literal preservation contract even if the
                    # unmodified original can now be accepted without repair.
                    raw[h]['magnitude_assumption'] = '변동성이 높아서 주가가 하락할 가능성이 높다.'
                snapshot = copy.deepcopy(raw)
                payload = dict(packet['contexts'][case['context_key']],
                    forecast_policy='evidence_roles_v15', semantic_policy=d.SEMANTIC_POLICY)
                row = forecast(raw[h], payload['context'], case['horizon'])
                for policy in ('evidence_roles_v15', d.FORECAST_POLICY):
                    issues = d.forecast_field_issues(row, dict(payload, forecast_policy=policy)).get('counter_condition', [])
                    self.assertEqual(not issues, preserve)
                    if not preserve:
                        self.assertIn('counter_condition_event_effect_unverified', issues)
                async def replay(phase, rules, request, schema):
                    counter = TypeAdapter(schema.model_fields[h].annotation.model_fields['counter_condition'].annotation)
                    if preserve:
                        self.assertEqual(request['preserved_counter_conditions'][h], raw[h]['counter_condition'])
                        self.assertNotIn(h, request['constrained_counter_options'])
                        self.assertEqual(counter.validate_python(raw[h]['counter_condition']), raw[h]['counter_condition'])
                        with self.assertRaises(ValidationError):
                            counter.validate_python('원문을 다른 조건으로 바꾸었다.')
                    else:
                        self.assertNotIn(h, request['preserved_counter_conditions'])
                        self.assertIn('counter_condition_event_effect_unverified', request['field_errors'][h]['counter_condition'])
                    return {h: {k: v for k, v in raw[h].items() if k != 'scale_multiple'}}
                result, _, audit = asyncio.run(d.repair_forecast_explanations(raw, payload, replay))
                if audit is None:
                    self.assertTrue(preserve)
                    self.assertEqual(getattr(result, h).counter_condition, raw[h]['counter_condition'])
                else:
                    self.assertEqual(h in audit['preserved_counter_conditions'], preserve)
                self.assertEqual(raw, snapshot)
                checked += 1
        self.assertEqual(checked, 35)

    def test_growth_shortfall_reads_the_predicate_not_the_expansion_noun(self):
        def issues(text, number):
            return d.atomic_counter_issues(text, number, strict=True, expanded=True, zero_outcome=True)
        support = 'counter_condition_alternative_supports_forecast'
        unknown = 'counter_condition_event_effect_unverified'
        for event in ('판매 확대가 예상보다 부진하', '매출 증가가 저조하', '수요 증가가 미흡하'):
            self.assertFalse(issues(event + '다면 성장 기대가 낮아질 수 있다.', 1))
            self.assertIn(support, issues(event + '다면 성장 기대가 낮아질 수 있다.', -1))
            for a, b in ((event, 'MACD가 시그널 아래로 내려가'), ('MACD가 시그널 아래로 내려가', event)):
                self.assertFalse(issues(a + '거나 ' + b + '면 상승 전망이 약화될 수 있다.', 1))
        self.assertIn(support, issues('판매가 확대되면 상승 전망이 약화될 수 있다.', 1))
        self.assertIn(unknown, issues('판매 확대가 예상보다 부진하지 않다면 성장 기대가 낮아질 수 있다.', 1))
        self.assertIn(support, issues('판매 확대가 부진하거나 이익이 증가하면 상승 전망이 약화될 수 있다.', 1))

    def test_contextual_business_conditions_require_matching_company_product_and_evidence(self):
        from scripts.recheck_full_explanations import INPUT
        packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
        examples = [
            (9, 'HBM4 샘플 공급이 대량 주문으로 이어지지 않', '상승 추세가 약화될 수 있다.', -1, '양산'),
            (100, 'HBM3E와 서버 SSD 수요가 감소하지 않', '하락 압력이 약화될 수 있다.', 1, '판매 확대'),
            (176, 'HBM과 서버용 메모리 수요가 정체되', '주가에 부정적인 영향을 줄 수 있다.', -1, '실적 배경'),
            (349, '일회성 비용이 증가하', '예상되는 긍정적 영향이 약화될 수 있다.', -1, '비용 감소')]
        unknown = 'counter_condition_event_effect_unverified'
        support = 'counter_condition_alternative_supports_forecast'
        for n, event, outcome, effect, premise in examples:
            case = next(r for r in packet['rows'] if r['review_id'] == f'review_{n:04}')
            payload = packet['contexts'][case['context_key']]
            text = event + '으면 ' + outcome
            def issues(p=payload, number=-effect, wording=text):
                return d.atomic_counter_issues(wording, number, strict=True, expanded=True, zero_outcome=True, payload=p)
            with self.subTest(event=event):
                snapshot = copy.deepcopy(payload)
                self.assertFalse(issues())
                self.assertIn(support, issues(number=effect))
                self.assertIn(unknown, issues(number=0))
                self.assertIn(unknown, issues(p=None))
                self.assertIn(unknown, issues(p=dict(payload, basis={})))
                self.assertIn(unknown, issues(p=dict(payload, context=dict(payload['context'], target='다른 회사'))))
                self.assertIn(unknown, issues(wording=event + '았다.'))
                self.assertIn(unknown, issues(wording=event + '으면 주가가 상승한다.'))
                if 'HBM' in text:
                    self.assertIn(unknown, issues(wording=text.replace('HBM', 'HBM99')))
                missing = copy.deepcopy(payload)
                for key in missing['basis']:
                    for obs in d.basis_observations(missing, key).values():
                        obs['quote'] = obs['quote'].replace(premise, '삭제된 근거')
                self.assertIn(unknown, issues(p=missing))
                for a, b in ((event, '경쟁이 심화되'), ('경쟁이 심화되', event)):
                    self.assertIn(unknown, issues(wording=a + '거나 ' + b + '면 ' + outcome))
                self.assertEqual(payload, snapshot)

    def test_demand_ellipsis_does_not_cross_another_subject_or_sentence(self):
        from scripts.recheck_full_explanations import INPUT
        packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
        case = next(r for r in packet['rows'] if r['review_id'] == 'review_0176')
        payload = packet['contexts'][case['context_key']]
        def issues(text):
            return d.atomic_counter_issues(text, 1, strict=True, expanded=True, zero_outcome=True, payload=payload)
        start = 'HBM과 서버용 메모리 수요가 감소하'
        outcome = ' 주가에 부정적인 영향을 줄 수 있다.'
        self.assertFalse(issues(start + '거나 정체되면' + outcome))
        self.assertFalse(issues('MACD가 시그널 아래로 내려가거나 ' + start + '거나 정체되면' + outcome))
        unknown = 'counter_condition_event_effect_unverified'
        for text in ('정체되거나 ' + start + '면' + outcome,
                     start + '거나 경쟁이 심화되거나 정체되면' + outcome,
                     start + '면' + outcome + ' 정체되면' + outcome,
                     start + '거나 정체되지 않으면' + outcome):
            self.assertIn(unknown, issues(text))

    def test_counter_paraphrases_keep_polarity_and_each_or_alternative(self):
        support = 'counter_condition_alternative_supports_forecast'
        unknown = 'counter_condition_event_effect_unverified'
        events = [('실적이 잠정 전망치에 미치지 못', -1), ('실적이 예상보다 저조하', -1),
                  ('반도체 수요가 급증하여 DS 부문의 실적이 크게 개선되', 1),
                  ('MACD가 하락세로 전환되', -1), ('MACD가 상승세로 전환되', 1)]
        for event, effect in events:
            def issues(text, number):
                return d.atomic_counter_issues(text, number, strict=True, expanded=True)
            with self.subTest(event=event):
                self.assertFalse(issues(event + '면 전망이 약해질 수 있다.', -effect))
                self.assertIn(support, issues(event + '면 전망이 약해질 수 있다.', effect))
                for first, second in ((event, '외부 경제 요인이 부정적으로 작용하'),
                                      ('외부 경제 요인이 부정적으로 작용하', event)):
                    self.assertIn(unknown, issues(first + '거나 ' + second + '면 전망이 약해질 수 있다.', -effect))
        for event in ('실적이 잠정 전망치에 미치지 못하지 않', '실적이 예상보다 저조하지 않',
                      '수요가 급증하지 않', '실적이 개선되지 않', 'MACD가 하락세로 전환되지 않'):
            with self.subTest(negation=event):
                for sign in (-1, 1):
                    self.assertIn(unknown, issues(event + '으면 전망이 약해질 수 있다.', sign))

    def test_not_below_ma_requires_delivered_current_position_and_is_not_a_price_rise(self):
        from scripts.recheck_full_explanations import INPUT
        packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
        case = next(r for r in packet['rows'] if r['review_id'] == 'review_0340')
        payload = packet['contexts'][case['context_key']]
        unknown = 'counter_condition_event_effect_unverified'
        text = '가격이 주요 이동평균선 아래로 하락하지 않는다면 하락세가 약화될 수 있다.'
        def issues(p, number=-1, wording=text):
            return d.atomic_counter_issues(wording, number, strict=True, expanded=True, zero_outcome=True, payload=p)
        self.assertFalse(issues(payload))
        self.assertIn('counter_condition_alternative_supports_forecast', issues(payload, 1))
        self.assertIn(unknown, issues(payload, 0))
        self.assertIn(unknown, issues(None))
        metrics = d.available_market_metrics(payload)
        for close in (min(metrics[n] for n in ('MA20', 'MA30', 'MA60')) - 1,
                      metrics['MA20'], metrics['MA60'], None):
            with self.subTest(close=close):
                self.assertIn(unknown, issues(dict(payload, context=dict(payload['context'], base_close=close))))
        self.assertIn(unknown, issues(dict(payload, basis={})))
        self.assertIn(unknown, issues(payload, wording=text.replace('하락하지 않는다면', '하락하지 않는 것은 아니라면')))
        self.assertIn(unknown, issues(payload, wording=text.replace('하락하지 않는다면', '하락하지 않는다면 상승 모멘텀이 강화될 수 있다.'), number=0))

    def test_nine_reviewed_candidates_preserve_counter_numbers_and_normal_rsi(self):
        from scripts.check_explanation_role_repairs import examples, reviewed_candidate
        from scripts.recheck_full_explanations import forecast, field_issues
        checked = 0
        for case, payload, original, _, category in examples():
            with self.subTest(case=case['review_id']):
                snapshot = copy.deepcopy(original)
                candidate = reviewed_candidate(original, payload, case['horizon'], category)
                h = 'd' + case['horizon']
                async def replay(*args):
                    return {h: {k: v for k, v in candidate.items() if k != 'scale_multiple'}}
                result, errors, _ = asyncio.run(d.repair_forecast_explanations({h: original}, payload, replay))
                row = getattr(result, h)
                self.assertIsNotNone(row, errors)
                self.assertEqual(row.counter_condition, original['counter_condition'])
                self.assertEqual(row.scale_multiple, original['scale_multiple'])
                self.assertEqual(row.expected_return_pct, forecast(original, payload['context'], case['horizon']).expected_return_pct)
                self.assertEqual([(r.basis_id, r.observation_ids, r.interpretation) for r in row.evidence_roles],
                    [(r['basis_id'], r['observation_ids'], r['interpretation']) for r in original['evidence_roles']])
                if category == 'neutral_rsi_false_positive':
                    self.assertEqual(row.evidence_roles[2].reason, original['evidence_roles'][2]['reason'])
                self.assertFalse(field_issues(d, row, dict(payload, forecast_policy=d.FORECAST_POLICY)))
                self.assertEqual(original, snapshot)
                checked += 1
        self.assertEqual(checked, 9)

    def test_repair_schema_requires_in_place_rsi_fix_and_rejects_added_role_or_invented_reversal(self):
        from scripts.check_explanation_role_repairs import examples, reviewed_candidate
        for case, payload, original, archived, category in examples():
            if case['review_id'] not in ('review_0229', 'review_0319'):
                continue
            h = 'd' + case['horizon']
            candidate = reviewed_candidate(original, payload, case['horizon'], category)
            candidate.pop('scale_multiple')
            async def replay(phase, rules, request, schema):
                row_type = schema.model_fields[h].annotation
                row_type.model_validate(candidate)
                self.assertEqual(row_type.model_json_schema()['properties']['evidence_roles']['maxItems'], 3)
                self.assertIn('원래 항목 수를 넘겨 역할을 추가하지 않는다', request['role_corrections'])
                added = copy.deepcopy(candidate)
                added['evidence_roles'].append(copy.deepcopy(added['evidence_roles'][-1]))
                with self.assertRaises(ValueError):
                    row_type.model_validate(added)
                bad = copy.deepcopy(candidate)
                if category == 'added_role':
                    bad['evidence_roles'][2]['reason'] = original['evidence_roles'][2]['reason']
                else:
                    bad['evidence_roles'][1] = archived['evidence_roles'][1]
                with self.assertRaises(ValueError):
                    row_type.model_validate(bad)
                return {h: candidate}
            result, errors, audit = asyncio.run(d.repair_forecast_explanations({h: original}, payload, replay))
            self.assertIn(h, audit['accepted_horizons'], errors)

    def test_neutral_rsi_polite_negation_is_preserved_and_extreme_or_directional_claims_still_fail(self):
        from scripts.check_explanation_role_repairs import examples
        from scripts.recheck_full_explanations import forecast
        case, payload, original, _, _ = next(e for e in examples() if e[0]['review_id'] == 'review_0340')
        row = forecast(original, payload['context'], case['horizon'])
        role = row.evidence_roles[2].model_copy(deep=True)
        single = row.model_copy(update=dict(evidence_roles=[role], supporting_basis_ids=[], opposing_basis_ids=[]))
        for ending in ('아니다.', '아닙니다.', '되지 않는다.'):
            role.reason = '중립 구간 RSI는 방향을 지지하거나 반대하는 근거가 ' + ending
            d.validate_evidence_roles(single, payload)
            self.assertEqual(d.neutral_rsi_repair_reason(single, payload, role.basis_id, role.observation_ids), role.reason)
        role.reason = '중립 RSI가 상승 방향을 지지한다.'
        with self.assertRaises(ValueError):
            d.validate_evidence_roles(single, payload)
        self.assertEqual(d.neutral_rsi_repair_reason(single, payload, role.basis_id, role.observation_ids), d.MIDRANGE_RSI_REASON)
        for value, valid in ((30, True), (70, True), (29.9, False), (70.1, False)):
            p = copy.deepcopy(payload)
            for observation in p['basis'][role.basis_id]['observations']:
                if observation['evidence_id'] in role.observation_ids:
                    quote = json.loads(observation['quote']); quote['value'] = value
                    observation['quote'] = json.dumps(quote)
            role.reason = original['evidence_roles'][2]['reason']
            if valid:
                d.validate_evidence_roles(single, p)
            else:
                with self.assertRaises(ValueError):
                    d.validate_evidence_roles(single, p)

    def test_false_positive_removal_does_not_admit_deferred_counters_without_repair(self):
        from scripts.recheck_full_explanations import INPUT, decode
        packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
        texts = {r['id']: r['text'] for r in packet['texts']}
        targets = {119, 120, 220, 295, 296, 297}
        checked = 0
        for case in packet['rows']:
            if int(case['review_id'].split('_')[1]) not in targets:
                continue
            h = 'd' + case['horizon']
            payload = dict(packet['contexts'][case['context_key']], forecast_policy='evidence_roles_v15', semantic_policy=d.SEMANTIC_POLICY)
            result, errors = d.normalize_forecasts({h: decode(case['original'], texts)}, payload)
            self.assertIsNone(getattr(result, h))
            self.assertIn('counter_condition_event_effect_unverified', str(errors))
            checked += 1
        self.assertEqual(checked, 6)

    def test_legacy_can_correct_mislabeled_reversal_to_observed_trend(self):
        from scripts.recheck_full_explanations import INPUT, decode
        packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
        texts = {r['id']: r['text'] for r in packet['texts']}
        case = next(r for r in packet['rows'] if r['review_id'] == 'review_0016')
        h = 'd' + case['horizon']
        payload = dict(packet['contexts'][case['context_key']], forecast_policy='evidence_roles_v15', semantic_policy=d.SEMANTIC_POLICY)
        original, candidate = decode(case['original'], texts), decode(case['repair_attempt'], texts)
        self.assertEqual(original['evidence_roles'][1]['interpretation'], 'reversal_risk')
        self.assertEqual(candidate['evidence_roles'][1]['interpretation'], 'trend_continuation')
        async def replay(phase, rules, request, schema):
            answer = {h: {k: v for k, v in candidate.items() if k != 'scale_multiple'}}
            schema.model_validate(answer)
            return answer
        result, errors, audit = asyncio.run(d.repair_forecast_explanations({h: original}, payload, replay))
        self.assertIn(h, audit['accepted_horizons'], errors)
        self.assertEqual(getattr(result, h).evidence_roles[1].role, 'opposing')

    def test_persistence_wording_has_one_present_and_explicit_macd_subject(self):
        _, row, payload = saved_case('review_0008')
        for prefix in ('현재는 ', '현재 ', ''):
            with self.subTest(prefix=prefix):
                original = prefix + 'MACD 상승 모멘텀이 지속되고 있다. RSI는 별도로 검토한다.'
                row.rationale = original
                revised = d.grounded_explanation(row, payload)
                self.assertEqual(revised.rationale.count('현재'), 1)
                self.assertNotIn('이 상태', revised.rationale)
                self.assertIn('MACD가 시그널보다 높은 관계가 이전부터 지속됐는지', revised.rationale)
                self.assertEqual(row.rationale, original)
                self.assertEqual(d.grounded_explanation(revised, payload).rationale, revised.rationale)


if __name__ == '__main__':
    unittest.main()
