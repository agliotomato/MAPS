# MAPS 작품 설명 포스터 v3 - 네 전문 에이전트와 시스템 흐름

작성일: 2026-10-22. 가로 1,000 × 세로 1,100mm, 1페이지 벡터 PDF. 사용자 요청에 따라 작품의 작동 방식과 에이전트 내부 처리 흐름을 중심으로 재구성했다. 성능 평가·한계는 하단에 유지했다. 기존 v1/v2는 보존했다.

## 산출물

- [포스터 PDF](../output/pdf/MAPS_POSTER_DRAFT_20261022_v3.pdf)
- [전체 미리보기](../outputs/poster_draft_20261022_v3/preview.png)
- [편집용 SVG](../outputs/poster_draft_20261022_v3/MAPS_POSTER_EDITABLE.svg)
- [제작 코드](../outputs/poster_draft_20261022_v3/build_poster.py), [검증 코드](../outputs/poster_draft_20261022_v3/validate_poster.py)
- [문구별 좌표](../outputs/poster_draft_20261022_v3/text_layout.json), [출처와 동결 수치](../outputs/poster_draft_20261022_v3/source_manifest.json), [검증 결과](../outputs/poster_draft_20261022_v3/validation.json)

## 핵심 문구

**제목:** MAPS / 반도체 주가 방향 예측을 위한 / 도메인 특화 멀티에이전트 시스템

**작품 소개:** 네 분야의 자료를 전문적으로 해석하고, 근거를 연결해 하나의 기간별 전망으로 통합한다.

**저자:** Team 젠슨 Kwang | 김우재 · 서현택 · 이재용 · 이치우. 초기 발표 표지에 따른 임시 순서이며 소속·지도교수는 확인 전이다.

**주 흐름:** 사용자 입력 → 네 분야 자료 조회·처리 → 근거 정리 → 분야별 독립 해석 → 통합 에이전트 → 공통 검사 → 최종 예측 보고서.

사용자 입력은 대상 기업·분석 기준일·분석 질문이다. 분야별 전달물은 관측 근거·조건부 영향·반박 조건·불확실성이다. 각 전문 분석이 가격 방향을 투표하는 구조가 아니며, 기간별 방향·수익률 판단은 통합 단계에서 생성한다.

## 영역·배치

좌표는 왼쪽 위 원점의 mm 근사값이다. 실제 문구별 좌표는 위 JSON을 따른다. 논리 좌표 1400×1540을 1000×1100mm로 비례 변환한다.

| 영역 | x / y / 너비 / 높이(mm) | 그림·문구 |
|---|---|---|
| 상단 | 36 / 25 / 928 / 141 | 제목, 작품 소개, 팀 표기 |
| 시스템 흐름 | 36 / 179 / 928 / 591 | 입력 바 → 4개 에이전트 → 근거 정리 → 전문 해석 → 통합·검사·보고서 |
| 에이전트 내부 | 각 x=36·271·507·743 / y=283 / w=221 / h=191 | 분야 색으로 구분한 자료와 처리 단계 |
| 평가 결과 | 36 / 786 / 928 / 231 | 고정 자료 평가 범위, 왼쪽 최초 정확도 7조건, 오른쪽 최종 결과 3조건 |
| 한계·다음 검증 | 36 / 1031 / 928 / 49 | 개발 노출·자료 판본·사람 검수·매매 검증 한계, 후속 대조 |
| 출처 | 36 / 1086 / 928 / 10 | 멘토링 자료/현재 코드와 비교 결과 출처 |

## 네 에이전트 문구와 구현 대응

사용자가 지목한 [1차 멘토링 자료](../멘토링/1차멘토링자료/Multi%20AI%20Agent%20기반%20반도체%20주가%20예측.pdf)의 4쪽(반도체), 6~7쪽(경제), 9쪽(시장), 11쪽(뉴스)을 참고했다. 7쪽은 이미지 기반 도식이므로 렌더링해 실제 구성을 확인했다. 초기 도식을 그대로 현재 성과로 복제하지 않고 현재 연결 경로와 대조했다.

