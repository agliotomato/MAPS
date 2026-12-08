# 252일 가격 사람 검수용 근거 보충표 — 2026-10-18

**P01·P02·P08·P10·P11의 원문 위치와 적용 범위를 연결했다.** 보충표 준비는 완료했으며, 다섯 질문의 사람 판정은 모두 대기다. 원 체크시트·252행 대기 상태·생산 승인 필드는 변경하지 않았다.

사례 `MAPS-V2-20251103-005930` · 삼성전자 005930 보통주 · 학습 기간 2024-10-18~2025-10-31 · cutoff 2025-11-03 09:00 KST 미만. 원문 39개 항목은 자료 접근 지점의 수이며, 독립 공시 39건이나 승인 39건을 뜻하지 않는다.

[기존 12질문 확인표](PRICE_252_REVIEW_CHECKLIST_20261018.md) · [날짜별 252행](PRICE_252_DATE_REVIEW_20261018.md) · [구조화 보충표](results/price_252_human_review_supplement_20261018.json) · [오늘 보고서](../reports/graduation/DAILY_UPDATE_20261018.md)

## 검수자가 사용할 순서

1. P01에서 대상 파일·종목·252일 범위를 확인한다.
2. P02에서 과거 규정과 현재 화면 설명의 적용 범위를 구분한다.
3. P08에서 운영 공지·연간 공표·휴장 규정의 날짜 대응을 확인한다.
4. P10에서 주식 사건·기간 이전 이월·배당기준일을 구분한다.
5. P11에서 사건/효력일·보고서 기재일·게시시각·사후 수집시각을 구분한다.

각 표의 ‘확인할 점’은 사람이 판단할 질문이다. 본문에 적은 기존 발견을 사람 승인으로 복사하지 않는다. HTML은 보존된 원 공시, TXT는 추출문 또는 화면 보존문, JSON은 수집 영수증/AI 검수 장부인지 구별해 표시했다. 링크의 행 번호는 로컬 파일 행이며 웹의 쪽 번호가 아니다.

## P01 원본·종목·252일 범위

| 읽을 위치 | 원문에서 확인할 점 | 적용 범위·남은 대기 |
|---|---|---|
| [005930 원 수집 영수증](C:/Users/skht0/MAPS/outputs/evaluation_input_audit_20261017_v1/krx_price_receipts.json)의 `/0` | 005930 선택, 조회2024-09-01~2026-06-19, 비수정, CP949, 수집시각 | 2026-10-17 KST의 수집 기록. 각 거래일 최초 공개 영수증은 아님 |
| [비수정 원 CSV](C:/Users/skht0/MAPS/outputs/evaluation_input_audit_20261017_v1/krx_005930_20240901_20260619_unadjusted.csv) | 현재 원파일과 영수증의 해시 대상이 같은가 | 434행 전체 파일. 이번에 가격 수치/CSV를 다시 파싱하지 않음 |
| [기존 252일 창 감사](C:/Users/skht0/MAPS/docs/results/evaluation_input_audit_20261017.json)의 `/windows/0` | 2024-10-18~2025-10-31, 기대/관측 252, 누락 0, 창 해시 | 기존 검사 재사용. 당시 판본 승인과 다름 |
| [252개 날짜와 원 행 위치](C:/Users/skht0/MAPS/outputs/price_252_review_checklist_20261018_v1/date_locator_index.json)의 `/records` | 날짜와 원 물리적 행 407~156의 대응 | 원파일 내림차순, 확인표 오름차순. 252행 모두 최초 공개/정정/판본 대기 |

현재 원파일 해시 `473ec2e79e527abdde12f3246cde8cc32bdec73551e0df66b14697eb56bf109e`와 252일 창 해시 `c7212931800a94242d7fa80c5aa32b44d7dab557006809693c439d4814be039e`는 다른 객체다. 현재 434행에는 이후 거래일이 있어 전체 파일이 cutoff 이전에 존재했음을 요구하지 않는다. 당시 252일 자료와 현재 같은 252행의 의미·값 대조는 R01~R03으로 남아 있다. 원 수집의 추가 거래장소(venue)·조정 기준일 조건은 R04 대기다.

