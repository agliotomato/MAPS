"""One AI-reviewed citation correction from the outcome-excluded packet.

This creates a separate reviewed copy, not a production rewriting rule or a
new model response. No original experiment, model client, or scoring imports.
"""
import argparse
import asyncio
import copy
import json
from pathlib import Path
import re
import socket
from unittest.mock import patch

from scripts.recheck_full_explanations import ROOT, INPUT, current as d, decode, forecast, field_issues, digest, save


def example():
    packet = json.loads((INPUT / 'packet.json').read_text(encoding='utf-8'))
    case = next(r for r in packet['rows'] if r['review_id'] == 'review_0100')
    texts = {r['id']: r['text'] for r in packet['texts']}
    payload = dict(packet['contexts'][case['context_key']],
                   forecast_policy='evidence_roles_v15', semantic_policy=d.SEMANTIC_POLICY)
    return case, payload, decode(case['original'], texts)


def reviewed_candidate(original, payload):
    """Explicit AI review: keep IDs/interpretations and disclose mixed windows."""
    result = copy.deepcopy(original)
    role = result['evidence_roles'][2]
    selected = d.basis_observations(payload, role['basis_id'])[role['observation_ids'][0]]
    assert selected['kind'] == 'computed_price_observation'
    intervals = {int(n): dict(start=start, end=end, change=float(change)) for n, start, end, change in
        re.findall(r'(\d+)구간 \((\d{4}-\d{2}-\d{2}) → (\d{4}-\d{2}-\d{2})\) (-?\d+\.\d+)%', selected['quote'])}
    for count, expected in ((20, -9.271), (5, 4.240), (1, .299)):
        assert intervals[count]['change'] == expected
        assert intervals[count]['end'] <= payload['context']['as_of']
    observed = ' '.join(f"{intervals[n]['start']}부터 {intervals[n]['end']}까지 {n}관측 구간의 등락은 "
                        f"{intervals[n]['change']:+.3f}%다." for n in (20, 5, 1))
    role['reason'] = (observed + ' 구간별 방향은 다르다. 최근 5·1관측 구간의 반등을 하락 전망의 반대 근거로 '
                      '고려하는 것은 미검증 추세 해석이며, 앞으로의 지속은 확인되지 않았다.')
    # Preserve the original upward interpretation; correct its relationship to
    # the fixed bearish forecast instead of inventing a downward MA argument.
    role['role'] = 'opposing'
    result['evidence_roles'][0]['role'] = 'opposing'
    # The delivered quote names server SSD demand but does not quantify or
    # explicitly state its increase. Keep the conditional business effect.
    result['evidence_roles'][0]['reason'] = original['evidence_roles'][0]['reason'].replace(
        '서버 SSD 수요 증가', '서버 SSD 수요')
    result['rationale'] = (observed + ' MACD가 시그널보다 낮은 현재 관계는 하락 모멘텀으로 해석할 수 있다. '
        '최근 반등과 HBM3E 판매 확대·서버 SSD 수요의 긍정적 사업 효과는 하락 전망에 반대되는 근거다.')
    result['priority_reason'] = ('기존 하락 전망은 최근 반등과 긍정적 사업 효과보다 MACD의 하락 모멘텀을 '
        '우선한 미검증 판단으로 남긴다. 제공 근거는 이 우선순위의 확률이나 미래 지속을 입증하지 않는다.')
    result['opposition_review'] = ('최근 5·1관측 구간의 반등과 HBM3E 판매 확대·서버 SSD 수요의 긍정적 사업 효과를 '
        '하락 전망의 반대 근거로 검토했다. 20관측 구간은 하락이어서 구간별 방향이 다르며, '
        'MACD의 현재 하락 모멘텀을 우선하는 것은 미검증 판단이다.')
    return result, intervals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    baseline = ROOT / 'outputs/explanation_counter_six_20261021_v1/full/source_code/domain_reasoning.py'
    paths = [INPUT/'packet.json', INPUT/'ai_review.json', ROOT/'domain_reasoning.py', baseline, Path(__file__),
             ROOT/'outputs/explanation_counter_six_20261021_v1/validation.json',
             ROOT/'outputs/explanation_human_review_20261021_v1/human_decisions_20261021_v4.json']
    hashes = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    assert digest(ROOT/'domain_reasoning.py') == digest(baseline), 'Production code must stay unchanged'
    assert digest(INPUT/'packet.json') == '38454b6e01122f046747c66c2d9e54c3bbcc779bba4059c46d55e609f8d109ad'
    case, payload, original = example()
    snapshot = copy.deepcopy(original)
    candidate, intervals = reviewed_candidate(original, payload)
    h = 'd' + case['horizon']
    old = forecast(original, payload['context'], case['horizon'])
    new = forecast(candidate, payload['context'], case['horizon'])
    strict = dict(payload, forecast_policy=d.FORECAST_POLICY)
    checks = []
    def check(name, condition):
        assert condition, name
        checks.append(dict(name=name, passed=True))
    connect = socket.socket.connect
    def offline(sock, address):
        if isinstance(address, tuple) and address[0] in ('127.0.0.1', '::1'):
            return connect(sock, address)
        raise AssertionError('External network forbidden')
    with patch.object(socket.socket, 'connect', offline):
        old_issues = field_issues(d, old, strict)
        new_issues = field_issues(d, new, strict)
        check('original citation failure reproduced', 'ma_position_not_grounded_in_selected_observations'
              in old_issues.get('evidence_roles[2]', []))
        check('reviewed copy passes current text and role-reason checks', not new_issues)
        check('normal counter preserved verbatim', new.counter_condition == old.counter_condition)
        check('fixed prediction and multiplier preserved', new.expected_return_pct == old.expected_return_pct
              and new.scale_multiple == old.scale_multiple)
        check('all original observations and interpretations preserved',
              [(r.basis_id, r.observation_ids, r.interpretation) for r in new.evidence_roles] ==
              [(r.basis_id, r.observation_ids, r.interpretation) for r in old.evidence_roles])
        check('normal MACD and RSI reasons preserved', all(new.evidence_roles[i].reason == old.evidence_roles[i].reason for i in (1, 3)))
        check('business reason does not add an unobserved demand increase',
              new.evidence_roles[0].reason == old.evidence_roles[0].reason.replace('서버 SSD 수요 증가', '서버 SSD 수요'))
        check('normal limitation and magnitude text preserved', all(getattr(new, k) == getattr(old, k) for k in ('limitations', 'magnitude_assumption')))
        check('no unsupported MA claim retained in reviewed text', all('이동평균' not in getattr(new, k) for k in ('rationale', 'priority_reason', 'opposition_review'))
              and '이동평균' not in new.evidence_roles[2].reason)
        validations = {}
        # v18's initial wire schema requires a canonical RSI sentence. Do not
        # rewrite a normal saved RSI sentence just to migrate an old envelope.
        d.validate_evidence_roles(new, dict(payload, forecast_policy='evidence_roles_v18'))
        check('reviewed relative roles pass directional semantic validation', True)
        try:
            d.validate_evidence_roles(old, dict(payload, forecast_policy='evidence_roles_v18'))
        except ValueError as error:
            check('old business role contradiction reproduced', 'Explicit business effect contradicts' in str(error))
        else:
            check('old business role contradiction reproduced', False)
        for policy in ('evidence_roles_v15',):
            accepted, errors = d.normalize_forecasts({h: copy.deepcopy(candidate)}, dict(payload, forecast_policy=policy))
            returned = getattr(accepted, h)
            check(policy + ' reviewed relative-role envelope accepted', returned is not None)
            check(policy + ' accepted counter is original', returned.counter_condition == original['counter_condition'])
            validations[policy] = dict(accepted=True, returned=returned.model_dump(), focused_errors=errors.get(case['horizon'], []))
        # A repair exercise with the reviewed copy: only a controlled volatility
        # error is introduced; the original rejection and candidate stay separate.
        damaged = copy.deepcopy(candidate)
        damaged['magnitude_assumption'] = '변동성이 높아서 주가가 하락할 가능성이 높다.'
        calls = []
        async def replay(phase, rules, request, schema):
            from pydantic import TypeAdapter, ValidationError
            calls.append(phase)
            check('counter locked during another explanation repair', request['preserved_counter_conditions'].get(h) == original['counter_condition'])
            adapter = TypeAdapter(schema.model_fields[h].annotation.model_fields['counter_condition'].annotation)
            check('schema accepts exact normal counter', adapter.validate_python(original['counter_condition']) == original['counter_condition'])
            try:
                adapter.validate_python('반박을 다른 문장으로 바꾼 모의 오류다.')
            except ValidationError:
                check('schema rejects counter mutation', True)
            else:
                check('schema rejects counter mutation', False)
            return {h: {k: v for k, v in candidate.items() if k != 'scale_multiple'}}
        repaired, errors, audit = asyncio.run(d.repair_forecast_explanations({h: damaged}, payload, replay))
        check('local repair accepted with original counter', getattr(repaired, h) is not None
              and getattr(repaired, h).counter_condition == original['counter_condition'])
        check('original missing-citation guard remains active', bool(d.role_citation_issues(old.evidence_roles[2], strict)))
        restored_error = new.evidence_roles[2].model_copy(update={'reason': old.evidence_roles[2].reason})
        check('reintroducing old claim still rejected', 'ma_position_not_grounded_in_selected_observations'
              in d.role_citation_issues(restored_error, strict))
    check('original input not modified', original == snapshot)
    check('source and human ledgers unchanged', all(digest(ROOT/p) == sha for p, sha in hashes.items()))
    selected_ids = {oid for r in original['evidence_roles'] for oid in r['observation_ids']}
    observations = {oid: o for key in payload['basis'] for oid, o in d.basis_observations(payload, key).items()}
    evidence = [dict(observation_id=oid, quote=o['quote'], kind=o['kind'], selected_in_original=oid in selected_ids,
                     source_date=o.get('metadata', {}).get('as_of') or o.get('metadata', {}).get('published_at'))
                for oid, o in observations.items() if oid in selected_ids or re.search(r':MA(?:20|30|60)@', oid)]
    deltas = [dict(field=k, original=original[k], revised=candidate[k]) for k in original if k != 'evidence_roles' and original[k] != candidate[k]]
    for i, (a, b) in enumerate(zip(original['evidence_roles'], candidate['evidence_roles'])):
        deltas.extend(dict(field=f'evidence_roles.{i}.{k}', original=a[k], revised=b[k]) for k in a if a[k] != b[k])
    summary = dict(periods=1, checks=len(checks), citation_issue_before=1, citation_issue_after=0,
        normal_counter_preserved=True, prediction_preserved=True, references_preserved=True,
        role_relationships_corrected=2, edited_fields=len(deltas), production_code_changed=False,
        current_v32_text_checks_only=True, full_360_recheck_repeated=False,
        local_mock_invocations=len(calls), new_experiment_api_calls=0, new_model_responses=0,
        new_model_cost_usd=0, external_requests=0, future_outcomes_used=False, new_human_judgments=0)
    save(out/'results.json', dict(summary=summary, checks=checks, source_hashes=hashes,
        review_id=case['review_id'], as_of=payload['context']['as_of'], horizon=case['horizon'],
        base_date=payload['context']['base_date'], base_close=payload['context']['base_close'],
        original=original, ai_reviewed_candidate=candidate, edits=deltas, evidence=evidence, intervals=intervals,
        original_current_text_issues=old_issues, reviewed_current_text_issues=new_issues,
        relative_role_validation=validations, controlled_repair_audit=audit,
        limitations=['AI-reviewed copy; original experiment retained, not a new model response.',
            'The original v15 envelope already passed its legacy validator; the controlled repair above is a separate mock.',
            'Current v32 text checks passed; no new v32 effect-wire response or generation was tested.',
            'Historical return windows, not future outcomes or forecasting accuracy.']))
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
