# 실제 40개 평가 입력 — 파일·해시·승인 근거 대응표

2026-10-17. **40개 사례의 파일·해시·검수 근거 연결을 완료했다. 정규화 본문 파일 생성과 실제 자료 승인은 대기다.** 기존 문서 선택 85건과 역할 배치 170건을 유지했고, 없는 파일·당시 판본·공개시각을 추정해서 채우지 않았다.

[전체 대응표 JSON](results/packet_source_crosswalk_20261017.json) · [검증 결과](results/packet_source_crosswalk_validation_20261017.json) · [재현 스크립트](../scripts/map_packet_sources_20261017.py) · [생성기 계약](COMMON_PACKET_BUILDER_20261017.md)

## 완료한 범위

| 구분 | 결과 | 의미 |
|---|---:|---|
| 고정 평가 입력 | 40/40 연결 | 20날짜 × 삼성전자·SK하이닉스, 09:00 KST |
| 문서 선택 / 역할 배치 | 85건 / 170건 | 시장40·경제40·뉴스45·반도체45. 같은 문서 역할 복사는 독립 자료가 아님 |
| 정규화 파일 계획 | 문서13 + 가격40 + 달력40 = 93개 | **현재 존재0/93**, 생성할 경로만 지정 |
| 승인 대상 계획 | 자료93 + 전체 명세1 = 94개 | **승인0/94**. 사례 수는 여전히40 |
| 필수 검수 항목 | 361칸, 모두 대기 | 문서39 + 가격200 + 달력120 + 전체 명세2 |
| 보존 파일 무결성 | 53파일 확인 | 이전 해시47/47 일치, 이번 현재 해시 기록6개. 누락·불일치0 |
| 생성/실행 상태 | 실제 패킷0·적격0/40 | 본문 적재·모델 호출·실제 정답 생성 없음 |

달력40개는 **사례별 당시 판본을 확인하기 위한 계획 단위**다. 원본은 2024·2025·2026년 3파일이며, 최종 판본·회사·공개시각·내용이 같은지 검수하기 전에는 합성 예시처럼 달력2개로 합치지 않는다. 승인 후 동일한 파일과 승인 대상을 재사용할 수 있다. 93개는 최종 물리 파일 수 확정이 아니다.

## 파일과 해시를 읽는 방법

정규화 자료 폴더의 **예정 경로**는 `outputs/evaluation_packet_data_20261017_v1/`이다. 아직 이 폴더에 실제 본문을 만들지 않았다.

| 자료 | 예정 상대경로 | 필요한 JSON 형식 |
|---|---|---|
| 문서13개 | `documents/{source_id}.json` | 검수한 텍스트를 담은 JSON 문자열 |
| 사례별 가격40개 | `prices/{case_id}.json` | 정확히252행과 행별 공개시각·조정/달력/기업행동 근거를 담은 가격 객체 |
| 사례별 달력40개 | `calendars/{case_id}.json` | 회사·판본·공개시각·범위·세션을 담은 `maps_calendar_v1` 객체 |

JSON의 `assets[].normalization`에서 경로와 존재 여부를 확인한다. 현재 `payload_ref=null`, 승인용 `subject_sha256=null`, 전체 `builder_manifest_sha256=null`, 사례 `packet_sha256=null`이다. 내용과 메타데이터가 완성되기 전에 승인 해시를 만들지 않는다.

| 해시 | 이번 처리 | 구분해야 할 점 |
|---|---|---|
| 원본 보존 파일 SHA-256 | 파일 바이트를 읽어 재대조 | 원문 내용/당시 공개/정정 이력을 승인하는 값이 아님 |
| 기존 요약 UTF-8 SHA-256 | 장부의13개 값을 그대로 연결, 재계산하지 않음 | 요약을 JSON 문자열로 저장한 파일의 바이트 해시와 다름 |
| 252일 날짜·종가 창 SHA-256 | 기존 수치 감사40개를 대조해 재사용 | 거래량·행별 공개시각·조정 근거가 포함된 새 가격 JSON 해시가 아님 |
| 정규화 파일 SHA-256 | 파일 미생성으로 대기 | 생성 후 **실제 저장 바이트**로 계산 |
| 규약 SHA-256 | 원본 파일 해시와 canonical 객체 해시를 별도 기록 | 생성기는 canonical 객체 해시를 요구 |
| 자료/명세 승인 SHA-256 | 대기 | 공개 범위·판본·파일 해시까지 채운 검수 대상 객체를 canonical 해시화 |
| 공통 패킷 SHA-256 | 대기 | 생성기의 전체 승인·내용 검증을 통과한 후 고정 |