## P02 종가·시장·수정주가 의미

| 읽을 위치 | 원문에서 확인할 점 | 적용 범위·남은 대기 |
|---|---|---|
| [코스피 업무규정 제54차](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision54.txt:203) · [원 HTML](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision54.html); 거래시간 [제4조](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision54.txt:306) | 제2조8항의 종가·기세 포함, 제4조의 정규장 종료/임시 변경 | 2024-10-18~2025-03-03. 제55·56차는 같은 시행일이며 해당 종가 정의 동일. 전문 전체 동일 주장 아님 |
| [코스피 업무규정 제55차](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision55.txt:202) · [원 HTML](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision55.html); 거래시간 [제4조](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision55.txt:305) | 제2조8항의 종가·기세 포함, 제4조의 정규장 종료/임시 변경 | 2025-03-04~2025-10-31. 제55·56차는 같은 시행일이며 해당 종가 정의 동일. 전문 전체 동일 주장 아님 |
| [코스피 업무규정 제56차](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision56.txt:209) · [원 HTML](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision56.html); 거래시간 [제4조](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision56.txt:304) | 제2조8항의 종가·기세 포함, 제4조의 정규장 종료/임시 변경 | 2025-03-04~2025-10-31. 제55·56차는 같은 시행일이며 해당 종가 정의 동일. 전문 전체 동일 주장 아님 |
| [화면 12003 현재 주석](C:/Users/skht0/MAPS/outputs/krx12003_policy_audit_20261018_v1/screen12003_notes.txt:5)의 주1~5 | 당일 장중값, 수정주가, OHLC 정규시장, 거래량 집계 | 2026-10-18 현재 화면. 2025년 당시 화면 판본은 대기 |
| [현재 API 가격 집계 범위](C:/Users/skht0/MAPS/outputs/krx12003_policy_audit_20261018_v1/faq_price_scope.txt:13) · [현재 API 비수정 원가격](C:/Users/skht0/MAPS/outputs/krx12003_policy_audit_20261018_v1/faq_adjusted_price.txt:9) | API의 KRX 정규장 가격·기업행동 비수정 의미 | API와 화면은 별도 경로. 비수정은 오류 정정 없음이 아님 |
| [현재 화면 조건](C:/Users/skht0/MAPS/outputs/krx12003_policy_audit_20261018_v1/screen12003_controls.json)의 `/controls` | 현재 수정주가 true와 P01 영수증 false 구분 | 현재 기본 상태를 원 수집 조건에 소급하지 않음 |

가격 설명의 ‘정규시장’과 거래량 상세 칸의 ‘정규시장’은 집계 범위가 다르다. 단위·거래장소·당시 서비스 설명은 추가 검수가 필요하다. 화면의 20분 지연, API의 08시, 피드의 16시·18:10 안내를 252일 각각의 실제 공개시각으로 대입할 수 없다. R04는 대기다.

## P08 달력·운영 공지와 휴장 근거

### 개별 코스피 운영 공지

