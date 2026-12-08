# 평가 구현 결과와 다음 작업

최신 갱신: **2026-10-17 · MAPS** (파일명은 최초 작성일 유지)

**가격 정답 생성·채점 재계산의 전체 134개 회귀와 합성 5종을 검증했고, 전체 KRX 원가격 868행으로 40/40 입력의 252일 창 및 120/120 기준·예정 목표 가격 존재를 확인했다. 주요 소각 3건을 교차 확인했으나 전체 기업행동·당시 자료 적격성은 미완료다. 적격 입력 0/40·실행 차단을 유지한다.**

**앞선 원 공시 검수:** 변경상장 3/3건의 변경일·보통주 수량이 KRX 일별 자료와 일치한다. 소각일과 변경상장일 차이는 14·12·14달력일이다. 배당 기준일 12개 중 배당락 공식 적용일은 8개 확인했고 삼성전자 분기 4건이 남는다. 회사별 정지 공시는 지정 검색에서 0건이나 시장 전체 CB 3일(2026-03-04·03-09·06-08)의 중단·재개 6개 원문을 확인했다. 각 20분 중단이며 일봉 6/6행이 존재한다. [원 공시 검수 설명](MARKET_NOTICE_AUDIT_20261017.md), [당시 사건 검수](results/market_notice_audit_20261017.json). 사람 검수·전체 범위 승인·실제 정답 생성은 미완료다.

**10/17 후속 조사:** 로그인 후 KRX에서 3/27 원종가 **삼성전자 179,700원·SK하이닉스 922,000원**을 확인해 해당 불일치 2/2를 해소했다. 공식 CSV 2개·6행과 조회 조건·해시를 보존했으며 기존 종가 6/6이 일치한다. SK하이닉스 DART 근거도 일치한다. Yahoo 종가는 각각 전일 값이지만 공급자 내부 원인은 미확정이다. 자기주식 소각을 분할로 처리하지 않았고 정답 승인·실행 차단 상태를 바꾸지 않았다. [공식 자료 조사](PRICE_RECONCILIATION_20261017.md), [최신 KRX 판정](results/price_reconciliation_krx_20261017.json), [로그인 전 기록](results/price_reconciliation_20261017.json).

**앞선 효력일·이월 검수:** [상세 설명](CORPORATE_ACTION_EFFECTIVE_AUDIT_20261017.md), [새 JSON·pending](results/corporate_action_effective_audit_20261017.json). 기간 이전 계약·권리·정책 8묶음, 기존 27개 사건의 날짜 역할을 연결했다. 매입 6기간·처분 원 표 13개 대조, 하이닉스 2026-02-06 처분일 → 01-29·02-02·02-05(426,307주) 정정. 반기 지급일과의 차이는 원인 미확정으로 보존했다. 새 원 응답592·재사용87·이전 입력11·메타데이터9 해시 검사를 통과했다. 배당락4건은 공식 자료 대기, 전체 범위 인증·사람 승인·실행 게이트 변경은 없다.

**앞선 교환사채·73주 검수:** [JSON·pending](results/hynix_bond_cleanup_audit_20261017.json). 7/10 투자설명서에서 **2026-05-28 전액 상환** 완료 문구 확인. 반기 주석은 전액 주식 교환·잔액0을 명시한다. 공시상 완료일은 보강했지만 현금 지급/최종 개별 교환일과는 분리한다. 73주 취득은 **2026년5월**까지만 확인, 정확한 날짜 미확보. 두 수량 차이 모두73주로 일치. 사용자 요청대로 정확한 취득일과 정산 방식은 공식 자료 대기다.