`file_inventory`에는 전체53파일의 절대경로, 이전/현재 **전체64자리** 해시, 상태와 용도를 저장했다. 아래 표의 짧은 해시는 식별용이며 검증에 쓰지 않는다. 이번에는 원본 바이트를 해시 검사했지만 HTML/텍스트/CSV 내용·달력 세션을 모델 payload로 읽거나 변환하지 않았다.

## 문서13개 대응

각 문서는 표의 ID로 `assets[asset_id="doc:ID"]`에 연결된다. 기업 문서8개는 뉴스·반도체 역할이 같은 파일/승인 대상을 공유하고, FOMC5개는 경제 역할에 배치한다. 원본 보존 파일은 **12개**다. 삼성전자 일부 자료가 같은 웹 추출 묶음을 가리키므로 문서13개를 원본13파일로 세지 않는다.

| ID / 제목 | 연결 사례 수 | 기록된 공개 범위·원 시간대 | 보존 원본 / 해시 앞12자리 | 정규화 예정 파일 |
|---|---:|---|---|---|
| `samsung_q3`<br>삼성전자 2025년 3분기 실적 발표 | 9 | 2025-10-30 · Asia/Seoul · day | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/samsung_q3.web.json>) · `2845a0cc9062` | `documents/samsung_q3.json` |
| `sk_q3`<br>SK하이닉스 2025년 3분기 실적 발표 | 9 | 2025-10-29 · Asia/Seoul · day | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/raw/sk_q3.html>) · `d31da6bca6a2` | `documents/sk_q3.json` |
| `fed_oct_statement`<br>2025년 10월 FOMC 정책 성명 | 8 | 2025-10-29T14:00:00-04:00 · America/New_York · minute | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/raw/fed_oct_statement.html>) · `042319c0a71f` | `documents/fed_oct_statement.json` |
| `samsung_fy25`<br>삼성전자 2025년 4분기 및 연간 실적 | 9 | 2026-01-29 · Asia/Seoul · day | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_releases.web.json>) · `e2f261162422` | `documents/samsung_fy25.json` |
| `samsung_q1_26`<br>삼성전자 2026년 1분기 실적 | 2 | 2026-04-30 · Asia/Seoul · day | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/samsung_q1_26.raw>) · `5d81152855c4` | `documents/samsung_q1_26.json` |
| `samsung_q4_guidance`<br>삼성전자 2025년 4분기 잠정 실적 가이던스 | 2 | 2026-01-08 · Asia/Seoul · day | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_q4_guidance.web.json>) · `83c666b8e619` | `documents/samsung_q4_guidance.json` |
| `samsung_q1_guidance`<br>삼성전자 2026년 1분기 잠정 실적 가이던스 | 3 | 2026-04-07 · Asia/Seoul · day | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_releases.web.json>) · `e2f261162422` | `documents/samsung_q1_guidance.json` |
| `sk_fy25`<br>SK하이닉스 2025년 4분기 및 연간 실적 | 8 | 2026-01-28 · Asia/Seoul · day | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/sk_fy25.raw>) · `581a8e28f3db` | `documents/sk_fy25.json` |
| `sk_q1_26`<br>SK하이닉스 2026년 1분기 실적 | 3 | 2026-04-23 · Asia/Seoul · day | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/sk_q1_26.raw>) · `c2fe1454c8e2` | `documents/sk_q1_26.json` |
| `fed_dec25`<br>2025년 12월 FOMC 정책 성명 | 10 | 2025-12-10T14:00:00-05:00 · America/New_York · minute | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_dec25.raw>) · `26af436af636` | `documents/fed_dec25.json` |
| `fed_jan26`<br>2026년 1월 FOMC 정책 성명 | 8 | 2026-01-28T14:00:00-05:00 · America/New_York · minute | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_jan26.raw>) · `8e50a21bf2ed` | `documents/fed_jan26.json` |
| `fed_mar26`<br>2026년 3월 FOMC 정책 성명 | 10 | 2026-03-18T14:00:00-04:00 · America/New_York · minute | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_mar26.raw>) · `01bf5dce0608` | `documents/fed_mar26.json` |
| `fed_apr26`<br>2026년 4월 FOMC 정책 성명 | 4 | 2026-04-29T14:00:00-04:00 · America/New_York · minute | [보존본](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_apr26.raw>) · `15313383afa9` | `documents/fed_apr26.json` |