| 원 공시·찾을 부분 | 게시 표시 KST | 적용 날짜·범위 | 사람이 확인할 점 |
|---|---|---|
| [기타시장안내(대학수학능력시험일(11.14) 거래시간 임시 변경)](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20241031000086_body.txt:1) · [원 HTML](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20241031000086_body.html) | 2024-10-31 10:00 | 2024-11-14, 학습창 | 1. 나. 변경 후 정규시장 10:00~16:30 / 3. 시행일 |
| [기타시장안내(2024년 연말 시장운영 일정 및 2025년 연초 개장일(1월 2일) 매매거래시간 안내)](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20241217000106_body.txt:1) · [원 HTML](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20241217000106_body.html) | 2024-12-17 10:40 | 2024-12-30·12-31·2025-01-02, 학습창 | 1. 최종 거래/휴장 / 2. 연초 정규장 10:00~15:30 |
| [유가증권시장휴장안내(1/27, 임시공휴일)](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20250116000061_body.txt:1) · [원 HTML](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20250116000061_body.html) | 2025-01-16 10:00 | 2025-01-27, 학습창 | 휴장일자·임시공휴일 사유·유가증권시장 |
| [유가증권시장휴장안내(5/1, 근로자의 날)](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20250430000149_body.txt:1) · [원 HTML](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20250430000149_body.html) | 2025-04-30 10:00 | 2025-05-01, 학습창 | 휴장일자·근로자의 날·대상시장 |
| [유가증권시장휴장안내(6/3, 대통령 선거일)](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20250520000110_body.txt:1) · [원 HTML](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20250520000110_body.html) | 2025-05-20 10:00 | 2025-06-03, 학습창 | 휴장일자·대통령선거 임시공휴일·대상시장 |
| [기타시장안내(대학수학능력시험일(11.13) 거래시간 임시 변경)](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20251030000102_body.txt:1) · [원 HTML](C:/Users/skht0/MAPS/outputs/representative_price_calendar_audit_20261018_v1/20251030000102_body.html) | 2025-10-30 10:00 | 2025-11-13, 학습창 밖 목표기간 | cutoff 전 공지됐으나 252행에 넣지 않음 |

게시 표시가 분 단위라는 기존 정밀도를 유지한다. 원문 시행일·게시 표시·당시 파일 동일성을 구분하며, 현재 보존한 본문만으로 최초 게시나 무정정을 인증하지 않는다. 연말 공지의 12-27 배당락 안내는 특정 결산배당 기준일을 전제로 한 일반 안내이므로 삼성 분기배당락 3건을 대체하지 않는다.

### 연간 공표·규정으로 연결한 15개 휴장일

| 원문 위치 | 확인할 내용·적용 범위 | 남은 대기 |
|---|---|---|
| [2024 월력요항 원 첨부·표](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/kasi_2024_announcement_attachment.txt:897) · [원 HWP](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/kasi_2024_announcement_attachment.hwp) 공휴일 표 | 2024-12-25. 2023-06-22 발표를 명시된 2024년 일정으로 이월 | 발표 HTML 당시 보존 확인과 첨부 HWP 당시 동일 바이트는 별도 |
| [2025 월력요항 원 첨부·표](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/kasi_2025_announcement_attachment.txt:953) · [원 HWP](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/kasi_2025_announcement_attachment.hwp) 공휴일 표 | 아래 2025년 14일. 2024-06-20 발표를 2025년 일정으로 이월 | 현재 첨부명 최종 수정2의 수정 경위·당시 HWP 대기 |
| [공휴일 규정 2023-05-04 시행](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/gov_rule_post.txt:1) · [원 HTML](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/gov_rule_post.html) 제2조·제3조 | 공휴일·대체공휴일 사유 | 현재 공식 연혁 본문이며 당시 웹 바이트 인증과 구분 |
| [제54차 제5조](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision54.txt:310) · [제55차 제5조](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision55.txt:309) · [제56차 제5조](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/krx_kospi_revision56.txt:308) | 공휴일·근로자의 날·토요일·연말휴장·시장관리일의 코스피 적용 | 효력 판본 구분 및 사람 판정 대기 |
| [15개 휴장일 규정/공표 대응](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/holiday_date_rule_crosswalk.json)의 `/new_holidays` | 각 날짜의 원 공표·정부 조항·코스피 판본 대응 | AI 연결 결과. 원 HWP의 표 행·열 대조는 사람 검수 |

| 날짜 | 원 공표와 판별할 사유 |
|---|---|
| 2024-12-25 | 2024년 표·기독탄신일 |
| 2025-01-01·01-28·01-29·01-30 | 2025년 표·신정/설 연휴 |
| 2025-03-03 | 03-01 토요일 중복의 대체공휴일 |
| 2025-05-05·05-06 | 어린이날/부처님오신날 중복과 대체휴일. 05-07 추가 금지 |
| 2025-06-06·08-15 | 현충일·광복절 |
| 2025-10-03·10-06·10-07·10-08·10-09 | 개천절·추석·대체휴일·한글날. 10-05 일요일은 원인 날짜 |