**앞선 주식보상 검수:** [새 JSON·pending](results/hynix_share_delivery_audit_20261017.json). **04-06 곽노정2,329·차선용2,329·안현2,360주, 06-05 최준기2,205주**의 보유증가와2021/2022옵션 연결 확인. 네 날짜 중 두 날짜에 걸친4명 직접 근거이며 날짜별 전원 교부명세는 미완료다. 04-06 장부 차이9,007주 중1,989주와05-13~반기말 차이3,656주 중1,451주는 미배분이다. 05-20의191주는 공제 전 예정 수량이며05-22의 실제 인도량은 미확정이다. 신규32·재사용16해시와25항목 [검증](results/hynix_share_delivery_validation_20261017.json) 통과. 근거·상충·남은 항목은 [오늘 보고서](../reports/graduation/DAILY_UPDATE_20261017.md)의 마지막 절에 있다.

**최신 1~2월 날짜 대조:** [새 검수 JSON](results/hynix_february_dates_audit_20261017.json). 원 처분일 **01-29·02-02·02-05**는 각각6,092·9,408·410,807주, 합계426,307주다. 개인 공시7명으로3날짜 모두 보강했다.02-06은 결과보고서 제출/잔액 기준일이며1분기·반기 요약의 상여지급일이기도 하다. 요약 작성 이유는 공식 설명 대기이며 단순 오기·결제 시차로 확정하지 않는다. 신규31·재사용6해시 및28항목 [검증](results/hynix_february_dates_validation_20261017.json) 통과. 남은 교부 수량은 사용자 요청대로 공식 자료 대기다.

**최신 40개 입력 장부:** [보기 좋은 설명·40행](EVALUATION_INPUT_PROVENANCE_20261017.md), [JSON](results/evaluation_input_provenance_20261017.json). 오전09시 기준 공식 문서13개·85연결 재대조, 선택 변경0/40. 당시 문서 버전·요약 사람 승인0/13, 적격0/40.40개 모두 문서 전처리/모의 개발·사후 가격 검수 이력을 연결했다. 파일66개 해시 기록, 이전 해시40/40 일치, 감사273항목 통과. 미노출 평가 인증·공통 패킷 고정은 미완료이며 실행 차단을 유지한다.

**최신 공개시각 경계 수정:** [검증 JSON](results/evidence_time_boundary_validation_20261017.json), [검사 코드](../tests/test_evidence_time.py). 문서 필터의 동일시각 허용을 수정하고 패킷의 날짜 범위 종료 경계를 맞췄다. 새10개·전체144개 통과,40사례360시간 판정 일치. 실제 실행기 패킷 검사는 정확히09시를 기존에도 거부했으며, 원자료→공통 패킷 생성 경로는 별도 미구현이다. 구 장부P06의 코드 수정은 완료, 입력 고정P05는 대기다.

**최신 공통 패킷 준비:** [필드 대응·설명](COMMON_PACKET_PREPARATION_20261017.md), [준비 명세](results/common_packet_preparation_20261017.json), [신규9개 검증](results/common_packet_preparation_validation_20261017.json).40사례·13문서·85연결·170역할 배치 완료. 문서 선별 함수를 검수 준비에 연결했고, 실제 패킷/본문/가격 행은 만들지 않았다. 분 단위5문서·DST 날짜 표현을 임의로 timestamp로 승격하지 않는다. 현재 적격0/40·패킷 출력0개. 생산 코드 변경이 없어 이번에는 전체144개를 반복하지 않았다.

**최신 시간 계약 완료:** [분 범위·원 시간대·부모 관계](PACKET_PUBLICATION_TIME_20261017.md), [새 준비JSON](results/common_packet_preparation_intervals_20261017.json), [검증](results/packet_publication_time_validation_20261017.json). 신규14개 포함 전체167개 통과.13/13문서 표현 가능·40사례 선택 유지·나머지9종 검수 대기. 실제 패킷0·적격0/40·실행 차단 유지. 위 준비 단계의 시간 대응 보류는 해소했다.

**최신 승인 자료 생성기:** [규칙·실행법](COMMON_PACKET_BUILDER_20261017.md), [검증](results/common_packet_builder_validation_20261017.json). 신규16개 포함 전체183개 통과.합성40패킷 생성·승인 누락 전 적재 차단·파일 변조 시 전체 출력 차단.1합성 사례3조건의11회 모의 호출에서 공통 입력 동일,9응답 모두 보류.실제 패킷0·적격0/40·실행 차단은 유지한다.