날짜 범위8개와 분 범위5개의 원 값·원 시간대·포함 시작/미포함 끝을 그대로 보존했다. 표현 가능13/13은 당시 판본 승인13/13을 뜻하지 않는다. 각 문서의 보조 추출문·검수 anchor는 원 장부와 `supporting_files`에 연결했다.

**별도 상충:** `sk_q1_26`은 목록 날짜2026-04-22와 본문 날짜2026-04-23이 다르다. 정확한 공개시각은 미확인이다. 기존 보수적 날짜 범위를 유지했고 04-28·05-11·05-20 하이닉스3사례에 연결했다. 선택 변경0건이어도 공식 설명/판본 근거가 생긴 것은 아니다. 삼성전자 Q1 보조 추출문의 시각 표기도 기존 날짜 정밀도를 임의로 승격하는 근거로 사용하지 않았다.

## 가격·달력 원본

가격은 회사별 원종가 CSV2개, 달력은 연도별 JSON3개를 연결했다. 252행 수치·가격 목표일 존재 검사는 재실행하지 않고 기존 감사 결과를 재사용했다. 조회·수집시각을 가격 행/달력의 당시 공개시각으로 바꾸지 않았다.

| 종류 | 보존 파일 | 현재 바이트 SHA-256 |
|---|---|---|
| 가격 | [krx_005930_20240901_20260619_unadjusted.csv](<C:/Users/skht0/MAPS/outputs/evaluation_input_audit_20261017_v1/krx_005930_20240901_20260619_unadjusted.csv>) | `473ec2e79e527abdde12f3246cde8cc32bdec73551e0df66b14697eb56bf109e` |
| 가격 | [krx_000660_20240901_20260619_unadjusted.csv](<C:/Users/skht0/MAPS/outputs/evaluation_input_audit_20261017_v1/krx_000660_20240901_20260619_unadjusted.csv>) | `fae57902466327d8be4290d2ecba66a16f53ddfd1fbc607bd59d0c8f1c96fe6c` |
| 달력 | [krx_holidays_2024.json](<C:/Users/skht0/MAPS/outputs/evaluation_input_audit_20261017_v1/krx_holidays_2024.json>) | `dd343d48ba84b7bd6f2491b5aa8f954165097556681813d8ea614d25022a9eef` |
| 달력 | [krx_holidays_2025.json](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_price_validation_20261006_v1/krx_holidays_2025.json>) | `4bd6612a53cf6aa864e6d9951b67bf8079f2845399d862bd5e8c48e7582de17d` |
| 달력 | [krx_holidays_2026.json](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_readiness_20261007_v1/krx_holidays_2026.json>) | `e60dc5a3d4f8a02afc842f34544f2edf162836bc124209b75dc7456030858dfe` |

달력 범위는 각 가격 창의 시작부터 **분석일+30달력일 이후 첫 유효 거래일**까지 필요하다. 과거에 확인한 예정 목표일은 달력/거래상태 승인과 다르며 최종 종료일은 승인된 세션으로 검증한다. 원 휴장 목록을 완성된 `maps_calendar_v1`로 간주하지 않는다.

## 40개 사례별 연결