위 15일과 개별 공지로 연결한 12-31·01-27·05-01·06-03의 4일을 합하면 19일이다. 임시휴장 01-27·06-03을 최초 연간 공표에 소급하지 않는다. 보존 HWP를 열 때는 공휴일 표와 해당 추출문을 나란히 확인한다. 기념일·국기 게양일·지방공휴일을 코스피 휴장으로 바꾸지 않는다. 당시 달력 응답·첨부 판본과 전체 거래정지·재개 내역은 R05/P09 대기다.

## P10 기업행동·기간 이전 이월

### 학습창에서 연결한 주요 주식 사건 7건

| 원문·찾을 위치 | 실제 날짜 역할 | 적용 판단·대기 |
|---|---|---|
| [2025년 소각·변경상장 원문](C:/Users/skht0/MAPS/outputs/market_notice_audit_20261017_v1/notice_20250228000236_body.html:22) ④ 발행일 / ⑦ 변경상장일 | 소각 2025-02-20 / 변경상장 03-06 | 서로 다른 날짜. 상장주식 수 감소 비율로 가격 분할계수 생성 금지 |
| [2024-11-20~2025-02-13 취득기간 결과보고](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20250217001201_body.html:75)의 선행보고서·실행기간 / 원보고서 2·3항 | 취득(체결일 기준) 2024-11-20~2025-02-13; 보고서 표기일 2025-02-17 | 기존 사건 검수 재사용. 결제일·공개시각으로 전환하지 않음 |
| [2025-02-19~2025-05-13 취득기간 결과보고](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20250516000524_body.html:75)의 선행보고서·실행기간 / 원보고서 2·3항 | 취득(체결일 기준) 2025-02-19~2025-05-13; 보고서 표기일 2025-05-16 | 기존 사건 검수 재사용. 결제일·공개시각으로 전환하지 않음 |
| [2025-07-09~2025-09-29 취득기간 결과보고](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20251002000618_body.html:75)의 선행보고서·실행기간 / 원보고서 2·3항 | 취득(체결일 기준) 2025-07-09~2025-09-29; 보고서 표기일 2025-10-02 | 기존 사건 검수 재사용. 결제일·공개시각으로 전환하지 않음 |
| [2025-05-26 처분 결과보고](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20250528000614_body.html:74)의 선행보고서·실행기간 / 원보고서 2·3항 | 처분 2025-05-26; 보고서 표기일 2025-05-28 | 기존 사건 검수 재사용. 결제일·공개시각으로 전환하지 않음 |
| [2025-07-28 처분 결과보고](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20250731000717_body.html:74)의 선행보고서·실행기간 / 원보고서 2·3항 | 처분 2025-07-28; 보고서 표기일 2025-07-31 | 기존 사건 검수 재사용. 결제일·공개시각으로 전환하지 않음 |
| [2025-10-31 처분 결과보고](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20251105000599_body.html:74)의 선행보고서·실행기간 / 원보고서 2·3항 | 처분 2025-10-31; 보고서 표기일 2025-11-05 | 11-05 결과는 cutoff 이후 사후 감사용 |

이 7건은 이미 보존된 주요 사건을 읽기 위한 목록이며, 학습창의 모든 기업행동이 7건뿐이라는 전수 판정이 아니다. 1주당 취득·처분가액은 종가와 다른 필드이므로 ARIMA 가격이나 방향 정답으로 사용하지 않는다.

### 배당기준일과 공식 배당락일

