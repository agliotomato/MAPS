# 삼성전자 3분기 실적·10월 FOMC 사람 검수용 근거 보충표

**2026-10-18 · 보충표 준비 완료 / 사람 판정 대기.** 기존 두 문서의 16질문과 내용·공개시각·당시 판본의 6영역에 확보된 근거를 연결했다. 두 PDF의 cutoff 이전 동일 파일 증빙은 앞선 AI 검수에서 확보됐으며, 이번에는 사람 승인으로 바꾸지 않았다.

대표 사례 `MAPS-V2-20251103-005930`의 cutoff는 **2025-11-03 09:00 KST보다 엄격히 이전**이다. 삼성 자료는 기존 뉴스룸 요약과 별도의 실적 PDF를 함께 검수한다. FOMC는 성명 1~2쪽을 대상으로 하며 집행 부록 3~4쪽과 구분한다. 쪽수는 표지부터 1로 센 PDF 물리적 페이지, 행 번호는 로컬 추출문/HTML의 행이다.

[기존 13문서 체크시트](DOCUMENT_HUMAN_CHECKLIST_20261017.md) · [구조화 보충표](results/document_evidence_supplement_20261018.json) · [앞선 판본 검수](HISTORICAL_VERSION_AUDIT_20261018.md) · [오늘 보고서](../reports/graduation/DAILY_UPDATE_20261018.md)

## 읽고 기록하는 순서

1. 각 문서의 기존 요약을 연다. C1~C4에서 문장별 출처·단위·기간·한계를 확인한다.
2. A1~A2에서 공식 발표 표시, 아카이브 캡처, 현재 수집시각을 분리한다.
3. V1~V2에서 선택한 PDF/뉴스룸/성명 판본과 정정 범위를 확인한다.
4. 질문별 판정과 문서별 세 영역 판정을 기록한다. 확인하지 못한 항목은 대기로 남긴다.

판정은 기존 체크시트와 같이 **확인 / 수정 필요 / 대기**를 사용한다. `S_`는 삼성, `F_`는 FOMC 근거 ID다. 아래 ID 링크와 JSON의 `sources`가 대응한다. 원문 위치 연결은 사람 검수 결과가 아니며, 확인된 일부 근거로 전체 입력을 승인하지 않는다.

## 삼성전자: 내용 확인 위치

기존 요약: [레지스트리 22행](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:22)의 `/sources/0/content`. 원출처: [뉴스룸 기존 추출문](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/samsung_q3.txt:3). 공식 발표 PDF: [삼성 3Q25 PDF](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/samsung_2025_3q.pdf). 기존 비교 S01~S08은 [PDF 검수 기록](C:/Users/skht0/MAPS/docs/results/representative_pdf_review_20261017.json)의 `/claim_comparisons/0`~`/claim_comparisons/7`에 있다.

| 위치 | 확인할 내용 | 적용 범위·주의할 점 |
|---|---|---|
| [S_P1 · PDF 1쪽](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p01.txt:4) · [S_P2 · 2쪽](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p02.txt:2) | 표제·K-IFRS 연결 기준·외부 검토 전 단서 | 2025년 3분기 발표자료. 관측 종료일 09-30과 맞는지 확인. 감사 완료 확정치로 표현하지 않는다. |
| [S_P5 · 5쪽](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p05.txt:2) · [S_P6 · 6쪽](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p06.txt:13) | 연결 매출 86.1·영업이익 12.2조원 | 3Q25 열과 Sales/Operating profit 행. 기존 핵심 수치 대조를 재사용한다. |
| [S_P7 · 7쪽 DS 영업이익](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p07.txt:7) · [매출](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p07.txt:17) · [주석](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p07.txt:24) | DS 영업이익 7.0·매출 33.1조원, 부문간 거래 포함 | 매출과 영업이익을 바꾸지 않고, 부문매출 단순 합계를 연결매출로 해석하지 않는다. |
| [S_P8 · 8쪽](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p08.txt:30) · [8쪽 이미지](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/render/samsung-08.png) · [S_P9 · 9쪽](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p09.txt:19) | HBM3E 판매 확대·일회성 비용 감소와 전망 | 8쪽 상단은 3Q 실적, 중단은 4Q 전망, 하단은 2026 전망. 텍스트 추출 순서만으로 기간을 묶지 않는다. |
| [S_OLD · 14·20행](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/samsung_q3.txt:14) · [S_H1 · 68·73행](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:68) · [S_H2 · 같은 위치](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:68) | 3분기 서버 SSD 수요와 HBM4 고객 샘플 | 구체적 근거는 뉴스룸. PDF 8쪽 eSSD는 4분기 전망이므로 3분기 서버 SSD 설명을 그대로 대체하지 않는다. |
| [S_OLD · 22행](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/samsung_q3.txt:22) · [S_H1 · 75행](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:75) · [S_H2 · 75행](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:75) | 2026 HBM4 양산 및 판매 기반 확대 계획 | 실현 성과가 아닌 당시 계획. PDF 9쪽 HBM4 베이스다이를 완제품 양산 증거로 바꾸지 않는다. |