**최신 실제 입력 대응표:** [파일·해시·승인 근거/40행](COMMON_PACKET_SOURCE_MAP_20261017.md), [JSON](results/packet_source_crosswalk_20261017.json), [검증](results/packet_source_crosswalk_validation_20261017.json). 정규화 예정93개(문서13·가격40·달력40), 승인 대상94개·필수 검수361칸을 연결했다. 실제 정규화0/93·승인0/94·적격0/40. 보존53파일 중 이전47해시 모두 일치, 전용9개 검사 통과·이전111해시 항목 유지. 생산 코드 변경 없이 대응표를 검증했고 전체183개는 반복하지 않았다.

**최신 문서 체크시트:** [문서13개 사람 검수용 질문/위치](DOCUMENT_HUMAN_CHECKLIST_20261017.md), [JSON](results/document_human_checklist_20261017.json), [검증](results/document_human_checklist_validation_20261017.json).104질문·39영역 판정 전부 대기. 원문12·보조14파일·요약13위치·85사례 복사 위치를 연결하고 요약 해시/복사 일치 및71검색어 위치를 확인했다. 전용9개 검사 통과, 기존 입력30파일 유지·이전29해시 일치. 준비 열람E09 추가, 사람 검수0·실제 패킷0·적격0/40. 기존 전체183개 회귀는 반복하지 않았다.

## 1. 지금 어디까지 완료했는가

가격 수치 검수는 [전체 기간 기업행동·252일 입력 감사](EVALUATION_INPUT_AUDIT_20261017.md), [수치 결과](results/evaluation_input_audit_20261017.json)에 있고, 최신 사건 검수는 위 효력일·이월 설명과 새 JSON에 있다. [이전 사건 장부](results/corporate_action_review_20261017.json)는 당시 상태를 보존한다. 2024-10-18~2026-06-19를 검수 범위로 산출했다. 기존 가격은 창당 59~192일이어서 완비 0/40이었고 새 KRX 원자료는 40/40이다. 이는 사후 원자료의 길이·수치 검증이며 ARIMA 실제 적합·성능이나 당시 이용 가능성 인증이 아니다. 전체 시세 조회에 따른 자료 검수 노출도 남겼다.

| 구분 | 완료한 내용 | 확인할 파일 |
|---|---|---|
| 평가 기준 | 비교군·종목·기간·지표·표본 계획·통계 규칙 정리 | [평가 기준 요약](EVALUATION_OVERVIEW_20261016.md), [v2 규약](../benchmarks/contribution_protocol_v2.json) |
| 기간 지원 | 분석·통합·비교 코드의 전망 기간을 1/7/30달력일로 변경 | [변경 검증 기록](results/evaluation_change_validation_20261016.json) |
| 기본 지표 | 전체 MCC, 전체/유효 응답 Accuracy, Coverage와 원인별 집계 | [채점 코드](../benchmarks/score_forecasts.py) |
| 날짜 블록 통계 | 7일 두 비교의 4/2/6날짜 순환 블록, NA 전파, 신뢰구간·수치상 우위 판정 | 같은 채점 코드의 `--statistics`, [통계 검증 기록](results/statistics_validation_20261016.json) |
| 공통 최종 응답 | 기간별 형식·근거 검사, 부분 실패 분리, 재시도 0회와 원문/오류 기록 | [최종 응답 정책](FINAL_RESPONSE_POLICY_20261016.md), [비교 어댑터](../benchmarks/contribution.py) |
| ARIMA | 최근 252거래일, d=1·p/q 0~2 중 학습 AICc 선택, 별도 달력·목표일 대조 | [ARIMA 규칙·실행법](ARIMA_BASELINE_20261016.md), [구현](../benchmarks/arima.py) |
| 요청·비용 실행기 | 전송 전 예약·공유 상한, SDK/HTTP 재시도 0회, 미확인 비용 유지·차단, 원문 장부 | [실행기 규칙](REQUEST_RUNNER_20261016.md), [코드](../benchmarks/request_runner.py) |
| 가격 정답 | 원종가·주식 수 조정, 거래일·정지 근거, 누락/불일치 시 전체 차단, 채점 전 재계산 | [규칙·사용법](PRICE_LABELS_20261017.md), [검증](results/price_labels_validation_20261017.json) |
| 결과 연결 | 고정 사례·조건 기준 정렬, 누락 유지, 중복·해시·기간 검사 | 같은 채점 코드의 `align`, `score_run` |
| 실행 방법 | 정답 명세와 정규화 응답을 읽는 오프라인 CLI | [입력 형식과 사용법](EVALUATION_SCORING.md) |
| 구현 검증 | 합성 회귀, All_Agent 산술 대조, CLI 실행 | [검증 결과](results/scoring_validation_20261016.json), [회귀 코드](../tests/test_score_forecasts.py) |

