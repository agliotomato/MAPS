# 삼성전자 3분기 실적·10월 FOMC 당시 판본 및 정정 이력

검수일: **2026-10-18 KST** · 사례: `MAPS-V2-20251103-005930` · 기준: **2025-11-03 09:00 KST = 2025-11-03 00:00 UTC**, 정확히 같은 시각은 제외.

**두 공식 PDF가 cutoff 전에 같은 바이트로 존재했다는 보존 증빙을 확보했다.** Internet Archive가 공식 URL에서 수집한 PDF 2개를 회수했고, 2026-10-17에 공식 서버에서 받은 파일과 SHA-256 및 실제 바이트가 모두 같았다. 기존 요약의 원출처인 삼성 뉴스룸과 FOMC HTML도 cutoff 이전 보존본과 대조했다. 이는 AI 자료 검수 완료이며, 사람 승인·생산 입력 적재 완료와 구분한다.

[구조화 결과·해시](results/historical_version_audit_20261018.json) · [내용 비교 기록](../outputs/historical_version_audit_20261018_v1/content_comparison.json) · [직전 PDF 대조](REPRESENTATIVE_PDF_REVIEW_20261017.md) · [오늘 보고서](../reports/graduation/DAILY_UPDATE_20261018.md)

## 1. 당시 PDF 보존본

