# 문서13개 사람 검수용 체크시트

**2026-10-17 · 준비 완료 / 사람 검수·승인 대기.** 원문·보조 추출문·기존 요약의 위치를 연결했다. 13문서의8질문씩104항목과 내용/공개시각/당시 판본39개 판정은 모두 대기다. 실제 적격 입력은0/40이다.

## 작성 방법

- 각 문서의 기존 요약 링크를 열고 보존 원문과 대조한다. 보조 추출문은 검색을 돕는 자료이며 원문 전체와 같다고 가정하지 않는다.
- 각 질문에 `확인 / 수정 필요 / 대기` 중 하나와 근거 파일·행 또는 JSON Pointer, 검수자, 시각, 메모를 남긴다. 모르면 대기로 둔다.
- 아래 질문의 숫자와 표현은 **기존 요약의 검수 대상**이며 이번에 사실로 승인한 내용이 아니다. 링크/검색어/해시 일치는 위치 확인이다.
- 문서별 세 판정과 검수자·시각·판본 근거가 갖춰져도 이 체크시트는 생성기 승인 파일이 아니다. 정규화 파일 생성 후 새 해시로 별도 승인을 연결한다.
- 공식 URL은 기존 원 출처 식별용이다. 현재 페이지를 새로 열어 얻은 내용만으로 과거 판본을 인증하지 않는다. 이번 신규 웹 조회는 없다.

기존 요약은 `sources.json`의 `content`에 있다. 사례별 복사본은 `inputs.document_draft.json`에 있다. **구 초안의 다음날00시 cutoff·7/14/30거래일 질문은 이번09시·1/7/30달력일 규약과 다르므로 재사용하지 않는다.** 아래 JSON Pointer는 요약 위치만 가리킨다.

[기계 판독 체크시트](results/document_human_checklist_20261017.json) · [위치/무결성 검증](results/document_human_checklist_validation_20261017.json) · [40개 입력 대응표](COMMON_PACKET_SOURCE_MAP_20261017.md)

## 문서 목록