### 적용한 세 지표

| 지표 | 확정한 계산 기준 | 보류·실패 처리 |
|---|---|---|
| **MCC** | UP/NON_UP/INVALID를 포함한 일반화 MCC | INVALID로 포함. 분모 0이면 NA와 사유 반환. JSON은 `null` |
| **Accuracy** | 정답 수 ÷ 전체 평가 건수 N | 전체 분모에 유지하고 오답 처리 |
| **Coverage** | 유효한 UP/NON_UP 응답 수 ÷ 전체 N | 분자에서 제외. 유효한 오답은 분자에 포함 |
| 유효 응답 Accuracy · 보조 | 정답 수 ÷ 유효 응답 수 | 유효 응답이 없으면 NA |

N=0이면 점수·비율은 모두 NA다. N>0인데 전부 보류·실패라면 전체 Accuracy와 Coverage는 0, MCC와 유효 응답 Accuracy는 NA다. MCC는 전체 혼동행렬에서 계산하므로 실패 한 건을 개별 MCC 0점으로 처리하는 방식은 아니다.

**All_Agent에서 유지한 것:** 전체 사례를 남기는 방식과 일반화 MCC 산식. **바꾼 것:** 계산 불능 MCC를 0으로 대신하던 부분을 NA와 사유로 기록한다.

## 2. 검증 결과와 해석 범위

| 검증 | 확인한 결과 | 의미 |
|---|---|---|
| 최신 전체 회귀 | **183개 통과, 실패0** | 이전167개+승인 생성기16개. [최신 검증](results/common_packet_builder_validation_20261017.json) |
| 가격 정답 독립 CLI | 합성 2사례·4조건·8워크플로, 5종 참조 시나리오 | 정상 채점 N=2/기간·조건, 결측/불일치/모호한 사건·ARIMA 날짜 불일치 차단 |
| All_Agent와 합성 대조 | 4문항 조합 **1,296개** | 실제 종목 예측 결과가 아님 |
| 계산 가능한 MCC | **1,092개 일치** | 정의 가능한 산식 결과 유지 |
| 계산 불능 MCC | **204개: 기존 0 → NA** | 합의한 변경이 해당 경우에만 적용됨 |
| Accuracy·Coverage | **1,296개 일치** | 전체 분모와 유효 응답 집계 확인 |
| 독립 CLI | 4사례 × 2조건, 기대 응답 8개 중 7개 전달 | 누락 1개도 분모에 유지됨을 확인 |
| 통계 CLI | 40사례 × 7조건, 기대 280개 중 279개 응답. 블록 길이마다 10,000회 | 누락 유지, 한 비교만 통과하면 두 비교 전체 우위를 인정하지 않음 |
| 최종 응답 연결 | 같은 7일 오류를 S1/M0/M1에 주입하고 별도 채점 CLI로 연결 | 세 조건 모두 7일만 실패, 1·30일 정상 응답과 기간별 N 유지 |
| ARIMA 실제 수치 적합·독립 CLI | 1합성 사례 × 4가격 조건, 9후보 중 유효 7개·미수렴 2개 | 합성 자료의 (1,1,0) 선택, 세 기간 채점 연결. 실제 주가 성능 아님 |
| 실제 SDK + 모의 HTTP 실행기 | 정상 11전송, 요청 상한·비용 부족·타임아웃·사용량 누락 차단 | 5실행 각각 1사례·3조건, 모두 채점 N 유지. 실제 API 호출/비용 0 |
| 정상 모의 비교 | 기존 진단 10조건·20모의 콜백, 전체/부분 실패 0 | 실제 7조건 본평가나 모델 호출이 아님 |