아래 사례ID마다 `prices/{사례ID}.json`, `calendars/{사례ID}.json`을 계획했다. 두 파일 모두 **미생성·해시 대기**, 관련 승인도 전부 대기다. 문서 파일은 위13개를 공유한다. 가격 창의 전체 해시는 JSON의 각 가격 asset `window.raw_date_close_sha256`에 있다.

| 사례ID | 252거래일 창 | 문서 ID | 역할 배치 수 |
|---|---|---|---:|
| `MAPS-V2-20251103-005930` | 2024-10-18 ~ 2025-10-31 | `samsung_q3`, `fed_oct_statement` | 4 |
| `MAPS-V2-20251103-000660` | 2024-10-18 ~ 2025-10-31 | `sk_q3`, `fed_oct_statement` | 4 |
| `MAPS-V2-20251112-005930` | 2024-10-29 ~ 2025-11-11 | `samsung_q3`, `fed_oct_statement` | 4 |
| `MAPS-V2-20251112-000660` | 2024-10-29 ~ 2025-11-11 | `sk_q3`, `fed_oct_statement` | 4 |
| `MAPS-V2-20251121-005930` | 2024-11-07 ~ 2025-11-20 | `samsung_q3`, `fed_oct_statement` | 4 |
| `MAPS-V2-20251121-000660` | 2024-11-07 ~ 2025-11-20 | `sk_q3`, `fed_oct_statement` | 4 |
| `MAPS-V2-20251202-005930` | 2024-11-18 ~ 2025-12-01 | `samsung_q3`, `fed_oct_statement` | 4 |
| `MAPS-V2-20251202-000660` | 2024-11-18 ~ 2025-12-01 | `sk_q3`, `fed_oct_statement` | 4 |
| `MAPS-V2-20251211-005930` | 2024-11-27 ~ 2025-12-10 | `samsung_q3`, `fed_dec25` | 4 |
| `MAPS-V2-20251211-000660` | 2024-11-27 ~ 2025-12-10 | `sk_q3`, `fed_dec25` | 4 |
| `MAPS-V2-20251222-005930` | 2024-12-06 ~ 2025-12-19 | `samsung_q3`, `fed_dec25` | 4 |
| `MAPS-V2-20251222-000660` | 2024-12-06 ~ 2025-12-19 | `sk_q3`, `fed_dec25` | 4 |
| `MAPS-V2-20260105-005930` | 2024-12-17 ~ 2026-01-02 | `samsung_q3`, `fed_dec25` | 4 |
| `MAPS-V2-20260105-000660` | 2024-12-17 ~ 2026-01-02 | `sk_q3`, `fed_dec25` | 4 |
| `MAPS-V2-20260114-005930` | 2024-12-27 ~ 2026-01-13 | `samsung_q3`, `samsung_q4_guidance`, `fed_dec25` | 6 |
| `MAPS-V2-20260114-000660` | 2024-12-27 ~ 2026-01-13 | `sk_q3`, `fed_dec25` | 4 |
| `MAPS-V2-20260123-005930` | 2025-01-09 ~ 2026-01-22 | `samsung_q3`, `samsung_q4_guidance`, `fed_dec25` | 6 |
| `MAPS-V2-20260123-000660` | 2025-01-09 ~ 2026-01-22 | `sk_q3`, `fed_dec25` | 4 |
| `MAPS-V2-20260203-005930` | 2025-01-20 ~ 2026-02-02 | `samsung_fy25`, `fed_jan26` | 4 |
| `MAPS-V2-20260203-000660` | 2025-01-20 ~ 2026-02-02 | `sk_fy25`, `fed_jan26` | 4 |
| `MAPS-V2-20260212-005930` | 2025-02-04 ~ 2026-02-11 | `samsung_fy25`, `fed_jan26` | 4 |
| `MAPS-V2-20260212-000660` | 2025-02-04 ~ 2026-02-11 | `sk_fy25`, `fed_jan26` | 4 |
| `MAPS-V2-20260226-005930` | 2025-02-13 ~ 2026-02-25 | `samsung_fy25`, `fed_jan26` | 4 |
| `MAPS-V2-20260226-000660` | 2025-02-13 ~ 2026-02-25 | `sk_fy25`, `fed_jan26` | 4 |
| `MAPS-V2-20260310-005930` | 2025-02-24 ~ 2026-03-09 | `samsung_fy25`, `fed_jan26` | 4 |
| `MAPS-V2-20260310-000660` | 2025-02-24 ~ 2026-03-09 | `sk_fy25`, `fed_jan26` | 4 |
| `MAPS-V2-20260319-005930` | 2025-03-06 ~ 2026-03-18 | `samsung_fy25`, `fed_mar26` | 4 |
| `MAPS-V2-20260319-000660` | 2025-03-06 ~ 2026-03-18 | `sk_fy25`, `fed_mar26` | 4 |
| `MAPS-V2-20260330-005930` | 2025-03-17 ~ 2026-03-27 | `samsung_fy25`, `fed_mar26` | 4 |
| `MAPS-V2-20260330-000660` | 2025-03-17 ~ 2026-03-27 | `sk_fy25`, `fed_mar26` | 4 |
| `MAPS-V2-20260408-005930` | 2025-03-26 ~ 2026-04-07 | `samsung_fy25`, `samsung_q1_guidance`, `fed_mar26` | 6 |
| `MAPS-V2-20260408-000660` | 2025-03-26 ~ 2026-04-07 | `sk_fy25`, `fed_mar26` | 4 |
| `MAPS-V2-20260417-005930` | 2025-04-04 ~ 2026-04-16 | `samsung_fy25`, `samsung_q1_guidance`, `fed_mar26` | 6 |
| `MAPS-V2-20260417-000660` | 2025-04-04 ~ 2026-04-16 | `sk_fy25`, `fed_mar26` | 4 |
| `MAPS-V2-20260428-005930` | 2025-04-15 ~ 2026-04-27 | `samsung_fy25`, `samsung_q1_guidance`, `fed_mar26` | 6 |
| `MAPS-V2-20260428-000660` | 2025-04-15 ~ 2026-04-27 | `sk_q1_26`, `fed_mar26` | 4 |
| `MAPS-V2-20260511-005930` | 2025-04-24 ~ 2026-05-08 | `samsung_q1_26`, `fed_apr26` | 4 |
| `MAPS-V2-20260511-000660` | 2025-04-24 ~ 2026-05-08 | `sk_q1_26`, `fed_apr26` | 4 |
| `MAPS-V2-20260520-005930` | 2025-05-08 ~ 2026-05-19 | `samsung_q1_26`, `fed_apr26` | 4 |
| `MAPS-V2-20260520-000660` | 2025-05-08 ~ 2026-05-19 | `sk_q1_26`, `fed_apr26` | 4 |

