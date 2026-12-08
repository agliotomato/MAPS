"""Read-only, paired audit of the frozen 40-case B/C one-day run. No API calls.

AI notes describe inspected market-analysis/final text, not causes of price moves.
All golds were exposed. Neither these notes nor this cohort is a new holdout.
"""
import argparse
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from statistics import mean

from benchmarks import contribution as c
from scripts.diagnose_seven_day_errors import OLD, payload, trace
from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import INPUT, ref
from scripts.run_retrospective_evaluation import GOLD

LEDGER = ROOT/'benchmarks/runs/samsung_volatility_repair_20261020_v2/summary.json'
CONDITIONS = {'B': 'generic_panel', 'C': 'specialist_panel'}

# Human-readable AI annotations after inspecting all 80 market analyses/finals.
# These are review observations, not a classifier or exhaustive defect-rate labels.
REVIEWS = {
 '20251103-005930': '둘 다 조정을 택해 적중. C는 MA 상회 분석 market:0을 선택하지 않고 RSI·변동성·거래량을 하락 압력으로 연결한다. B도 조건부 변동성 증가를 현재 사실로 쓴다. 적중이 이 논리를 검증하지 않는다.',
 '20251103-000660': 'B는 MACD 상승과 조건부 실적을, C는 RSI 조정을 우선. C 전문가는 MACD>signal을 RSI와 함께 조정 가능성으로 묶고, 낮은 거래량 비율에서 관심 감소를 추측한다. 최종이 반복한다. B의 컨센서스 초과 단정도 미확인이다.',
 '20251112-005930': 'B는 MACD<signal·음수 히스토그램을 우선해 적중. C 전문가는 MACD 자체 양수를 상승으로 요약하고 최종도 이를 우선한다. 시그널 아래라는 반대 관측은 전달됐지만 최종에서 논의하지 않는다.',
 '20251112-000660': 'C는 RSI/MACD를 함께 과매수로 묶은 분석과 거래량→관심/상승 모멘텀 추측을 채택한다. B는 같은 과매수에서 조정을 선택해 적중했으나 변동성→하락과 미관측 매도 추측은 별도 약점이다.',
 '20251121-005930': 'B 최종은 가격이 세 MA 모두 위라고 잘못 단정한다. 실제는 MA20 아래·MA30/60 위다. C는 MA20 아래·MACD 하방을 정확히 구분해 적중. 동일 변동성을 B는 높다, C는 크지 않다고 쓴다.',
 '20251121-000660': '둘 다 MACD 하방과 실적/사업을 비교하나, 확인되지 않은 기대 초과 가능성을 단기 상승으로 우선한다. C counter의 MACD 상향 돌파→상승 제한도 반대 방향이다. 오답의 유일한 원인은 확정하지 못한다.',
 '20251202-005930': '둘 다 적중. C 전문가의 MA20/30 위·MA60 아래 조건은 현재 MA60 위와 다르지만 최종은 MA20/30만 쓴다. 금리 효과와 MACD 하방을 비교한다. B의 낮은 변동성→상승은 기준이 없다.',
 '20251202-000660': '둘 다 적중했지만 MA20/30 아래·MA60 위를 모두 위로 단정한다. RSI34.24를 과매도 미해소로 표현한 것도 잘못이다. 조건문을 관측 사실로 승격한 통합 오류의 정상 적중 대조다.',
 '20251211-005930': '둘 다 금리/사업 또는 MA 상회를 우선해 적중. C는 RSI 과매수 진입을 가능성으로 남겼지만, 과거 비교 없는 높은 변동성 및 지속→위험 증가 분석이 남는다. 금리의 1일 전달 시차는 검증되지 않았다.',
 '20251211-000660': 'C는 MA 상방과 MACD 하방의 혼재를 이유로 0%를 선택해 NON_UP 적중. 실제 -2.73%를 예측한 것은 아니다. B는 상승 선택, 변동성 증가를 상승 요인으로 사용한다.',
 '20251222-005930': '둘 다 하락 오답. RSI60.87을 과매수 근접 조정으로 확장하고 MACD 하방을 우선한다. C 최종은 세 MA 상회 분석을 빼고 기준 없는 높은 변동성을 더한다. B 전문가는 같은 변동성을 낮다고 쓴다.',
 '20251222-000660': 'C 전문가는 MACD 하방·RSI만 해석하고 MA60 상방은 원관측으로 남는다. 최종은 MACD와 금리 전달 지연/고용 위험을 선택한다. B는 MA60 지지와 MACD 하방을 함께 적어 +0.1배로 적중. 가중의 인과 우위는 미확정이다.',
 '20260105-005930': 'C 전문가가 RSI와 MACD>signal을 조정 근거로 묶고 최종이 반복한다. MA 상회는 원관측으로 전달되지만 선택되지 않는다. B는 MACD 상승을 우선해 적중하나 거래량→관심 추측도 있다. 이후 수정에 사용한 노출 사례다.',
 '20260105-000660': '둘 다 상승 적중. C는 MA/MACD 상승과 RSI 근접 조정을 함께 설명한다. 같은 추세/조정 상충에서도 C가 항상 조정만 선택하지 않는 대조다. 변동성→조정/상승폭 축소 가정은 별도 미검증이다.',
 '20260114-005930': 'B는 RSI89.82 조정을, C는 MACD 상승을 우선하여 C만 적중. C는 RSI/MACD를 상승 모멘텀으로 묶는다. 변동성은 B 낮음·C 높음. 일관되게 C만 보수적이라는 가설의 반례다.',
 '20260114-000660': '둘 다 RSI90.30 조정을 우선해 오답. C는 MA 상방을 인정하면서 근거 없는 높은 변동성을 조정 압력에 더한다. B도 MACD 상방을 인정한다. 조정 우선 문제는 B/C 공통이다.',
 '20260123-005930': '둘 다 RSI80.36 조정보다 상승 모멘텀을 우선했지만 오답. C는 RSI/MACD를 상승으로 묶고 B/C 모두 거래량에서 관심을 추측한다. 같은 변동성을 B 낮음·C 높음으로 표현한다.',
 '20260123-000660': 'B는 RSI/MACD 하방을 우선해 적중. C는 같은 반대 신호를 명시하면서 MA 상방을 우선해 오답. 단순히 상승 추세를 우선하도록 강제하면 나아진다고 볼 수 없는 대조다.',
 '20260203-005930': 'C는 RSI64 근접 조정과 MACD 하방을 선택하며 높은 변동성 때문에 -0.5배라고 쓴다. MA20 상회도 전달됐다. B는 실적 증가를 선택해 적중하나 기대/가격 반영과 RSI 근접 근거는 불확실하다.',
 '20260203-000660': 'B는 MA/MACD 상승을, C는 실적 기대 초과 가능성 및 MACD 상승을 우선해 둘 다 적중. C의 RSI62.78 근접 조정/과매수 표현과 미확인 컨센서스는 적중과 별개다.',
 '20260212-005930': '둘 다 실적을 우선해 적중. C 전문가의 만약 골든크로스가 발생한다면 조건을 최종이 아직 발생하지 않았다는 사실로 바꾼다. 단면 MA20>MA30>MA60만으로 교차 발생/미발생을 확정할 수 없다.',
 '20260212-000660': '둘 다 MA 상방과 MACD 하방을 비교하고 +0.5배로 적중. 같은 변동성을 B 낮음·C 다소 높음으로 표현한다. C 반대 조건은 상승 모멘텀 강화 조건이라 선택한 UP을 반박하지 않는다.',
 '20260226-005930': 'B는 RSI/MACD 상충으로 0%를, C는 실적 가설을 우선해 상승 적중. C 시장 전문가는 RSI만 과매수라고 했으나 최종은 MACD도 조정 근거로 합친다. 전문가는 변동성 유지→증가, 최종은 낮다고 하여 내부 불일치도 있다.',
 '20260226-000660': 'B는 RSI73.86/변동성 조정, C는 MA 상승을 우선해 C만 적중. C도 높은 변동성→조정/상승폭 제한을 가정한다. 이 결과는 B/C의 가중이 일관되지 않는 반례이며 C 논리 전체 통과가 아니다.',
 '20260310-005930': '둘 다 하락 오답. C 전문가는 세 MA 아래라면이라는 조건을 제시하고 최종은 모두 아래라고 단정한다. 실제 MA60 위다. MACD 하방 자체는 맞고 이후 반등의 원인은 입력만으로 미확정이다.',
 '20260310-000660': '둘 다 하락 오답. MA60 위를 누락하여 평균선 하회를 일반화한다. C 전문가가 RSI48.29를 과매도로 오독하고 최종도 반복한다. B는 RSI<50 약세라고 하여 과매도 오독은 하지 않는다.',
 '20260319-005930': '둘 다 MA 상방과 MACD 하방의 혼재를 설명하지만 +0.5배의 부호 우선 근거는 미검증이다. C 반대 조건은 MACD 상향 돌파→상승 강화로 예측을 반박하지 않는다. 실제 하락만으로 가중의 인과 오류를 확정할 수 없다.',
 '20260319-000660': 'B는 MACD 상승을, C는 실적 기대 초과 가능성과 MA 골든크로스를 우선해 둘 다 오답. C는 전문가 조건을 교차 발생 사실로 바꾸고, B 낮음·C 높음의 변동성 표현도 충돌한다.',
 '20260330-005930': '둘 다 하락 적중했지만 MA20/30 아래·MA60 위를 평균선 하회로 일반화한다. 방향 적중이 반대 관측 누락을 정당화하지 않는다. C 변동성 유지→위험 증가도 별도 해석 문제다.',
 '20260330-000660': '둘 다 하락 적중. C는 MA20/30 하방을 구분했지만 MA60 상방은 최종에서 빠졌다. B는 세 MA 아래라고 틀리게 단정한다. 같은 방향/적중에서도 관측 정확도가 다른 대조다.',
 '20260408-005930': '둘 다 상승 적중. C는 MACD 자체 양수와 음수 히스토그램을 함께 적고 MA 상방을 우선한다. B의 시장 예상 초과 주장은 확인되지 않았다. C가 MACD<signal을 무조건 하락으로 읽지 않는 대조다.',
 '20260408-000660': '둘 다 하락 오답. C는 MA20/30 아래·MA60 위와 반대 가능성을 함께 전달하고 최종도 남겼다. RSI38.49를 과매도 근접이라 한 해석 한계는 있지만, 반대 관측 전달 누락이 이 사례의 원인이라고 할 수 없다.',
 '20260417-005930': '둘 다 MA/MACD 상승을 우선했으나 오답. C는 RSI67.47 근접 조정을 상승 모멘텀 문장에 묶는다. 지표의 방향 해석을 바로잡는 것만으로 모든 시장 오답을 설명할 수 없다.',
 '20260417-000660': '둘 다 상승 적중. B는 RSI67.68이 70에 근접했다고, C는 근접하지 않았다고 쓴다. 근접의 수치 기준이 없고 C의 높은 변동성→0.5배 축소도 보정되지 않은 가정이다.',
 '20260428-005930': '둘 다 RSI70 경계와 낮은 거래량에서 조정을 선택해 오답. B 전문가도 MACD>signal을 조정과 묶는다. C는 거래량→관심 감소와 높은 변동성→부정적 영향으로 확장한다. 70 초과와 70 이상을 구분하여 집계한다.',
 '20260428-000660': '둘 다 실적/상승 모멘텀을 우선해 상승 적중. C는 RSI87의 조정을 함께 고려한다. 실제 +0.0774%에 +1.9875%이므로 방향 적중이 크기 정확도를 뜻하지 않는다. 컨센서스 조건의 실제 충족은 미확인이다.',
 '20260511-005930': 'B는 MACD 상승·조건부 실적을, C는 RSI 조정을 우선하여 B만 적중. C 전문가 분석은 RSI·거래량만 해석하고 MACD/MA는 원관측으로 남는다. 최종도 반대 추세를 논의하지 않는다.',
 '20260511-000660': 'B는 RSI/MACD 상충으로 0%, C는 RSI와 높은 MACD를 조정 근거로 묶어 -0.5배. 둘 다 오답이며 C 전문가의 묶음 해석이 최종에 반복된다. 0%는 유보가 아니라 유효 NON_UP이다.',
 '20260520-005930': '둘 다 상승 적중. C는 RSI67.23 근접 과매수를 상승 모멘텀 문장에 묶으며 B는 근접하지 않았다고 쓴다. 근접 표현의 일관성 문제와 C의 변동성→크기 제한이 남는다.',
 '20260520-000660': '둘 다 MA 상승과 RSI71.07 조정을 비교하고 상승 적중. C 전문가/최종의 변동성 지속→위험 증가 및 상승폭 제한은 별도 미검증이다. 과매수라도 C가 상승을 고르는 정상 방향 대조다.',
}

