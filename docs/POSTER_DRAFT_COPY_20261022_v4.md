# MAPS 포스터 v4 - 정기 분석과 결과 이력 관리 추가안

작성일: 2026-10-22. 기존 v3의 네 에이전트 내부 흐름·평가 결과·한계를 유지하고, 사용자 제안의 n8n·FastAPI·Daily Snapshot을 운영 확장 설계로 연결했다. 가로 1,000×세로 1,100mm의 1페이지 PDF다. 실제 자동화를 생성하거나 API 서버를 구축한 결과가 아니다.

## 산출물

- [포스터 PDF v4](../output/pdf/MAPS_POSTER_DRAFT_20261022_v4.pdf)
- [전체 미리보기](../outputs/poster_draft_20261022_v4/preview.png), [편집용 SVG](../outputs/poster_draft_20261022_v4/MAPS_POSTER_EDITABLE.svg)
- [제작 코드](../outputs/poster_draft_20261022_v4/build_poster.py), [검증 코드](../outputs/poster_draft_20261022_v4/validate_poster.py)
- [검증 결과](../outputs/poster_draft_20261022_v4/validation.json), [출처·설계 상태](../outputs/poster_draft_20261022_v4/source_manifest.json)
- [이전 v3의 에이전트별 문구·구현 대응](POSTER_DRAFT_COPY_20261022_v3.md)

## 포스터에 넣는 방식

자동화를 별도 긴 설명 단락으로 늘리지 않고, 기존 시스템 그림의 **시작과 끝**에 붙였다. 중앙의 네 전문 에이전트는 그대로 크게 유지한다.

| 위치 | 실제 삽입 문구 | 표현 |
|---|---|---|
| 시스템 그림 상단 왼쪽 | **n8n 정기 실행** / 예: 매일 16:00 · 22:00 KST | 점선 상자, FastAPI로 연결 |
| 시스템 그림 상단 가운데 | **FastAPI 모듈 호출** / HTTP 요청 → 분야별 분석 엔드포인트 | 점선 상자, 네 분야 모듈로 연결 |
| 시스템 그림 상단 오른쪽 | **사용자 입력** / 대상 기업 · 분석 기준일 · 질문 | 기존 수동 입력 경로 유지 |
| 최종 보고서 아래 | **Daily Snapshot 저장** / DB 후보: SQLite / PostgreSQL / 입력·분야 분석·최종 리포트·실행 로그를 날짜별 보존 | 분야별 전달물과 최종 보고서에서 점선으로 연결 |
| 그림 제목 오른쪽 | **점선: 자동화 확장 설계** | 현재 구현과 추가 설계 구분 |

설명용 한 문장: **“정해진 시각에 분야별 분석 API를 호출하고, 각 에이전트의 분석과 최종 예측을 일일 스냅샷으로 보존하는 운영 구조를 설계한다.”**

이 자동화가 추가하는 가치는 반복 실행과 결과 이력 관리다. 자동화 자체가 예측 정확도를 높였다고 주장하지 않는다. 스냅샷 보존은 후속 재현·비교에 사용할 수 있지만, 당시 자료의 완전성이나 설명 정확성을 자동 보장하지 않는다.

## 현재 구현 여부와 운영 설계 경계

로컬 Python·설정·의존성 파일에서 `FastAPI`, `APIRouter`, 라우트 데코레이터와 `n8n`을 검색하고 `main.py`의 실행·저장 경로를 읽었다. 독립 FastAPI 엔드포인트나 n8n 워크플로우 정의는 확인하지 못했다. 경제 모듈의 async 호출 설명에는 FastAPI 환경과의 호환 언급이 있으나 서버 구축 증거는 아니다.

`main.py`는 팀 분석을 실행하고 `reports/report_<timestamp>.md`를 저장한다. 분야별 DB와 기존 실험 로그·원문 저장은 존재하지만, n8n이 정기 실행하고 입력·분석·최종 예측·실행 상태를 공통 Daily Snapshot DB에 저장하는 전체 연결은 이번 점검에서 확인하지 못했다. 외부에서 별도 운영 중인 서버나 워크플로우의 존재 여부도 확인하지 않았다.