## 승인 근거 대응과 남은 검수

`approval.checks[].candidate_evidence_refs`는 **검수할 자료 위치**다. 기존 AI 감사·공식 URL·해시 일치만으로 승인된 근거가 되지 않는다. `approved_evidence_refs`는 모두 빈 목록이며 승인자·승인시각도 비워 두었다. 합성 승인 기록은 복사하지 않았다.

| 대상 | 필수 항목 | 연결한 후보 근거 | 완료에 필요한 것 |
|---|---|---|---|
| 전체 명세1개 | `source_selection`, `exposure_policy` | 실제 준비40행·기존 선택 규칙·E01~E07 노출 장부 | 자료 배치 확정, 팀 열람/실행 선언, 평가 주장 범위 결정 |
| 문서13개 | `content`, `availability`, `historical_version` | 원본/추출문·공개 표기·기존 요약 해시·장부별 행 | 요약 내용 사람 검수, 당시 공개/정정 판본 근거, 상충 해소 |
| 가격40개 | 위3개 + `price_adjustment`, `corporate_actions` | KRX CSV·252일 감사·v2규약·기업행동 감사6묶음 | 정확한 행별 이용 가능 시각/판본, 가격 조정·전체 기업행동 범위 승인 |
| 달력40개 | `availability`, `historical_version`, `sessions` | 휴장 목록3개·기존 달력/가격 감사 | 당시 배포 판본과 정확한 공개시각, 범위/세션 승인 |