# Deliberately finite AI-reviewed examples, not new semantic regex guards.
C_RSI_ADJUSTMENT = ('20251103-005930', '20251103-000660', '20251222-005930',
 '20260105-005930', '20260114-000660', '20260203-005930', '20260428-005930',
 '20260511-005930', '20260511-000660')
FINAL_VOL_CONFLICTS = {
 '20251121-005930': ('변동성은 다소 높은 수준', '변동성이 크지 않기'),
 '20260114-005930': ('낮은 변동성', '변동성이 높아'),
 '20260123-005930': ('낮은 변동성', '변동성이 높아'),
 '20260212-000660': ('변동성도 상대적으로 낮은 수준', '변동성은 다소 높은 수준'),
 '20260319-000660': ('변동성이 낮아', '변동성이 높은 상태'),
}


def audited_trace(result):
    t = trace(result, '1')
    market_call = next(call for call in result['calls'] if call['phase'] == 'analysis_market')
    evidence = payload(market_call)['evidence']
    numeric = {key: e for key, e in evidence.items()
               if e['kind'] == 'metric' and c.decode_json(e['quote'])['value'] is not None}
    basis = t['final_payload']['basis']
    observations = {}
    for entry in basis.values():
        for obs in entry['observations']:
            key = obs['evidence_id']
            if key in observations and observations[key] != obs:
                raise ValueError('Conflicting duplicate observation: '+key)
            observations[key] = obs
    missing = [key for key, e in numeric.items()
               if key not in observations or observations[key]['quote'] != e['quote']]
    if missing or len(numeric) != 10:
        raise ValueError('Missing/altered market metric: '+str(missing))
    selected = t['forecast']['basis_ids']
    if not set(selected) <= basis.keys():
        raise ValueError('Unknown selected basis')
    price = [e for e in observations.values() if e['kind'] == 'computed_price_observation']
    if len(price) != 1:
        raise ValueError('Expected one delivered price-window summary')
    t['delivery_audit'] = dict(non_null_metrics_preserved=10, price_window_summaries=1,
        null_metrics=[key for key, e in evidence.items()
                      if e['kind'] == 'metric' and c.decode_json(e['quote'])['value'] is None],
        selected_market_basis=[key for key in selected if key.startswith('market:')],
        unselected_market_basis=[key for key in basis if key.startswith('market:') and key not in selected],
        limitation='Not citing a basis ID is not proof that the model ignored it.')
    return t


