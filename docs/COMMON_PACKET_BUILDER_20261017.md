# 승인 자료 기반 공통 패킷 생성기

2026-10-17. 승인 명세를 먼저 검증하고, 승인된 JSON 바이트만 적재하는 [생성기](../benchmarks/build_packets.py)를 구현했다. **한 사례라도 미확인·변조·불일치가 있으면 전체40사례를 남긴 검수 기록만 저장하고 패킷은0개 출력한다.** 실제 자료 승인과 실행 허용은 자동으로 부여하지 않는다. **신규16개 포함 전체183개 검사 통과**,실패0이다.

[합성 실행 결과](../outputs/common_packet_builder_20261017_v1/examples/summary_verified.json), [검증JSON](results/common_packet_builder_validation_20261017.json), [전용 검사](../tests/test_build_packets.py).

## 1. 생성 흐름

| 단계 | 확인하는 것 | 실패 시 |
|---|---|---|
| 고정 대상 | 현재v2규약 해시·40사례ID·2종목·20날짜·09시 기준 | 사례 삭제/교체 없이 전체 차단 |
| 승인 사전 검사 | 입력 명세 해시,자료별 검수 항목·근거 참조·검수자·검수시각 | **본문 읽기0회**,검수 기록만 출력 |
| 자료 적재 | 지정 폴더 내부의 JSON,파일 SHA-256,중복 키·비유한 수치 없음 | 승인 후 바뀐 파일도 차단 |
| 공통 입력 검사 | 시간 범위·부모 연결·가격252행·달력·공유 출처 일치 | 앞서 통과한 사례도 내보내지 않음 |
| 고정·출력 | 패킷·전체/역할별 모델 입력·달력 해시,정답용 신원 명세 | 모든 검증 이후 새 폴더로 묶어 공개.기존 폴더는 덮어쓰지 않음 |

생성기는 [시간 범위 계약](PACKET_PUBLICATION_TIME_20261017.md), `contribution.validate_packet`, `model_packet`, `arima.prepare/target`, `price_labels.validate_manifest`를 재사용한다. ARIMA는252행 정합성과1·7·30일 목표 **달력 범위**만 검사하며 적합·예측·미래 종가 조회를 하지 않는다.

## 2. 입력 명세와 승인 기록

CLI는 입력 명세·승인 기록·자료 폴더를 분리한다. 완전한 예시는 [합성 입력 명세](../outputs/common_packet_builder_20261017_v1/examples/source_manifest.json), [합성 승인 기록](../outputs/common_packet_builder_20261017_v1/examples/approvals.json)에 있다. 예시의 검수자와 근거는 모두 합성이며 사람 승인으로 사용할 수 없다.

입력 명세는 다음 구조다.

```text
version: maps_packet_build_v1
protocol_sha256: 현재 v2규약 객체의 canonical JSON SHA-256
scope: synthetic 또는 historical
cases[40]:
  id: MAPS-V2-YYYYMMDD-종목코드
  company_code, as_of
  evidence[]: 공통 출처 필드 + 시간 범위 필드 + payload_ref
  calendar: source_ref, version_ref, available_at, payload_ref
```

`payload`를 입력 명세에 직접 넣지 않는다. 대신 `payload_ref={"path":"상대경로.json","sha256":"파일 바이트 SHA-256"}`로 연결한다. 승인된 문서/요약은 **JSON 문자열**, 가격은 기존 가격 payload 객체, 달력은 `maps_calendar_v1` 객체로 저장한다. 문자열을 요약하거나 HTML/CSV를 자동 변환하지 않는다. 상대경로가 자료 폴더 밖으로 나가면 읽지 않는다.

승인 기록은 `maps_packet_approvals_v1`이며 입력 명세 전체 해시와 동일한 `scope`를 요구한다. `reviews`는 검수 대상 객체의 canonical SHA-256을 키로 사용한다. 각 기록에는 `status="approved"`, `reviewer`,시간대가 있는 `reviewed_at`,아래 항목별 비어 있지 않은 근거 참조 목록이 필요하다.