가격행·달력은 현재 생성기가 **정확한 공개시각**을 요구한다. 날짜/분 범위 근거만 확보되면 거래 종료시각을 임의 입력하지 말고 계약 확장이 필요한지 검토한다. 기업행동 감사는 사후 검수 근거이며 그대로 당시 모델 입력에 넣지 않는다.

사용자 지정 공식 자료 대기는 유지한다: 삼성전자 배당락4건, 하이닉스73주 정확한 취득일·정산 방식, 남은 보상 교부 수량, 02-06 지급일 표기 이유. 이번에 재조회하거나 문의를 보내지 않았다. 전체 기업행동 범위 승인도 별도다.

기존40사례의 문서 전처리/모의 개발·사후 가격 검수 노출은 유지하고 이번 메타데이터/해시 검수는 `E08`로 추가 기록했다. 원 장부는 변경하지 않았다. E08은 최초 노출시각이나 미노출 증명이 아니며 원문 내용 열람/모델 실행으로 분류하지 않는다.

## 검증과 다음 작업

이번 대응표 전용 **9개 검사 통과·실패0**: 결정적 재생성 일치, 원본 해시 불일치/누락을 대기로 보존, 고정 시각 변경 거부, 기존 출력 덮어쓰기 거부, 이전111해시 항목 유지, 가짜 파일/승인 해시 없음, 역할 복사의 동일 자료 연결, 생성기 직접 투입 차단이다. 40개 사례행도 실행 패킷으로 모두 거부됐다. 생산 코드 변경이 없어 앞서 통과한 전체183개 회귀는 반복하지 않았다. 183과9를 새 전체 검사 수로 합산하지 않는다.

[실행한 검증 스크립트](../outputs/packet_source_crosswalk_20261017_v1/verify_crosswalk.py) · [검증 기록](../outputs/packet_source_crosswalk_20261017_v1/checks.json). 바이트 해시 대조와 경계 검사는 실제 수행했고, 변조·누락은 메모리 모의 대조로 원본을 바꾸지 않았다. 주가 예측 성능 실험은 아니다.

- 바로 가능한 작업: 이 표의 문서13개에 대해 원문 위치·기존 요약 위치·내용/판본/공개시각 검수 질문을 담은 **사람 검수용 체크시트**를 준비한다. 승인은 대기로 두고 사후 정보 혼입 여부를 확인할 위치부터 정리한다.
- 사람/외부 자료 대기: 문서 내용·당시 판본/시각, 가격/달력 판본, 전체 기업행동 범위, 팀 노출 선언/평가 주장 승인. 자료 확보 시 해당 asset의 누락만 보완한다.
- 승인 후 작업: 검수한 내용으로 정규화 JSON 저장 → 실제 파일 바이트 해시 계산 → 완전한 명세/자료 검수 대상 해시 계산 → 검수자·항목별 승인 근거 연결 → 생성기 전체 검증. 현재 대응표 자체를 승인 명세로 이름만 바꾸지 않는다.
- 별도 실행 준비: ARIMA 적격 개발자료 안정성, 실제 모델/단가·공유 비용 원장·실행 게이트. 패킷 생성 성공만으로 실제 실행하지 않는다.

확인한 명령은 다음과 같다. 출력 경로는 이미 존재하므로 재현 시 **새 파일명**을 사용한다. 기존 Python 환경을 사용하며 새 패키지는 필요 없다.

```powershell
cd C:\Users\skht0\MAPS
python -B -X utf8 scripts/map_packet_sources_20261017.py --output docs/results/packet_source_crosswalk_20261017.json
python -B -X utf8 outputs/packet_source_crosswalk_20261017_v1/verify_crosswalk.py
git diff --check
```

검증 스크립트도 `checks.json`을 덮어쓰지 않는다. 새 검증 실행이 필요할 때 출력 경로를 새 것으로 지정하도록 먼저 복사/수정한다. 새 변경이 없으면 이미 완료한 검사를 반복하지 않는다. 이 작업의 모델 API·네트워크·ARIMA 적합·정답 생성·사람 검수는 모두0, 추가 프로젝트 API 비용은$0이다. `outputs/`는 Git 제외이므로 별도로 보존한다.
