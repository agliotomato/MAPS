# 1·7·30일 가격 정답 생성 규칙과 실행 방법

2026-10-17 · `maps_price_labels_v1` · [구현](../benchmarks/price_labels.py) · [검사](../tests/test_price_labels.py)

**분리된 원종가·거래일·기업행동 자료에서 UP/NON_UP 정답을 만들고 공통 채점기에 연결했다. 합성 자료 검증 완료이며 실제 40개 입력의 적격성이나 실제 정답 확정을 뜻하지 않는다.** 기존 [v2 가격 정책](../benchmarks/contribution_protocol_v2.json)을 코드로 구체화했다. 새로운 가격 공급자 조회나 모델 호출은 하지 않는다.

## 1. 날짜와 기준 가격

| 항목 | 적용한 규칙 |
|---|---|
| 분석 시점 | 분석일 09:00 KST. UTC 등 다른 표기도 같은 시각이면 허용 |
| 기준 종가 | 분석일보다 앞선 가장 최근 **거래정지가 아닌 예정 거래일**의 검증된 원종가 |
| 명목 목표일 | 분석일의 한국 날짜 + 1·7·30 **달력일** |
| 예정 목표일 | 명목 목표일 이상인 첫 KRX 예정 거래일. 주말·휴장은 제공된 달력으로 판단 |
| 실제 목표일 | 예정 목표일의 종가. 공식 근거로 확인된 거래정지일만 건너뛰어 재개 세션으로 이동 |
| 저장 정보 | `base_session`, `nominal_date`, `scheduled_session`, `session`, 휴장/정지 지연일 수, 건너뛴 세션과 정지 근거 ID |

거래정지 구간은 `start_session` 포함, `resumption_session` 제외다. 시작·재개일과 출처/버전이 필요하며 재개일이 불명확하거나 달력 밖이면 차단한다. 기준일 직전이 정지일이면 공식 근거가 있는 해당 구간만 뒤로 건너뛴다. **가격 행 누락을 휴장·거래정지로 간주해 더 오래된 기준 종가나 더 늦은 목표 종가를 선택하지 않는다.** 정지일에 종가 행이 함께 들어오면 모순으로 차단한다.

달력은 검사 범위의 모든 예정 거래일을 포함한다고 검수된 목록이어야 한다. 평일을 자동으로 거래일로 만들지 않는다. 분석일도 달력에 있어야 하며, 기준일부터 실제 30일 목표일까지 달력·기업행동·거래 상태 검수 범위가 모두 이어져야 한다.

## 2. 기업행동과 방향 판정

**KRW 원종가(`raw_close`)만 입력한다.** 이미 수정된 종가나 총수익률 계열을 입력해 다시 조정하지 않는다. 공식 KRX 종가와 공식 기업행동 기록을 기준으로 하며 기존 Naver/Yahoo/저장 가격의 숫자 일치만으로 검증 완료 처리하지 않는다.

기준 세션을 B, 목표 세션을 T라 할 때 적용 대상은 **B < 효력 세션 ≤ T**다. 기준일 당일 원종가에는 그날의 기업행동이 이미 반영됐다고 보고 다시 적용하지 않는다. `effective_session`은 공시 발표일·주주명부 기준일이 아니라 **새 주식 단위가 가격에 적용되는 첫 거래 세션**이다. 이 날짜를 확인하지 못하면 검수 미완료로 둔다.

```text
R = 적용 대상 기업행동의 (신주 수 / 구주 수)를 모두 곱한 값
조정 기준 종가 = 기준 원종가 / R
조정 목표 종가 = 목표 원종가
가격 수익률 = 조정 목표 종가 / 조정 기준 종가 - 1
UP = 조정 목표 종가 > 조정 기준 종가
NON_UP = 같거나 낮음
```

| 사건 | 처리 |
|---|---|
| 액면분할 `split` | 확인된 신주/구주 비율 > 1 |
| 병합 `reverse_split` | 확인된 신주/구주 비율 < 1 |
| 무상증자 `bonus_issue`, 주식배당 `stock_dividend` | 기존 주주에게 동일 비율로 배정되는 단순 주식 수 변화만 지원. 신주/구주 비율 > 1 |
| 현금배당 `cash_dividend` | 금액을 더하거나 가격에 배당 조정하지 않음. 제외한 사건 ID는 저장 |
| 유상증자·합병·분할 등 | 자동 추정하지 않고 차단. 명확한 새 정책과 자료 검토가 먼저 필요 |
| 사건은 있지만 조정 비율 누락/역전/0 | 차단 |

단순 분할 1주→2주, 원종가 100→51이면 조정 기준 50과 목표 51을 비교해 **UP, +2%**다. 원종가만 비교한 -49%를 방향 정답으로 사용하지 않는다. 현금배당락으로 100→99가 됐다면 배당 현금은 더하지 않아 **NON_UP**이다. 이번 평가는 주식 수 조정 가격 변화이며 총수익률·실현 매매수익률이 아니다.

