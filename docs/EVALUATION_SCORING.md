# MCC·Accuracy·Coverage 채점기

구현: [benchmarks/score_forecasts.py](../benchmarks/score_forecasts.py) · 규칙: [평가 기준 요약](EVALUATION_OVERVIEW_20261016.md)

All_Agent의 일반화 MCC 산식과 전체 사례 유지 방식을 사용하고, MAPS 합의에 맞춰 계산 불능 MCC를 `None`으로 반환한다. JSON에는 `null`, 사람이 보는 표에는 **NA**로 표시한다. 비율은 0~1 값이며, 백분율 표시는 출력할 때 100을 곱한다.

## 1. 계산하는 항목

| 출력 필드 | 의미 |
|---|---|
| `n`, `correct_n`, `valid_n` | 전체 사례 수, 정답 수, 유효 방향 응답 수 |
| `mcc_all` | UP/NON_UP/INVALID를 포함한 전체 일반화 MCC. 계산 불능은 null |
| `mcc_na_reasons` | `no_cases`, `all_invalid`, `constant_prediction`, `single_gold_class` 등 계산 불능 원인. 해당 원인이 여러 개면 함께 기록 |
| `accuracy_all` | 정답 수 / 전체 N. 보류·실패는 0점 |
| `accuracy_valid` | 정답 수 / 유효 응답 수. 유효 응답이 없으면 null |
| `coverage` | 유효 방향 응답 수 / 전체 N. 오답도 유효한 방향이면 포함 |
| `abstention_rate`, `failure_rate` | 중복 없는 최종 보류율·실패율 |
| `invalid_counts`, `invalid_rates` | 보류·호출 실패·형식 실패·검사 거절·누락 등의 원인별 건수와 비율 |
| `gold_counts`, `prediction_counts`, `confusion` | 정답/예측 분포와 3×3 혼동행렬. 정답 INVALID 행은 항상 0 |

N=0이면 모든 점수·비율은 null이다. N>0에서 전부 보류·실패하면 전체 Accuracy=0, Coverage=0, 유효 응답 Accuracy와 MCC는 null이다. 항상 한 방향만 예측해도 MCC는 null일 수 있으므로 Accuracy·Coverage를 계속 보고한다.

## 2. 순수 계산 함수

```python
from benchmarks.score_forecasts import metrics

scores = metrics(
    ['UP', 'NON_UP', 'UP', 'NON_UP'],
    [
        {'prediction': 'UP', 'reason': 'valid'},
        {'prediction': 'NON_UP', 'reason': 'valid'},
        {'prediction': 'INVALID', 'reason': 'abstained'},
        {'prediction': 'INVALID', 'reason': 'generation_failed'},
    ],
)
# 합성 예시: mcc_all ≈ 0.447214, accuracy_all=0.5,
# coverage=0.5, accuracy_valid=1.0
```

입력은 **최종 검사 후 정규화된 상태**다. 유효 방향은 `UP`/`NON_UP`와 `reason='valid'`, 보류·실패는 `INVALID`와 아래 사유를 사용한다.

| 사유 | 의미 |
|---|---|
| `abstained` | 명시적 판단 보류 |
| `generation_failed` | 호출·생성 실패 |
| `malformed_report` | 출력 형식 실패 |
| `validation_failed` | 필수 최종 검사 거절 |
| `missing_response` | 고정 사례에 대한 최종 응답 누락 |
| `generation_or_validation_failed` | 과거 어댑터의 생성/검사 통합 실패. 과거 기록은 그대로 읽고 채점기가 원인을 추측해 세분하지 않음. 새 어댑터는 확인한 실패 유형을 구분 |

원문 `ABSTAIN`은 기존 비교 어댑터에서 `INVALID/abstained`로 변환한다. 이 채점기는 자유 서술이나 `Neutral`을 임의로 방향으로 변환하지 않는다. 잘못된 정답, 라벨/사유 모순, 길이가 다른 배열은 오류로 거절한다. 실제 모델의 형식 오류는 상위 출력 검사에서 INVALID로 기록하고 채점에 포함한다. 정규화된 채점 파일 자체가 잘못됐을 때는 파일을 고쳐야 하며, 이를 임의로 맞는 예측으로 바꾸지 않는다.