| 원문 위치 | 확인된 기준일 | 공식 배당락일 |
|---|---|---|
| [2025-03-31 배당기준일 원 공시](C:/Users/skht0/MAPS/outputs/market_notice_audit_20261017_v1/notice_20250430000094_body.html:59)의 배당기준일 항목 | 2025-03-31 | 대기 |
| [2025-06-30 배당기준일 원 공시](C:/Users/skht0/MAPS/outputs/market_notice_audit_20261017_v1/notice_20250731000035_body.html:59)의 배당기준일 항목 | 2025-06-30 | 대기 |
| [2025-09-30 배당기준일 원 공시](C:/Users/skht0/MAPS/outputs/market_notice_audit_20261017_v1/notice_20251030000075_body.html:59)의 배당기준일 항목 | 2025-09-30 | 대기 |

KRX/KIND 배당 결정과 기존 SEIBro 화면 전사는 기준일·배당액 근거다. 공식 배당락일은 `null`로 유지한다. 학습창의 직접 대상은 3건이며, 전체 장부의 네 번째인 2026년 건도 대기로 유지한다.

### 기간 이전 공시의 이월 3주제

| 원문 계보 | 적용 범위 | 사람이 구분할 점 |
|---|---|---|
| [삼성디스플레이 차입 계약 20230214001201](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20230214001201_body.html) → [삼성디스플레이 차입 계약 20250731000710](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20250731000710_body.html) | 2023년 차입 계약과 2025-07-31 연장, 08-17 변경금리 | 과거 만기를 실제 상환일로 확정하지 않음. 주식 단위 조정 사건 아님 |
| [텍사스 반도체 공장 투자 계획 20211124000009](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20211124000009_body.html) → [텍사스 반도체 공장 투자 계획 20240416000005](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20240416000005_body.html) → [텍사스 반도체 공장 투자 계획 20241223000004](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20241223000004_body.html) | 2021년 투자계획·2024년 예비/최종 협약 정정 | 2026년 가동 목표는 실제 가동 증명이 아님. 사업 공시 정정과 가격 CSV 정정 구분 |
| [2024~2026 주주환원 정책 20240131000110](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20240131000110_body.html) | 2024~2026년 정책 기간 | 정책이 개별 배당·취득·소각 실행을 대체하지 않음 |

가격 처리는 [기존 가격 처리 규약](C:/Users/skht0/MAPS/docs/PRICE_LABELS_20261017.md:42)의 현금배당·미지원 사건 규칙과 함께 읽는다. 현금배당을 가격에 더하거나 자기주식 취득·처분·소각에서 새 분할계수를 만들지 않는다. 미지원 증자·합병 등은 차단 규칙을 유지한다. R06의 배당락 3건·전체 사건 범위·사람 판정은 대기다.

## P11 사건일·공시일·정정일의 경계

| 먼저 읽을 원문 | 구분할 시점 | 허용되는 해석과 남은 대기 |
|---|---|---|
| [2025-10-31 처분 결과보고](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20251105000599_body.html:74) 2. 처분보고 / 3. 처분내용 | 선행보고서 10-30 표기 / 처분 10-31 / 결과보고서 11-05 | 10-31 실행의 사후 확인용. 11-03 입력에 소급 불가. 10-30 원 결정의 당시 판본을 결과 본문으로 대체하지 않음 |
| P10의 취득·처분 결과보고 6건 | 거래 실행기간과 보고서 표기일 | 보고서 표기일을 최초 게시의 초 단위 시각으로 간주하지 않음. 정밀도·공개 이력은 별도 |
| [2025 월력요항 추출문 첫머리](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/kasi_2025_announcement_attachment.txt:1) · [원 HWP](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/kasi_2025_announcement_attachment.hwp) · [발표 HTML](C:/Users/skht0/MAPS/outputs/holiday_rule_carryover_audit_20261018_v1/kasi_2025_announcement.html) | 2024-06-19 09:00 언론 배포 / 06-20 게시·보도 | 배포일로 available_at을 앞당기지 않음. 현재 첨부의 정정 경위 대기 |
| [삼성디스플레이 차입 계약 20250731000710](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20250731000710_body.html)·[텍사스 반도체 공장 투자 계획 20241223000004](C:/Users/skht0/MAPS/outputs/corporate_action_effective_audit_20261017_v1/notice_20241223000004_body.html) 정정표 | 결정·계약 효력·사업 목표·정정 공시 | 공시 내용 정정은 가격 CSV 오류 정정 이력을 대체하지 않음 |
| [현재 화면 조건](C:/Users/skht0/MAPS/outputs/krx12003_policy_audit_20261018_v1/screen12003_controls.json) 및 P01 영수증 | 2026년 조회·수집 / 2025년 거래일 | 거래일·현재 수집시각으로 당시 가격 판본의 공개를 인증하지 않음 |