**사람이 결정할 보강 후보 3개:** 외부 검토 전 단서, 부문간 거래 주석, ‘HBM4 양산 확대’를 ‘HBM4 양산 및 판매 기반 확대 계획’으로 구체화할지 여부. 기존 요약은 수정하지 않았다. 문구를 채택하면 원 요약을 덮어쓰지 말고 별도 새 판본과 문장별 근거를 남긴다.


### 삼성전자 2025년 3분기 실적 발표 · 기존 8질문 대응

| 질문 | 원문 근거 ID | 사람이 확인하고 기록할 내용 | 판정 |
|---|---|---|---|
| C1 · 내용 | [S_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:22) · [S_OLD](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/samsung_q3.txt:3) · [S_P1](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p01.txt:4) · [S_P2](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p02.txt:2) · [S_IR](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/samsung_ir_landing.html:2133) | 관측 종료일 2025-09-30과 문서 종류를 확인. 외부 검토 전 발표자료를 감사 완료 확정치로 표현하지 않았는지 판정. | 대기 |
| C2 · 내용 | [S_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:22) · [S_P5](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p05.txt:2) · [S_P6](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p06.txt:13) · [S_P7](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p07.txt:7) · [S_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60) · [S_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:60) | 3Q25 열·매출/영업이익 행·조원 단위와 부문간 거래 주석을 함께 확인. 단순 부문 합산은 금지. | 대기 |
| C3 · 내용 | [S_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:22) · [S_P8](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p08.txt:30) · [S_P9](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p09.txt:19) · [S_OLD](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/samsung_q3.txt:3) · [S_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60) · [S_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:60) | 3분기 실적·4분기 대응·2026 전망을 분리. PDF 9쪽 베이스다이를 HBM4 완제품 양산 증거로 바꾸지 않음. | 대기 |
| C4 · 내용 | [S_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:22) · [S_P2](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p02.txt:2) · [S_P7](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p07.txt:7) · [S_P8](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/samsung_2025_3q_p08.txt:30) · [S_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60) · [S_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:60) · [PDF_AUDIT](C:/Users/skht0/MAPS/docs/results/representative_pdf_review_20261017.json) | 세 후보의 반영 여부와 문장별 출처를 사람이 결정. 기존 요약을 자동 수정하거나 정정 이력 전체 부재를 승인하지 않음. | 대기 |
| A1 · 공개시각 | [S_OLD](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/samsung_q3.txt:3) · [S_IR](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/samsung_ir_landing.html:2133) · [S_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60) · [S_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:60) · [DOWNLOAD](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/download_receipts.json) · [EXTRACT](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/pdf_extraction.json) | 날짜 단위와 Asia/Seoul을 유지. PDF 생성일·Last-Modified·현재 수집시각을 최초 공개시각으로 넣지 않음. | 대기 |
| A2 · 공개시각 | [CHECKLIST](C:/Users/skht0/MAPS/docs/results/document_human_checklist_20261017.json) · [S_ARCHIVE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_wayback_20251030152026.pdf) · [ARCH_PDF_RECEIPTS](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/archived_pdf_and_correction_receipts.json) · [S_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60) · [S_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:60) · [ARCH_HTML_RECEIPTS](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/archived_html_receipts.json) | 공개 범위·캡처·수집을 구분하고 모든 연결 사례에 대한 적용을 검수. 대표 1건 준비로 9건을 승인하지 않음. | 대기 |
| V1 · 당시 판본 | [S_PDF](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/samsung_2025_3q.pdf) · [S_ARCHIVE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_wayback_20251030152026.pdf) · [S_CDX](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_pdf_all_captures.json) · [ARCH_PDF_RECEIPTS](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/archived_pdf_and_correction_receipts.json) · [S_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60) · [S_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:60) · [DECODE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/html_decoding_manifest.json) · [COMPARE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/content_comparison.json) | Internet Archive는 제3자 보존. PDF 동일성과 뉴스룸 선택 내용 동일성을 별도로 승인. HTML 전체 동일성으로 확대하지 않음. | 대기 |
| V2 · 당시 판본 | [S_CORR](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_kind_20251030_correction.html:31) · [S_CAPEX](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_20260129_capex_correction.html) · [S_CDX](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_pdf_all_captures.json) · [VERSION_AUDIT](C:/Users/skht0/MAPS/docs/results/historical_version_audit_20261018.json) · [S_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:22) | 선택 PDF/뉴스룸 판본을 고정. PDF 교체·전체 중간 수정 이력의 완전성은 미확인으로 유지. | 대기 |