| 에이전트 | 자료 조회·처리 | 전문 해석의 질문 | 현재 코드 근거 |
|---|---|---|---|
| 뉴스·공시 | NAVER 뉴스·DART 공시·저장 SNS → 기업 검색·수집 → 본문·발표일·출처 정리 | 어떤 사건이 사업에 영향을 주는가? | `search_agent/search_agent.py`의 `run`, `_build_payload`; `integration_tools.search_news_and_disclosures` |
| 경제 | 거시 시계열 + 뉴스·KCIF 보고서 / TimescaleDB·Chroma RAG → 거시·지정학 분석 → 병합 | 수요·비용·할인율에 어떻게 전달되는가? | `economy_agent/src/macro_agent/graph.py`, `nodes/data_retrieval.py`, `nodes/synthesizer.py`; 공통 경제 전문 지시는 기업 실적·재무도 제공 범위 내 해석 |
| 시장 | 가격·거래량·수급·지수 → 저장 시계열 조회 → MA·RSI·MACD·상대강도 계산 → 추세·모멘텀·수급·위험 | 추세 지속과 반전 위험은 무엇인가? | `market_agent/market_agent.py`의 `MarketFeatureBuilder`, `MarketReporter`; 통합 도구는 기본 `use_gpt=False`, `collect_data=False` |
| 반도체 기술 | 논문·기술 보고서·기업 자료 / Qdrant·BGE-M3 RAG → 관련 문서의 기술 이벤트 → 기술 평가·경쟁 구도 | 기술 단계와 경쟁력이 어떻게 달라지는가? | `semiconductor_agent_design/app/agent/pipeline.py`의 `run_from_rag`, `run`; `app/rag/retriever.py`; `integration_tools.analyze_semiconductor_tech` |

포스터는 핵심 처리 단계로 압축했다. 경제의 도메인 필터·지표 대조, 반도체의 기댓값·시장 반영 확인 등 모든 하위 함수를 그린 실행 추적도는 아니다. 반도체 파이프라인 내부 점수나 과거 모듈 보고서의 방향을 최종 예측으로 직접 투표하지 않는다. 원자료가 공통 근거 경로로 전달된다.

### 공통 처리와 통합의 의미

- `main.py`, `agent_team.py`에서 네 수집 도구를 연결한다. 외곽 네 열은 기능 분담이다. 네 도구가 동시에 실행됨을 주장하지 않는다. 경제 모듈 내부에는 거시·지정학 분기가 있다.
- `integration_tools.py`가 출처·날짜·관측을 근거로 전달하고 `independent_reasoning.catalog`, `domain_reasoning.prepare`가 대상·시점·분야 적격성을 정리한다. 게시일 확인이 과거 시점의 자료 판본까지 완전하게 인증한다는 뜻은 아니다.
- `domain_reasoning.field_prompt`에 따라 각 분야는 주가 전망 대신 관측에 연결된 영향 조건·반박·불확실성을 작성한다. `joint_payload`가 분야 분석과 연결 원자료를 통합에 전달한다.
- 통합 에이전트는 영향·상충을 비교해 1·7·30달력일 예측을 생성한다. 공통 검사는 출처·수치·일부 의미 규칙을 검사하며 설명의 완전한 진실성을 보장하지 않는다. 설명 교정 후에도 실패·유보가 가능하다.
- 출력은 방향·수익률·판단 근거다. 포스터는 특정 기업에 대한 새 전망을 생성하지 않았다.

### 초기 자료와 다르게 표현한 부분

