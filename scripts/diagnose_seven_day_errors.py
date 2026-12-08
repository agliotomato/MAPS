"""Preserve paired traces for all 16 specialist seven-day errors; no model calls."""
import argparse
from collections import Counter
from datetime import datetime
from fractions import Fraction

from benchmarks import contribution as c
from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import ref
from scripts.run_retrospective_evaluation import GOLD

OLD = ROOT/'benchmarks/runs/retrospective_full40_live_20261019_v3'
CASE = 'MAPS-V2-20260105-005930'

# AI trace review, not causal labels for subsequent market moves. Overlap is intentional.
REVIEWS = {
 '20251103-005930': ('integration', 'news:0의 기대 대비 실적은 미확인 조건인데 최종은 긍정적 실적과 수요 지속을 7일 상승으로 연결. 10/30 자료이며 새로운 7일 촉매·가격 반영 근거가 없다. B도 같은 방향·배수.'),
 '20251112-005930': ('integration', '13일 전 실적·샘플 공급의 사업 가능성을 7일 +1배로 연결하지만 시차 근거가 없다. B +0.5배보다 크게 추정. 시장 분석에 MACD 양수와 음수 히스토그램의 상충이 충분히 압축되지 않았다.'),
 '20251112-000660': ('expert,integration', 'market:1은 거래량 비율로 투자자 관심과 상승 모멘텀을 추론하고 최종이 반복한다. 시장 심리는 관측되지 않았다. 실적 원문의 과거 판매 증가를 향후 지속으로 가정한다.'),
 '20251121-000660': ('integration', '시장 전문가는 MACD가 시그널 아래라는 하방 관측을 전달했다. C 최종은 금리·HBM4만 채택해 7일 +1배를 가정하고 해당 반대 관측을 설명하지 않는다. B는 MACD 상쇄를 설명하며 +0.5배.'),
 '20251211-005930': ('unresolved', '금리 인하와 이동평균 상회 대 고용 위험을 함께 비교했지만 결과는 -0.37%. 이 오답만으로 특정 단계 결함을 확정할 수 없다. 비교 분포 없이 변동성이 높다고 쓴 한계는 별도 관찰.'),
 '20251211-000660': ('integration', '43일 전 실적에 대해 기대 초과 가능성을 선택하고 다음 해 판매·투자 계획을 7일 상승 근거로 연결. 컨센서스와 그 기간 재평가 근거는 입력에 없다. B도 같은 약점.'),
 '20251222-005930': ('expert,integration', 'RSI 60.87에서 시장 전문가는 70에 가까워질 경우를 제시했으나 최종은 현재 과매수 근접 조정을 강조. 가격은 세 이동평균 모두 위인데 최종은 하방 MACD·RSI·변동성만 채택. 상방 관측은 payload에 보존되어 있다.'),
 '20251222-000660': ('integration', 'C는 MACD 하방의 지속을 우세하게 선택, B는 오래된 실적·HBM 수요를 우세하게 선택. 같은 자료로 가중치가 다르지만 C의 MACD 관측 자체는 맞다. B 적중은 B 실적 기대초과 주장의 검증이 아니다.'),
 '20260105-005930': ('expert,integration', 'C 시장 분석이 RSI 과매수와 MACD>시그널을 함께 조정 신호로 묶고 하향 교차를 반박 조건으로 사용. 최종도 반복하고 세 이동평균 상회·양의 히스토그램을 반대 근거로 검토하지 않는다. B는 MACD를 상승 모멘텀으로 해석. 이 유일한 B정답/C오답 삼성 사례를 수정 대상으로 선정.'),
 '20260226-005930': ('integration', '시장 전문가는 RSI 과매수를 설명했지만 최종은 RSI와 MACD 모두 과매수라고 확장. MACD는 시그널 위. 최종의 낮은 변동성도 비교 기준이 없다. 28일 전 실적을 7일 상승으로 연결.'),
 '20260226-000660': ('unresolved', 'C는 이동평균 상회와 금리 동결의 조건부 효과를 우세하게 선택하고 RSI 조정 위험도 기록. 사후 하락만으로 어느 단계가 원인인지 확정 불가. 순금리 노출·컨센서스 미확인은 공통 자료 한계.'),
 '20260310-000660': ('expert,integration', '시장 전문가는 RSI 48.29를 50 이하 과매도로 해석, 최종이 반복. 가격 836000은 MA60 765866.67 위인데 세 이동평균 아래라는 조건이 최종의 포괄적 사실로 바뀜. 실제는 MA20/30 아래·MA60 위.'),
 '20260319-005930': ('integration', '금리 동결의 수요 효과를 주된 7일 근거로 선택하지만 직접 전달·시차는 미확인. counter_condition의 고용 회복·MACD 상향 교차는 선택한 상승 예측을 반박하지 않고 강화한다. 중동 위험 분석도 최종에서 빠졌다.'),
 '20260319-000660': ('integration', '전문가의 실적 기대초과·이동평균 상향 교차는 미확인 조건인데 최종은 기대초과 가능성과 기술적 강세를 선택. 직전/현재 평균선 관계만으로 교차 발생은 확인되지 않는다. 실적은 50일 전 자료.'),
 '20260330-005930': ('expert,integration', '가격 179700은 MA20/30 아래지만 MA60 168255 위. 시장 조건문과 최종이 평균선 하회를 포괄적으로 서술한다. 방향을 주지 않는 변동성을 하락 압력 설명에 함께 사용. B도 하락.'),
 '20260408-000660': ('integration', '시장은 MA20/30 아래·MA60 위의 혼재와 반등 가능성을 전달했으나 C 최종은 부정적 기술 신호를 요약하며 MA60 지지를 빠뜨림. MACD 하방 관측은 맞고 반등 발생 원인은 이 입력만으로 확정 못함. B도 하락.'),
}


