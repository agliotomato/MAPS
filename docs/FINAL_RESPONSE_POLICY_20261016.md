# 공통 최종 응답·부분 실패·재시도 규칙

기준일: **2026-10-16** · 정책 버전: **`maps_final_response_v1`**

**완성된 JSON의 기간별 오류는 해당 기간에만 적용한다. 응답 전체를 신뢰할 수 없거나 필수 초기 분석 단계가 실패하면 세 기간 모두 실패로 기록한다. 자동 재시도는 기존 v2대로 0회다.**

적용 범위는 [고정 입력 비교 어댑터](../benchmarks/contribution.py)의 단일 분석(S1), 일반 멀티(M0), 분야별 멀티(M1), 기존 진단 조건과 계산형 기준선이다. 운영 `main.py`와 각 수집 도구의 별도 재시도 설정을 변경한 것은 아니다. 본평가의 실제 입력·유료 실행 준비는 여전히 별도다.

## 1. 무엇을 유효한 최종 응답으로 보는가

| 단계 | 통과 기준 | 실패 처리 |
|---|---|---|
| 생성 완료 | 객체 응답, `finish_reason='stop'`, 거절 없음, 비어 있지 않은 문자열 `content` | 세 기간 `generation_failed` |
| 전체 JSON | 최상위는 `predictions` 하나, 값은 객체. 기간 키는 1/7/30만 허용 | 세 기간 `malformed_report` |
| JSON 해석 | 중복 키·NaN/Infinity 상수·코드 블록·깨진 JSON을 허용하지 않음 | 세 기간 `malformed_report`. 자동 보정/일부 문자열 추출 없음 |
| 기간별 구조 | 필수 필드·자료형·방향 라벨이 맞고 추가 필드가 없음 | 해당 기간 `malformed_report` |
| 본문·인용 | 의미 없는 자리표시자가 없고 원자료 ID가 입력에 존재. 방향 판단에는 원자료 ID 필요 | 해당 기간 `validation_failed` |
| 채택 가설 | 실제 존재하는 동일 기간·동일 방향의 분석이며 그 주근거 ID가 연결됨 | 해당 기간 `validation_failed` |
| 기존 근거 검사 | 회사/재무 귀속·가격 관측 창·반대 조건·임의 가격 임계값·경제 근거·제외된 분석 등의 기존 검사 통과 | 해당 기간 `validation_failed` |

각 기간은 `direction`, `source_ids`, `selected_hypotheses`, `observation`, `hypothesis`, `counter_condition`, `limitations`를 갖는다. 방향은 **UP/NON_UP/ABSTAIN**만 허용한다. `Neutral`, 대소문자가 다른 라벨, 숫자 등을 임의로 변환하지 않는다. 본문 네 필드는 공백이나 `/`, `없음`, `null` 같은 자리표시자를 허용하지 않는다.

ABSTAIN도 형식과 본문·인용 검사를 거친다. 제대로 작성한 보류는 `INVALID/abstained`이고, 보류라고 쓰면서 형식이나 근거 검사를 어긴 응답은 해당 실패 사유로 기록한다. 검사 실패를 보류로 바꾸지 않는다.

### 허용하는 인용 정리

기존 인용 연결 동작은 유지한다. 같은 ID의 중복을 제거하고, 모델이 명시적으로 채택한 가설의 주근거 ID를 `source_ids`에 연결할 수 있다. **방향·본문·가설을 새로 생성하거나 고치지 않는다.** 변경 전후는 `binding_adjustments`에 기록하고 모델 원문은 `raw_final`에 보존한다. JSON 객체의 중복 키를 허용한다는 뜻은 아니다.

이 검사는 코드로 확인 가능한 구조와 정해 둔 표현·근거 조건을 검사한다. 통과했다고 사실 정확성, 인과 추론의 타당성이나 주가 예측력을 인증하지 않는다.

## 2. 부분 실패의 경계

| 상황 | 1일 | 7일 | 30일 | 실행 상태 |
|---|---|---|---|---|
| 세 기간 모두 정상 방향 | 유지 | 유지 | 유지 | `complete` |
| 7일만 정상적인 판단 보류 | 유지 | `INVALID/abstained` | 유지 | `complete` |
| 7일 필드 누락·형식 오류 | 유지 | `INVALID/malformed_report` | 유지 | `partial_failure` |
| 7일의 출처·가설·근거 검사 실패 | 유지 | `INVALID/validation_failed` | 유지 | `partial_failure` |
| JSON 전체 오류·알 수 없는 14일 키·중복 JSON 키 | 실패 | 실패 | 실패 | `failed` |
| 잘린 응답·거절·호출 오류 | 실패 | 실패 | 실패 | `failed` |
| 필수 초기 분석의 호출·형식·인용 연결 실패 | 실패 | 실패 | 실패 | `failed` |

초기 분석 실패 시 성공한 분석과 호출 이력은 보존하지만 남은 단계와 최종 통합은 호출하지 않는다. 4인 패널을 임의로 3인 패널로 바꾸면 비교 조건이 달라지기 때문이다. 초기 분석의 구조·인용은 정상이지만 기존 의미 검사에서 검토 대상이 된 가설은 기존처럼 `excluded_hypotheses`로 전달하고 최종 채택을 거절한다.

계산형 기준선도 기간별로 실패를 분리한다. 이력 부족·계산 예외는 `generation_failed`, 비유한 수익률이나 방향과 수치의 불일치는 `validation_failed`다. 수익률 0은 NON_UP이다. `always_up`·`momentum_20`처럼 방향만 출력하는 조건에 수익률을 만들어 넣지 않으며, 계산형 기준선에 LLM 설명문을 만들어 붙이지 않는다.