## 3. 고정 사례와 비교 결과 연결

`score_run(cases, results, conditions)`는 사례 ID와 조건명으로 정렬한다. 응답 파일의 순서는 점수에 영향을 주지 않는다. 조건 목록은 결과를 보기 전에 정한 목록을 전달하며, 응답이 존재하는 조건만 자동 선택하지 않는다.

**정답 파일 `labels.json`**은 아래 형태다. 아래 값은 형식 설명용이며 실제 가격에서 만든 정답이 아니다.

```json
{
  "conditions": ["single_llm", "generic_panel", "specialist_panel"],
  "cases": [
    {
      "id": "SYNTHETIC-EXAMPLE",
      "company_code": "005930",
      "as_of": "2026-10-12T09:00:00+09:00",
      "input_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "targets": {
        "1": {"gold": "UP"},
        "7": {"gold": "NON_UP"},
        "30": {"gold": "UP"}
      }
    }
  ]
}
```

실제 `input_sha256`에는 생성 당시 `contribution.sha(packet)` 값을 넣는다. 문서의 `aaaa…`는 합성 예시다. 정답 파일은 생성 입력과 분리해서 보관한다. 본평가의 전체 7조건은 v2의 `primary_condition_ids`를 사용하고, 위 3조건은 형식 설명을 위한 부분집합이다.

**예측 파일 `predictions.json`**은 `contribution.run_condition()` 결과 객체들의 JSON 배열이다. `run_comparison()`을 사용했다면 반환값의 `results` 배열을 저장한다. 필요한 필드는 다음과 같다. 기존 결과의 나머지 필드는 그대로 보존해도 된다.

```json
[
  {
    "case_id": "SYNTHETIC-EXAMPLE",
    "condition": "single_llm",
    "original_input_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "failure": null,
    "predictions": {
      "1": {"prediction": "UP", "reason": "valid"},
      "7": {"prediction": "INVALID", "reason": "abstained"},
      "30": {"prediction": "INVALID", "reason": "abstained"}
    }
  }
]
```

이 예시에서 빠진 일반 멀티·분야별 멀티 응답도 전체 분모에 남고 `missing_response`로 집계된다. 다음 검사를 거친 뒤 **1/7/30일 각각과 종목별로** 점수를 계산한다.

- 중복 사례 ID, 동일 종목·기준 시각의 별도 ID, 예상하지 않은 조건/사례, 중복 결과를 거절한다.
- 기준 시각은 시간대가 명시된 09:00 KST이며, 두 합의 종목과 1/7/30일 정답을 요구한다. 가격 결측을 정답 INVALID로 대체하지 않는다.
- 결과의 원본 입력 해시가 고정 정답 명세의 입력 해시와 달라지면 거절한다.
- 이미 정규화된 결과에는 세 기간이 모두 있어야 한다. 누락된 기간 키나 남아 있는 14일 키는 계약 오류다. [공통 최종 응답 검사](FINAL_RESPONSE_POLICY_20261016.md)는 원문에서 빠지거나 잘못된 기간을 INVALID로 채워 세 기간을 전달한다.
- 흐름 전체에 `failure`가 기록돼 있으면 유효 방향이나 명시적 보류로 저장된 결과를 거절한다. 실패 원인과 INVALID 상태를 일치시켜야 한다.
- 부분 실패는 `failure=null`, `final_validation.status='partial_failure'`로 기록한다. 이 새 검사 요약이 있으면 실패 기간·오류 사유·전체 상태와 정규화 결과의 일치도 확인한다. 과거 요약 없는 기록은 읽기 호환을 유지한다.

해시 일치는 기록된 입력 버전 일치 검사다. 정답의 진위·역사적 자료 적격성·원문 응답 검사의 완료를 인증하지 않는다. N은 전달받은 고정 정답 명세로 정하며, 이 계산기가 소표본을 자동으로 40건 본평가라고 승인하지 않는다.

## 4. 실행과 검증

```powershell
cd C:\Users\skht0\MAPS
python -B -X utf8 -m benchmarks.score_forecasts --labels outputs/scoring_example/labels.json --results outputs/scoring_example/predictions.json --output outputs/scoring_example/scores.json
python -B -X utf8 -m unittest discover -s tests -p test_score_forecasts.py -v
```

