# FinBen 평가 방식과 MAPS 평가의 차이

2026-10-19 KST. 사용자가 말한 “benfin”은 기존 프로젝트가 사용한 **FinBen**으로 해석했다. 논문·공개 채점 코드·우리 실행 계획을 대조했다. 새 모델 호출·정답 열람·재채점은 하지 않았다.

## FinBen은 무엇을 평가했나

FinBen은 하나의 주가 예측 모델이 아니라 금융 언어모델의 여러 능력을 평가하는 벤치마크다. NeurIPS 2024 최종 논문은 42개 데이터셋·24개 과제·8개 영역과 21개 모델을 다룬다. 논문 자체 평가는 zero-shot이고, 일부 few-shot 결과는 선행 논문에서 가져왔다. 직접 평가한 결과는 3회 평균으로 보고한다. 따라서 모든 표의 숫자를 같은 모델·같은 실행 조건의 단일 실험으로 보면 안 된다. [최종 논문, 1·6·8쪽](https://proceedings.neurips.cc/paper_files/paper/2024/file/adb1d9fa8be4576d28703b396b82ba1b-Paper-Datasets_and_Benchmarks_Track.pdf)

| 구분 | 입력과 수행 | 대표 지표 |
|---|---|---|
| ACL18 등 주가 방향 | 저장된 과거 가격 특징·트윗으로 지정일의 Rise/Fall 예측 | Accuracy, MCC |
| 금융 질의응답·요약 | 문서·표·질문을 제공하고 정답·참조 요약과 비교 | 과제별 EM/F1, ROUGE·BERTScore 등 |
| 거래 의사결정 | 별도 FinTrade 자료와 FinMem 에이전트로 과거 거래 모의실험 | 누적 수익률·Sharpe·변동성·최대낙폭 |

ACL18과 FinMem 거래 평가는 별도 과제다. 논문에 에이전트/RAG 평가가 포함됐다고 해서 ACL18이 네 전문 에이전트를 실시간 DB에 연결해 평가했다는 뜻은 아니다. 논문 표의 ACL18 test 크기는 **3,720건**이다. [논문, 5~6쪽](https://proceedings.neurips.cc/paper_files/paper/2024/file/adb1d9fa8be4576d28703b396b82ba1b-Paper-Datasets_and_Benchmarks_Track.pdf)

ACL18 배포 카드의 질문은 과거 가격·트윗을 주고 특정 종목·날짜의 종가 방향을 Rise 또는 Fall로 답하게 한다. 현재 삼성전자 DB, 뉴스/경제/시장/반도체별 개별 검색, 국내 1/7/30달력일 전망의 평가는 아니다. 공개 주소는 현재 `TheFinAI/en-sm-acl`로 연결된다. 기존 프로젝트가 보존한 입력을 새 배포본으로 교체하지 않았다. [공식 배포 카드](https://huggingface.co/datasets/TheFinAI/en-sm-acl)

## 공개 채점 코드에서 확인한 주의점

확인 버전은 PIXIU 커밋 `860d6a085378ee0bd2c21287d978f00393f17aaa`다. 이 현재 공개 코드가 2024 논문의 모든 실행에 그대로 사용됐다고 소급 단정하지 않는다.

`StockMovement.process_results`는 응답 안의 단어를 부분 문자열로 찾는다. Rise 외에 yes/positive, Fall 외에 no/negative/neutral을 인정하고, 못 찾으면 **기본값 Fall**을 쓴다. 둘 다 있으면 `choices`에서 먼저 만나는 쪽을 고른다. 보류를 별도로 판정하지 않아 이 경로의 `missing`이 실제 미응답을 드러내지 못할 수 있다. [공개 채점 구현](https://github.com/The-FinAI/PIXIU/blob/860d6a085378ee0bd2c21287d978f00393f17aaa/src/tasks/flare.py)

`choices=[Rise,Fall]`로 만든 합성 예시에서 `Neutral`, `판단 유보`, `Insufficient evidence`는 Fall로 처리됐다. `Yesterday…`는 단어 안의 `yes` 때문에 Rise, `Rise or Fall cannot be determined`도 Rise가 된다. **이는 파서의 동작 예시이며 실제 논문 응답에서 해당 오류가 발생한 빈도를 측정한 결과는 아니다.** 다운로드한 외부 코드는 실행하지 않고 AST로 상수만 읽어 동일 비교 규칙을 확인했다. 위 코드는 Accuracy 외에 F1·MCC도 계산하지만 파서 문제는 공통으로 영향을 줄 수 있다. [검증 예시·원문 해시](results/finben_evaluation_review_20261019.json)

평가 실행기는 기본 few-shot 수 0, test split 우선, seed 42 섞기 후 선택적 `limit`을 사용한다. 따라서 같은 데이터 이름만으로 표본과 순서가 같다고 가정할 수 없다. [공개 실행기](https://github.com/The-FinAI/PIXIU/blob/860d6a085378ee0bd2c21287d978f00393f17aaa/src/evaluator.py)

## 우리는 어떻게 평가했나

| 항목 | FinBen ACL18 기준 | MAPS의 보존된 10/19 비교 |
|---|---|---|
| 범위 | 논문 test 3,720건 | 기존 고정 test 300 ID·63개 목표 날짜·83종목 |
| 입력 | 과거 가격 특징·트윗 | 같은 저장 가격 특징·트윗. 모든 분석자에게 동일 자료 전달 |
| 구조 | 모델별 과제 응답 | A 단일 1회, B 일반 분석 4회+통합, C 전문 역할 분석 4회+통합 |
| 모델 | 논문의 여러 모델·일부 선행 결과 | 동일 `gpt-4o-mini-2024-07-18`, temperature 0, seed 20260929 |
| 정답 | 원래 Rise/Fall | 원래 라벨을 생성 종료 후 대조. 국내 기간 라벨로 바꾸지 않음 |
| 주 점수 | 방향 분류 Accuracy·MCC | 보류·실패를 분모에 남긴 전체 정확도·MCC, 별도 Coverage·보류/실패·비용 |
| 보류 처리 | 확인한 공개 파서는 기본 Fall 대체 | 주 평가에서 INVALID로 구분. Fall 대체는 별도 호환 진단 |
| 현재 DB | 이 과제의 입력이 아님 | 이 비교에서도 운영 DB·역할별 도구를 실행하지 않음 |

10/19 보존 결과의 검사 후 전체 정확도는 **A 31/300=10.33%, B 145/300=48.33%, C 143/300=47.67%**다. C의 **275/300=91.67%는 방향 응답의 검사 통과율**이며 정확도가 아니다. 통과한 275개만의 정확도는 143/275=52.00%다. B보다 C가 2건 적게 맞혔고, A는 233건 보류이므로 전문화 우위를 주장할 수 없다. [기존 결과와 한계](ACL18_RERUN_RESULTS_20261019.md)

이 비교는 이미 확인한 test300에 대한 사후 버전 비교다. 프롬프트·검사 정책도 바뀌었으므로 새 미노출 성능 검증이나 FinBen 전체 재현으로 부르면 안 된다. 현재 삼성전자 사례는 다시 별개의 **운영 연결·자료 적합성·통합 품질 개발 점검**이다. 한 사례의 정상 실행으로 예측 정확도를 산출하지 않는다.

## 이후 평가에 적용할 결론

1. 운영 점검에서는 실제 자료 출처·기업·날짜·본문·보류·최종 채택 근거를 확인한다. 이번 반도체/뉴스 수정은 이 층위다.
2. 전문화 효과는 같은 시점의 같은 자료·같은 예산을 쓰는 A/B/C에서 비교하되, 담당 분야 원문을 실제로 제공해야 한다. ACL18 가격·트윗에 역할 이름만 붙인 결과로 DB 분업 효과를 대신하지 않는다.
3. 예측 성능은 사전에 고정한 미노출 사례·기간별 정답으로 측정한다. 보류·실패·전체 분모·커버리지와 예측 정확도를 함께 보고하고, Fall 대체는 호환성 진단에만 둔다.
4. 이번 점검을 보고 다시 같은 test300에 맞춰 조정하거나 유료 재평가하지 않았다. FinBen 현재 파서를 그대로 가져와 점수를 높이는 변경도 하지 않았다.

원문 보존: [공개 코드 사본](../benchmarks/runs/finben_review_20261019/flare.py), [실행기 사본](../benchmarks/runs/finben_review_20261019/evaluator.py), [논문 PDF](../benchmarks/runs/finben_review_20261019/finben_neurips2024.pdf), [일일 보고서](../reports/graduation/DAILY_UPDATE_20261019.md).
