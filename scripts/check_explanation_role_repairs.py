"""Review nine saved rejections using only the outcome-excluded packet.

The explicit wording edits below are local AI-reviewed candidates, not model
responses or production rewriting rules. Original files remain read-only.
"""
import argparse
import asyncio
import copy
import importlib.util
import json
import socket
from pathlib import Path
from unittest.mock import patch

from scripts.recheck_full_explanations import ROOT, INPUT, current, decode, forecast, field_issues, digest, save

REFERENCE = ROOT / 'outputs/explanation_counter_recognition_20261021_v1'


def examples():
    prior = json.loads((REFERENCE / 'validation.json').read_text(encoding='utf-8'))
    targets = {r['review_id']: r for r in prior['restored_counter_probe'] if not r['period_accepted']}
    assert len(targets) == 9
    packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
    texts = {r['id']: r['text'] for r in packet['texts']}
    for case in packet['rows']:
        if case['review_id'] not in targets:
            continue
        prior_error = targets[case['review_id']]['remaining_rejection']
        category = 'added_role' if 'Explanation repair added an evidence role' in prior_error else 'neutral_rsi_false_positive'
        payload = dict(packet['contexts'][case['context_key']], forecast_policy='evidence_roles_v15', semantic_policy=current.SEMANTIC_POLICY)
        yield case, payload, decode(case['original'], texts), decode(case['repair_attempt'], texts), category