가격과 주식 수는 **십진 문자열 또는 정수**로 받는다. 부동소수점·bool·0·음수·NaN·Infinity는 거부한다. `Decimal`로 읽고 `Fraction`으로 정확히 계산해 3:1 등 나눗셈의 반복 소수도 반올림 없이 비교한다. 조정 가격·배율·수익률은 `{"numerator":"...","denominator":"..."}`로 저장한다. 표시용 반올림이나 중립 허용 구간을 방향 판정에 넣지 않는다.

## 3. 결측은 모델 실패와 구분한다

- 기준/목표 가격 누락, 미검수·분쟁 상태, 검수 범위 부족, 기업행동 근거 부족은 **정답 준비 오류**다.
- 선형 보간·전일 값 채우기·공급자 교체·NON_UP/INVALID 정답 대체를 하지 않는다.
- 한 사례라도 실패하면 전체 정답 파일은 `status=blocked`다. 모든 고정 사례 ID를 유지하며 실패 사례에 `label_status=blocked`, 빈 `targets`, 오류를 남긴다. 준비된 다른 사례가 있어도 해당 묶음을 채점하지 않는다.
- 모델 보류·생성 실패는 기존 규칙대로 예측 INVALID이며 N에 남는다. 정답 준비 실패를 모델 Accuracy/Coverage 실패로 계산하지 않는다.
- 형식 자체가 깨진 manifest/JSON(중복 키 포함)은 생성 전 거절한다. 유효한 manifest의 자료 오류는 차단 결과 파일로 보존한다. 사례당 최초 차단 원인을 기록하며, 모든 오류를 한 번에 수집하는 기능은 아니다.

## 4. 입력과 출력 계약

두 파일을 분리해 사용한다. 실제 입력 패킷과 해시는 예측 전에 고정한다.

| 파일 | 내용 |
|---|---|
| `manifest.json` | `conditions` 배열과 `cases` 배열. 사례는 `id`, `company_code`, `as_of`, `input_sha256` 네 필드만 포함. 해시는 공통 패킷의 `contribution.sha(packet)` 값 |
| `reference.json` | `version=maps_price_reference_v1`, `data_kind=synthetic` 또는 `official_krx`, `companies`에 종목별 자료 |
| 생성된 `labels.json` | 원본 manifest/reference 스냅샷, 해시, 사례별 기준·목표·조정 계산·정답, 전체 ready/blocked 상태와 오류 |

종목별 자료는 다음 여섯 필드를 사용한다. 검사에 필요한 구조를 고정했으며 알 수 없는 필드는 거절한다.

| 필드 | 내용 |
|---|---|
| `currency`, `price_basis` | 각각 `KRW`, `raw_close` |
| `calendar` | `coverage_start`, `coverage_end`, 정렬·중복 없는 `sessions`, 검수 메타데이터 |
| `closes` | `{session, close, status, source_ref, version_ref}` 배열. 필요한 기준·목표 세션 값은 필수. 중간 모든 가격을 정답 계산에 쓰지는 않음 |
| `actions` | 검수 범위·메타데이터와 `events`. 사건이 없어도 검수한 범위와 빈 배열을 명시 |
| `trading_status` | 검수 범위·메타데이터와 거래정지 `events`. 정지가 없어도 같은 명시 필요 |

검수 메타데이터는 `status`, `source_ref`, `version_ref`다. 사용되는 자료는 `status=verified`와 비어 있지 않은 출처/버전이 필요하다. 미검수·누락·불일치에는 `pending`, `missing`, `disputed` 등을 남기면 차단된다. 코드의 `verified` 확인은 **입력 선언의 검사**다. 공식 문서를 실제로 읽었다거나 사람 검수를 끝냈다고 인증하지 않는다. 합성 fixture의 verified도 합성 자료 계약의 선언일 뿐이다.

기업행동 사건은 `{id, type, effective_session, status, source_ref, version_ref}`에 주식 수 변화라면 `new_shares`, `old_shares`를 추가한다. 현금배당 사건에는 주식 수 비율을 넣지 않는다. 거래정지는 `{id, start_session, resumption_session, status, source_ref, version_ref}`다. 중복 사건 ID·중복 종가·겹치는 정지 구간·범위 밖 사건은 거절한다. 현재 계약은 선언한 달력/검수 범위 안에 사건 시작과 재개/효력일이 모두 있는 유한 구간을 받는다.

**정답 참조 자료는 사후 검수 자료를 포함할 수 있으므로 모델 패킷이나 ARIMA의 당시 달력에 전달하지 않는다.** 가격 입력의 과거 시점별 수정 근거를 재구성하는 기능은 별도 작업이다. 해시 일치는 전달된 패킷이 같다는 뜻이지 그 가격의 당시 적격성 증명이 아니다.

완전한 합성 입력은 [검사 fixture](../tests/test_price_labels.py)의 `fixture()`와 [독립 실행 입력](../outputs/price_labels_examples_20261017/run/success/reference.json)에서 확인한다.

## 5. 공통 채점 연결과 실행