초기 반도체/뉴스 슬라이드의 `ReAct + RAG` 및 `Forecast → Backtesting → DB` 순환은 현재 메인 통합 경로 전체와 같지 않다. 반도체 메인 도구는 `run_from_rag`를 호출하고, 뉴스 메인 도구는 NAVER/DART/저장 Threads 수집기를 호출한다. 따라서 현재 그림에 ReAct나 자동 학습 피드백 순환을 구현 성과처럼 추가하지 않았다. RAG와 모듈 내부 분석은 실제 연결된 위치에 표시했다. 사용자 요청의 설계 참고는 반영하되 현재 제품 기능과 구분했다.

## 평가 결과와 한계

출처: [동결 비교 JSON](../outputs/fresh_evaluation_20261022_v1/comparison.json). 이번 편집에서 재실험·재채점은 없었다.

대상: 삼성전자·SK하이닉스, 20날짜×2종목=40건, 2025-11-03~2026-05-20. 주평가 7달력일. 분석일 09:00 KST 이전 입력을 사용하며 목표일 또는 이후 첫 유효 거래일 종가와 직전 유효 종가를 비교한다. 실패·유보도 전체 분모에 남긴다. 1·7·30일 결과를 합한 360기간은 360개의 독립 사례가 아니다.

이번 수치는 `benchmarks/contribution.py`가 고정 원자료를 공통 분석·통합 경로에 넣은 비교다. 상단의 실시간 자료 수집 전 과정까지 이 평가로 검증했다고 주장하지 않는다.

| 조건 | 최초 정확도 | 검사 후 적중/40 | 검사 후 MCC | 검사 후 수용/40 |
|---|---:|---:|---:|---:|
| A 단일 | 52.5% | 20/40 | 0.021 | 36/40 |
| B 일반 멀티 | 62.5% | 22/40 | 0.022 | 36/40 |
| C 전문 멀티 | 55.0% | 19/40 | -0.052 | 36/40 |
| 항상 상승 | 70.0% | - | - | - |
| 모멘텀 | 62.5% | - | - | - |
| ARIMA | 47.5% | - | - | - |
| 항상 비상승 | 30.0% | - | - | - |

최초 정확도는 검사 전 숫자 진단이며 최종 수용 결과와 구분한다. 기준 모델은 추가 텍스트 미사용, 상수 예측 MCC는 정의되지 않는다. A/B/C의 최종 정확도는 각각 50.0%/55.0%/47.5%이다.

**현재 결론:** 현재 40개 개발 사례에서는 전문화 우위 미확인.

**한계:** 개발 노출 40건 · 당시 자료 판본 일부 미인증 · 사람 검수 미완료 · 매매 수익 검증 아님.

**다음 검증:** 반도체 고유 정보·역할 효과를 분리한 대조 → 미노출 자료 평가.

기존 사용자 주석에 따라 모델 설정·호출·비용 표, A/B 구조 그림, 설명 오류 사례는 계속 제외했다. A/B는 성능 비교군으로만 남겼다.

## 제작·검수와 남은 확인

ReportLab 벡터 PDF와 자체 포함 한글 글꼴 SVG를 같은 좌표에서 생성한다. 신규 이미지 생성/API·제품 실행 없이 기존 결과만 사용한다. PDF 1페이지·규격·글꼴·핵심 문구·수치·SVG·이전 산출물 보존을 검사하고 Poppler 최종 렌더를 AI가 시각 검수한다. 실제 검사 결과는 위 `validation.json`을 따른다.

```powershell
& 'C:/Users/skht0/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe' -X utf8 outputs/poster_draft_20261022_v3/build_poster.py
& 'C:/Users/skht0/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdftoppm.exe' -png -singlefile -scale-to 2600 output/pdf/MAPS_POSTER_DRAFT_20261022_v3.pdf outputs/poster_draft_20261022_v3/preview
& 'C:/Users/skht0/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe' -X utf8 outputs/poster_draft_20261022_v3/validate_poster.py
```

소속·지도교수·저자 순서, 팀의 최종 문구 검수, 마감·추가 제출 규칙은 대기한다. 이 문서는 최종 제출이나 사람 검수 완료 기록이 아니다.