## FOMC: 내용 확인 위치

기존 요약: [레지스트리 106행](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:106)의 `/sources/2/content`. 원출처: [기존 성명 추출문](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/fed_oct_statement.txt:1). 공식 파일: [FOMC PDF](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/fomc_20251029.pdf). 기존 F01~F06은 [PDF 검수 기록](C:/Users/skht0/MAPS/docs/results/representative_pdf_review_20261017.json)의 `/claim_comparisons/8`~`/claim_comparisons/13`에 있다.

| 위치 | 확인할 내용 | 적용 범위·주의할 점 |
|---|---|---|
| [F_P1 · PDF 1쪽](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:1) · [1쪽 이미지](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/render/fomc-1.png) | 발행 주체·발표일·14:00 EDT | 10-29 정책 성명. 나중 공개된 회의록 및 3~4쪽 집행 부록과 구분. |
| [F_P1 · 13행](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:13) · [F_P2 · 8행](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p02.txt:8) | 0.25%p 인하·3.75~4.00%, 두 반대 의견 | Miran은 0.50%p 인하 선호, Schmid는 동결 선호. |
| [F_P1 · 4행](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:4) · [16행](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:16) | 고용 하방 위험·높은 물가·12-01 자산축소 종료 결정 | 당시 경제 평가와 향후 시행 결정을 구분. 실제 이후 이행 확인으로 쓰지 않음. |
| [F_H1 · 284행부터](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:284) · [F_H2 · 같은 위치](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt:284) · [본문 비교 기록](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/content_comparison.json) | 두 당시 HTML의 성명 본문과 기존 자료 대응 | 정규화 1,954자 본문 비교. 한국 주가 반응을 측정하지 않는다는 문장은 프로젝트 주석이며 연준의 주장이 아님. |

### 2025년 10월 FOMC 정책 성명 · 기존 8질문 대응

| 질문 | 원문 근거 ID | 사람이 확인하고 기록할 내용 | 판정 |
|---|---|---|---|
| C1 · 내용 | [F_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:106) · [F_OLD](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/fed_oct_statement.txt:1) · [F_P1](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:1) · [F_P2](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p02.txt:8) · [F_IR](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/fomc_landing.html:1335) | 성명 1~2쪽과 집행 부록 3~4쪽·나중 공개된 회의록을 구분. 관측 종료일은 성명 날짜로 검수. | 대기 |
| C2 · 내용 | [F_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:106) · [F_P1](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:1) · [F_P2](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p02.txt:8) · [F_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:280) · [F_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt:280) | Miran의 0.50%p 인하 선호와 Schmid의 동결 선호를 서로 바꾸지 않았는지 확인. | 대기 |
| C3 · 내용 | [F_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:106) · [F_P1](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:1) · [F_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:280) · [F_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt:280) | 당시 평가·미래 시행 결정으로 표현됐는지 판정. 이후 실제 이행을 확인한 문장으로 바꾸지 않음. | 대기 |
| C4 · 내용 | [F_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:106) · [F_P1](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:1) · [F_P2](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p02.txt:8) · [COMPARE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/content_comparison.json) · [PDF_AUDIT](C:/Users/skht0/MAPS/docs/results/representative_pdf_review_20261017.json) | 한국 주가 반응을 측정하지 않는다는 문장은 프로젝트 주석. 연준 주장·부록·웹 추천 내용과 혼합하지 않음. | 대기 |
| A1 · 공개시각 | [F_P1](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:1) · [F_IR](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/fomc_landing.html:1335) · [F_OLD](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_documents_20261008_v1/text/fed_oct_statement.txt:1) · [F_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:280) · [F_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt:280) | America/New_York·UTC-04:00·분 정밀도 유지. KST 10-30 03:00을 정확한 최초 HTTP 제공 초로 간주하지 않음. | 대기 |
| A2 · 공개시각 | [CHECKLIST](C:/Users/skht0/MAPS/docs/results/document_human_checklist_20261017.json) · [F_ARCHIVE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_wayback_20251029184121.pdf) · [ARCH_PDF_RECEIPTS](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/archived_pdf_and_correction_receipts.json) · [F_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:280) · [F_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt:280) · [ARCH_HTML_RECEIPTS](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/archived_html_receipts.json) | 분 범위 전체와 각 cutoff를 확인. 캡처·현재 수집시각을 발표시각으로 바꾸거나 8건 승인으로 전파하지 않음. | 대기 |
| V1 · 당시 판본 | [F_PDF](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/fomc_20251029.pdf) · [F_ARCHIVE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_wayback_20251029184121.pdf) · [F_CDX](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_pdf_all_captures.json) · [ARCH_PDF_RECEIPTS](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/archived_pdf_and_correction_receipts.json) · [F_H1](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:280) · [F_H2](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt:280) · [DECODE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/html_decoding_manifest.json) · [COMPARE](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/content_comparison.json) | 정규화 본문 1,954자와 PDF 전체 바이트 비교를 구분. 당시 회의록/FRASER 별도 파일 확보를 주장하지 않음. | 대기 |
| V2 · 당시 판본 | [F_IR](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/fomc_landing.html:1335) · [F_CDX](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_pdf_all_captures.json) · [VERSION_AUDIT](C:/Users/skht0/MAPS/docs/results/historical_version_audit_20261018.json) · [F_SUMMARY](C:/Users/skht0/All_Agent/benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json:106) | 미발견을 정정 없음 인증으로 바꾸지 않음. 중간 수정 이력의 완전성과 사람 판정은 대기. | 대기 |