따라서 자동화3요소는 **확장 설계**로 표시했다. 실제 구현·배포 증빙이 확보되면 해당 점선을 실선으로 바꾸고 운영 결과를 별도로 기록할 수 있다. 현재 산출물은 포스터 추가안이며, 서버 배포·스케줄 활성화·유료 모델 실행은 수행하지 않았다.

## 시간과 저장 방식의 문구

- **16:00·22:00 KST는 사용자가 제시한 운영 예시**로만 표시했다. 시장 개장/폐장 시각과의 정확한 관계를 이번 편집에서 확인하지 않았으므로 “미국 장 개장 전”, “장 마감 직후”라는 표현은 포스터에 붙이지 않았다.
- 기존 평가의 **09:00 KST 이전 입력**을 평가 영역에 추가해 운영 예시와 구분했다. 현 성능 수치를 16:00/22:00 운영 실적으로 전환하지 않는다. 실제 운영 구현 시 입력 기준시각·목표 가격 기준은 별도 확정이 필요하다.
- **SQLite / PostgreSQL은 저장소 후보**다. 두 DB 모두에 저장하는 현재 기능을 뜻하지 않는다. 선정·배포·스키마 구축은 미완료다.
- 스냅샷에는 입력, 분야별 분석, 최종 리포트, 실행 로그를 포함하는 설계를 제안했다. 실제 구현 시 분석 기준시각과 실행시각, 고유 실행 ID를 구분하면 같은 날 재실행 이력을 식별할 수 있다. 구체적 API 경로나 DB 스키마는 이번 포스터 작업에서 확정하지 않았다.

## 유지한 평가와 한계

[동결 비교 결과](../outputs/fresh_evaluation_20261022_v1/comparison.json)를 그대로 사용했다. 대상은 삼성전자·SK하이닉스의 개발40사례이며, 7일 최초 정확도는 A52.5%·B62.5%·C55.0%, 검사 후 적중은20/40·22/40·19/40, MCC는0.021·0.022·-0.052, 수용은각36/40이다. 기준 모델4종의 최초 정확도도 유지했다. 현재 전문화 우위 미확인, 자료 판본 일부 미인증, 사람 검수 미완료, 매매 수익 검증 아님을 유지했다.

이 평가는 고정 원자료로 분석·통합을 비교한 결과다. 실시간 수집·API·자동화·Daily Snapshot 전체의 운영 성능은 평가하지 않았다. 기존 삭제 요청인 호출/비용 표, A/B 구조도, 설명 오류 사례는 계속 제외했다.

## 배치·재생성

논리 캔버스1400×1540을1000×1100mm로 비례 변환한다. 시작의 자동화/API/수동 입력은 y303~360, 기존 네 에이전트 그림은 y396~1052를 유지했다. Daily Snapshot은 x600~1350/y1073~1125, 평가·한계는 y1155 이후다. 점선 연결은 주 분석 흐름과 겹치지 않게 오른쪽 여백을 따라 배치했다.

```powershell
& 'C:/Users/skht0/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe' -X utf8 outputs/poster_draft_20261022_v4/build_poster.py
& 'C:/Users/skht0/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdftoppm.exe' -png -singlefile -scale-to 2600 output/pdf/MAPS_POSTER_DRAFT_20261022_v4.pdf outputs/poster_draft_20261022_v4/preview
& 'C:/Users/skht0/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe' -X utf8 outputs/poster_draft_20261022_v4/validate_poster.py
```

최종 렌더를 실제 확인한 뒤 PDF·미리보기 해시를 `visual_review.json`에 기록한다. 검증기는 규격·폰트·문구·수치·SVG·출처와 이전 산출물 보존을 검사한다. 사람 내용 검수와 소속·지도교수·저자 순서, 제출 추가 규칙은 여전히 확인 대기다.