| 검수 대상 | 필수 checks |
|---|---|
| 전체 입력 명세 | `source_selection`, `exposure_policy` |
| 문서·요약 | `content`, `availability`, `historical_version` |
| 가격 | 위3개 + `price_adjustment`, `corporate_actions` |
| 달력 | `availability`, `historical_version`, `sessions` |

자료 검수 대상은 출처 객체에서 역할 배치용 `id`, `role`, `parents`만 제외한 객체다. **본문 해시·공개 범위·원 시간대·출처·판본 근거가 모두 승인에 묶인다.** 역할 배치와 부모 연결은 전체 명세 승인에 묶인다. 같은 문서를 뉴스/반도체 역할에 배치해도 동일한 자료 검수 기록을 재사용할 수 있다. 검수시각을 역사적 공개시각으로 대체하지 않는다.

`status`만 바꾸는 것으로 누락된 판본 근거·항목별 검수 참조가 생기지 않는다. 명세 수정 후 예전 승인을 사용하면 거부한다. 검수자가 당시 공개/정정 판본·내용·가격 조정·기업행동 범위 등을 확인한 **선언의 정합성**을 검사하는 것이며,검수자의 신원·서명·근거 문서의 진위를 자동 인증하는 시스템은 아니다.

## 3. 내용과 모델 입력의 경계

- 모든 사례에 네 역할과 원 가격 출처1개가 필요하다. 가격은 정확히252행,직전 세션까지의 값이며 승인된 달력의 직전252세션과 맞아야 한다. 누락 행 채움·잘못된 거래일 이동·가격 조정 계산은 하지 않는다.
- 날짜·분 단위 범위와 원 시간대를 그대로 보존한다. 자료 시각·판본·근거가 없으면 승인 전에 차단하며,승인 기록이 있어도 시점/가격/달력이 모순되면 차단한다.
- 한 사례의 같은 `origin`은 같은 본문·시간·판본·원출처·부모 원출처를 가져야 한다. 역할 복사본의 문구가 달라지면 차단한다. 독립 근거로 중복 집계하지 않는다.
- 검수자·검수시각·노출 검토 의견은 모델 패킷에 넣지 않는다. 모델에는 기존 계약의 출처/시간/내용과 중립적 제한 코드만 들어간다.
- 현재 주평가7조건의 가격과 텍스트 근거를 지원한다. `news/disclosure/economy/technology/derived`는 문자열,`price`는 가격 객체다. 진단용 `engine_signal/event_outcome`의 별도 수치 적재는 지원하지 않으며 자동으로 바꾸지 않는다.
- 정답·사후 감사값을 임의의 구조 필드로 추가하면 거부한다. **자유 텍스트 안의 사후 정보까지 기계적으로 식별하는 것은 아니므로 내용·판본 사람 검수는 필수**다.
- 가격 행과 ARIMA 달력의 공개시각은 기존 정확한 시각 계약을 유지한다. 실제 근거가 날짜/분 단위만 있으면 별도 계약 확장이 필요하며 장 마감·수집시각을 대신 부여하지 않는다.

## 4. 출력과 실행 방법

| 출력 | 내용 |
|---|---|
| `audit.json` | 상태·40사례·차단 이유·승인/명세/규약 해시·읽은 파일 참조·패킷/달력/전체 및 역할별 입력 해시 |
| `packets.json` | 전체40개 공통 패킷 배열. 모든 사례가 통과했을 때만 생성 |
| `calendars.json` | 사례ID→달력 객체. 요청 실행기의 `--calendars` 형식 |
| `manifest.json` | 고정7조건·사례 신원·입력 해시. 정답 생성기에 전달할 형식이며 정답값은 없음 |