def summarize(rows):
    return dict(n=len(rows), gold_counts=dict(Counter(r['gold'] for r in rows)),
        paired_counts=dict(Counter(r['paired_group'] for r in rows)),
        conditions={tag: dict(correct_n=sum(r[tag+'_correct'] for r in rows),
            accuracy=sum(r[tag+'_correct'] for r in rows)/len(rows),
            predicted_non_up=sum(r[tag]['prediction']['prediction']=='NON_UP' for r in rows),
            negative_n=sum(r[tag]['forecast']['expected_return_pct']<0 for r in rows),
            zero_n=sum(r[tag]['forecast']['expected_return_pct']==0 for r in rows),
            false_non_up=sum(r['gold']=='UP' and r[tag]['prediction']['prediction']=='NON_UP' for r in rows),
            false_up=sum(r['gold']=='NON_UP' and r[tag]['prediction']['prediction']=='UP' for r in rows),
            mae_pct_points=mean(abs(r[tag]['forecast']['expected_return_pct']-r['actual_return_pct']) for r in rows),
            scale_multiples=dict(Counter(str(r[tag]['forecast']['scale_multiple']) for r in rows)))
            for tag in CONDITIONS})


def diagnose():
    paths = [OLD/'predictions.json', OLD/'scores.json', GOLD, INPUT, LEDGER]
    refs = [ref(path) for path in paths]
    results = read(paths[0]); golds = read(GOLD)['cases']
    idx = {(r['case_id'], r['condition']): r for r in results}
    if len(idx) != len(results) or len(golds) != 40 or len({g['id'] for g in golds}) != 40:
        raise ValueError('Duplicate/missing cases')
    if {g['id'].removeprefix('MAPS-V2-') for g in golds} != REVIEWS.keys():
        raise ValueError('AI review coverage mismatch')
    rows = []
    for g in golds:
        r = {tag: idx[g['id'], cond] for tag, cond in CONDITIONS.items()}
        t = {tag: audited_trace(result) for tag, result in r.items()}
        if t['B']['role_input_hashes'] != t['C']['role_input_hashes']:
            raise ValueError('Paired role inputs differ')
        if r['B']['calls'][-1]['request']['messages'][0] != r['C']['calls'][-1]['request']['messages'][0]:
            raise ValueError('Paired final system messages differ')
        target = g['targets']['1']; v = target['price_return']
        actual = float(Fraction(v['numerator'])/Fraction(v['denominator'])*100)
        label = target['gold']
        if label != ('UP' if actual>0 else 'NON_UP'):
            raise ValueError('Gold sign mismatch')
        ok = {tag: t[tag]['prediction']['prediction']==label for tag in t}
        m = t['C']['metrics']; base = t['C']['final_payload']['context']['base_close']
        if base != g['base_close_raw']['close']:
            raise ValueError('Base price mismatch')
        row = dict(case_id=g['id'], company_code=g['company_code'], gold=label,
            actual_return_pct=actual, base_session=g['base_session'], target_session=target['session'],
            B_correct=ok['B'], C_correct=ok['C'],
            paired_group=f'B_{"correct" if ok["B"] else "wrong"}__C_{"correct" if ok["C"] else "wrong"}',
            same_domain_inputs=True, same_final_system=True,
            state=dict(rsi=m['RSI14'], price_above_all_ma=base>max(m[k] for k in ('MA20','MA30','MA60')),
                       macd_above_signal=m['MACD']>m['MACD_Signal']),
            AI_market_final_review=REVIEWS[g['id'].removeprefix('MAPS-V2-')], **t)
        for tag in t:
            f = t[tag]['forecast']; pred = t[tag]['prediction']
            if pred['reason']!='valid' or t[tag]['full_workflow_failure'] or f['expected_return_pct']!=pred['expected_return_pct']:
                raise ValueError('Invalid historical forecast')
            if pred['prediction'] != ('UP' if f['expected_return_pct']>0 else 'NON_UP'):
                raise ValueError('Prediction sign mismatch')
        rows.append(row)
    summary = summarize(rows)
    scores = read(paths[1])['horizons']['1']['conditions']
    for tag, cond in CONDITIONS.items():
        if summary['conditions'][tag]['correct_n'] != scores[cond]['correct_n'] or scores[cond]['valid_n'] != 40:
            raise ValueError('Original score disagreement')
    subset = [r for r in rows if r['state']['rsi']>=70 and r['state']['price_above_all_ma'] and r['state']['macd_above_signal']]
    strict = [r for r in subset if r['state']['rsi']>70]
    adjustment = [r for r in rows if r['case_id'].removeprefix('MAPS-V2-') in C_RSI_ADJUSTMENT]
    conflicts = []
    for row in rows:
        key = row['case_id'].removeprefix('MAPS-V2-')
        if key in FINAL_VOL_CONFLICTS:
            excerpts = FINAL_VOL_CONFLICTS[key]
            for tag, text in zip(CONDITIONS, excerpts):
                f = row[tag]['forecast']
                if text not in f['rationale']+' '+f['magnitude_assumption']:
                    raise ValueError('Unmatched review quote')
            conflicts.append(dict(case_id=row['case_id'], B_excerpt=excerpts[0], C_excerpt=excerpts[1],
                                  metric_value=row['C']['metrics']['Volatility_20D']))
    if [ref(path) for path in paths] != refs:
        raise ValueError('Source changed during audit')
    return dict(version='one_day_trace_review_v1', source_refs=refs, summary=summary,
        per_company={code:summarize([r for r in rows if r['company_code']==code]) for code in ('005930','000660')},
        overbought_and_upward_snapshot=dict(definition='RSI>=70, price>MA20/30/60, MACD>signal; descriptive, NOT a prediction rule',
            summary=summarize(subset), case_ids=[r['case_id'] for r in subset],
            strict_rsi_above_70_summary=summarize(strict), boundary_70_case_ids=[r['case_id'] for r in subset if r['state']['rsi']==70]),
        AI_reviewed_C_rsi_adjustment=dict(case_ids=[r['case_id'] for r in adjustment], n=len(adjustment),
            correct_n=sum(r['C_correct'] for r in adjustment),
            scope='Explicit C negative forecasts prioritizing RSI adjustment in inspected text; includes sub-70 proximity claims. Not causal labels.'),
        AI_reviewed_final_volatility_conflicts=conflicts,
        source_and_delivery=dict(equal_role_input_pairs=40, equal_final_system_pairs=40,
            preserved_market_metric_workflows=80, metrics_per_workflow=10, price_window_summaries_per_workflow=1,
            all_original_files_unchanged=True),
        execution=dict(new_model_calls=0, new_model_cost_usd=0, new_forecasts=0,
            local_response_replay_calls=0, historical_workflows_read=80,
            historical_initial_calls_represented=sum(len(idx[g['id'],cond]['calls']) for g in golds for cond in CONDITIONS.values()),
            latest_ledger_usd=read(LEDGER)['accounted_usd'], historical_workflow_failures=0, historical_horizon_failures=0),
        limits=dict(human_reviews=0, untouched_holdout=False, retrospective_vintages_verified=False,
            attribution='AI inspection of delivered market analysis and final reports. No causal claim about subsequent prices or unique cause of errors.',
            current_code='Frozen 20261019_v3 forecasts precede later Samsung fixes. This is not current-version performance.',
            missing='Four investor-flow fields are null in every delivered market packet. Document metadata and original traces retained; absence in these packets does not prove absence in All_Agent.',
            zero='0% is valid NON_UP, not abstention. A non-UP hit at 0% does not predict a negative magnitude.',
            priority='No rule forces UP for overbought/trending cases. Both directions can be wrong; expose and assess the opposing evidence.'),
        cases=rows)