첫 명령은 해당 경로에 입력 파일을 준비한 뒤 사용한다. 출력 파일이 이미 있으면 덮어쓰지 않고 실패한다. JSON 결과에 정답·응답 파일과 채점 코드의 SHA-256을 남긴다. 별도 패키지 설치 없이 Python 표준 라이브러리로 채점한다.

이번 검증에서는 위 `outputs/scoring_example/`에 별도의 **4사례·2조건 합성 입력**을 생성해 실행했다. 기대 응답 8개 중 7개를 전달했고, 빠진 1개가 분모에 유지되는 것을 확인했다. 로컬 결과가 이미 존재하므로 다시 실행할 때는 새 출력 파일명을 사용한다. `outputs/`는 Git 제외이며 실제 시장 정답을 담지 않는다.

구현 검사는 [채점 회귀](../tests/test_score_forecasts.py), All_Agent의 순수 계산과 합성 대조는 [검증 기록](results/scoring_validation_20261016.json)을 따른다. 실제 주가 예측 성능을 측정한 결과와 구분한다.

**기본 실행 범위:** 세 핵심 지표, 유효 응답 Accuracy, 원인별 집계·혼동행렬, 누락을 유지하는 고정 사례 연결, 기간별·종목별 출력. 날짜 블록 신뢰구간·수치상 우위 판정은 아래 통계 옵션으로 실행한다. 가격 정답 생성·원문 응답 재검증·자료 적격성 승인은 수행하지 않으므로 `final_evaluation_eligible`와 `superiority_claim_allowed`는 계속 false다.

## 5. 날짜 블록 신뢰구간과 우위 판정

Python에서는 `score_run(cases, results, conditions, with_statistics=True)`, CLI에서는 **`--statistics`**를 추가한다. 옵션이 없으면 기존 기본 채점만 수행한다. 외부 패키지나 모델 호출은 필요 없다.

통계 옵션은 [v2 규약](../benchmarks/contribution_protocol_v2.json)에 고정한 **20날짜 × 두 종목 40사례**와 S1/M0/M1 세 조건을 요구한다. 날짜 대체·표본 축소·한 종목 제거·주비교 조건 제외는 오류로 거절한다. 사례와 조건을 명세에 남긴 상태에서 실제 응답이 빠진 경우는 기존대로 `INVALID/missing_response`로 채점한다. 전체 7조건도 전달할 수 있으며 주 통계는 두 사전 비교만 계산한다. 기본 지표 모드는 작은 합성 입력에도 계속 사용할 수 있다.

| 설정 | 적용 내용 |
|---|---|
| 주평가 | 7달력일, `specialist_panel-single_llm`과 `specialist_panel-generic_panel` |
| 차이 | MCC·전체 Accuracy·Coverage 각각 왼쪽−오른쪽. 개별 사례 MCC의 평균이 아니라 재표집 전체 혼동행렬에서 계산 |
| 재표집 단위 | 날짜순으로 정렬한 묶음. 같은 날짜의 두 종목·모든 조건을 함께 이동하고 중복 횟수를 유지 |
| 순환 블록 | 시작점을 20날짜 중 균등 복원 추출, 연속 날짜를 이어 20개까지 자름. 끝에서는 첫 날짜로 순환 |
| 길이·반복 | 주 블록 4날짜, 민감도 2/6날짜. 길이마다 10,000회, 시드 20261016으로 RNG를 새로 시작 |
| 짝 유지 | 한 반복의 날짜 인덱스를 두 비교와 세 지표에 공통 적용. 조건마다 별도로 추출하지 않음 |
| 구간 | 정렬된 B개 차이의 `(B−1)×q` 위치를 선형 보간. 97.5%: q=.0125/.9875, 95%: q=.025/.975 |
| NA | 원표본 MCC 불능이면 그 차이·MCC 구간 NA. 재표집 중 하나라도 불능이면 해당 비교의 MCC 구간 전체 NA. 반복 건수·비율 기록, 삭제·0 치환·대체 추출 없음 |