## 공개시각: 발표 표시·캡처·수집을 분리

| 문서 | 기존 발표 범위·원 시간대 | 별도 보존 증거 | 검수 시 유지할 경계 |
|---|---|---|---|
| 삼성 | `[2025-10-30 00:00, 2025-10-31 00:00)` KST, 날짜 단위, `Asia/Seoul` | 뉴스룸 첫 보존 10-30 10:40:38 KST, PDF 보존 10-31 00:20:26 KST | 초 단위 최초 공개시각은 미확인. PDF 캡처가 다음 날이라고 발표일을 바꾸거나 PDF와 뉴스룸의 시각을 합치지 않음 |
| FOMC | `[2025-10-29 14:00, 14:01)` EDT, 분 단위, `America/New_York` (`-04:00`). KST `[10-30 03:00, 03:01)` | HTML 첫 보존 10-30 03:23:59 KST, PDF 보존 03:41:21 KST | 공식 발표 표시를 분 범위로 유지. 정확한 최초 서버 제공 초를 캡처에서 역산하지 않음 |

두 PDF의 2026-10-17 수집시각과 기존 요약 원출처의 2026-10-08 수집시각은 사후 수집 기록이다. PDF 생성/수정 메타데이터·HTTP Last-Modified도 공개시각을 대체하지 않는다. 판본 존재 증거가 확보된 부분과 최초 공개시각이 미확인인 부분을 함께 기록한다. 정확한 최초 제공 초를 모른다는 이유만으로 기존 날짜·분 범위 근거를 버리지 않는다. 검수자는 입증된 공개 범위·판본과 남은 한계를 구분해 판정한다.

발표 위치: [삼성 IR 2133행](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/samsung_ir_landing.html:2133), [뉴스룸 60행](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60), [FOMC PDF 1쪽](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/text_plain/fomc_20251029_p01.txt:1), [당시 HTML 280·282행](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:280). 수집·속성 위치: [수집 영수증](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/download_receipts.json)의 `/0`~`/3`, [PDF 추출 기록](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/pdf_extraction.json)의 `/0/metadata`·`/1/metadata`.

기존 연결 범위는 삼성 9개 사례, FOMC 8개 사례이며 두 목록의 중복을 포함한 문서-사례 연결 수다. 상세 cutoff는 구조화 보충표의 `documents[].uses`를 따른다. 가장 이른 cutoff는 두 문서 모두 2025-11-03 09:00 KST다. 이번 보충표의 대표 사례 근거를 다른 사례의 자료 선택·최신성·사람 승인으로 자동 전파하지 않는다.

## 당시 판본: 같은 PDF와 같은 본문을 구분