근거는 [기본 지표 검증](results/scoring_validation_20261016.json), [통계 검증](results/statistics_validation_20261016.json), [최종 응답 검증](results/final_response_validation_20261016.json)이다. 앞선167개에 승인 생성기16개를 포함해 전체183개를 실행했다. 전용 검사는 전체에 포함되므로 중복 합산하지 않는다. [ARIMA 검증](results/arima_validation_20261016.json)과 [실행기 검증](results/request_runner_validation_20261016.json)에서 로그와 해시를 확인한다. 이 구현·검증 작업들의 **실제 모델 호출 0회, 추가 프로젝트 실험 비용 $0, 사람 성능 검수 0회**다.

검증한 것은 계산과 입력 계약의 동작이다. **어느 모델의 주가 예측 성능이 더 좋은지는 아직 알 수 없다.** 채점 결과의 `final_evaluation_eligible`와 `superiority_claim_allowed`도 현재는 false다. 원문 응답 검증과 정답 가격 생성은 별도 모듈이며 새 정답은 채점 시 재계산 대조한다. 역사적 자료 적격성·출처 진위 확인은 별도 검수다.

## 3. 본평가에서 사용할 범위

| 항목 | 확정 내용 |
|---|---|
| 목적 | 같은 사례에 대한 주가 방향 예측 성능 비교 |
| 비교군 | 단순 기준·ARIMA·단일 분석(S1)·일반 멀티(M0)·분야별 멀티(M1), **5종** |
| 실제 결과 조건 | 단순 기준 3개(`always_up`, `hold_price`, `momentum_20`)와 `arima`, `single_llm`, `generic_panel`, `specialist_panel`, **7조건** |
| 대상·기간 | 삼성전자·SK하이닉스, **7달력일 주평가 / 1·30달력일 보조** |
| 계획 표본 | 20날짜 × 2종목 = 입력 40개, **기간별 N=40**. 세 기간을 독립 표본 120개로 해석하지 않음 |
| 정보 기준 | 분석일 09:00 KST 이전 정보. 직전 유효 거래일 종가를 기준으로 목표 종가가 높으면 UP, 같거나 낮으면 NON_UP |
| 목표일 | 분석일에 해당 달력일 수를 더한 날 이후 첫 유효 거래일 |
| 주비교 | M1−S1, M1−M0의 7일 MCC 차이 |

현재 **입력 적격성 확인 완료는 0/40개**다. ARIMA 어댑터는 구현했고 252거래일 가격·달력 빈티지 검수와 본평가 실행 준비가 남아 있다. 위 표는 실행 결과가 아니라 확정한 계획이다. 비교의 의미와 주장 한계는 [평가 기준 요약](EVALUATION_OVERVIEW_20261016.md)을 따른다.

## 4. 다음 작업 순서

### 바로 진행 가능한 자료 검수·정리

| 순서 | 작업 | 구체적인 첫 행동 | 완료 기준 |
|---|---|---|---|
| 1 | 가격·달력 사람 검수용 체크시트 준비 | 대응표 `assets[kind=price/calendar]`의40창/40달력 계획과 공개시각·판본·조정/세션 근거를 연결 | 원 가격/달력 수치 검사를 반복하지 않고 누락 증거와 검수 질문을 구체화. 자료/사람 승인 대기 유지 |
| **2** | 노출 장부 보완·평가 주장 범위 | 새 JSON의 `exposure_events`, `domestic_live_inventory`, `pending[P03]`를 팀 수동 열람·다른 실행 기록과 대조 | 미확인을 무노출로 바꾸지 않음. 사후 비교/새 코호트 필요 판단은 예측 전 별도 규약으로 명시 |
| **3** | 추가 이월·거래 상태 범위 확인 | 기존 효력일 검수의 `pending`에서 아직 검토하지 않은 범위를 확인 | 완료한252일 길이·변경상장·CB·개인 보유증가 대조를 반복하지 않음 |

