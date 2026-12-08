# 남은 11문서의 확보 근거·보존 형식·검수 우선순위

작성일: 2026-10-18 KST · 상태: **목록과 검수 순서 준비 완료 / 사람 판정·당시 판본 확인 대기**

삼성전자 2025년 3분기 실적과 2025년 10월 FOMC는 [앞선 보충표](DOCUMENT_EVIDENCE_SUPPLEMENT_20261018.md)에 있으므로 제외했다. 이번에는 [13문서 체크시트](DOCUMENT_HUMAN_CHECKLIST_20261017.md)의 나머지 11개를 대상으로 기존 파일의 형식·해시·수집 기록·요약 위치를 연결했다. 새 원문을 확보하거나 11개 내용을 전부 대조해 승인한 작업은 아니다.

## 현재 확보 수준

| 구분 | 확인 결과 | 남은 일 |
|---|---|---|
| 원문 보존 | 8문서의 HTML 저장본과 수집 영수증이 연결됨 | 당시 판본·정정 범위·내용 사람 검수 |
| 웹 추출문 보존 | 삼성 FY2025, 2026년 1분기 잠정실적, 2025년 4분기 잠정실적 3문서 | 원 HTML 또는 공식 대체 원문과 기존 추출문의 대응 확보 |
| 파일 구성 | 원자료 컨테이너 10개, 문서별 TXT 11개, 하이닉스 목록 HTML 1개 | 두 삼성 문서가 같은 JSON 컨테이너를 공유하므로 문서 수와 파일 수를 구분 |
| 적용 사례 | 문서-사례 연결 68건, 중복 제거 시 36사례 | 전체 40사례 중 연결 범위이며 68개의 독립 표본이나 적격 사례가 아님 |
| 당시 판본 | 조사한 연결 장부에서 11문서 모두 cutoff 이전 판본 근거 미연결 | 당시 원 배포/보존본과 현재 선택 내용의 비교 필요. 보존본이 어디에도 없다는 뜻은 아님 |
| 사람 판정 | 88질문·33영역 대기, 이번 11문서 승인 0/11 | 기존 전체 문서 승인 0/13·전체 적격 0/40·실행 차단 유지 |

HTML 8개는 기존 영수증의 URL·바이트 수·SHA-256과 대조했다. 확장자 `.raw`도 내용은 HTML이다. 11문서의 수집 기록은 2026-10-08로 해당 평가 시점보다 늦다. 현재 저장본의 해시가 맞는 것과 평가 당시 같은 내용을 볼 수 있었다는 것은 각각 확인해야 한다. 공식 HTML도 원문 근거가 될 수 있으므로 모든 문서를 PDF로 다시 확보해야 하는 것은 아니다.

## 검수 순서

**하이닉스 3분기를 먼저** 검수해 2025-11-03 첫 하이닉스 사례의 경로를 마련한다. 다음은 연결 사례가 많은 순서로 진행한다. 동률이면 원 HTML 부족 → 두 종목 공통 FOMC → 이른 첫 cutoff → 문서 ID 순이다. 이는 작업 순서이며 평가 가중치·표본 제외·승인 규칙은 바꾸지 않는다.