| 문서·위치 | 확보된 근거와 앞선 비교 결과 | 확인 범위·미확인 |
|---|---|---|

| [S 공식 PDF](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/samsung_2025_3q.pdf) · [S 당시 PDF](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_wayback_20251030152026.pdf) · [S CDX](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_pdf_all_captures.json) | 캡처 KST `2025-10-31T00:20:26+09:00`. 보존 PDF와 공식 수집 파일의 전체 바이트·SHA-256 일치 | 지정 CDX 반환 10개 중 cutoff 전 1개. 실제 PDF 회수는 1개. 최초 공개·연속 무수정·모든 URL 포괄 인증은 아님 |
| [F 공식 PDF](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/fomc_20251029.pdf) · [F 당시 PDF](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_wayback_20251029184121.pdf) · [F CDX](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_pdf_all_captures.json) | 캡처 KST `2025-10-30T03:41:21+09:00`. 보존 PDF와 공식 수집 파일의 전체 바이트·SHA-256 일치 | 지정 CDX 반환 15개 중 cutoff 전 6개. 실제 PDF 회수는 1개. 최초 공개·연속 무수정·모든 URL 포괄 인증은 아님 |
| [삼성 첫 HTML](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60) · [마지막 HTML](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:60) | KST 10-30 10:40:38 / 11-01 18:20:21. 기존 추출문 13·14·19·20·22행, 5문단×2보존본 = 10/10 일치 | 뉴스룸 선택 문단의 내용 비교. 기사 전체·이미지·표·HTML 전체 바이트 동일성은 주장하지 않음 |
| [FOMC 첫 HTML](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:280) · [마지막 HTML](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt:280) | KST 10-30 03:23:59 / 11-01 22:41:43. 성명 본문 2/2 일치 | 본문 시작부터 마지막 반대 의견까지. 웹 메뉴·첨부·연락처를 포함한 전체 HTML 비교가 아님 |

PDF 근거 연결: [회수 영수증](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/archived_pdf_and_correction_receipts.json)의 `/0`·`/1` → `headers/memento-datetime`·`requested_url`·`final_url`·`sha256` → [판본 비교](C:/Users/skht0/MAPS/docs/results/historical_version_audit_20261018.json)의 `/pdf_comparisons/0`·`/pdf_comparisons/1`.

HTML 근거 연결: [회수 영수증](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/archived_html_receipts.json)의 `/0`~`/3` → [해제·추출 명세](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/html_decoding_manifest.json) → [선택 내용 비교](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/content_comparison.json). 원 HTML 4개 중 3개는 gzip 원응답이다. 사람이 브라우저로 읽을 때는 아래 해제본을 사용하되 원응답 해시는 별도로 보존한다.

- S_H1: [원응답](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.html) · [읽기용 HTML](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.decoded.html) · [추출문](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_first_20251030014038.visible.txt:60)
- S_H2: [원응답](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.html) · [읽기용 HTML](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.decoded.html) · [추출문](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_news_last_20251101092021.visible.txt:60)
- F_H1: [원응답](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.html) · [읽기용 HTML](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.decoded.html) · [추출문](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_first_20251029182359.visible.txt:280)
- F_H2: [원응답](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.html) · [읽기용 HTML](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.decoded.html) · [추출문](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/fomc_html_last_20251101134143.visible.txt:280)

Internet Archive는 제3자 보존 서비스다. 공식 발행기관의 직접 인증으로 표현하지 않는다. 보존 시점의 존재와 지정 내용 비교는 확보됐지만, 보존 사이 모든 순간의 수정 부재는 입증하지 못했다. FRASER 회의 자료의 수록 안내는 앞서 확인했으나 개별 성명 PDF를 직접 확보하지 못했으므로 독립 판본 근거로 추가하지 않는다.

### 정정 이력의 적용 범위

- 삼성 [10-30 원 정정표](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_kind_20251030_correction.html:31): 10-14 잠정 공시를 정정했다. [정정 전 47행](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_kind_20251030_correction.html:47)·[정정 후 48행](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_kind_20251030_correction.html:48)에서 분기 매출 86.00→86.06조원, 영업이익 12.10→12.17조원을 구분한다. 86.1·12.2는 소수 첫째 자리 표현과 맞지만 이것이 발표 PDF의 사후 교체 증명은 아니다.
- 삼성 [2026-01-29 시설투자 정정](C:/Users/skht0/MAPS/outputs/historical_version_audit_20261018_v1/samsung_20260129_capex_correction.html): 별도 계획의 후속 실적 갱신이다. cutoff 이후 사후 감사 범위 확인용이며 2025-11-03 입력에 소급하지 않는다.
- FOMC [공식 페이지 Last Update](C:/Users/skht0/MAPS/outputs/representative_pdf_review_20261017_v1/fomc_landing.html:1413): 표시일은 2025-10-29. [앞선 조사 기록](C:/Users/skht0/MAPS/docs/results/historical_version_audit_20261018.json)의 `/corrections/3`은 지정 공식 페이지·검색에서 별도 정정을 발견하지 못했다는 뜻이다. 삼성 PDF 교체 조사 `/corrections/2`와 함께 전체 정정 부재 인증으로 바꾸지 않는다.