**구현한 통계 규칙:** 날짜 순서를 유지하는 순환 블록 재표집, 주 블록 4날짜·민감도 2/6날짜, 각각 10,000회, 시드 20261016. 두 주비교는 각각 97.5% 보정 구간과 95% 설명용 구간을 보고한다. 원표본 MCC가 NA면 해당 차이와 MCC 구간도 NA다. 재표집 중 계산 불능이 하나라도 있으면 해당 MCC 구간을 NA로 기록하고, 0 치환·표본 삭제·대체 추출을 하지 않는다.

통계적 우위는 해당 비교의 세 블록 길이 모두에서 보정 구간 하한이 0보다 커야 한다. 해당 표본에서 종합적으로 더 낫다는 판단에는 관측 ΔMCC≥0.05와 전체 Accuracy·Coverage 차이≥0도 요구한다. 세부 판정과 소표본 한계는 [v2 규약](../benchmarks/contribution_protocol_v2.json)이 기준이다.

### 자료·사람 검수 선행 조건이 있는 작업

| 작업 | 먼저 확인할 것 | 완료 기준 |
|---|---|---|
| 문서13개 사람 검수 | [체크시트](DOCUMENT_HUMAN_CHECKLIST_20261017.md)의 첫 문서 `samsung_q3` C1~C4부터 원문/요약 대조 | 문서별 내용·시각·판본 판정, 검수자·시각·근거·메모 기록. 준비/기계적 위치 확인을 사람 승인으로 대체하지 않음 |
| 기업행동·거래 상태 전수 검수 | 변경상장3건·배당 기준일12개·배당락8개·CB3쌍·이월8묶음·기존27개 날짜 역할 보강. 보상4명 실제 보유증가 확인. 보상 미배분1,989/1,451주·전원 교부명세,73주 정확한 취득일·정산 의미·추가 이월/거래 상태 범위 승인 대기 | 필요한 범위가 누락 없이 연결된 참조 작성. 장부 차이와 개별 실제 인도를 구분 |
| 하이닉스 지급 요약·교부 상세 공식 자료 대기 | 날짜 대조 JSON의 `pending[0]`:02-06 상여지급일의 업무상 의미 또는 정정 근거. 기존 보상 검수의 미배분1,989/1,451주와 개인별 공제/교부 상세도 대기 | 실제 세 처분일은 유지. 공식 설명 없이 오기·결제 지연으로 확정하거나 잔여량을 임의 배분하지 않음 |
| 삼성전자 분기배당락 4건 직접 근거 — 공식 자료 확보 대기 | [최신 조회 결과](results/samsung_exdiv_audit_20261017.json)의 `ui_route_findings`부터 확인. SEIBro에서 기준일/금액 4/4 대조했지만 배당락 필드 없음. KRX 로그인 후 연간 배당통계·종목정보도 적용일 미제공. 같은 경로 재조회는 해결책이 아님 | 005930과 실제 적용일이 연결된 공식 원자료/공식 답변 확보. API 성공 경로는 미확인, 문의 초안은 오늘 보고서에 미발송 상태로 보존 |
| 40개 입력 적격성 확인 | 원시252거래일40/40·버전/노출 장부40행 작성 완료. 기업행동 전체 범위·가격/달력/문서 당시 버전·팀 노출 선언·평가 주장 판단은 대기 | 사람 검수·근거 승인 후 공통 패킷 고정. 장부 작성만으로 적격 승인하지 않음 |
| ARIMA 개발 검증 | 평가 첫 기준일 이전에 30일 목표까지 종료된 적격 개발 자료 | 사전 252일/d=1 설정의 안정성 확인. 변경 시 개발 근거·노출 기록·새 버전, 본평가 정답 사용 금지 |
| 실제 평가 준비·실행 | 위 자료, ARIMA, 최종 모델 설정·전송 재시도 차단·비용 상한 | 입력·조건을 고정한 뒤 실행하고 호출·비용·실패·재사용을 구분해 기록 |

