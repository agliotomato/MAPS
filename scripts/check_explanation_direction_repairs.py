"""Review two bullish explanations using only the frozen outcome-free packet.

Explicit reviewed copies and a local callback replay; not model responses or a
production rewrite. The already-reviewed bearish sibling is a preservation control.
"""
import argparse
import asyncio
import copy
import json
from pathlib import Path
import socket
from unittest.mock import patch

from scripts.recheck_full_explanations import ROOT, INPUT, current as d, decode, forecast, field_issues, digest, save


def reviewed_candidate(original, payload, horizon, intervals):
    result = copy.deepcopy(original)
    observed = ' '.join(f"{intervals[str(n)]['start']}부터 {intervals[str(n)]['end']}까지 {n}관측 구간의 등락은 "
                        f"{intervals[str(n)]['change']:+.3f}%다." for n in (20, 5, 1))
    options = d.counter_options(forecast(original, payload['context'], horizon), payload)
    assert options == ['코드 제공 조건(미검증): 향후 MACD가 시그널 아래에 머물면 하방 압력이 지속되어 상승 가설이 약해질 수 있다.']
    result['counter_condition'] = options[0]
    result['evidence_roles'][0]['reason'] = original['evidence_roles'][0]['reason'].replace('서버 SSD 수요 증가', '서버 SSD 수요')
    result['evidence_roles'][2]['reason'] = (observed + ' 구간별 방향은 다르다. 최근 5·1관측 구간의 반등을 상승 전망의 지지 근거로 '
        '고려하는 것은 미검증 추세 해석이며, 앞으로의 지속은 확인되지 않았다.')
    result['rationale'] = ('HBM3E 판매 확대와 서버 SSD 수요의 긍정적 사업 효과를 상승 전망의 근거로 고려했다. '
        + observed + f' MACD가 시그널보다 낮은 현재 관계는 하방 위험으로 해석할 수 있다. 과거 관측 구간과 {horizon}일 예측 기간은 서로 다르다.')
    result['priority_reason'] = (f'기존 {horizon}일 상승 전망은 MACD의 하락 모멘텀보다 HBM3E 판매 확대·서버 SSD 수요의 '
        '긍정적 사업 효과를 우선한 미검증 판단으로 남긴다. 제공 근거는 이 우선순위의 확률이나 미래 지속을 입증하지 않는다.')
    result['opposition_review'] = ('MACD가 시그널보다 낮은 현재 관계를 상승 전망의 반대 근거로 검토했다. '
        '20관측 구간의 하락과 최근 5·1관측 구간의 반등이 섞여 있어 같은 방향의 추세가 확인된 것은 아니다. '
        '사업 효과를 우선하는 것은 미검증 판단이다.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    prior_path = ROOT/'outputs/explanation_citation_repair_20261021_v1/review_v3/results.json'
    baseline = ROOT/'outputs/explanation_counter_six_20261021_v1/full/source_code/domain_reasoning.py'
    paths = [INPUT/'packet.json', INPUT/'ai_review.json', prior_path, baseline, ROOT/'domain_reasoning.py',
             Path(__file__), ROOT/'scripts/recheck_full_explanations.py',
             ROOT/'outputs/explanation_human_review_20261021_v1/human_decisions_20261021_v4.json']
    hashes = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    assert digest(ROOT/'domain_reasoning.py') == digest(baseline)
    assert digest(INPUT/'packet.json') == '38454b6e01122f046747c66c2d9e54c3bbcc779bba4059c46d55e609f8d109ad'
    packet = json.loads((INPUT/'packet.json').read_text(encoding='utf-8'))
    prior = json.loads(prior_path.read_text(encoding='utf-8'))
    texts = {r['id']: r['text'] for r in packet['texts']}
    cases = {r['horizon']: r for r in packet['rows'] if r['review_id'] in ('review_0100', 'review_0101', 'review_0102')}
    assert len({r['context_key'] for r in cases.values()}) == 1
    payload = dict(packet['contexts'][cases['1']['context_key']],
                   forecast_policy='evidence_roles_v15', semantic_policy=d.SEMANTIC_POLICY)
    strict = dict(payload, forecast_policy=d.FORECAST_POLICY)
    originals = {h: decode(case['original'], texts) for h, case in cases.items()}
    snapshot = copy.deepcopy(originals)
    control = prior['ai_reviewed_candidate']
    checks, records, calls = [], [], []
    def check(name, condition):
        assert condition, name
        checks.append(dict(name=name, passed=True))
    connect = socket.socket.connect
    def offline(sock, address):
        if isinstance(address, tuple) and address[0] in ('127.0.0.1', '::1'):
            return connect(sock, address)
        raise AssertionError('External network forbidden')
    with patch.object(socket.socket, 'connect', offline):
        selected = {oid: o for role in originals['7']['evidence_roles']
                    for oid, o in d.basis_observations(payload, role['basis_id']).items() if oid in role['observation_ids']}
        check('same selected observations across three horizons', all(
            [(r['basis_id'], r['observation_ids']) for r in value['evidence_roles']] ==
            [(r['basis_id'], r['observation_ids']) for r in originals['1']['evidence_roles']] for value in originals.values()))
        price_quote = selected['market:price:005930@observed_returns']['quote']
        check('historical intervals match selected quote', all(
            f"{n}구간 ({prior['intervals'][str(n)]['start']} → {prior['intervals'][str(n)]['end']}) {prior['intervals'][str(n)]['change']:.3f}%" in price_quote
            and prior['intervals'][str(n)]['end'] <= payload['context']['as_of'] for n in (20, 5, 1)))
        metrics = {json.loads(o['quote'])['indicator']: json.loads(o['quote'])['value'] for o in selected.values() if o['kind'] == 'metric'}
        check('MACD is below signal in selected contemporary evidence', metrics['MACD'] < metrics['MACD_Signal'])
        check('normal bearish control retains original counter', control['counter_condition'] == originals['1']['counter_condition'])
        check('normal bearish control passes current text checks', not field_issues(d, forecast(control, payload['context'], '1'), strict))
        candidates = {}
        for h in ('7', '30'):
            original = originals[h]
            candidate = reviewed_candidate(original, payload, h, prior['intervals'])
            candidates['d'+h] = candidate
            old, new = (forecast(v, payload['context'], h) for v in (original, candidate))
            old_issues, new_issues = (field_issues(d, v, strict) for v in (old, new))
            check(h+' original counter and citation errors reproduced',
                  'counter_condition_alternative_supports_forecast' in old_issues.get('counter_condition', [])
                  and 'ma_position_not_grounded_in_selected_observations' in old_issues.get('evidence_roles[2]', []))
            check(h+' reviewed copy passes current text checks', not new_issues)
            check(h+' prediction and scale frozen', (new.expected_return_pct, new.scale_multiple) == (old.expected_return_pct, old.scale_multiple))
            check(h+' role labels interpretations and citations preserved',
                  [{k: v for k, v in r.items() if k != 'reason'} for r in candidate['evidence_roles']] ==
                  [{k: v for k, v in r.items() if k != 'reason'} for r in original['evidence_roles']])
            check(h+' normal MACD RSI limitation and magnitude preserved', all(
                  candidate['evidence_roles'][i]['reason'] == original['evidence_roles'][i]['reason'] for i in (1, 3))
                  and all(candidate[k] == original[k] for k in ('limitations', 'magnitude_assumption')))
            check(h+' unsupported MA and demand-increase wording removed',
                  '이동평균' not in candidate['evidence_roles'][2]['reason'] and '서버 SSD 수요 증가' not in json.dumps(candidate, ensure_ascii=False))
            d.validate_evidence_roles(new, dict(payload, forecast_policy='evidence_roles_v18'))
            check(h+' reviewed relative roles pass directional validation', True)
            accepted, errors = d.normalize_forecasts({'d'+h: candidate}, payload)
            check(h+' reviewed legacy envelope directly accepted', getattr(accepted, 'd'+h) is not None)
            reverted = new.model_copy(update={'counter_condition': old.counter_condition})
            check(h+' original counter reintroduction still rejected', 'counter_condition_alternative_supports_forecast' in field_issues(d, reverted, strict).get('counter_condition', []))
            changes = [dict(field=k, original=original[k], revised=candidate[k]) for k in original if k != 'evidence_roles' and original[k] != candidate[k]]
            changes += [dict(field=f'evidence_roles.{i}.reason', original=a['reason'], revised=b['reason'])
                        for i, (a, b) in enumerate(zip(original['evidence_roles'], candidate['evidence_roles'])) if a['reason'] != b['reason']]
            records.append(dict(review_id=cases[h]['review_id'], horizon=h, fixed_prediction_pct=new.expected_return_pct,
                original=original, ai_reviewed_candidate=candidate, edits=changes,
                original_current_text_issues=old_issues, reviewed_current_text_issues=new_issues))
        # Identical wording is judged against its period's sign, including each
        # original OR branch; it must not be put on a global allowlist.
        branches = ['MACD가 시그널 라인을 상향 돌파하면, 하락 압력은 약화될 수 있다.',
                    'HBM3E와 서버 SSD 수요가 감소하지 않는다면, 하락 압력은 약화될 수 있다.']
        for i, text in enumerate(branches):
            issues = {h: field_issues(d, forecast(originals[h], payload['context'], h).model_copy(update={'counter_condition': text}), strict).get('counter_condition', []) for h in ('1', '7', '30')}
            check(f'original OR branch {i+1} valid only for bearish sibling', not issues['1'] and all('counter_condition_alternative_supports_forecast' in issues[h] for h in ('7', '30')))
        check('bullish replacement is rejected if copied onto bearish control',
              'counter_condition_alternative_supports_forecast' in field_issues(d, forecast(control, payload['context'], '1').model_copy(
                  update={'counter_condition': candidates['d7']['counter_condition']}), strict).get('counter_condition', []))
        async def replay(phase, rules, request, schema):
            from pydantic import TypeAdapter, ValidationError
            calls.append(phase)
            check('repair requests only two invalid bullish horizons', set(request['invalid_forecasts']) == {'d7', 'd30'})
            check('bad counters are not locked as normal', not request['preserved_counter_conditions'])
            for key, candidate in candidates.items():
                adapter = TypeAdapter(schema.model_fields[key].annotation.model_fields['counter_condition'].annotation)
                check(key+' grounded replacement allowed by repair contract', adapter.validate_python(candidate['counter_condition']) == candidate['counter_condition'])
                try:
                    adapter.validate_python(originals[key[1:]]['counter_condition'])
                except ValidationError:
                    check(key+' wrong original forbidden by repair contract', True)
                else:
                    check(key+' wrong original forbidden by repair contract', False)
            return {key: {k: v for k, v in candidate.items() if k != 'scale_multiple'} for key, candidate in candidates.items()}
        batch = dict(d1=copy.deepcopy(control), d7=copy.deepcopy(originals['7']), d30=copy.deepcopy(originals['30']))
        before, _ = d.normalize_forecasts(batch, payload)
        check('initial batch accepts only bearish control', before.d1 is not None and before.d7 is None and before.d30 is None)
        repaired, errors, audit = asyncio.run(d.repair_forecast_explanations(batch, payload, replay))
        check('local replay accepts both reviewed bullish copies', repaired.d7 is not None and repaired.d30 is not None and not errors)
        check('normal bearish forecast preserved in full during sibling repairs', repaired.d1.model_dump() == before.d1.model_dump())
        check('replay preserves all three numbers and counter choices', all(
            getattr(repaired, 'd'+h).expected_return_pct == forecast(originals[h], payload['context'], h).expected_return_pct for h in ('1', '7', '30'))
            and all(getattr(repaired, key).counter_condition == value['counter_condition'] for key, value in candidates.items()))
    check('source inputs and human ledger unchanged', originals == snapshot and all(digest(ROOT/p) == sha for p, sha in hashes.items()))
    summary = dict(reviewed_periods=2, normal_control_periods=1, checks=len(checks),
        counter_issue_before=2, counter_issue_after=0, citation_issue_before=2, citation_issue_after=0,
        edited_fields=sum(len(r['edits']) for r in records), role_label_changes=0,
        normal_counter_preserved=True, predictions_and_references_preserved=True,
        production_code_changed=False, current_v32_text_checks_only=True, full_360_recheck_repeated=False,
        local_mock_invocations=len(calls), new_experiment_api_calls=0, new_model_responses=0,
        new_model_cost_usd=0, external_requests=0, future_outcomes_used=False, new_human_judgments=0)
    save(out/'results.json', dict(summary=summary, checks=checks, source_hashes=hashes,
        as_of=payload['context']['as_of'], base_date=payload['context']['base_date'],
        selected_contemporary_evidence=selected, rows=records, original_or_branches=branches,
        normal_control=dict(source=str(prior_path.relative_to(ROOT)), original=control, preserved=repaired.d1.model_dump()),
        local_replay_audit=audit, local_replay_final=repaired.model_dump(),
        limitations=['Explicit AI-reviewed copies, not fresh model responses or human approval.',
            'Legacy v15 envelope, v18 relative-role semantics and current v32 text checks are separate scopes.',
            'One local callback simulates the existing repair contract; no paid model generation tested.',
            'Historical observed intervals are not calendar forecast horizons; fixed predictions were not evaluated.',
            'Production unchanged: prior 360-period and 31 regression results inherited, not rerun.']))
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