2026-10-17 보고서의 ‘당시 판본 미확인’은 당시 작업 종료 상태다. 10-18에 확보된 동일 PDF·HTML 증거를 이 보충표에 추가 연결했으며, 과거 기록을 덮어쓰거나 사람 승인으로 변경하지 않았다.

## 사람 판정 기록칸

질문 16개는 위 표와 JSON `documents[].questions[].human_review`에 각각 기록한다. 이어서 문서별 세 영역을 아래에 판정한다. 검수자·시간대 포함 시각·읽은 원문 ID·적용 범위·남은 대기를 함께 남긴다.

| 문서 | 영역 | 판정 | 검수자·시각 | 근거 ID·적용 범위·남은 대기 |
|---|---|---|---|---|
| 삼성 | 내용 | 대기 | ___ | ___ |
| 삼성 | 공개시각 | 대기 | ___ | ___ |
| 삼성 | 당시 판본 | 대기 | ___ | ___ |
| FOMC | 내용 | 대기 | ___ | ___ |
| FOMC | 공개시각 | 대기 | ___ | ___ |
| FOMC | 당시 판본 | 대기 | ___ | ___ |

6영역은 JSON의 `documents[].category_decisions`와 대응한다. 이 표의 확인은 생성기 승인 파일을 직접 만들지 않는다. 승인할 내용·시각·판본을 고정한 후 새 정규화 파일과 해당 해시의 승인 근거를 연결해야 한다. 기존 요약·104질문·39영역·승인 필드는 그대로 유지했다.

## 검증 범위와 다음 순서

원문 36개 항목과 입력 파일 60개를 연결했다. 36개는 접근 항목 수이며 독립 문서 수가 아니다. 기존 PDF 내용/바이트·HTML 문단 비교는 재사용했고 새 외부 조회·다운로드는 없다. 기존 렌더 중 삼성 8쪽과 FOMC 1쪽의 이미지 총 2개를 다시 열어 기간 제목·발표 표기의 위치를 확인했다. 새 렌더와 사람 검수는 수행하지 않았다.

**로컬 검사 23/23 통과.** [검증 결과](results/document_evidence_supplement_validation_20261018.json)에 원문 행 위치 64개·출처 포인터 10개·원 질문 포인터 16개·입력 파일 60개와 문서 링크 176개의 확인 결과를 남겼다. 60개 중 57개는 이전 기록 해시와 대조했고, 3개는 이번에 기록한 스냅샷이다. 사람 승인이나 새 예측 성능 검증을 뜻하지 않는다.

모델 실험 API·ARIMA·새 예측/정답/채점 0, 추가 프로젝트 실험 API 비용 $0, 실험 실패 0(미실행), 외부 연락 0이다. 재열람과 실적/정책 수치 노출은 새 E18에 기록했으며, 미노출 평가를 인증하지 않는다.

**바로 진행 가능:** 사람이 C1~C4부터 읽고 삼성의 세 보강 후보와 두 문서의 출처·판본 수용 여부를 기록한다. 사람 검수와 별도로 나머지 문서 11개의 기존 근거·원문 보존 형식·부족한 판본 자료를 우선순위표로 정리할 수 있다.

**선행 조건 대기:** 16질문·6영역 사람 판정, 미확인 최초 제공시각/전체 수정 이력, 승인 범위와 새 정규화 해시. 가격의 당시 공개·정정·판본과 기업행동 공식 자료, 팀 노출 선언·사후 비교 규약도 별도 대기다. 문서 사람 승인 0/13·대표 정규화 승인 0/4·전체 적격 0/40·`execution_enabled=false`를 유지한다.

원 증빙과 이미지가 있는 `outputs/`는 Git 제외 대상이다. Markdown·JSON과 함께 기존 원자료도 별도로 보존·전달한다.