계산 불능이 있어도 정해진 반복 수를 수행하여 NA 발생 건수/비율을 기록한다. 한 비교의 MCC가 NA라고 다른 비교나 Accuracy·Coverage 구간까지 버리지 않는다. **97.5% 보정의 확증 대상은 두 주비교의 MCC**다. Accuracy·Coverage 구간도 출력하지만 별도의 다중 지표 통계 우위나 비열등성을 주장하는 근거로 쓰지 않는다. 1/30일·종목별 결과는 현재 기본 점수만 제공한다.

### 결과 JSON에서 읽을 항목

| 경로 | 의미 |
|---|---|
| `statistics.observed_deltas` | 두 비교의 원표본 MCC·전체 Accuracy·Coverage 차이 |
| `statistics.blocks["4"/"2"/"6"].contrasts[비교명][지표]` | `observed`, `ci_975`, `ci_95`, `na_replicates`, `na_rate`, `na_reasons` |
| `statistics.decisions[비교명].statistical_superiority` | 원표본 MCC가 모두 정의되고 **세 블록 길이 모두** 보정 MCC 구간 하한 > 0 |
| `statistics.decisions[비교명].better_overall_in_cohort` | 위 조건에 ΔMCC≥0.05, 관측 전체 Accuracy·Coverage 차이≥0까지 충족 |
| `statistics.decisions[비교명].checks`, `unmet_requirements` | 각 요건의 충족 여부와 미충족 항목 |
| `statistics.statistical_superiority_over_both` | 두 비교가 모두 통계 조건 충족 |
| `statistics.better_than_both_in_cohort` | 두 비교가 모두 종합 개선 조건 충족 |
| `statistics.dates`, `case_ids_by_date`, `protocol_sha256` | 실제 사용한 날짜·사례 묶음과 규약 버전 |

우위 미충족은 동등성이나 열등성의 입증이 아니다. ΔMCC 0.05는 프로젝트 판단 기준이며 검정력·경제적 성과로 검증된 임계값이 아니다. 입력 자료 적격성과 실제 실행 검수 전에는 수치 조건이 true여도 성능 주장 승인 필드는 false다. 20날짜 소표본과 국면 변화에 대한 한계도 함께 출력한다.

### 검증된 통계 CLI 예시

```powershell
cd C:\Users\skht0\MAPS
python -B -X utf8 -m benchmarks.score_forecasts --labels outputs/statistics_example_20261016/labels.json --results outputs/statistics_example_20261016/predictions.json --output outputs/statistics_example_20261016/scores.json --statistics
python -B -X utf8 -m unittest discover -s tests -p test_forecast_statistics.py -v
```

`statistics_example_20261016`은 고정 날짜·종목 형태를 사용한 **가짜 정답·예측 입력**이다. 날짜 모양이 본평가와 같아도 실제 가격이나 모델 결과가 아니다. 로컬 `outputs/`는 Git 제외이고 이미 저장한 출력은 덮어쓰지 않으므로 재실행 시 새 출력 파일명을 사용한다. 4사례짜리 기존 `scoring_example`은 통계 옵션의 표본 요건을 충족하지 않는다.

검증 코드는 [통계 회귀](../tests/test_forecast_statistics.py), 실행 결과와 코드 해시는 [통계 검증 기록](results/statistics_validation_20261016.json)에 있다. All_Agent의 비순환 블록·퇴화 MCC 0 유지 방식을 가져오지 않고, 이번에 확정한 순환 블록과 NA 전파를 적용했다.

## 6. ARIMA 결과 연결

`benchmarks/contribution.py --conditions arima --calendar 달력.json`이 생성하는 `predictions.json`은 이 채점기의 `--results` 입력으로 바로 사용한다. [ARIMA 학습·차수·달력 규칙과 실행 예시](ARIMA_BASELINE_20261016.md)를 따른다. 기존 CLI의 `results.json`은 실행 메타데이터를 포함한 전체 묶음이며, 그 안 `results` 배열이 `predictions.json`과 같다.

새 `arima_audit`가 있는 결과의 **유효 기간**에는 정답 명세의 날짜 정보가 필요하다.