| 문서 | 연결 사례 | 기록된 공개값 | 세 판정 |
|---|---:|---|---|
| [samsung_q3](#samsung-q3) · 삼성전자 2025년 3분기 실적 발표 | 9 | 2025-10-30 | 내용/시각/판본 모두 대기 |
| [sk_q3](#sk-q3) · SK하이닉스 2025년 3분기 실적 발표 | 9 | 2025-10-29 | 내용/시각/판본 모두 대기 |
| [fed_oct_statement](#fed-oct-statement) · 2025년 10월 FOMC 정책 성명 | 8 | 2025-10-29T14:00:00-04:00 | 내용/시각/판본 모두 대기 |
| [samsung_fy25](#samsung-fy25) · 삼성전자 2025년 4분기 및 연간 실적 | 9 | 2026-01-29 | 내용/시각/판본 모두 대기 |
| [samsung_q1_26](#samsung-q1-26) · 삼성전자 2026년 1분기 실적 | 2 | 2026-04-30 | 내용/시각/판본 모두 대기 |
| [samsung_q4_guidance](#samsung-q4-guidance) · 삼성전자 2025년 4분기 잠정 실적 가이던스 | 2 | 2026-01-08 | 내용/시각/판본 모두 대기 |
| [samsung_q1_guidance](#samsung-q1-guidance) · 삼성전자 2026년 1분기 잠정 실적 가이던스 | 3 | 2026-04-07 | 내용/시각/판본 모두 대기 |
| [sk_fy25](#sk-fy25) · SK하이닉스 2025년 4분기 및 연간 실적 | 8 | 2026-01-28 | 내용/시각/판본 모두 대기 |
| [sk_q1_26](#sk-q1-26) · SK하이닉스 2026년 1분기 실적 | 3 | 2026-04-23 | 내용/시각/판본 모두 대기 |
| [fed_dec25](#fed-dec25) · 2025년 12월 FOMC 정책 성명 | 10 | 2025-12-10T14:00:00-05:00 | 내용/시각/판본 모두 대기 |
| [fed_jan26](#fed-jan26) · 2026년 1월 FOMC 정책 성명 | 8 | 2026-01-28T14:00:00-05:00 | 내용/시각/판본 모두 대기 |
| [fed_mar26](#fed-mar26) · 2026년 3월 FOMC 정책 성명 | 10 | 2026-03-18T14:00:00-04:00 | 내용/시각/판본 모두 대기 |
| [fed_apr26](#fed-apr26) · 2026년 4월 FOMC 정책 성명 | 4 | 2026-04-29T14:00:00-04:00 | 내용/시각/판본 모두 대기 |

## samsung-q3

**삼성전자 2025년 3분기 실적 발표**

- 원 출처: [공식 발표](https://news.samsung.com/global/samsung-electronics-announces-third-quarter-2025-results). 보존본: [web_tool_extract_not_origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/samsung_q3.web.json>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:22>) · JSON Pointer `/sources/0/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/0/evidence/0/content`. 전체9개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [samsung_q3.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/samsung_q3.txt:3>) — `Korea on October 30, 2025` → 3행; `86.1` → 9,13행; `12.2` → 9,13행; `33.1` → 19행; `7.0` → 19행; `HBM3E` → 14,20,21행; `HBM4` → 20,22,31행
- 공개 범위: **[2025-10-30T00:00:00+09:00, 2025-10-31T00:00:00+09:00) KST** · 원 시간대 `Asia/Seoul` · 정밀도 `day`.
- 관측 종료일 `2025-09-30` / 수집시각 `2026-10-08T01:32:22+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20251103-005930`, `MAPS-V2-20251112-005930`, `MAPS-V2-20251121-005930`, `MAPS-V2-20251202-005930`, `MAPS-V2-20251211-005930`, `MAPS-V2-20251222-005930`, `MAPS-V2-20260105-005930`, `MAPS-V2-20260114-005930`, `MAPS-V2-20260123-005930`.
- 요약 UTF-8 SHA-256: `0c42f1c1093034e4d94f8b87b956cb6c86c2f8b7e5b6591b23a8e687afb3fc6a`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 삼성전자 2025년 3분기 실적 발표의 발행 주체·문서 종류·관측 종료일2025-09-30가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 연결 매출86.1·영업이익12.2조원과 DS 매출33.1·영업이익7.0조원의 단위·범위가 맞는가? | 대기 / ___ |
| C3·내용 | HBM3E 판매/서버SSD 수요·일회성 비용과 HBM4 샘플/2026년 양산 계획을 구분했는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 공식 뉴스룸의 Korea on October 30, 2025 표시. 원문 HTTP 저장 2회 실패 후 공식 페이지 웹 추출본 보존. 시각은 추정하지 않음. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## sk-q3

**SK하이닉스 2025년 3분기 실적 발표**

- 원 출처: [공식 발표](https://news.skhynix.com/en/sk-hynix-announces-3q25-financial-results/). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/raw/sk_q3.html>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:66>) · JSON Pointer `/sources/1/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/1/evidence/0/content`. 전체9개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [sk_q3.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/sk_q3.txt:1>) — `Seoul, October 29, 2025` → 1행; `24.4489` → 1행; `11.3834` → 1행; `12.5975` → 1행; `preliminary` → 1행; `fourth quarter` → 1행
- 공개 범위: **[2025-10-29T00:00:00+09:00, 2025-10-30T00:00:00+09:00) KST** · 원 시간대 `Asia/Seoul` · 정밀도 `day`.
- 관측 종료일 `2025-09-30` / 수집시각 `2026-10-08T01:30:25.128852+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20251103-000660`, `MAPS-V2-20251112-000660`, `MAPS-V2-20251121-000660`, `MAPS-V2-20251202-000660`, `MAPS-V2-20251211-000660`, `MAPS-V2-20251222-000660`, `MAPS-V2-20260105-000660`, `MAPS-V2-20260114-000660`, `MAPS-V2-20260123-000660`.
- 요약 UTF-8 SHA-256: `1b82dd091b903e1e08955ac7ce784422702ca91dfea3a30dcdd0226618a31527`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | SK하이닉스 2025년 3분기 실적 발표의 발행 주체·문서 종류·관측 종료일2025-09-30가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 매출24.4489·영업이익11.3834·순이익12.5975조원을 서로 바꾸거나 확정 실적으로 표현하지 않았는가? | 대기 / ___ |
| C3·내용 | 4분기 HBM4 출하·다음 해 판매/투자 확대를 당시 계획으로 보존하고 K-IFRS 잠정치 한계를 적었는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 본문 Seoul, October 29, 2025와 잠정 실적 기준일을 대조. 현재 페이지의 별도 AI Summary·추천 기사·탐색 메뉴는 추출에서 제외. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## fed-oct-statement

**2025년 10월 FOMC 정책 성명**

- 원 출처: [공식 발표](https://www.federalreserve.gov/newsevents/pressreleases/monetary20251029a.htm). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/raw/fed_oct_statement.html>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:106>) · JSON Pointer `/sources/2/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/0/evidence/1/content`. 전체8개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [fed_oct_statement.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/fed_oct_statement.txt:1>) — `October 29, 2025` → 1행; `For release at 2:00 p.m. EDT` → 1행; `3-3/4 to 4` → 1행; `December 1` → 1행
- 공개 범위: **[2025-10-30T03:00:00+09:00, 2025-10-30T03:01:00+09:00) KST** · 원 시간대 `America/New_York` · 정밀도 `minute`.
- 관측 종료일 `2025-10-29` / 수집시각 `2026-10-08T01:30:25.129852+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20251103-005930`, `MAPS-V2-20251103-000660`, `MAPS-V2-20251112-005930`, `MAPS-V2-20251112-000660`, `MAPS-V2-20251121-005930`, `MAPS-V2-20251121-000660`, `MAPS-V2-20251202-005930`, `MAPS-V2-20251202-000660`.
- 요약 UTF-8 SHA-256: `b957f84c3f0cce12d17fa1a373355126a2942064fafa524b8da41eacea412eb2`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 2025년 10월 FOMC 정책 성명의 발행 주체·문서 종류·관측 종료일2025-10-29가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 0.25%p 인하와 목표3.75~4.00%, Miran/Schmid의 서로 다른 반대 방향이 원 성명과 같은가? | 대기 / ___ |
| C3·내용 | 12월1일 자산축소 종료 결정·고용 하방 위험·높은 물가를 당시 결정/평가로 표현했는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 성명의 October 29, 2025 / For release at 2:00 p.m. EDT 표시. 회의 의사록과 구분. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## samsung-fy25

**삼성전자 2025년 4분기 및 연간 실적**

- 원 출처: [공식 발표](https://news.samsung.com/global/samsung-electronics-announces-fourth-quarter-and-fy-2025-results). 보존본: [web_tool_extract_not_origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_releases.web.json>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:292>) · JSON Pointer `/sources/6/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/27/evidence/0/content`. 전체9개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [samsung_fy25.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/samsung_fy25.txt:1>) — `January 29, 2026` → 1행; `93.8` → 2,3행; `20.1` → 2,3행; `333.6` → 3행; `43.6` → 3행; `44.0` → 4행; `16.4` → 4행
- 공개 범위: **[2026-01-29T00:00:00+09:00, 2026-01-30T00:00:00+09:00) KST** · 원 시간대 `Asia/Seoul` · 정밀도 `day`.
- 관측 종료일 `2025-12-31` / 수집시각 `2026-10-08T02:19:08.413500+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260203-005930`, `MAPS-V2-20260212-005930`, `MAPS-V2-20260226-005930`, `MAPS-V2-20260310-005930`, `MAPS-V2-20260319-005930`, `MAPS-V2-20260330-005930`, `MAPS-V2-20260408-005930`, `MAPS-V2-20260417-005930`, `MAPS-V2-20260428-005930`.
- 요약 UTF-8 SHA-256: `d906b1f97e503de6969d4ad9bfc52438e5e3aba1da4dd1998d8bfef3b27c9fdd`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 삼성전자 2025년 4분기 및 연간 실적의 발행 주체·문서 종류·관측 종료일2025-12-31가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 4분기93.8/20.1, 연간333.6/43.6, DS44.0/16.4조원을 매출/영업이익·기간별로 정확히 구분했는가? | 대기 / ___ |
| C3·내용 | 01-08 잠정치와 01-29 실적 발표를 별도 판본으로 유지하고 후속 비교 수치로 소급 교체하지 않았는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 공식 뉴스룸 Korea on 날짜 표시. 웹 도구 추출 보존 시각을 retrieved_at으로 기록. 공개 시각은 추정하지 않음. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## samsung-q1-26

**삼성전자 2026년 1분기 실적**

- 원 출처: [공식 발표](https://news.samsung.com/global/samsung-electronics-announces-first-quarter-2026-results). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/samsung_q1_26.raw>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:335>) · JSON Pointer `/sources/7/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/54/evidence/0/content`. 전체2개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [samsung_q1_26.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/samsung_q1_26.txt:1>) — `2026-04-30T08:55:00+09:00` → 1행; `133.9` → 3행; `57.2` → 3행; `81.7` → 3행; `53.7` → 3행; `HBM4` → 3행
- 공개 범위: **[2026-04-30T00:00:00+09:00, 2026-05-01T00:00:00+09:00) KST** · 원 시간대 `Asia/Seoul` · 정밀도 `day`.
- 관측 종료일 `2026-03-31` / 수집시각 `2026-10-08T02:14:17.101919+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260511-005930`, `MAPS-V2-20260520-005930`.
- 요약 UTF-8 SHA-256: `0bfb2c41aa83a9d24ff2f8b420b63f6dfc29fbb6e4104b713dc527f50063c2e8`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 삼성전자 2026년 1분기 실적의 발행 주체·문서 종류·관측 종료일2026-03-31가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 연결 매출133.9/영업이익57.2, DS 매출81.7/영업이익53.7조원을 구분했는가? | 대기 / ___ |
| C3·내용 | HBM4·SOCAMM2 판매 개시와 2분기 HBM4E 샘플 공급 계획을 실현/전망으로 나눴는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 공식 HTML NewsArticle 게시 일시와 본문. 필터에는 보수적인 한국 날짜 단위를 적용. 08:55 표기가 최초 공개인지 수정 시각인지 확인하기 전 날짜 정밀도를 유지한다. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## samsung-q4-guidance

**삼성전자 2025년 4분기 잠정 실적 가이던스**

- 원 출처: [공식 발표](https://news.samsung.com/global/samsung-electronics-announces-earnings-guidance-for-fourth-quarter-2025). 보존본: [web_tool_extract_not_origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_q4_guidance.web.json>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:377>) · JSON Pointer `/sources/8/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/21/evidence/1/content`. 전체2개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [samsung_q4_guidance.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/samsung_q4_guidance.txt:1>) — `January 8, 2026` → 1행; `Approximately 93` → 3행; `Approximately 20` → 4행; `92 trillion to 94` → 6행; `19.9 trillion to 20.1` → 7행
- 공개 범위: **[2026-01-08T00:00:00+09:00, 2026-01-09T00:00:00+09:00) KST** · 원 시간대 `Asia/Seoul` · 정밀도 `day`.
- 관측 종료일 `2025-12-31` / 수집시각 `2026-10-08T02:19:25.140826+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260114-005930`, `MAPS-V2-20260123-005930`.
- 요약 UTF-8 SHA-256: `0ee34aa58c1ab4e0e2ef6be98d529f1d3fe1ebeba8979390bb3d4f3ebd2187f6`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 삼성전자 2025년 4분기 잠정 실적 가이던스의 발행 주체·문서 종류·관측 종료일2025-12-31가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 대표값93/20조원과 매출92~94·영업이익19.9~20.1조원 범위/중앙값을 정확히 옮겼는가? | 대기 / ___ |
| C3·내용 | 잠정 추정치임을 유지하고 01-29의93.8/20.1조원 발표로 덮어쓰지 않았는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 공식 뉴스룸 Korea on 날짜 표시. 웹 도구 추출 보존 시각을 retrieved_at으로 기록. 공개 시각은 추정하지 않음. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## samsung-q1-guidance

**삼성전자 2026년 1분기 잠정 실적 가이던스**

- 원 출처: [공식 발표](https://news.samsung.com/global/samsung-electronics-announces-earnings-guidance-for-first-quarter-2026). 보존본: [web_tool_extract_not_origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_releases.web.json>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:418>) · JSON Pointer `/sources/9/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/45/evidence/1/content`. 전체3개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [samsung_q1_guidance.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/samsung_q1_guidance.txt:1>) — `April 7, 2026` → 1행; `133` → 3행; `57.2` → 4행; `132 trillion to 134` → 6행; `57.1 trillion to 57.3` → 7행
- 공개 범위: **[2026-04-07T00:00:00+09:00, 2026-04-08T00:00:00+09:00) KST** · 원 시간대 `Asia/Seoul` · 정밀도 `day`.
- 관측 종료일 `2026-03-31` / 수집시각 `2026-10-08T02:19:08.413500+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260408-005930`, `MAPS-V2-20260417-005930`, `MAPS-V2-20260428-005930`.
- 요약 UTF-8 SHA-256: `b61fb37464db775dec165582f5fff377f9eab66aab502efb42e0b53fcddde79a`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 삼성전자 2026년 1분기 잠정 실적 가이던스의 발행 주체·문서 종류·관측 종료일2026-03-31가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 대표값133/57.2조원과 매출132~134·영업이익57.1~57.3조원 범위/중앙값을 정확히 옮겼는가? | 대기 / ___ |
| C3·내용 | 잠정 추정치임을 유지하고 04-30의133.9/57.2조원 발표와 섞지 않았는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 공식 뉴스룸 Korea on 날짜 표시. 웹 도구 추출 보존 시각을 retrieved_at으로 기록. 공개 시각은 추정하지 않음. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## sk-fy25

**SK하이닉스 2025년 4분기 및 연간 실적**

- 원 출처: [공식 발표](https://news.skhynix.com/en/sk-hynix-announces-fy25-financial-results/). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/sk_fy25.raw>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:459>) · JSON Pointer `/sources/10/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/28/evidence/0/content`. 전체8개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [sk_fy25.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/sk_fy25.txt:1>) — `Seoul, January 28, 2026` → 1행; `97.1467` → 1행; `47.2063` → 1행; `42.9479` → 1행; `32.8267` → 1행; `19.1696` → 1행; `15.2460` → 1행
- 공개 범위: **[2026-01-28T00:00:00+09:00, 2026-01-29T00:00:00+09:00) KST** · 원 시간대 `Asia/Seoul` · 정밀도 `day`.
- 관측 종료일 `2025-12-31` / 수집시각 `2026-10-08T02:14:37.102996+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260203-000660`, `MAPS-V2-20260212-000660`, `MAPS-V2-20260226-000660`, `MAPS-V2-20260310-000660`, `MAPS-V2-20260319-000660`, `MAPS-V2-20260330-000660`, `MAPS-V2-20260408-000660`, `MAPS-V2-20260417-000660`.
- 요약 UTF-8 SHA-256: `6d4ba1a7924bb7488b2d9854292eb28a3c8114c8beb9e91f24f26355181485d2`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | SK하이닉스 2025년 4분기 및 연간 실적의 발행 주체·문서 종류·관측 종료일2025-12-31가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 연간97.1467/47.2063/42.9479조원과 4분기32.8267/19.1696/15.2460조원을 매출/영업이익/순이익 순으로 구분했는가? | 대기 / ___ |
| C3·내용 | HBM·서버 일반 메모리 수요 설명은 회사 발표의 설명으로 한정하고 주가 상승 원인으로 확대하지 않았는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 공식 발표 본문의 날짜 확인. 현재 별도 AI Summary·추천 기사·탐색 메뉴를 요약에 사용하지 않음. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## sk-q1-26

**SK하이닉스 2026년 1분기 실적**

- 원 출처: [공식 발표](https://news.skhynix.com/en/q1-2026-business-results/). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/sk_q1_26.raw>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:502>) · JSON Pointer `/sources/11/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/52/evidence/0/content`. 전체3개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [sk_q1_26.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/sk_q1_26.txt:1>) — `Seoul, April 23, 2026` → 1행; `52.5763` → 1행; `37.6103` → 1행; `40.3459` → 1행
- 보조 검색 위치: [sk_release_index.raw](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/discovery/sk_release_index.raw:425>) — `q1-2026-business-results` → 425행; `April 22, 2026` → 436,467행
- 공개 범위: **[2026-04-23T00:00:00+09:00, 2026-04-24T00:00:00+09:00) KST** · 원 시간대 `Asia/Seoul` · 정밀도 `day`.
- 관측 종료일 `2026-03-31` / 수집시각 `2026-10-08T02:14:37.585305+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260428-000660`, `MAPS-V2-20260511-000660`, `MAPS-V2-20260520-000660`.
- 요약 UTF-8 SHA-256: `ae694ef6bf5b144df71786f269558a6bcab9da74e8b7dce15e2f1ab602ca9b8c`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | SK하이닉스 2026년 1분기 실적의 발행 주체·문서 종류·관측 종료일2026-03-31가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 매출52.5763·영업이익37.6103·순이익40.3459조원의 숫자·단위·기간이 맞는가? | 대기 / ___ |
| C3·내용 | AI 인프라 수요와 HBM/서버DRAM/eSSD 판매 설명을 원문 수준으로 유지하고 목록/본문 날짜 차이를 숨기지 않았는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 공식 발표 본문의 날짜 확인. 현재 별도 AI Summary·추천 기사·탐색 메뉴를 요약에 사용하지 않음. 목록 4/22와 본문 4/23이 달라 더 늦은 본문 4/23의 하루가 지난 뒤에만 허용. 정확한 최초 공개 시각은 미확인. 목록425행의 해당 기사 URL과436행의 날짜를 함께 대조한다.467행의 다른 날짜 검색 결과와 혼동하지 않는다. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## fed-dec25

**2025년 12월 FOMC 정책 성명**

- 원 출처: [공식 발표](https://www.federalreserve.gov/newsevents/pressreleases/monetary20251210a.htm). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_dec25.raw>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:553>) · JSON Pointer `/sources/12/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/12/evidence/1/content`. 전체10개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [fed_dec25.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/fed_dec25.txt:1>) — `December 10, 2025` → 1행; `For release at 2:00 p.m. EST` → 1행; `lower the target range` → 1행; `3-1/2 to 3‑3/4` → 1행
- 공개 범위: **[2025-12-11T04:00:00+09:00, 2025-12-11T04:01:00+09:00) KST** · 원 시간대 `America/New_York` · 정밀도 `minute`.
- 관측 종료일 `2025-12-10` / 수집시각 `2026-10-08T02:14:37.663594+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20251211-005930`, `MAPS-V2-20251211-000660`, `MAPS-V2-20251222-005930`, `MAPS-V2-20251222-000660`, `MAPS-V2-20260105-005930`, `MAPS-V2-20260105-000660`, `MAPS-V2-20260114-005930`, `MAPS-V2-20260114-000660`, `MAPS-V2-20260123-005930`, `MAPS-V2-20260123-000660`.
- 요약 UTF-8 SHA-256: `487908dfeca231c7ac7b90def65f43b7e2d7f3d6d27dc2c3a51e998fb9c8a2a5`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 2025년 12월 FOMC 정책 성명의 발행 주체·문서 종류·관측 종료일2025-12-10가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 0.25%p 인하와 목표3.50~3.75%가 맞으며 유지 결정으로 잘못 옮기지 않았는가? | 대기 / ___ |
| C3·내용 | 고용 하방 위험·높은 물가·향후 자료와 위험 균형에 따른 조정을 확정 전망으로 바꾸지 않았는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 성명 본문 날짜 및 2:00 p.m. EST/EDT 표기 확인. 미국 동부 표준시·서머타임 오프셋 구분. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## fed-jan26

**2026년 1월 FOMC 정책 성명**

- 원 출처: [공식 발표](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260128a.htm). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_jan26.raw>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:590>) · JSON Pointer `/sources/13/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/27/evidence/1/content`. 전체8개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [fed_jan26.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/fed_jan26.txt:1>) — `January 28, 2026` → 1행; `For release at 2:00 p.m. EST` → 1행; `maintain the target range` → 1행; `3‑1/2 to 3‑3/4` → 1행
- 공개 범위: **[2026-01-29T04:00:00+09:00, 2026-01-29T04:01:00+09:00) KST** · 원 시간대 `America/New_York` · 정밀도 `minute`.
- 관측 종료일 `2026-01-28` / 수집시각 `2026-10-08T02:14:38.264561+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260203-005930`, `MAPS-V2-20260203-000660`, `MAPS-V2-20260212-005930`, `MAPS-V2-20260212-000660`, `MAPS-V2-20260226-005930`, `MAPS-V2-20260226-000660`, `MAPS-V2-20260310-005930`, `MAPS-V2-20260310-000660`.
- 요약 UTF-8 SHA-256: `e60cb4c47d540e5f3be10b3dbdfdc773d8c2a88d4ddab9e1672c023937d7b998`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 2026년 1월 FOMC 정책 성명의 발행 주체·문서 종류·관측 종료일2026-01-28가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 목표3.50~3.75% 유지가 맞으며 인하로 표현하지 않았는가? | 대기 / ___ |
| C3·내용 | 견조한 활동·낮은 고용 증가·실업률 안정 조짐·높은 물가의 조건부 표현이 보존됐는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 성명 본문 날짜 및 2:00 p.m. EST/EDT 표기 확인. 미국 동부 표준시·서머타임 오프셋 구분. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## fed-mar26

**2026년 3월 FOMC 정책 성명**

- 원 출처: [공식 발표](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260318a.htm). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_mar26.raw>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:627>) · JSON Pointer `/sources/14/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/39/evidence/1/content`. 전체10개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [fed_mar26.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/fed_mar26.txt:1>) — `March 18, 2026` → 1행; `For release at 2:00 p.m. EDT` → 1행; `maintain the target range` → 1행; `3‑1/2 to 3‑3/4` → 1행; `Middle East` → 1행
- 공개 범위: **[2026-03-19T03:00:00+09:00, 2026-03-19T03:01:00+09:00) KST** · 원 시간대 `America/New_York` · 정밀도 `minute`.
- 관측 종료일 `2026-03-18` / 수집시각 `2026-10-08T02:14:38.645052+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260319-005930`, `MAPS-V2-20260319-000660`, `MAPS-V2-20260330-005930`, `MAPS-V2-20260330-000660`, `MAPS-V2-20260408-005930`, `MAPS-V2-20260408-000660`, `MAPS-V2-20260417-005930`, `MAPS-V2-20260417-000660`, `MAPS-V2-20260428-005930`, `MAPS-V2-20260428-000660`.
- 요약 UTF-8 SHA-256: `08e734dcd2b2eea4b0438351663b4e3b5b7170a03ef00bb3c1bd3b9fcea6e51e`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 2026년 3월 FOMC 정책 성명의 발행 주체·문서 종류·관측 종료일2026-03-18가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 목표3.50~3.75% 유지와 경제/고용/물가의 표현이 성명과 같은가? | 대기 / ___ |
| C3·내용 | 중동 상황의 영향은 불확실하다는 평가를 실제 영향 확인으로 바꾸지 않았는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 성명 본문 날짜 및 2:00 p.m. EST/EDT 표기 확인. 미국 동부 표준시·서머타임 오프셋 구분. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**


## fed-apr26

**2026년 4월 FOMC 정책 성명**

- 원 출처: [공식 발표](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260429a.htm). 보존본: [origin_html](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_apr26.raw>).
- 기존 요약: [레지스트리 해당 행](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:665>) · JSON Pointer `/sources/15/content`.
- 첫 사례 복사본: [구 초안](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json>) · `/cases/54/evidence/1/content`. 전체4개 연결 위치는 JSON `uses`에 있다.
- 보조 검색 위치: [fed_apr26.txt](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/fed_apr26.txt:1>) — `April 29, 2026` → 1행; `For release at 2:00 p.m. EDT` → 1행; `maintain the target range` → 1행; `3‑1/2 to 3‑3/4` → 1행; `global energy prices` → 1행
- 공개 범위: **[2026-04-30T03:00:00+09:00, 2026-04-30T03:01:00+09:00) KST** · 원 시간대 `America/New_York` · 정밀도 `minute`.
- 관측 종료일 `2026-04-29` / 수집시각 `2026-10-08T02:14:38.737820+00:00`. 수집시각은 공개시각이 아니다.
- 적용 사례: `MAPS-V2-20260511-005930`, `MAPS-V2-20260511-000660`, `MAPS-V2-20260520-005930`, `MAPS-V2-20260520-000660`.
- 요약 UTF-8 SHA-256: `fb9763929c89028e432fd1c48ef5ba810b97cdaafd65e097b3a6c79d36e6c62d`. 정규화 파일 해시와 구분한다.
- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.

| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |
|---|---|---|
| C1·내용 | 2026년 4월 FOMC 정책 성명의 발행 주체·문서 종류·관측 종료일2026-04-29가 요약과 맞는가? | 대기 / ___ |
| C2·내용 | 목표3.50~3.75% 유지와 에너지 가격/물가 설명이 성명에 있는 내용인가? | 대기 / ___ |
| C3·내용 | 중동·전망 불확실성을 이후 실현 결과 또는 한국 종목 가격 반응으로 확대하지 않았는가? | 대기 / ___ |
| C4·내용 | 원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가? | 대기 / ___ |
| A1·시각 | 발표 표기와 원 시간대를 확인했는가? 성명 본문 날짜 및 2:00 p.m. EST/EDT 표기 확인. 미국 동부 표준시·서머타임 오프셋 구분. | 대기 / ___ |
| A2·시각 | 기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가? | 대기 / ___ |
| V1·판본 | 해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가? | 대기 / ___ |
| V2·판본 | 정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가? | 대기 / ___ |

**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**

## 검증 범위와 다음 작업

기존 요약13개 UTF-8 해시와 선택된 사례의85복사본이 일치하며, 보조14파일의 검색어 위치를 연결했다. 기록된 시간 범위로85연결이 cutoff 전임을 확인했으나 당시 공개 사실을 인증하지 않는다. 원본12파일을 포함한 전체 입력 해시는 기계 판독 JSON에 있다. 질문104개를 사람 검수104건으로 세지 않는다.

요약 레지스트리31항목·구 초안60사례를 파싱해 대상13문서/40사례를 연결했다. 선택 범위 밖 자료의 준비 열람 가능성까지 E09로 기록한다. 보조 추출문을 읽었으며 이는 사람 승인·독립 AI 사실 검토·모델 입력 적재와 다르다. 기존E01~E08과 미노출 미인증 상태를 유지한다.

- 바로 시작: 첫 문서 `samsung_q3`의 C1~C4를 사람이 원문/요약과 대조하고 근거·메모를 작성한다. 기계적으로 준비 가능한 후속 작업은 가격40창·달력40대상의 공개시각/판본/조정 근거 체크시트다.
- 공식 자료/사람 판단 대기: 13문서 내용 검수·당시 판본, 하이닉스 Q1 목록04-22/본문04-23, 삼성전자 Q1 08:55 표기의 성격. 가격/달력·기업행동 범위·팀 노출 승인도 별도다.
- 사용자 지정 대기: 삼성전자 배당락4건, 하이닉스73주 취득일/정산·남은 보상 수량·02-06 표기 이유. 이번 재조회/문의 없음.
- 기존 요약이나 원본을 수정할 때는 새 검수 판본을 만들어 변경 이유·이전/이후 해시를 남긴다. 그 수정으로 영향을 받는 사례를 `uses`에서 찾아 다시 검수한다. 이전 실험/증거는 덮어쓰지 않는다.

생산 코드·평가 규칙은 변경하지 않았다. 모델/API·네트워크·실제 정답/예측 생성0, 추가 프로젝트 API 비용$0. 앞서 통과한 전체183개 회귀는 반복하지 않았다.