| 순서 | 문서 ID · 문서 | 연결 건수 | 적용 cutoff 날짜 범위(KST 09:00) | 보존 형식 | 중점 확인 |
|---|---|---:|---|---|---|
| 1 | `sk_q3` · SK하이닉스 2025년 3분기 실적 발표 | 9 | 2025-11-03 ~ 2026-01-23 | 원 HTML | 매출·영업이익·순이익 및 K-IFRS 잠정치, HBM4 출하/다음 해 투자 계획, AI Summary와 기사 본문 구분 |
| 2 | `fed_dec25` · 2025년 12월 FOMC 정책 성명 | 10 | 2025-12-11 ~ 2026-01-23 | 원 HTML | 금리 인하와 유지 결정 구분, 14:00 EST 원 시간대와 성명 본문 범위 |
| 3 | `fed_mar26` · 2026년 3월 FOMC 정책 성명 | 10 | 2026-03-19 ~ 2026-04-28 | 원 HTML | 금리 유지·중동 영향의 불확실성 표현, 14:00 EDT, EST와 오프셋 구분 |
| 4 | `samsung_fy25` · 삼성전자 2025년 4분기 및 연간 실적 | 9 | 2026-02-03 ~ 2026-04-28 | 웹 추출 JSON | 4분기·연간·DS 수치 구분, 01-08 잠정치와 01-29 발표 구분, 공유 웹 추출 컨테이너의 정확한 기사 선택 |
| 5 | `fed_jan26` · 2026년 1월 FOMC 정책 성명 | 8 | 2026-02-03 ~ 2026-03-10 | 원 HTML | 금리 유지와 조건부 경제 평가, 14:00 EST, 후속 성명·회의록과 구분 |
| 6 | `sk_fy25` · SK하이닉스 2025년 4분기 및 연간 실적 | 8 | 2026-02-03 ~ 2026-04-17 | 원 HTML | 연간/4분기의 매출·영업이익·순이익 구분, 회사의 수요 설명과 주가 원인 추론 분리 |
| 7 | `fed_apr26` · 2026년 4월 FOMC 정책 성명 | 4 | 2026-05-11 ~ 2026-05-20 | 원 HTML | 금리 유지·에너지 가격·물가 설명, 14:00 EDT, 이후 실현 결과를 소급하지 않음 |
| 8 | `samsung_q1_guidance` · 삼성전자 2026년 1분기 잠정 실적 가이던스 | 3 | 2026-04-08 ~ 2026-04-28 | 웹 추출 JSON | 잠정 범위·중앙값과 04-30 후속 실적 구분, 공유 웹 추출 컨테이너에서 해당 기사만 선택 |
| 9 | `sk_q1_26` · SK하이닉스 2026년 1분기 실적 | 3 | 2026-04-28 ~ 2026-05-20 | 원 HTML | 목록 04-22와 본문 04-23의 날짜 차이, 매출·영업이익·순이익, AI Summary 혼입 방지 |
| 10 | `samsung_q4_guidance` · 삼성전자 2025년 4분기 잠정 실적 가이던스 | 2 | 2026-01-14 ~ 2026-01-23 | 웹 추출 JSON | 잠정 대표값·범위·중앙값 구분, 01-29 실적을 01-14·01-23 사례에 소급하지 않음 |
| 11 | `samsung_q1_26` · 삼성전자 2026년 1분기 실적 | 2 | 2026-05-11 ~ 2026-05-20 | 원 HTML | 연결/DS 수치와 HBM4·SOCAMM2 실적/전망 구분, datePublished·dateModified의 역할 검수 |

보존본 회수나 공식 설명이 대기이면 대기 이유를 남기고 다음 문서로 진행한다. 순서와 독립적으로 원 HTML이 부족한 삼성 3건의 회수 가능 경로와 하이닉스 1분기의 날짜 차이를 조사할 수 있다. 이번에는 외부 조회·문의·회수를 실행하지 않았다.

## 문서별 근거를 여는 위치

아래 “추출문”은 기존 보조 파일이며 전체 원문이라는 보증은 아니다. “기존 요약”은 평가 후보에 쓰였던 레지스트리 내용이다. 원 체크시트 JSON의 문서 포인터 아래 `questions`에 C1~C4(내용)·A1~A2(공개 범위)·V1~V2(당시 판본/정정) 질문이 있다. 실제 검수자는 해당 질문에 이름·판정시각·근거·적용 범위·메모를 기록한다.

### 1. SK하이닉스 2025년 3분기 실적 발표 — `sk_q3`