정답 생성 계약과 합성 검증은 완료했다. 공식 자료를 기다리는 동안 기존 원본·해시와 적격성 기록 항목을 준비할 수 있다. 실행기는 모의 검증을 마쳤으며 실제 실행 전 기존 공유 원장의 미해결 예약·최종 모델 가용성/단가/금액 상한을 대조해야 한다. ARIMA의 창·차수 선택 알고리즘은 사전 고정했으며 적격 개발 자료의 안정성 검증·최적화 완료를 뜻하지 않는다. 기본 채점기의 해시 일치 검사는 자료의 진위나 당시 이용 가능성을 인증하지 않는다.

## 5. 재개할 때 사용할 경로와 명령

작업 폴더는 `C:\Users\skht0\MAPS`다. 정답은 모델 생성 입력과 분리한다.

| 용도 | 경로 |
|---|---|
| 확정 규칙 | `benchmarks/contribution_protocol_v2.json` |
| 구현·검사 | `benchmarks/score_forecasts.py`, `tests/test_score_forecasts.py`, `tests/test_forecast_statistics.py` |
| 합성 정답·응답 | `outputs/scoring_example/labels.json`, `outputs/scoring_example/predictions.json` |
| 기존 합성 채점 출력 | `outputs/scoring_example/scores.json` |
| 통계 합성 입력·출력 | `outputs/statistics_example_20261016/labels.json`, `predictions.json`, `scores.json`, `execution.json` |
| 최종 응답 구현·검사 | `benchmarks/contribution.py`, `tests/test_final_response.py` |
| 최종 응답 모의 결과 | `outputs/final_response_mock_20261016/`, 부분 실패/채점 연결은 `outputs/final_response_cases_20261016/` |
| ARIMA 구현·검사·예시 | `benchmarks/arima.py`, `tests/test_arima.py`, `outputs/arima_example_20261016/` |
| 실행기 구현·검사·예시 | `benchmarks/request_runner.py`, `tests/test_request_runner.py`, `outputs/request_runner_examples_20261016/` |
| 가격 정답 구현·검사·예시 | `benchmarks/price_labels.py`, `tests/test_price_labels.py`, `outputs/price_labels_examples_20261017/run/` |
| 최신 전체 검사 로그 | `outputs/common_packet_builder_20261017_v1/regression.log` |

아래는 **실행 확인을 마친 명령**이다. 두 예시 폴더의 `scores.json`은 이미 있으므로 CLI를 재실행할 때는 `--output`을 새 파일명으로 바꾼다. `outputs/`는 Git 제외이며 다른 환경에는 합성 파일이 없을 수 있다. 입력 형식은 [사용법](EVALUATION_SCORING.md)을 따른다.

```powershell
cd C:\Users\skht0\MAPS
python -B -X utf8 -m unittest discover -s tests -p test_score_forecasts.py -v
python -B -X utf8 -m unittest discover -s tests -p test_forecast_statistics.py -v
python -B -X utf8 -m unittest discover -s tests -p test_final_response.py -v
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 -m benchmarks.score_forecasts --labels outputs/scoring_example/labels.json --results outputs/scoring_example/predictions.json --output outputs/scoring_example/scores.json
python -B -X utf8 -m benchmarks.score_forecasts --labels outputs/statistics_example_20261016/labels.json --results outputs/statistics_example_20261016/predictions.json --output outputs/statistics_example_20261016/scores.json --statistics
python -B -X utf8 benchmarks/contribution.py --input benchmarks/contribution_fixture.json --output outputs/final_response_mock_20261016
git diff --check
```