잘못된 입력 자료 묶음, 알 수 없는 조건, 지원하지 않는 정책 버전, 재시도 설정 위반은 호출 전에 오류로 거절한다. 이는 모델 응답 실패가 아니라 평가 준비 문제이며, 잘못된 입력으로 평가를 계속하지 않는다.

## 3. 재시도·재실행·비용 기록

| 항목 | 고정 규칙 |
|---|---|
| 자동 재시도 | **0회**, 필요한 단계당 콜백 최대 1회 |
| 선택할 답 | 첫 시도만 사용. 여러 답 중 더 유리한 답 선택 금지 |
| 오류 수정 요청 | 형식 수정 프롬프트, 토큰 상한 증가, 후속 기간만 재생성 없음 |
| 실패 이후 단계 | 초기 분석 실패 시 중단. 최종 응답은 검사 후 종료 |
| 수동 재실행 | 기존 실패를 덮어쓰지 않음. 정책 변경은 추론 전 별도 버전·실행 기록으로 관리 |
| 하위 전송 재시도 | `maps_request_runner_v1`은 SDK/HTTP 재시도 0회·리디렉션 차단을 모의 검증했다. 알려진 실행기의 전송 기록이 있으면 `transport_retries_verified=true`, 임의 콜백은 계속 false |
| 비용 | 실패 호출의 알려진 사용량/비용도 유지. 사용량·비용을 받지 못했으면 모르는 값으로 남기고 0으로 채우지 않음 |
| 원문·재사용 | 반환된 응답과 중단된 최종 내용도 보존. 어댑터의 자동 재사용/이어 실행은 없음. 외부 콜백이 선언한 재사용은 새 호출과 분리해 기록 |

코드에서 `generation.retries != 0`과 지원하지 않는 최종 정책 버전을 호출 전에 거절한다. [요청·비용 실행기](REQUEST_RUNNER_20261016.md)는 SDK/HTTP 재시도 차단·전송 전 비용 예약·미확인 비용 유지·후속 차단을 구현하고 모의 HTTP로 검증했다. 실제 공유 비용 원장·모델/단가·입력 검수와 유료 실행은 별도다.

## 4. 결과에서 확인할 필드

| 필드 | 의미 |
|---|---|
| `predictions` | 항상 1/7/30 세 기간의 최종 라벨·사유. 채점기는 이 값을 사용 |
| `final` | 검사를 통과한 방향·보류 행만 포함. 부분 실패면 세 행이 모두 있지 않을 수 있음 |
| `final_validation` | 정책 버전, `complete/partial_failure/failed`, 실패 기간, 기간별 오류 |
| `failure` | 전체 실행 또는 세 기간 모두 실패할 때만 오류 값. 부분 실패는 null이며 위 상태로 구분 |
| `raw_final` | 반환받은 최종 내용. 잘린 문자열도 보존하며 점수에는 사용하지 않음 |
| `calls` | 단계·`attempt=1`·요청/입력 해시·반환 응답·종료 사유·시간·검사 결과 |
| `calls[].state` | 전송 완료/실패 상태. `success`라도 내용 검사는 실패할 수 있으므로 `validation`과 함께 확인 |
| `binding_adjustments` | 인용 정리의 변경 전후 |
| `retry_policy`, `protocol_sha256` | 사용한 재시도 규칙과 규약 파일 버전 |

새 결과의 `final_validation`과 정규화 라벨·사유·`failure`가 모순되면 채점기가 거절한다. 과거의 정규화 기록에는 이 필드가 없을 수 있어 기존 읽기 호환은 유지한다. 과거 `generation_or_validation_failed`도 그대로 읽되, 새 어댑터는 확인한 실패 유형을 구분한다. 과거 원문·점수를 새 규칙으로 덮어쓰지 않는다.

## 5. 검증과 재개 경로

검사: [최종 응답 회귀](../tests/test_final_response.py), 채점 연결: [채점기](../benchmarks/score_forecasts.py), 실행 규약: [v2](../benchmarks/contribution_protocol_v2.json).

**전체 95개 회귀 통과**에 신규 최종 응답 검사 11개가 포함된다. 정상 모의 CLI는 기존 진단 10조건·20모의 콜백에서 전체/부분 실패 0이었다. 별도 합성 사례에서는 S1/M0/M1에 같은 7일 오류를 주입해 세 조건 모두 1·30일 정상 응답과 기간별 분모가 유지되는 것을 채점 CLI까지 확인했다. 이는 오류 처리 검증이며 실제 예측 성능이 아니다. [검증 기록·해시](results/final_response_validation_20261016.json).

```powershell
cd C:\Users\skht0\MAPS
python -B -X utf8 -m unittest discover -s tests -p test_final_response.py -v
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 benchmarks/contribution.py --input benchmarks/contribution_fixture.json --output outputs/final_response_mock_20261016
```

마지막 명령은 외부 호출이 없는 모의 비교다. 출력 폴더는 이미 있으면 거절하므로 재실행할 때 새 경로를 사용한다. [채점기 사용법](EVALUATION_SCORING.md)과 [현재 작업 인계](EVALUATION_HANDOFF_20261016.md)를 함께 확인한다. ARIMA·요청 상한·전송 재시도 차단은 후속 구현했고, 실제 평가 전에는 가격 정답·자료 적격성·최종 모델/단가·공유 비용 원장을 확인해야 한다.