- 확보 근거: [원 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/raw/sk_q3.html>) · [공식 원 URL](https://news.skhynix.com/en/sk-hynix-announces-3q25-financial-results/).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/sk_q3.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:66>)의 `/sources/1/content`. 원 체크시트 포인터 `/documents/1/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/raw/receipts.json>) `/1` — HTML 저장 성공(HTTP 200).
- 기존 공개 후보: `2025-10-29` (Asia/Seoul, 날짜 전체). 첫 사용 cutoff `2025-11-03T09:00:00+09:00` 이전 판본 증거는 대기.
- 대기: C/A/V 사람 판정, cutoff 이전 원 배포·보존본, 정정·교체 조사 범위와 승인할 판본.

### 2. 2025년 12월 FOMC 정책 성명 — `fed_dec25`

- 확보 근거: [원 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_dec25.raw>) · [공식 원 URL](https://www.federalreserve.gov/newsevents/pressreleases/monetary20251210a.htm).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/fed_dec25.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:553>)의 `/sources/12/content`. 원 체크시트 포인터 `/documents/9/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/6` — HTML 저장 성공(HTTP 200); [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/6`.
- 기존 공개 후보: `2025-12-10T14:00:00-05:00` (America/New_York, EST(UTC−05), 분 전체). 첫 사용 cutoff `2025-12-11T09:00:00+09:00` 이전 판본 증거는 대기.
- 대기: C/A/V 사람 판정, cutoff 이전 원 배포·보존본, 정정·교체 조사 범위와 승인할 판본.

### 3. 2026년 3월 FOMC 정책 성명 — `fed_mar26`

- 확보 근거: [원 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_mar26.raw>) · [공식 원 URL](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260318a.htm).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/fed_mar26.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:627>)의 `/sources/14/content`. 원 체크시트 포인터 `/documents/11/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/8` — HTML 저장 성공(HTTP 200); [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/8`.
- 기존 공개 후보: `2026-03-18T14:00:00-04:00` (America/New_York, EDT(UTC−04), 분 전체). 첫 사용 cutoff `2026-03-19T09:00:00+09:00` 이전 판본 증거는 대기.
- 대기: C/A/V 사람 판정, cutoff 이전 원 배포·보존본, 정정·교체 조사 범위와 승인할 판본.

### 4. 삼성전자 2025년 4분기 및 연간 실적 — `samsung_fy25`

- 확보 근거: [웹 도구 추출 JSON 문자열](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_releases.web.json>) · [공식 원 URL](https://news.samsung.com/global/samsung-electronics-announces-fourth-quarter-and-fy-2025-results).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/samsung_fy25.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:292>)의 `/sources/6/content`. 원 체크시트 포인터 `/documents/3/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/0` — 원문 요청 ReadTimeout, 저장 실패; [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/0`.
- 기존 공개 후보: `2026-01-29` (Asia/Seoul, 날짜 전체). 첫 사용 cutoff `2026-02-03T09:00:00+09:00` 이전 판본 증거는 대기.
- 원문 보완: JSON 최상위 문자열을 해제한 텍스트의 163·164행에 위 공식 URL이 있다. 파일 자체는 1행이다. 원 HTML/공식 대체 자료와 추출문의 대응·당시 판본을 추가 확보해야 한다.

### 5. 2026년 1월 FOMC 정책 성명 — `fed_jan26`

- 확보 근거: [원 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_jan26.raw>) · [공식 원 URL](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260128a.htm).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/fed_jan26.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:590>)의 `/sources/13/content`. 원 체크시트 포인터 `/documents/10/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/7` — HTML 저장 성공(HTTP 200); [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/7`.
- 기존 공개 후보: `2026-01-28T14:00:00-05:00` (America/New_York, EST(UTC−05), 분 전체). 첫 사용 cutoff `2026-02-03T09:00:00+09:00` 이전 판본 증거는 대기.
- 대기: C/A/V 사람 판정, cutoff 이전 원 배포·보존본, 정정·교체 조사 범위와 승인할 판본.

### 6. SK하이닉스 2025년 4분기 및 연간 실적 — `sk_fy25`

- 확보 근거: [원 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/sk_fy25.raw>) · [공식 원 URL](https://news.skhynix.com/en/sk-hynix-announces-fy25-financial-results/).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/sk_fy25.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:459>)의 `/sources/10/content`. 원 체크시트 포인터 `/documents/7/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/4` — HTML 저장 성공(HTTP 200); [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/4`.
- 기존 공개 후보: `2026-01-28` (Asia/Seoul, 날짜 전체). 첫 사용 cutoff `2026-02-03T09:00:00+09:00` 이전 판본 증거는 대기.
- 대기: C/A/V 사람 판정, cutoff 이전 원 배포·보존본, 정정·교체 조사 범위와 승인할 판본.

### 7. 2026년 4월 FOMC 정책 성명 — `fed_apr26`

- 확보 근거: [원 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/fed_apr26.raw>) · [공식 원 URL](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260429a.htm).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/fed_apr26.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:665>)의 `/sources/15/content`. 원 체크시트 포인터 `/documents/12/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/9` — HTML 저장 성공(HTTP 200); [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/9`.
- 기존 공개 후보: `2026-04-29T14:00:00-04:00` (America/New_York, EDT(UTC−04), 분 전체). 첫 사용 cutoff `2026-05-11T09:00:00+09:00` 이전 판본 증거는 대기.
- 대기: C/A/V 사람 판정, cutoff 이전 원 배포·보존본, 정정·교체 조사 범위와 승인할 판본.

### 8. 삼성전자 2026년 1분기 잠정 실적 가이던스 — `samsung_q1_guidance`

- 확보 근거: [웹 도구 추출 JSON 문자열](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_releases.web.json>) · [공식 원 URL](https://news.samsung.com/global/samsung-electronics-announces-earnings-guidance-for-first-quarter-2026).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/samsung_q1_guidance.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:418>)의 `/sources/9/content`. 원 체크시트 포인터 `/documents/6/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/2` — 원문 요청 ReadTimeout, 저장 실패; [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/3`.
- 기존 공개 후보: `2026-04-07` (Asia/Seoul, 날짜 전체). 첫 사용 cutoff `2026-04-08T09:00:00+09:00` 이전 판본 증거는 대기.
- 원문 보완: JSON 최상위 문자열을 해제한 텍스트의 286·287행에 위 공식 URL이 있다. 파일 자체는 1행이다. 원 HTML/공식 대체 자료와 추출문의 대응·당시 판본을 추가 확보해야 한다.

### 9. SK하이닉스 2026년 1분기 실적 — `sk_q1_26`

- 확보 근거: [원 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/sk_q1_26.raw>) · [공식 원 URL](https://news.skhynix.com/en/q1-2026-business-results/).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/sk_q1_26.txt>) · [목록 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/discovery/sk_release_index.raw>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:502>)의 `/sources/11/content`. 원 체크시트 포인터 `/documents/8/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/5` — HTML 저장 성공(HTTP 200); [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/5`.
- 기존 공개 후보: `2026-04-23` (Asia/Seoul, 날짜 전체). 첫 사용 cutoff `2026-04-28T09:00:00+09:00` 이전 판본 증거는 대기.
- 개별 대기: 목록 04-22와 본문 04-23의 차이, 정확한 첫 공개시각. 아래 날짜 해석을 적용한다.

### 10. 삼성전자 2025년 4분기 잠정 실적 가이던스 — `samsung_q4_guidance`

- 확보 근거: [웹 도구 추출 JSON 문자열](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/samsung_q4_guidance.web.json>) · [공식 원 URL](https://news.samsung.com/global/samsung-electronics-announces-earnings-guidance-for-fourth-quarter-2025).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/samsung_q4_guidance.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:377>)의 `/sources/8/content`. 원 체크시트 포인터 `/documents/5/questions`.
- 수집 기록: 조회한 영수증 집합에 이 문서의 원문 요청 기록 미연결; [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/2`.
- 기존 공개 후보: `2026-01-08` (Asia/Seoul, 날짜 전체). 첫 사용 cutoff `2026-01-14T09:00:00+09:00` 이전 판본 증거는 대기.
- 원문 보완: JSON 최상위 문자열을 해제한 텍스트의 1·2행에 위 공식 URL이 있다. 파일 자체는 1행이다. 원 HTML/공식 대체 자료와 추출문의 대응·당시 판본을 추가 확보해야 한다.

### 11. 삼성전자 2026년 1분기 실적 — `samsung_q1_26`

- 확보 근거: [원 HTML](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/samsung_q1_26.raw>) · [공식 원 URL](https://news.samsung.com/global/samsung-electronics-announces-first-quarter-2026-results).
- 대조 위치: [추출문 TXT](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/text/samsung_q1_26.txt>) · [기존 요약](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:335>)의 `/sources/7/content`. 원 체크시트 포인터 `/documents/4/questions`.
- 수집 기록: [기존 수집 영수증](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/receipts.json>) `/1` — HTML 저장 성공(HTTP 200); [출처 메모](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/source_notes.json>) `/1`.
- 기존 공개 후보: `2026-04-30` (Asia/Seoul, 날짜 전체). 첫 사용 cutoff `2026-05-11T09:00:00+09:00` 이전 판본 증거는 대기.
- 개별 대기: 현재 HTML의 게시/수정 메타데이터 18초 차이의 의미. 기존 날짜 단위를 유지한다.

## 혼동하기 쉬운 보존·시각 정보

**삼성 웹 추출문 3건:** `samsung_releases.web.json`은 여러 기사 결과를 담은 JSON 문자열이다. 첫 제목만 보고 FY2025나 1분기 잠정실적의 원문으로 판단하지 않는다. 공식 URL로 문서 구간을 선택한다. `source_notes.json`의 `web_lines`는 웹 도구가 붙인 L번호이므로 파일의 물리적 행이나 JSON 해제 후 행과 다르다. FY2025와 1분기 잠정실적의 기존 원 요청에는 ReadTimeout이 기록돼 있다. 4분기 잠정실적은 조회한 영수증 집합에 대응 요청 기록이 없어 실패 원인까지 단정하지 않는다. 이 과거 수집 실패는 이번 작업의 실행 실패 수에 넣지 않는다.

**하이닉스 1분기:** [목록의 대상 기사 URL](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/discovery/sk_release_index.raw:425>)에 이어 [같은 기사의 날짜](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/discovery/sk_release_index.raw:436>)는 2026-04-22, [본문 날짜](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/sk_q1_26.raw:275>)는 2026-04-23이다. 목록 467행은 다른 기사이므로 이 문서의 날짜 증거로 쓰지 않는다. 기존처럼 더 늦은 04-23의 날짜 전체 범위(04-24 00:00 KST 미만)를 유지한다. 첫 사용은 04-28 09:00 KST이므로 이 날짜 차이만으로 현재 사례의 시간 필터 결과가 바뀌지는 않는다. 차이의 원인·실제 공개시각·당시 판본은 대기다.

**삼성 1분기:** [현재 보존 HTML JSON-LD](<C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v2/releases/samsung_q1_26.raw:106>)에는 `datePublished=2026-04-30T08:55:00+09:00`, `dateModified=2026-04-30T08:55:18+09:00`가 있다. 이는 메타데이터의 18초 차이이며 실제 내용이 그때 바뀌었다는 증거는 아니다. 처음 공개된 정확한 시각으로 승인하거나 기존 날짜 단위를 분·초로 높이지 않는다. 최초 사용은 05-11 09:00 KST이다.

**발표와 정정의 역할:** 잠정실적을 이후 확정/상세 실적으로 소급 교체하지 않는다. 하이닉스 사업·반기보고서나 기업행동 감사 자료가 있다는 이유만으로 원 뉴스룸 기사의 당시 판본이 확인된 것으로 처리하지 않는다. FOMC도 성명·집행 부록·회의록을 구분하고 12월/1월 EST, 3월/4월 EDT를 유지한다.

## 다음 작업과 완료 기준

1. `sk_q3` 보존 HTML의 기사 본문·추출문·기존 요약을 대조해 C1~C4의 확인/수정 후보를 작성한다. AI Summary·메뉴를 기사 본문과 구분한다.
2. 같은 공식 URL의 **2025-11-03 09:00 KST 이전** 원 배포·보존본과 공식 정정 자료를 조사한다. 원 URL, 보존 시각, 회수 영수증, 해시, 비교 범위를 기록한다. 후속 수정본이 있으면 각 cutoff에 적용 가능한 판본을 나눈다.
3. 자료가 없거나 접근이 막히면 조사 범위·미확인 항목을 대기로 남기고 `fed_dec25` → `fed_mar26` → 표의 다음 문서로 이동한다. 별도의 원문 3건 보완·날짜 설명 조사와 사람 검수는 독립 진행할 수 있다.
4. 사람의 C/A/V 판정과 내용·시각·판본 승인 범위가 정해지면 원본 보존 후 새 정규화 파일·해시·승인 근거를 연결한다. 11개 중 일부 준비만으로 전체 40개 평가를 시작하지 않는다.

완료 기준은 문서마다 원문 위치·내용 대조·공개 범위·당시 판본/정정 범위·검수자 판정 또는 구체적 대기가 연결되는 것이다. 이 목록 자체는 승인서나 모델 입력이 아니다. 가격 최초 공개·정정·당시 판본, 달력/기업행동, 팀 노출 선언·사후 비교 규약도 기존 대기를 유지한다.

## 검증과 기록

로컬 검사 26/26 통과: 입력 파일 31/31개의 해시·바이트 수, 원문/추출문 행 위치 63개, 기존 요약 포인터 11개, 수집 영수증 포인터 10개·출처 메모 포인터 10개, 11문서 범위·순위·68연결/36사례·대기 상태를 확인했다. 새 문서·후속 보고서 구간·목록 행의 로컬 링크 70개에 누락이 없고 UTF-8/공백 검사와 `git diff --check`도 통과했다. 이는 근거 연결 검사이며 사람 승인·당시 판본 입증·예측 성능 검사가 아니다.

[구조화 목록·파일 해시·E19](results/remaining_document_review_priority_20261018.json) · [검증 기록](results/remaining_document_review_priority_validation_20261018.json) · [오늘 보고서](../reports/graduation/DAILY_UPDATE_20261018.md)

이번에는 기존 31개 입력 파일만 사용했다. 27개는 앞선 기록 해시와 대조하고 4개는 이번 목록 작성 시점의 입력 스냅샷으로 기록했다. 질문·수집 기록·실적/정책 표현의 재열람을 E19에 남겼으며 미노출 평가로 취급하지 않는다. 기존 E01~E18·실험 원문·요약·승인 장부·생산 코드는 보존했다.

외부 조회·다운로드·연락 0, 모델 실험 API·ARIMA·새 예측/정답/채점 0, 프로젝트 실험 API 추가 비용 $0, 실험 실패 0(미실행), 사람 검수·독립 AI 검토 0. 기존 가격·PDF·성능 검사는 재실행하지 않았다. 원 증빙은 MAPS 밖 `C:/Users/skht0/All_Agent/benchmarks/runs/`에도 있으므로 이 MD/JSON만 복사해 보존을 완료한 것으로 보지 않는다.