def check(result):
    """Runnable integrity/regression check, including an actual missing-observation mutation."""
    rows=result['cases']; s=result['summary']
    assert len(rows)==40 and sum(s['paired_counts'].values())==40
    assert s['paired_counts']=={'B_correct__C_correct':15, 'B_correct__C_wrong':8,
                               'B_wrong__C_correct':5, 'B_wrong__C_wrong':12}
    assert (s['conditions']['B']['correct_n'],s['conditions']['C']['correct_n'])==(23,20)
    assert result['overbought_and_upward_snapshot']['summary']['n']==14
    assert result['AI_reviewed_C_rsi_adjustment']['n']==9
    assert len(result['AI_reviewed_final_volatility_conflicts'])==5
    bad=deepcopy(next(r for r in read(OLD/'predictions.json') if r['condition']=='specialist_panel'))
    final=payload(bad['calls'][-1])
    for entry in final['basis'].values():
        entry['observations']=[e for e in entry['observations'] if ':MA60@' not in e['evidence_id']]
    bad['calls'][-1]['request']['messages'][1]['content']=c.canonical(final)
    try:
        audited_trace(bad)
    except ValueError as exc:
        assert 'Missing/altered market metric' in str(exc)
    else:
        raise AssertionError('Missing MA60 passed audit')
    for source in result['source_refs']:
        assert ref(ROOT/source['path'])==source


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--check', action='store_true', help='Read and verify an existing artifact; no writes')
    args=parser.parse_args()
    output=ROOT/args.output
    result=diagnose()
    check(result)
    if args.check:
        if read(output)!=result:
            raise ValueError('Saved audit differs from recomputed audit')
    else:
        save(output,result)
    print(c.canonical(dict(output=args.output, check_passed=True, summary=result['summary'],
                           execution=result['execution'])))