def reviewed_candidate(original, payload, horizon, category):
    """Explicit review edits to existing fields; never add observations or roles."""
    result = copy.deepcopy(original)
    row = forecast(original, payload['context'], horizon)
    if category == 'added_role':
        rsi = result['evidence_roles'][2]
        rsi['reason'] = current.neutral_rsi_repair_reason(row, payload, rsi['basis_id'], rsi['observation_ids'])
        assert rsi['reason'] == current.MIDRANGE_RSI_REASON
        old = 'RSI가 과매수 구간에 근접하여 조정 위험이 존재하며, '
        assert old in result['limitations']
        result['limitations'] = result['limitations'].replace(old, '중립 RSI만으로 조정 위험을 판단할 수 없다. ')
        result['opposition_review'] = ('RSI는 중립 구간으로 방향 근거가 아니다. 선택한 사업 실적 전망과 MACD 관측에서 '
            '반대 방향 역할은 선택하지 않았으며, 향후 하방 조건은 반박 문장에서 검토한다.')
    elif current.available_market_metrics(payload)['MACD_Hist'] < 0 and row.expected_return_pct > 0:
        # The RSI sentence is already normal. Fix the separate, observed MACD
        # contradiction without inventing a reversal to keep a supporting role.
        role = result['evidence_roles'][1]
        role['role'] = 'opposing'
        role['reason'] = current.market_role_reason(payload, role['basis_id'], role['observation_ids'], role['interpretation'])
        old = ('최근의 MACD 지표가 시그널보다 낮지만 여전히 상승 추세를 유지하고 있다는 점'
               if horizon == '1' else 'MACD 지표가 시그널보다 낮지만 상승 추세를 유지하고 있다는 점')
        assert old in result['rationale']
        result['rationale'] = result['rationale'].replace(old, 'MACD 히스토그램이 음수로 현재 하방 모멘텀을 나타낸다는 점')
        result['priority_reason'] = result['priority_reason'].split('와 MACD의')[0] + (
            '를 우선하는 미검증 가정입니다. MACD 히스토그램의 음수 값은 현재 하방 모멘텀이므로 반대 근거로 검토했습니다.')
        result['magnitude_assumption'] = result['magnitude_assumption'].split('이는 ')[0] + (
            '이는 MACD 하방 모멘텀보다 조건부 사업 효과를 우선한 미검증 가정입니다.')
        result['limitations'] = result['limitations'].split(', MACD')[0] + (
            ', MACD의 현재 관계만으로 추세의 지속 기간이나 미래 반전을 확인할 수 없습니다.')
        result['opposition_review'] = result['opposition_review'].split(', MACD')[0] + (
            ', MACD 히스토그램이 음수인 현재 하방 모멘텀은 상승 전망의 반대 근거로 검토했습니다. '
            '앞으로의 지속이나 반전은 제공된 한 시점 값만으로 확인할 수 없습니다.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    baseline = REFERENCE / 'full/source_code/domain_reasoning.py'
    spec = importlib.util.spec_from_file_location('before_role_repairs', baseline)
    before = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(before)
    sources = [INPUT / 'packet.json', INPUT / 'ai_review.json', REFERENCE / 'validation.json', baseline,
               ROOT / 'domain_reasoning.py', Path(__file__),
               ROOT / 'outputs/explanation_human_review_20261021_v1/human_decisions_20261021_v4.json']
    hashes = {str(p.relative_to(ROOT)): digest(p) for p in sources}
    connect = socket.socket.connect
    def offline(sock, address):
        if isinstance(address, tuple) and address[0] in ('127.0.0.1', '::1'):
            return connect(sock, address)
        raise AssertionError('External network forbidden')
    records, calls = [], []
    with patch.object(socket.socket, 'connect', offline):
        for case, payload, original, archived, category in examples():
            h = 'd' + case['horizon']
            snapshot = copy.deepcopy(original)
            candidate = reviewed_candidate(original, payload, case['horizon'], category)
            counter_only = dict(archived, counter_condition=original['counter_condition'])
            replay_results = {}
            for label, module, answer in (('before_counter_only', before, counter_only),
                    ('after_counter_only', current, counter_only), ('after_reviewed_candidate', current, candidate)):
                async def replay(phase, rules, request, schema):
                    calls.append(dict(review_id=case['review_id'], mode=label))
                    return {h: {k: v for k, v in answer.items() if k != 'scale_multiple'}}
                result, errors, audit = asyncio.run(module.repair_forecast_explanations({h: original}, payload, replay))
                returned = getattr(result, h)
                replay_results[label] = dict(period_accepted=returned is not None, repair_requested=audit is not None,
                    remaining_errors=errors.get(case['horizon'], []),
                    rejection=(audit or {}).get('rejected_patch_errors', {}).get(h, []),
                    returned=returned.model_dump() if returned is not None else None)
            assert original == snapshot
            returned = replay_results['after_reviewed_candidate']['returned']
            assert returned is not None, (case['review_id'], replay_results['after_reviewed_candidate'])
            actual = current.HorizonForecast.model_validate(returned)
            strict_payload = dict(payload, forecast_policy=current.FORECAST_POLICY)
            semantic = field_issues(current, actual, strict_payload)
            assert not semantic, (case['review_id'], semantic)
            assert actual.counter_condition == original['counter_condition']
            assert actual.scale_multiple == original['scale_multiple']
            assert actual.expected_return_pct == forecast(original, payload['context'], case['horizon']).expected_return_pct
            assert [(r.basis_id, r.observation_ids, r.interpretation) for r in actual.evidence_roles] == [
                (r['basis_id'], r['observation_ids'], r['interpretation']) for r in original['evidence_roles']]
            if category == 'neutral_rsi_false_positive':
                assert actual.evidence_roles[2].reason == original['evidence_roles'][2]['reason']
            selected = {oid: dict(quote=o['quote'], kind=o.get('kind'), metadata=o.get('metadata'))
                for r in original['evidence_roles'] for oid, o in current.basis_observations(payload, r['basis_id']).items()
                if oid in r['observation_ids']}
            records.append(dict(review_id=case['review_id'], horizon=case['horizon'], category=category,
                as_of=payload['context']['as_of'], original=original, archived_attempt=archived,
                ai_reviewed_candidate=candidate, selected_evidence=selected, replay=replay_results,
                current_v32_text_issues=semantic,
                normal_counter_preserved=True, normal_rsi_preserved=(category == 'neutral_rsi_false_positive'),
                annotations='Local AI review plus validator checks; not human adjudication or a newly generated model response.'))
    assert all(digest(ROOT / p) == sha for p, sha in hashes.items())
    summary = dict(periods=len(records), added_role=3, neutral_rsi_false_positive=6,
        modes={mode: sum(r['replay'][mode]['period_accepted'] for r in records) for mode in replay_results},
        normal_counters_preserved=sum(r['normal_counter_preserved'] for r in records),
        normal_rsi_preserved=sum(r['normal_rsi_preserved'] for r in records),
        v32_text_checks_only=True, local_mock_invocations=len(calls), new_model_responses=0,
        new_experiment_api_calls=0, new_model_cost_usd=0, future_outcomes_used=False)
    save(args.output / 'results.json', dict(summary=summary, rows=records, hashes=hashes, local_calls=calls))
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