P11의 구분 원칙을 확인하더라도 252일 각각의 최초 공개·정정·당시 판본 증명은 별도로 필요하다. R01~R03과 전체 시점 간 연결은 대기다. 공개시각의 원래 정밀도·시간대·범위를 유지하며, cutoff와 같은 09:00 자료나 cutoff를 포함하는 시각 범위는 차단한다.

## 사람 판정 기록칸

| 질문 | 판정 | 검수자·검수시각 | 읽은 원문 ID·적용 범위 | 남은 대기·메모 |
|---|---|---|---|---|
| P01 | 대기 | ___ / ___ | ___ | ___ |
| P02 | 대기 | ___ / ___ | ___ | ___ |
| P08 | 대기 | ___ / ___ | ___ | ___ |
| P10 | 대기 | ___ / ___ | ___ | ___ |
| P11 | 대기 | ___ / ___ | ___ | ___ |

판정 선택: **대기 / 근거 확인 / 추가 자료 필요 / 부적합**. ‘근거 확인’은 해당 질문의 지정 범위에 대한 판정이며, 전체 가격 입력 승인을 뜻하지 않는다. JSON의 `reviews[].human_review`에 검수자·시각·원문 ID·범위·메모 칸을 준비했다. 원문 ID는 같은 JSON의 `sources[].id`와 연결한다. 원 체크시트의 12질문과 252일 승인 필드를 자동 변경하지 않는다.

## 이번 작업의 범위와 다음 행동

외부 조회·새 다운로드·CSV 파싱·ARIMA·예측/정답/채점·실험 API·사람 검수·독립 AI 검토·외부 연락은 0회다. 기존 문서·공지·규정·HWP 추출문을 재사용했고, 가격 수치 검사는 반복하지 않았다. 원 처분표의 단가·수량을 열람한 노출은 E17에 명시했다. CSV 종가를 새로 조회하거나 모델 성능 실험을 수행한 것은 아니다.

**로컬 검사 26/26 통과.** [검증 기록](results/price_252_human_review_supplement_validation_20261018.json)에 원문 위치 45개·JSON 포인터 5개·질문과 출처 연결·입력 파일 76개 보존·대기 상태·문서 링크 결과를 남겼다. HWP 원표의 시각 대조·당시 파일 승인·사람 판정은 수행하지 않았다.

**바로 진행 가능:** 검수자가 위 순서로 5질문의 확보된 부분을 읽고 미확인 범위를 기록할 수 있다. 사람 검수 전에도 별도 문서 2개의 내용·공개시각·당시 판본 보충표를 원 체크시트에 연결하는 준비는 진행 가능하다.

**자료·사람 대기:** R01~R03 가격 최초 공개·정정·당시 판본, R04 당시 서비스·추가 수집 조건, R05 당시 달력·전체 거래상태, R06 배당락·기업행동 범위. 기존 문서 13개 판정, 하이닉스 관련 공식 자료, 팀 노출 선언·사후 비교 규약도 대기다.

대표 정규화 0/4·대표 적격 0/1·전체 적격 0/40·문서 사람 승인 0/13·`execution_enabled=false`를 유지했다. 이번 보충표는 `is_model_input=false`이며, 원 실험·가격·프로토콜·승인 장부는 보존했다. `outputs/`의 원 증빙은 Git 제외 대상이므로 별도 보존해야 한다.