`score_forecasts` CLI와 `score_labels(labels, results)`는 새 정답 파일을 보존된 원본 참조 자료로 **재계산해 대조**한다. blocked 파일·수정된 방향/가격/메타데이터·일부 사례 삭제는 거절한다. 기존 `score_run(cases, ...)` 직접 호출도 생성 사례의 체크섬과 전체 사례 집합을 검사한다. 참조 자료 전체 재계산이 필요한 새 파이프라인은 `score_labels`를 사용한다.

기존 수기 합성 `{conditions,cases}`는 과거 검증과의 호환을 위해 유지하고 `legacy_diagnostic_only`로 표시한다. 새 생성 사례에서 상위 스냅샷을 제거해 수기 형식인 것처럼 전달하면 거절한다. 해시/재계산은 실수·불일치 검출이지 고의 변조 방지나 공식 자료 인증이 아니다.

ARIMA 유효 응답의 기준일·명목 목표일·실제 목표일 대조도 유지한다. 거래정지로 정답이 11월 7일로 이동했는데 예측은 11월 5일 값이라면 채점을 중단한다. 이미 생성한 전망을 다른 날짜 전망으로 재해석하지 않는다. 그러한 사례의 본평가 가능 여부는 실행 전 자료/달력 일치 검수와 규약에 따라 해결해야 한다.

다음 명령은 실행 확인했다. 기존 출력이 있으므로 재실행할 때 **새 파일 경로**를 지정한다.

```powershell
cd C:\Users\skht0\MAPS
python -B -X utf8 -m benchmarks.price_labels --manifest outputs/price_labels_examples_20261017/run/manifest.json --reference outputs/price_labels_examples_20261017/run/success/reference.json --output outputs/price_labels_examples_20261017/run/success/labels.json
python -B -X utf8 -m benchmarks.score_forecasts --labels outputs/price_labels_examples_20261017/run/success/labels.json --results outputs/price_labels_examples_20261017/run/predictions.json --output outputs/price_labels_examples_20261017/run/success/scores.json
python -B -X utf8 -m unittest discover -s tests -v
```

생성기 종료 코드 0은 정답 구조 준비 완료, 1은 자료 문제로 차단 결과를 저장했거나 입력/출력 오류가 난 경우다. 파일의 상태·오류와 로그를 함께 확인한다. 채점 실패 시 점수 파일을 만들지 않는다. 출력은 덮어쓰지 않으며 기존 실험 원문도 수정하지 않는다. `ready`여도 `final_evaluation_eligible=false`, `provenance_authenticated=false`를 유지한다.

## 6. 검증 결과

**새 검사 16개를 포함해 전체 134개 통과, 실패 0**. [검증 JSON](results/price_labels_validation_20261017.json), [전체 로그](../outputs/price_labels_regression_20261017.log).

- 휴장·주말·달력 범위 부족, 기준/목표 행 누락, 분쟁·비정상 가격, 단순 분할·병합·복수 사건·경계일·현금배당 제외·정밀 소수 비교를 확인했다.
- 근거 있는 정지의 기준/목표 이동, 근거/재개일 부족 및 정지일 종가 모순의 차단을 확인했다.
- 전체 표본 보존, 정답 변조/일부 삭제 거절, 순서와 무관한 사례 연결, ARIMA 날짜 일치, 모델 입력의 미래 정답 차단을 확인했다.
- 기존 MCC/Accuracy/Coverage와 통계·응답·요청 상한 회귀를 함께 통과했다.

독립 CLI는 **합성 2사례 × 4조건(hold/always_up/momentum_20/ARIMA) = 8개 워크플로**, 24개 기간별 예측을 생성했다. ARIMA도 모형 대체 없이 각 9후보를 실제 수치 적합했고 두 사례 모두 (1,1,0)을 선택했다. 서로 비례한 합성 가격 창이므로 독립적인 시장 사례의 증거가 아니다. 같은 합성 예측을 아래 참조 변형 검사에 재사용했다.

| 참조 시나리오 | 정답 준비 | 공통 채점 | 보존 사례 |
|---|---|---|---:|
| 정상 | ready | 완료, 각 기간·조건 N=2 | 2/2 |
| 목표 종가 누락 | blocked | 차단, 점수 없음 | 2/2 |
| 기준 종가 불일치 | blocked | 차단, 점수 없음 | 2/2 |
| 거래정지로 목표 이동 | ready | ARIMA 목표일 불일치로 차단 | 2/2 |
| 불명확한 유상증자 | blocked | 차단, 점수 없음 | 2/2 |

실제 외부 모델 호출 **0회**, 추가 API 비용 **$0**, 실제 시장 자료 수집 **0회**, 실제 예측 결과 재사용 **0회**, 사람 성능 검수 **0회**다. 정상 합성 채점의 점수는 계산 연결 검증이며 주가 예측 성능 보고가 아니다. 실제 평가 입력은 계속 **0/40 적격**, 120개 실제 기간 정답은 미확정이다.