새 관련 변경이 없으면 통과한 검사를 반복하지 않는다. 통계는 `--statistics` 옵션으로 실행한다. ARIMA는 [실행법](ARIMA_BASELINE_20261016.md#5-실행-방법과-검증-범위)의 `--conditions arima`·`--calendar`와 별도 채점 CLI를 실행 확인했다. 모의 비교 출력 폴더도 이미 존재하므로 재실행 시 새 경로가 필요하다. 기존 실제 실험 원문·결과는 보존하고 후속 출력은 새 경로에 저장한다.

가격 정답 생성·채점 명령은 [가격 정답 사용법](PRICE_LABELS_20261017.md#5-공통-채점-연결과-실행)에서 확인한다. 작업 경과와 다음 첫 행동은 [10월 17일 보고서](../reports/graduation/DAILY_UPDATE_20261017.md)를 확인한다. [10월 16일 보고서](../reports/graduation/DAILY_UPDATE_20261016.md)는 당시 결과 그대로 보존한다. 이 문서는 현재 결과와 인계 순서를 정리하며 기존 평가 규칙을 변경하지 않는다.

전체 기간 수치 감사는 `python -X utf8 scripts/audit_evaluation_inputs_20261017.py --output docs/results/evaluation_input_audit_20261017.json`으로 실행 확인했다. 해당 출력은 이미 있으므로 재현 시 새 파일명 또는 `--output` 생략을 사용한다. 입력의 정확한 경로·해시는 감사 JSON의 `sources`에 있으며 현재 로컬 `outputs/`와 기존 All_Agent 원본이 필요하다. 모형 적합·패킷/정답 생성을 하지 않는 감사 명령이다.

효력일 검수의 저장 원문 무결성·13개 처분표 집계 확인(실제 실행 완료, 네트워크 없음):

```powershell
python -X utf8 scripts/verify_corporate_action_effective_audit_20261017.py
```

`--output` 생략 시 파일을 쓰지 않는다. 저장하려면 새 경로를 사용하며 기존 결과 덮어쓰기는 거부한다. 이 검사 통과는 사건 완전성이나 사람 승인과 다르다.

교환사채 후속 증거 묶음의 오프라인 검사(기존 BeautifulSoup 필요, 파일쓰기/네트워크 없음):

```powershell
python -X utf8 outputs/hynix_bond_cleanup_audit_20261017_v1/verify_evidence.py
```

40개 입력 버전·노출 장부의 오프라인 재현(네트워크/모델 호출 없음, 실제 통과):

```powershell
python -X utf8 scripts/audit_input_provenance_20261017.py
```

`--output`을 생략하면 파일을 쓰지 않는다. 기존 장부 경로에 덮어쓰기는 거부한다. 가격 창 수치 검사는 재실행하지 않고 이전 감사의40개 창 해시를 재사용한다. 입력66개 경로는 새 장부의 `source_files`에 있다.

공개시각 경계의 현재 검사(실제 통과):

```powershell
python -B -X utf8 -m unittest discover -s tests -p test_evidence_time.py -v
```

이전 장부/검증JSON과 감사 스크립트는 작성 시점의 기록으로 보존했다. 코드 수정 뒤에는 이전 `evidence_time.py` 해시와 달라지는 것이 정상이며, 구 스크립트의 고정된P06 문구를 현재 미완료 상태로 읽지 않는다. 최신 상태는 경계 검증JSON과 이 문서를 따른다. 당시 버전·사람 검수·노출 정책·원자료→공통 패킷 생성/고정은 여전히 남아 있다.

공통 패킷 검수 준비 전용 검사(신규9개, 실제 통과):

```powershell
python -B -X utf8 -m unittest discover -s tests -p test_common_packet_review.py -v
```

준비 CLI는 `COMMON_PACKET_PREPARATION_20261017.md`의 확인 명령을 따른다. 실행용 패킷을 출력하는 옵션은 없고 결과는 `validate_packet`과 실제 배치 진입에서 거부된다. 직전 전체144개 회귀와 이번9개 개별 검사를 구분하며 전체153개를 새로 실행한 것으로 합산하지 않는다.