def payload(call):
    return c.decode_json(call['request']['messages'][1]['content'])


def trace(result, horizon='7'):
    final = payload(result['calls'][-1])
    roles = {call['phase'].removeprefix('analysis_'): payload(call) for call in result['calls'][:-1]}
    docs, metrics = {}, {}
    for role, data in roles.items():
        sources = {}
        for key, item in data['evidence'].items():
            if item['kind'] == 'metric':
                metric = c.decode_json(item['quote'])
                metrics[metric['indicator']] = metric['value']
            if role != 'market':
                meta = item['metadata']
                published = meta.get('published_at')
                age = None if not published else (datetime.fromisoformat(data['context']['as_of']).date()
                    - datetime.fromisoformat(published).date()).days
                sources[item['source_id']] = dict(published_at=published, calendar_age_days=age,
                    url=meta.get('url'), title=meta.get('title'), evidence_ids=[k for k,v in data['evidence'].items() if v['source_id']==item['source_id']])
        docs[role] = list(sources.values())
    return dict(prediction=result['predictions'][horizon], forecast=result['report']['forecasts']['d'+horizon],
        role_input_hashes={role:c.sha(data) for role,data in roles.items()}, documents=docs, metrics=metrics,
        analyses=[dict(role=r['role'], analysis=r['analysis'], withheld_findings=r.get('withheld_findings', [])) for r in result['report']['analyses']],
        final_payload=final, full_workflow_failure=result['failure'], final_validation=result['final_validation'])


def diagnose():
    results = read(OLD/'predictions.json')
    gold = read(GOLD)['cases']
    idx = {(r['case_id'],r['condition']):r for r in results}
    paired, errors, controls = Counter(), [], []
    for case in gold:
        b, c_result = (idx[case['id'],cond] for cond in ('generic_panel','specialist_panel'))
        label = case['targets']['7']['gold']
        ok_b, ok_c = (r['predictions']['7']['prediction']==label for r in (b,c_result))
        paired[f'B_{"correct" if ok_b else "wrong"}__C_{"correct" if ok_c else "wrong"}'] += 1
        if ok_c:
            if not ok_b:
                controls.append(dict(case_id=case['id'], B=trace(b), C=trace(c_result)))
            continue
        tags, review = REVIEWS[case['id'].removeprefix('MAPS-V2-')]
        value = case['targets']['7']['price_return']
        tb, tc = trace(b), trace(c_result)
        if tb['role_input_hashes'] != tc['role_input_hashes']:
            raise ValueError('Paired domain input mismatch')
        errors.append(dict(case_id=case['id'], gold=label,
            actual_return_pct=float(Fraction(value['numerator'])/Fraction(value['denominator'])*100),
            B_correct=ok_b, B=tb, C=tc, same_domain_inputs=True,
            AI_trace_review=dict(stages=tags.split(','), assessment=review, causal_attribution_established=False),
            data_limitations='수급 4개 null, 뉴스 입력은 실적 발표 발췌. 일별 뉴스·컨센서스·DRAM/DXI 일별 가격·고객별 주문/수율 자료 없음. 현재 동결 패킷의 범위이며 All_Agent 전체 DB 부재를 뜻하지 않음.'))
    if len(errors)!=16 or set(REVIEWS)!={e['case_id'].removeprefix('MAPS-V2-') for e in errors}:
        raise ValueError('Review coverage mismatch')
    return dict(version='seven_day_trace_review_v1', baseline=ref(OLD/'predictions.json'), gold=ref(GOLD),
        cohort_n=40, specialist_errors=16, paired_counts=dict(paired), selected_samsung_case=CASE,
        selection='Only Samsung B-correct/C-wrong case; selected for observable indicator interpretation error, after gold exposure.',
        new_model_calls=0, human_reviews=0, untouched_holdout=False, retrospective_vintages_verified=False,
        review_scope='AI source/analysis/integration trace review, not causes of subsequent market prices. Stage tags overlap; unresolved means no specific causal defect established.',
        errors=errors, C_correct_B_wrong_control=controls)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=str, required=True)
    args=parser.parse_args()
    result=diagnose()
    save(ROOT/args.output, result)
    print(c.canonical(dict(errors=len(result['errors']), paired=result['paired_counts'], output=args.output)))