| 항목 | 삼성전자 2025년 3분기 실적 | 2025년 10월 FOMC 성명 |
|---|---|---|
| 원 공식 URL | [삼성 IR PDF](https://images.samsung.com/is/content/samsung/assets/global/ir/docs/2025_3Q_conference_eng.pdf) | [연준 PDF](https://www.federalreserve.gov/monetarypolicy/files/monetary20251029a1.pdf) |
| 회수한 보존본 | [20251030152026 캡처](https://web.archive.org/web/20251030152026id_/https://images.samsung.com/is/content/samsung/assets/global/ir/docs/2025_3Q_conference_eng.pdf) | [20251029184121 캡처](https://web.archive.org/web/20251029184121id_/https://www.federalreserve.gov/monetarypolicy/files/monetary20251029a1.pdf) |
| 캡처 시각 UTC | 2025-10-30 15:20:26 | 2025-10-29 18:41:21 |
| 캡처 시각 KST | **2025-10-31 00:20:26** | **2025-10-30 03:41:21** |
| cutoff 전 여부 | 통과 | 통과 |
| 공식 현재 파일과 비교 | 2,413,000바이트 전체 일치 | 172,946바이트 전체 일치 |
| 반환된 PDF 캡처 수 | 10개, 그중 cutoff 전 1개 | 15개, 그중 cutoff 전 6개 |
| 반환된 캡처의 CDX digest | 10개 모두 같은 값 1종 | 15개 모두 같은 값 1종 |
| 로컬 보존본 | [삼성 보존 PDF](../outputs/historical_version_audit_20261018_v1/samsung_wayback_20251030152026.pdf) | [FOMC 보존 PDF](../outputs/historical_version_audit_20261018_v1/fomc_wayback_20251029184121.pdf) |

SHA-256:

- 삼성: `4f92fd0526f3f6ef5912027ff3eeca93c278eb237354091f0fb9e2615e6f5fde`
- FOMC: `a7ed111aafc91558c58ff47d594b6198bf616c9ffc48b3e61da640ba939a8efe`

증거 연결은 **공식 URL → CDX 캡처 시각·digest → 동일 시각의 원응답 재생 → Memento-Datetime·원 서버 응답시각 → 회수 바이트/SHA-256 → 전날 공식 파일**이다. 두 PDF 모두 HTTP 200이며 요청한 캡처 URL이 최종 URL과 같았다. 현재 공식 사이트로의 리다이렉트를 보존본으로 오인하지 않았다. CDX digest와 회수 원응답의 SHA-1 Base32도 대조했다. [PDF 회수 영수증](../outputs/historical_version_audit_20261018_v1/archived_pdf_and_correction_receipts.json)

**확인 범위:** 해당 파일이 적어도 위 캡처 시점에는 공식 URL에 존재했다는 증빙이다. 최초 공개시각을 새로 확정한 것은 아니며 캡처 사이 모든 순간의 무변경·모든 대체 URL·전체 정정 이력의 완전성을 증명하지 않는다. 10개·15개는 지정 CDX 조회가 반환한 캡처 수다. 모든 캡처 PDF를 다운로드한 수가 아니며, 실제 PDF 회수는 각각 1개다.

Internet Archive는 제3자 보존 서비스다. 공식기관이 직접 보증한 보존본으로 표현하지 않는다. FRASER의 [2025-10-30 수록 안내](https://fraser.stlouisfed.org/news)와 [회의 자료 목록](https://fraser.stlouisfed.org/title/federal-open-market-committee-meeting-minutes-transcripts-documents-677/meeting-october-28-29-2025-707800)도 찾았으나, 직접 회수는 연결 종료·시간 초과로 실패했다. 회의 묶음 수록일을 개별 성명 파일의 수록일로 단정하거나 후일 공개된 회의록을 cutoff 이전 자료로 쓰지 않았다. 이번 판본 확인의 주된 근거는 실제 회수한 Wayback 보존본이다.

## 2. 기존 요약의 원출처도 연결

삼성 발표 PDF와 뉴스룸은 별도 문서다. 어제 PDF에 직접 나오지 않는다고 구분한 서버 SSD·HBM4 샘플·2026년 양산 계획을 확인하기 위해 원 뉴스룸의 당시 HTML을 함께 확보했다.

| 대상 | 회수한 HTML 캡처 KST | 기존 자료와 비교한 범위 | 결과 |
|---|---|---|---|
| 삼성 뉴스룸 | 2025-10-30 10:40:38 / 2025-11-01 18:20:21 | 기존 추출문 13·14·19·20·22행의 문단 5개 × 보존본 2개 | **10/10 일치** |
| FOMC 성명 | 2025-10-30 03:23:59 / 2025-11-01 22:41:43 | 성명 첫 본문부터 마지막 반대 의견 문장까지 × 보존본 2개 | **2/2 일치**, 정규화 본문 1,954자 |

원문 비교 위치:

- 삼성 [기존 추출문](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/samsung_q3.txt), [첫 보존본 텍스트](../outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt), [마지막 보존본 텍스트](../outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt).
- FOMC [기존 추출문](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/fed_oct_statement.txt), [첫 보존본 텍스트](../outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt), [마지막 보존본 텍스트](../outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt).
- [HTML 원응답·캡처 영수증](../outputs/historical_version_audit_20261018_v1/archived_html_receipts.json), [해제·추출 기록](../outputs/historical_version_audit_20261018_v1/html_decoding_manifest.json).

공백·Unicode NFKC·작은따옴표 형태를 정규화했다. 숫자나 문장을 요약·삭제해 맞춘 비교가 아니다. 삼성은 선택 문단의 전체 문자열, FOMC는 경계를 지정한 성명 본문을 비교했다. 삼성 기사 전체·이미지·표나 전체 HTML 바이트 동일성을 주장하지 않는다. FOMC 본문 해시는 어제 PDF와 비교한 해시와도 같다.

HTML 4개 중 3개는 원응답이 gzip 바이트였다. 원 바이트를 보존하고 별도 `.decoded.html`로 해제한 뒤 텍스트를 추출했다. 처음 잘못 해석된 파생 텍스트는 해제 후 다시 생성했으며 최종 추출문 4개에는 대체문자 U+FFFD가 없다. CDX 원응답 digest 차이만으로 기사 내용 변경을 판정하지 않았다. 기존 요약 문자열과 공개시각 정밀도·원 시간대는 변경하지 않았다.

## 3. 공식 정정 이력

| 확인 사항 | 판단 및 평가 입력에 미치는 의미 |
|---|---|
| 삼성 2025-10-14 잠정실적 → 2025-10-30 정정 | [삼성 공식 정정표](https://www.samsung.com/sec/ir/reports-disclosures/public-disclosure/3644/)와 [KRX 원 공시](https://kind.krx.co.kr/external/2025/10/30/000065/20251023000264/99626.htm)에서 확인. 연결 분기 매출 **86.00 → 86.06조원**, 영업이익 **12.10 → 12.17조원**. 10-30 정정은 cutoff 전이며, PDF/기존 요약의 86.1·12.2조원은 정정 후 수치의 소수 첫째 자리 표현과 일치한다 |
| PDF 자체를 교체했다는 이력 | 위 정정은 **10-14 잠정 공시를 정정한 것**이다. 10-30 발표 PDF를 나중에 수정·교체했다는 근거로 바꾸지 않는다. 지정 공식 페이지·검색 범위에서 PDF 직접 정정 공지는 찾지 못했고 반환된 PDF 캡처 digest는 같다 |
| 2026-01-29 시설투자 정정 | [KRX 정정표](https://kind.krx.co.kr/external/2026/01/29/000009/20260116000124/99618.htm)는 10-30 시설투자 **계획을 후속 실적으로 갱신한 별도 공시**다. 실적 PDF 정정으로 분류하지 않으며 cutoff 이후 자료이므로 입력에 소급하지 않는다 |
| FOMC 성명 정정 | [공식 성명](https://www.federalreserve.gov/newsevents/pressreleases/monetary20251029a.htm)의 표시상 Last Update는 2025-10-29다. 지정 공식 도메인 검색·성명 페이지에서 해당 성명의 별도 정정 공지는 찾지 못했다. 두 당시 HTML 본문과 회수 PDF가 기존 자료에 대응한다. 이는 **확인한 범위에서 정정 미발견**이며 공식적인 ‘정정 없음’ 보증은 아니다 |

현재 공식 HTML의 서버 Last-Modified가 2026년인 사실은 본문 정정의 증거가 아니다. 또한 삼성 관련 현재 페이지의 이전/다음 링크나 KIND 과거 접수번호 뷰어가 최신 문서를 보여줄 수 있으므로, URL의 날짜만으로 원 잠정실적 판본을 확정하지 않았다. 10-14 전후 수치는 원 공시의 정정표에 근거했다.

## 4. 상태 변화와 남은 검수

| 구분 | 10-17 작업 종료 | 이번 결과 |
|---|---|---|
| cutoff 이전 동일 PDF 존재 증빙 | 미확인 2개 | **확보·바이트 검증 2/2** |
| 삼성 뉴스룸 요약 근거의 당시 내용 | 현재 보존 추출문만 대조 | cutoff 이전 HTML 2개에서 선택 문단 일치 |
| FOMC 본문의 당시 내용 | 2026년 관찰본끼리 일치 | cutoff 이전 HTML 2개에서 본문 일치 |
| 사람 승인 | 문서 2개 미승인 | 그대로 대기. 기존 16질문·6영역 판정 미변경 |
| 정규화·실행 | 대표 0/4 정규화·적격 0/1, 전체 0/40 | 그대로. `execution_enabled=false` |

어제 결과가 잘못됐다는 뜻이 아니라 **새로 회수한 과거 증거로 미확인 범위를 줄인 것**이다. 이전 보고서·증빙 JSON은 당시 상태로 보존한다. 이번 결과의 `historical_evidence_verified`와 기존 사람 검수의 승인 필드를 구분한다.

바로 진행할 일:

1. 사람 검수 자료에 이 증빙을 연결해 내용·공개시각·판본 각각의 승인 근거를 확인한다. 삼성 외부 검토 전 단서·부문간 거래 주석·HBM4 표현 보강 후보도 함께 판단한다. 판본 재수집부터 반복할 필요는 없다.
2. 사람 검수와 독립적으로 대표 사례의 **252거래일 가격·달력 당시 공개/정정 근거와 코스피 운영 공지**를 확인한다. 이전 가격 완비 수치 검사는 변경이 없으면 반복하지 않는다.
3. 이후 승인된 범위에 한해 정규화·해시·근거 대응표를 새 판본으로 준비한다. 이번 대표 검수로 다른 평가 사례를 자동 승인하거나 전체 분모를 줄이지 않는다.

외부·사람 대기:

- 문서 2개 내용/공개시각/판본에 대한 검수자·판정시각·근거 기록. 전체 문서 사람 승인 0/13 유지.
- 공개일 표기와 캡처 시각을 구분한 기존 시간 계약 검수. 캡처 시각을 최초 공개시각으로 넣지 않는다.
- 전체 가격·달력·기업행동 범위 승인. 삼성 배당락 4건, 하이닉스 73주 취득·정산, 잔여 교부 수량, 2/6 표기 이유의 기존 대기는 유지한다. 대표 삼성 학습창에 해당하는 배당락은 기존 분류대로 3건이다.
- 팀 노출 선언·사후 재구성 비교 규약 채택·향후 평가 설계. 당시 자료를 찾았어도 현재 40개 사례가 미노출 평가가 되는 것은 아니다.

## 5. 검증·재사용·실행 범위

직접 네트워크 조회는 **23회: HTTP 200 응답 21회, FRASER 회수 실패 2회**, 같은 요청의 자동 재시도 0회다. 이와 별도로 웹 도구 10회(검색 21질의·열기 11건·클릭 3건·찾기 3건)를 사용했다. 웹 도구 하위 HTTP 수·서비스 비용은 측정하지 않았다. 직접 성공 응답은 아카이브 조회 JSON 10개·공식 HTML 5개·당시 PDF 2개·당시 HTML 4개다.

Wayback availability 4조회가 빈 결과를 반환했지만 별도 CDX에서 캡처를 찾았다. 빈 availability 응답을 ‘보존본 없음’으로 확정하지 않았다. CDX와 실제 원응답·시각·해시를 함께 검증한 것이 이번 조사에서 유효했던 해결 방식이다. [조회 영수증](../outputs/historical_version_audit_20261018_v1/archive_availability_receipts.json)과 [CDX 확대 조회](../outputs/historical_version_audit_20261018_v1/expanded_cdx_receipts.json)를 보존했다.

실험 모델 API 0·ARIMA 적합 0·새 예측/정답/채점 0·추가 프로젝트 실험 API 비용 $0·실험 실패 0(미실행)·사람 검수 0·독립 AI 검토 0이다. 이번 AI 검수는 자료 판본·문장 비교다. 원 PDF가 동일하므로 어제의 관련 10쪽 시각 검수를 재사용했고 새 렌더·전체 회귀검사는 반복하지 않았다.

새 열람은 결과 JSON의 **E12**로 남겼다. 당시 자료뿐 아니라 2026년 시설투자 후속 정정·현재 안내와 검색의 범위 밖 결과도 노출됐으며, 새 예측 입력으로 적재하지 않았다. E01~E11·원문·요약·규약은 변경하지 않았다. 원응답·영수증·파생물은 `outputs/historical_version_audit_20261018_v1/`에 있고 Git 제외 대상이므로 별도 보존·전달해야 한다. 영수증에는 필요한 응답 헤더만 남긴다.