정상은 종료코드0,검수/자료 차단은1이다. 잘못된 최상위JSON 문법이나 이미 있는 출력 경로는 예외로 거부한다. 저장 중 실패하면 임시 폴더를 정리하고 최종 출력 폴더를 공개하지 않는다. 별도 `--force`,승인 생성,실행 허용 옵션은 없다.

확인한 생성 명령이다. 아래 출력 폴더는 이미 있으므로 재현할 때는 **새 경로**를 사용한다.

```powershell
cd C:\Users\skht0\MAPS
python -B -X utf8 -m benchmarks.build_packets --manifest outputs/common_packet_builder_20261017_v1/examples/source_manifest.json --approvals outputs/common_packet_builder_20261017_v1/examples/approvals.json --data-root outputs/common_packet_builder_20261017_v1/examples/data --output outputs/common_packet_builder_20261017_v1/examples/ready
python -B -X utf8 -m unittest discover -s tests -p test_build_packets.py -v
python -B -X utf8 -m unittest discover -s tests -v
```

세 CLI 대조와 모의 실행의 재현 스크립트는 [run_examples.py](../outputs/common_packet_builder_20261017_v1/run_examples.py)다. 인자로 **새 출력 폴더**를 주며,기존 Python환경·저장소 테스트 helper를 사용한다. 새 의존성은 없다.

## 5. 합성 검증과 남은 일

| 대조 | 결과 |
|---|---|
| 정상 합성 자료 | 45파일(가격40·달력2·문서3)에서40패킷 생성,가격40×252행 검증. 네 출력 파일 저장 |
| 마지막 사례 승인 대기 | 본문 읽기0·패킷0,40사례를 남긴 audit만 저장 |
| 마지막 가격 해시 불일치 | 45회 파일 읽기 후 전체 차단. 앞서 검증한39사례도 출력하지 않음 |
| 현재 실제 검수 명세의 직접 전환 | 원래 검수 형식을 실행 입력으로 받아들이지 않음. 실제 본문 읽기0·패킷0·40사례 보존 |
| 생성 패킷→S1/M0/M1 | 합성1사례·3조건·모의 콜백11회,동일한 최종 공통 입력 확인 |
| 모의 응답 의미 | 형식 검사9/9통과,방향 유효 응답0/9·판단 보류9/9. 실제 예측 성능 결과 아님 |

초기 예시 요약의 `valid_horizon_predictions=9`는 형식 통과를 방향 유효 응답처럼 읽을 수 있어 [검증한 요약](../outputs/common_packet_builder_20261017_v1/examples/summary_verified.json)으로 구분했다. 기존 요약·응답 원문은 보존하고 형식9·방향0·보류9임을 명시했다.

**실제 자료 패킷0·적격0/40·실행 차단 유지.** `ready`는 승인 선언과 데이터 구조 검증을 통과했다는 뜻이다. 출력에도 `execution_enabled=false`, `eligible_packets=0`, `provenance_authenticated=false`를 유지하며 모델/비용/평가 게이트를 변경하지 않는다. 합성 출력에는 `SYNTHETIC_ONLY`도 붙인다.

후속 [실제40개 파일·해시·승인 근거 대응표](COMMON_PACKET_SOURCE_MAP_20261017.md)를 작성했다. 문서13·가격40·달력40의 정규화 예정 경로를 연결했으나 실제 파일0/93·승인0/94다. 다음은 문서13개 사람 검수용 체크시트 준비다. 실제 생성에는 당시 판본·공개시각 근거,13문서 내용 사람 검수,가격 조정/기업행동 범위,달력·노출 정책 승인이 필요하다. 승인 전에 실제 본문을 적재하거나 합성 승인 기록을 재사용하지 않는다.

02-06 지급일 표기 이유·남은 보상 교부명세·73주 취득일/정산 방식·삼성전자 배당락4건은 공식 자료 대기를 유지한다. ARIMA 개발 안정성·실제 모델/단가·공유 비용 원장도 별도 대기다. 완료한252일 수치·기업행동 검사를 새 문제 없이 반복하지 않는다.