```json
{
  "base_session": "2025-10-31",
  "targets": {
    "1": {"nominal_date": "2025-11-04", "session": "2025-11-05", "gold": "UP"},
    "7": {"nominal_date": "2025-11-10", "session": "2025-11-10", "gold": "UP"},
    "30": {"nominal_date": "2025-12-03", "session": "2025-12-03", "gold": "UP"}
  }
}
```

이는 **사례 필드의 일부를 보인 합성 예시**다. 기존 `id`, `company_code`, `as_of`, `input_sha256`도 필요하다. 예시의 11월 4일 휴장은 시험용 가정이며 실제 KRX 달력이 아니다. 정답 명세는 예측 생성과 분리한다.

예측의 `base_session`, `nominal_date`, `target_session`이 각각 정답 날짜와 일치해야 한다. 날짜 누락·불일치는 채점 오류로 중단하며, 정답이나 생성 목표일을 사후 변경하지 않는다. 실제 주식 거래정지 등으로 기준이 달라지는 경우 공식 근거와 규약을 검토해야 한다. 실패 행은 날짜를 꾸미지 않고 INVALID로 분모에 남긴다. 기존 메타데이터 없는 합성 ARIMA 행은 호환되지만 새 날짜 검증을 통과한 실험으로 볼 수 없다.

MCC/Accuracy/Coverage 계산과 통계 주비교는 그대로다. 실제 미래 종가·정답 생성과 공식 달력 검수는 이 채점기가 수행하지 않는다.

## 7. 요청·비용 실행기의 결과 연결

[요청·비용 실행기](REQUEST_RUNNER_20261016.md)의 `predictions.json`도 같은 `--results` 형식이다. 상한·비용 미확인으로 호출을 차단해도 조건·사례·세 기간을 삭제하지 않는다. 해당 조건의 `generation_failed`가 INVALID로 분모에 남는다. 전송 전 차단은 실제 API 호출/새 비용 0이며, 이미 전송한 요청의 미확인 과금은 `budget.json`의 예약액에 남긴다. 이 장부와 방향 채점은 별개다.

```powershell
python -B -X utf8 -m benchmarks.score_forecasts --labels outputs/request_runner_examples_20261016/labels.json --results outputs/request_runner_examples_20261016/request_cap/predictions.json --output outputs/request_runner_examples_20261016/request_cap/scores.json
```

위 명령을 실행 확인했고 출력 파일은 이미 있으므로 재실행 시 새 경로를 사용한다. 1합성 사례·S1/M0/M1의 가짜 정답과 모의 응답으로 분모만 검증한 결과이며 실제 예측 성능이 아니다. 통계 옵션의 40사례 요건을 충족하지 않는다.


## 8. 생성된 가격 정답 연결 — 2026-10-17

[가격 정답 생성기](PRICE_LABELS_20261017.md)의 `labels.json`을 기존 `--labels`로 전달한다. CLI와 `score_labels(labels, results)`는 원본 manifest/reference 스냅샷으로 날짜·조정·정답을 재계산해 일치해야 채점한다. `status=blocked`, 일부 사례 삭제, 방향/가격 수정은 점수 생성 전에 거절한다. 정답 준비 오류는 예측 INVALID로 바꾸지 않는다.

직접 `score_run(cases, ...)`를 호출하면 생성 사례의 상태·체크섬·전체 사례 집합을 검사한다. 전체 참조 재계산은 `score_labels`에서 수행한다. 기존 수기 합성 명세도 호환되지만 CLI 결과에 `legacy_diagnostic_only`로 표시한다. 새 생성 파일은 `recomputed`와 합성/공식 자료 선언을 기록하되 출처 진위·역사적 적격성 승인 값은 false다.

ARIMA 날짜 일치 검사는 그대로 적용한다. 공식 정지 근거가 있어 정답 목표일을 이동했더라도 예측 목표일과 다르면 중단한다. [독립 합성 결과](../outputs/price_labels_examples_20261017/run/summary.json)에서 정상 2사례×4조건은 각 기간 N=2로 채점됐고, 자료 누락/분쟁/모호한 기업행동·목표일 불일치는 점수 파일을 생성하지 않았다. 실제 방향 성능 결과가 아니다.
