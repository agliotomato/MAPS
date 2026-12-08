"""Four source-linked domain analyses; only the integrator forecasts returns.

The legacy independent_hypotheses_v1 contract remains readable for old runs.
Both production and the domestic comparison adapter use this module.
"""
import copy
import json
import re
import math
import statistics
from bisect import bisect_left
from datetime import date, timedelta
from typing import Literal, Union, get_args

from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator, model_serializer

from independent_reasoning import (ROLES, PREFIXES, catalog, target, digest, price_window_text,
                                   company_attribution_review, news_support_issues, counter_condition_issues)
from role_prompts import BOUNDARY, ROLE_RULES
from financial_claims import FINANCIAL_SCOPE_RULES, CONSENSUS_RULES, consensus_claim_issues

VERSION = 'domain_impact_v1'
BALANCE_POLICIES = ('evidence_balance_v3', 'evidence_balance_v4', 'evidence_balance_v5', 'evidence_roles_v6', 'evidence_roles_v7', 'evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
FORECAST_POLICY = BALANCE_POLICIES[-1]
EXPLICIT_EFFECT_POLICIES = ('evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
ROLE_POLICIES = BALANCE_POLICIES[3:]
BALANCE_FIELDS = ('supporting_basis_ids', 'opposing_basis_ids', 'priority_reason', 'no_opposing_reason')
SEMANTIC_POLICY = 'volatility_reference_v4'
SEMANTIC_POLICIES = ('counter_and_market_grounding_v1', 'counter_and_observed_psychology_v2',
                     'consensus_and_rsi_grounding_v3', SEMANTIC_POLICY)
NOTE_PREFIX = 'DomainAnalyst_'
HORIZONS = (1, 7, 30)

OBSERVATION_ROLE_RULES = (
    ' 이번 계약에서는 supporting_basis_ids/opposing_basis_ids 대신 evidence_roles를 출력한다. '
    '각 항목에 basis_id, 그 묶음에서 실제 사용한 observation_ids, role(supporting/opposing), '
    'interpretation(trend_continuation/reversal_risk/business_scenario), reason을 적는다. '
    '묶음 전체를 이유 없이 양쪽에 넣지 않는다. 각 reason은 관측에서 선택 부호를 지지/반대하는 '
    '조건부 해석을 한 문장으로 설명한다. 반대 목록은 이미 발생한 반전만을 뜻하지 않는다. '
    'RSI 극단값만 인용할 때는 reversal_risk: 과매수는 하방 조정 위험, 과매도는 상방 반등 위험이다. '
    '이는 반전 발생이나 확률의 관측이 아니다. 추세 지속은 가격/MA 또는 MACD와 signal을 함께 인용한다. '
    '추세가 상승이어도 reversal_risk로 하락을 선택할 수 있지만 관측된 반전이 아닌 미검증 역추세 가정이라고 쓴다. '
    '변동성/거래량은 어느 role의 observation_ids에도 넣지 않는다. 미확인 정보만으로 반대 역할을 만들지 않는다. '
    '각 기간은 최대4개 역할을 선택한다. 같은 관측의 다른 해석은 분리하고 이유를 적는다. '
    'priority_reason은 두 해석 중 그 기간에 무엇을 우선했는지 설명한다. '
    'magnitude_assumption에는 선택한 배수 숫자, 그 크기를 택한 가정과 한계를 명시한다. '
    '기간이 길어 std_return_pct가 커지는 효과는 코드에 이미 포함됐다. 기간만 길다는 이유로 배수를 추가로 키우지 않는다. '
    '방향을 지지하는 사업 호재만으로 특정 배수를 입증할 수 없다. 보정되지 않은 판단임을 명시한다. '
    '과거 변동성의 상대 수준으로 방향이나 배수의 크기를 정당화하지 않는다. '
    '과거 표준편차를 크기의 단위로 사용하는 설명은 가능하다. 상대 변동성 높음/낮음에서 방향·배수를 도출하지 않는다. '
    '관측되지 않은 변동성 증가나 감소를 만들어내지 않는다.'
)

REFERENCE_ROLE_RULES = (
    ' basis_id와 observation_ids는 스키마에 연결된 같은 묶음에서만 고른다. '
    'RSI가 30 이상 70 이하이면 그 자체로 방향 근거가 아니다. 인용하려면 context_only로 남기고 '
    '"중립 구간 RSI는 방향을 지지하거나 반대하는 근거가 아니다"라고 명시한다. '
    'context_only는 supporting/opposing 목록에 포함되지 않는다. '
    'opposing 역할이 하나도 없으면 no_opposing_reason은 null일 수 없다. 검토한 관측과 '
    '그 안에서 반대 해석을 선택하지 않은 이유를 12자 이상 쓴다. opposing이 있으면 null이다. '
    '빈 반대 목록을 채우기 위해 가상의 악재나 반전을 만들지 않는다. '
    '가격/MA 또는 MACD 추세와 반대 방향을 가정한 reversal_risk의 reason에는 '
    '"관측된 반전이 아닌 미검증 역추세 가정"임을 명시한다.'
)

OPPOSITION_REVIEW_RULES = (
    ' 이 판본은 no_opposing_reason을 모델이 출력하지 않는다. 대신 opposition_review를 항상 '
    '12자 이상의 문장으로 쓴다(null 금지). 반대 역할이 있으면 그 관측과 반대 효과를 검토한 내용을, '
    '없으면 검토한 관측 중 반대 효과를 선택하지 않은 이유와 검토 한계를 쓴다. '
    '이는 코드가 역할 목록에 맞춰 no_opposing_reason을 파생할 입력이며, 반대 근거가 없다는 단정을 강제하지 않는다.'
)

EFFECT_RULES = (
    ' evidence_roles의 각 항목에는 basis_id, observation_ids, interpretation, effect_direction, reason만 출력한다. '
    'role은 출력하지 않는다. effect_direction은 최종 예측과 독립적인 조건부 주가 영향 방향(up/down/non_directional)이다. '
    '사업 호재가 주가 상승으로 전달된다는 가정은 up, 악재가 하락으로 전달된다는 가정은 down이다. '
    '미확인·불확실 자체는 non_directional이다. 반영 완료 여부나 실제 전달은 관측이 아니라 가정임을 reason에 밝힌다. '
    '기술 관측은 스키마의 영향 방향을 사용한다. 중립 RSI는 non_directional이며 방향 근거가 아니다. '
    '관측된 가격 상승의 지속 가정은 up, 그와 반대인 하락 반전 가정은 down이다. '
    '과거 가격의 어느 구간을 해석했는지 reason에 적고 서로 다른 기간의 추세를 일반화하지 않는다. '
    '코드는 영향 방향과 최종 수익률 부호가 같으면 supporting, 반대이면 opposing으로 계산한다. '
    '0% 전망에서는 up/down 모두 횡보에 반대하는 영향이며, 비방향성이나 유보는 context_only다. '
    'priority_reason에는 기간별로 어떤 영향과 가정을 우선했는지, opposition_review에는 반대 영향을 검토한 내용을 쓴다. '
    '지지·반대 단어에 맞춰 영향 방향을 바꾸지 않는다. 수익률 크기는 과거 표준편차 × scale_multiple이며 '
    'magnitude_assumption에는 배수, 크기 선택 가정과 보정되지 않은 한계를 쓴다. 기간만 길다고 배수를 키우지 않는다. '
    '변동성·거래량·자료 부재로 방향을 정하지 않는다. 근거의 주가 영향 해석과 미래 수익률은 미검증이다.'
    ' MACD가 시그널 아래인 관측의 하락 지속은 trend_continuation/down이다. '
    '같은 관측의 reversal_risk/up은 앞으로 상승 반전한다는 별도 미검증 가정이다. '
    '현재 하락 모멘텀만 설명하면서 reversal_risk/up을 선택하지 않는다. 반대 상태도 대칭적으로 적용한다. '
    '양수 배수에는 up, 음수 배수에는 down인 실제 지지 해석이 필요하다. '
    '일관된 지지 해석을 선택할 수 없으면 이유를 밝히고 유보한다.'
)

ATTRIBUTION_REVIEW_RULES = (
    ' 중립 RSI는 방향성이 없다는 독립 문장으로 끝낸다. 이후 "이는/이러한 지표들은"으로 상승·하락 '
    '주장을 연결하지 말고 실제 원인인 가격/MA 또는 MACD를 다시 명시한다. '
    '중립 RSI를 상승 강도 약화, 하락 압력, 조정 위험의 원인으로 쓰지 않는다. '
    'opposition_review는 선택된 opposing 역할의 관측과 조건부 반대 영향을 구체적으로 검토한다. '
    '현재 반대 관측과 미래 반박 조건(counter_condition)을 구분한다. 예측을 강화하는 미래 사건만으로 '
    '반대 검토를 대신하지 않는다. 지지 근거를 함께 비교할 수 있지만 반대 근거를 반드시 명시한다. '
    '두 위험이 모두 하방이면 서로 상충한다고 쓰지 않는다. 출하 지연은 자료에 없는 현재 사실로 '
    '만들지 말고, 인용된 출하 계획의 실행 위험이라는 미검증 가정으로 한정한다.'
)

ZERO_RSI_RULES = (
    ' 0% 점추정의 반박 대상은 보합 균형 가정이다. NON_UP 분류와 구분하여 인용 관측의 상방 또는 하방 '
    '압력이 보합을 약화시키는 조건을 쓴다. 0% 수치를 바꾸거나 유보와 혼동하지 않는다. '
    '중립 RSI가 상승폭·하락폭을 제한/확대한다는 주장도 방향 귀속 오류다. '
    'MACD 자신의 모멘텀 설명과 중립 RSI 비교는 유지하되 두 지표를 공동 원인으로 묶지 않는다.'
)

BALANCE_RULES = (
    ' 각 기간의 supporting_basis_ids는 선택한 부호를 지지하는 basis 키, opposing_basis_ids는 '
    '그 부호에 반대하는 가장 강한 현재 관측의 basis 키다. 미래의 반대 조건과 현재의 반대 관측을 구분한다. '
    '두 목록을 따로 출력하고 basis_ids는 출력하지 않는다. 코드는 두 목록의 합집합으로 basis_ids를 만든다. '
    '같은 basis 안에 상충 관측이 함께 있으면 양쪽에 같은 키를 쓸 수 있으나 priority_reason에서 '
    '어떤 관측은 지지하고 어떤 관측은 반대하는지 구분한다. 목록 안의 중복 키는 금지한다. '
    '수치 예측에는 지지 근거가 반드시 필요하다. 반대 관측이 있으면 이를 인용한다. '
    '반대 관측이 없으면 opposing_basis_ids=[]와 no_opposing_reason에 검토 후 없다고 판단한 이유를 쓴다. '
    '반대 관측이 있으면 no_opposing_reason=null이다. 자료 부족만으로 반대 관측을 없다고 하지 않는다. '
    '여기서 반대 근거는 이미 발생한 반전만을 뜻하지 않는다. 현재 자료에 연결된 조건부 반대 해석도 포함한다. '
    '예를 들어 상승을 선택하면서 RSI 과매수에 따른 조정 위험을 논의했다면 그 RSI 근거는 반대 목록에 넣고, '
    'MACD 상승 모멘텀을 지지 목록에 넣어 왜 추세 지속을 우선하는지 설명한다. 하락 선택이면 그 관계를 바꾸어 비교한다. '
    'RSI 과매수 자체를 추가 설명 없이 상승 지지로 분류하지 않는다. '
    '본문에 반대 위험을 적고 목록은 비워 "반대 근거 없음"이라고 쓰면 자기모순이다. '
    '변동성·거래량 수준만 담은 basis는 수익률 부호의 지지/반대 목록에 넣지 말고 limitations에서 다룬다. '
    'priority_reason에는 해당 기간에 지지 관측을 우선한 이유와 미검증 가정을 한두 문장으로 쓴다. '
    '보합이면 양방향 효과가 상쇄된다는 가정을, 유보이면 비교를 수행할 수 없는 이유를 쓴다. '
    '관측된 추세와 추정한 반전을 구분하며 변동성 수준·분석자의 어조·자료 누락으로 부호를 정하지 않는다. '
    '이 구조는 참조와 비교 설명을 기록할 뿐 가중이나 수익률을 통계적으로 검증하지 않는다. '
)

VOLATILITY_RULES = (
    ' 변동성은 context.volatility_reference의 동일 종목·20관측구간·일간 수익률 표준편차 비교만 사용한다. '
    '0.0267 같은 소수 비율을 퍼센트로 쓸 때는 100을 곱하며 연율로 바꾸지 않는다. '
    '높다/낮다 대신 "과거 중앙값보다 높다/낮다"처럼 비교 대상을 명시하고 코드의 above/below/equal과 일치시킨다. '
    '비교가 unavailable이면 상대 수준은 미확인이다. 현재 수준의 유지는 증가나 감소가 아니다. '
    '상대 변동성은 손익 변동폭의 설명이지 추세 지속/조정 중 어느 방향의 우세 근거도 아니다. '
    '분석자의 위험 강조 어조로 부호를 정하지 않는다. 관측된 가격/MA·MACD 추세와 RSI 상태를 따로 비교하고, '
    '기간별 선택은 어떤 관측과 미검증 가정에 기댔는지 magnitude_assumption에 쓴다. 상승과 하락 어느 쪽도 강제하지 않는다. '
)

RSI_RULES = (
    ' RSI 해석: 과매수/과매도는 현재 구간이고 이후 수익률 부호나 반전 발생이 아니다. '
    'RSI와 MACD를 묶어 "둘의 강한 상승/하락 신호"라고 쓰지 말고 지표별 관측과 가정을 분리한다. '
    'RSI 70/30 경계 통과만으로 전망이 무효가 된다고 쓰지 않는다. 반대 조건은 가격과 이동평균의 관계 또는 MACD/시그널 등 독립 관측의 변화와 연결한다. '
    '과매수에서도 추세가 이어질 수 있다. 조정 위험을 선택하면 반전 관측과 미검증 역추세 가정을 구분한다. '
    '변동성은 수익률 크기의 기준이며 하락/상승 방향의 증거가 아니다. '
    '모든 기간을 같은 RSI 논리로 채우지 말고, 각 기간에서 추세 지속과 조정 가정 중 무엇을 우세하게 보았는지 설명한다. '
    '어느 방향도 강제하지 않는다. 새 반전 관측이 없어도 조건부 역추세 가정은 가능하나 이를 관측된 반전이나 검증된 확률로 쓰지 않는다. '
)

# Shared by generic/specialist analysts and the integrator; no directional target.
MARKET_READING_RULES = (
    ' market_state는 전달된 최신 지표의 산술 비교이며 예측이나 매매 규칙이 아니다. '
    'RSI의 통상적 70 초과/30 미만 구간과 MACD의 추세 모멘텀을 분리한다. '
    'MACD가 시그널보다 높다는 사실을 과매수나 하락 신호로 바꾸지 않는다. '
    'RSI가 50 미만이라는 이유로 과매도라고 하지 않는다. '
    '과매수에서도 상승 추세, 과매도에서도 하락 추세가 이어질 수 있다. '
    'RSI 극단값은 반전 가능성이지 반전 발생의 관측이 아니다. '
    '각 이동평균과 가격의 위치를 따로 비교하며 일부를 전체 평균선으로 일반화하지 않는다. '
    '최신 지표 한 점으로 교차 발생·지표 상승/하락의 시계열을 만들어내지 않는다. '
    '변동성과 거래량 수준만으로 방향·투자자 심리를 정하지 않는다. '
    '경계심·불안감·관심 증가·신뢰·매수세도 가격/거래량으로 관측한 사실이 아니다. '
    '조건문으로 바꾸어도 이 심리 추측은 허용되지 않는다. 변동성은 손익 변동 위험만 설명한다. '
    '지표가 상충하면 추세 지속을 지지하는 관측과 반전을 지지하는 관측을 각각 검토한다. '
    'counter_condition은 선택한 전달 경로 또는 예측을 약화시키는 조건이어야 한다. '
    '예를 들어 하락 예측에서 MACD 하향 교차를 하락을 반박하는 조건으로 쓰지 않는다. '
)


class Finding(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    evidence_ids: list[str] = Field(min_length=1, max_length=3)
    impact_channel: str = Field(min_length=12, max_length=800)
    counter_condition: str = Field(min_length=12, max_length=500)
    uncertainty: str = Field(min_length=12, max_length=500)


class DomainAnalysis(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    findings: list[Finding] = Field(max_length=4)
    missing_data: list[str] = Field(min_length=1, max_length=6)


class EvidenceRole(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    basis_id: str
    observation_ids: list[str] = Field(min_length=1, max_length=3)
    role: Literal['supporting', 'opposing', 'context_only']
    interpretation: Literal['trend_continuation', 'reversal_risk', 'business_scenario']
    reason: str = Field(min_length=12, max_length=400)
    effect_direction: Literal['up', 'down', 'non_directional'] | None = None
    effect_source: Literal['cited_arithmetic', 'model_assumption'] | None = None

    @model_serializer(mode='wrap')
    def preserve_legacy_shape(self, serialize):
        value = serialize(self)
        if self.effect_direction is None:
            value.pop('effect_direction', None)
        if self.effect_source is None:
            value.pop('effect_source', None)
        return value


class EvidenceEffect(BaseModel):
    """Wire contract: a relative supporting/opposing label is never generated."""
    model_config = ConfigDict(extra='forbid', strict=True)
    basis_id: str
    observation_ids: list[str] = Field(min_length=1, max_length=3)
    interpretation: Literal['trend_continuation', 'reversal_risk', 'business_scenario']
    effect_direction: Literal['up', 'down', 'non_directional']
    reason: str = Field(min_length=12, max_length=400)


class HorizonForecast(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    direction: Literal['UP', 'NON_UP', 'ABSTAIN']
    expected_return_pct: float | None = Field(ge=-100, allow_inf_nan=False)
    basis_ids: list[str] = Field(max_length=12)
    rationale: str = Field(min_length=12, max_length=1200)
    counter_condition: str = Field(min_length=12, max_length=600)
    limitations: str = Field(min_length=12, max_length=600)
    scale_multiple: float | None = Field(default=None, allow_inf_nan=False)
    magnitude_assumption: str | None = None
    supporting_basis_ids: list[str] | None = None
    opposing_basis_ids: list[str] | None = None
    priority_reason: str | None = None
    no_opposing_reason: str | None = None
    opposition_review: str | None = None
    evidence_roles: list[EvidenceRole] | None = None
    explanation_normalization: list[dict] | None = None

    @model_serializer(mode='wrap')
    def preserve_legacy_shape(self, serialize):
        value = serialize(self)
        if all(getattr(self, field) is None for field in BALANCE_FIELDS):
            for field in BALANCE_FIELDS:
                value.pop(field, None)
        if self.evidence_roles is None:
            value.pop('evidence_roles', None)
        if self.explanation_normalization is None:
            value.pop('explanation_normalization', None)
        if self.opposition_review is None:
            value.pop('opposition_review', None)
        return value

    @model_validator(mode='after')
    def consistent_return(self):
        value = self.expected_return_pct
        if self.direction == 'ABSTAIN':
            if value is not None:
                raise ValueError('Abstention has no numerical return estimate')
        elif value is None or not self.basis_ids or (value > 0) != (self.direction == 'UP'):
            raise ValueError('Direction, numerical return and evidence must agree')
        if len(set(self.basis_ids)) != len(self.basis_ids):
            raise ValueError('Duplicate forecast basis')
        return self


class Forecasts(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    d1: HorizonForecast | None
    d7: HorizonForecast | None
    d30: HorizonForecast | None


class DomainReport(BaseModel):
    model_config = ConfigDict(extra='forbid')
    contract_version: Literal['domain_impact_v1']
    context: dict
    analyses: list[dict]
    forecasts: Forecasts
    forecast_policy: Literal['legacy_dual_direction_v1', 'signed_scalar_partial_v2', 'evidence_balance_v3', 'evidence_balance_v4', 'evidence_balance_v5', 'evidence_roles_v6', 'evidence_roles_v7', 'evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'] = 'legacy_dual_direction_v1'
    semantic_policy: Literal['counter_and_market_grounding_v1', 'counter_and_observed_psychology_v2', 'consensus_and_rsi_grounding_v3', 'volatility_reference_v4'] | None = None
    forecast_errors: dict[str, list[str]] = Field(default_factory=dict)
    semantic_repair: dict | None = None
    evidence_trace: dict | None = None

    @model_validator(mode='after')
    def failed_horizons_match(self):
        failed = {str(h) for h in HORIZONS if getattr(self.forecasts, f'd{h}') is None}
        if failed != set(self.forecast_errors) or any(not issues or any(not s.strip() for s in issues)
                for issues in self.forecast_errors.values()):
            raise ValueError('Missing forecasts must have matching per-horizon validation errors')
        return self


def prepare(sources, task):
    context = target(task)
    if context is None:
        raise ValueError('One supported company, explicit as-of date and calendar-day horizons required')
    context['method'] = VERSION
    context['evidence_input_policy'] = 'company_news_context_v1'
    context['source_sha256'] = digest(sources)
    items, excluded = catalog(sources, task)
    # Forecast base is the prior close: same-day closing prices are unavailable
    # at the historical 09:00 cutoff even though their date is not in the future.
    for source in sources:
        if source['kind'] == 'price' and any(i['source_id'] == source['id'] for i in items.values()):
            if any(str(row['Date'])[:10] >= context['as_of'] for row in json.loads(source['text'])):
                items = {key: item for key, item in items.items() if item['source_id'] != source['id']}
                excluded.append(source['id'])
    blocked = {}
    # Reading company context and using it as a directional business event are
    # separate permissions. Keep weak-but-related news visible with its limit.
    for key, item in list(items.items()):
        if item['source_id'].startswith(PREFIXES['news']):
            issues = news_support_issues(task, [item], context_sources=sources, allow_context=True)
            if issues:
                blocked[key] = issues
                del items[key]
            else:
                directional_issues = news_support_issues(task, [item], context_sources=sources)
                item['news_admission'] = dict(
                    usage='context_only' if directional_issues else 'conditional_business_evidence',
                    issues=directional_issues,
                    limitation='공개된 회사 관련 관측이다. 요약·공시 목록·과거 사건을 실제 수주/매출이나 새 소식으로 확대하지 않는다. '
                               'context_only는 방향 근거가 아니며, 사업 사건도 미래 가격 효과를 입증하지 않는다.')
    valid_ids = {item['source_id'] for item in items.values()}
    prices = []
    for source in sources:
        if source['id'] in valid_ids and source['kind'] == 'price':
            prices.extend(row for row in json.loads(source['text'])
                          if str(row['Date'])[:10] < context['as_of'])
            # Reuse verified arithmetic instead of asking the model to infer a
            # sequence, date ordering or percentage from disconnected endpoints.
            key = source['id'] + '@observed_returns'
            items[key] = dict(source_id=source['id'], quote=price_window_text(source), kind='computed_price_observation',
                source_scope=source['source_scope'], metadata=dict(computation='independent_reasoning.price_window_text',
                    scope='delivered observations, not a prediction'), company_scope={'companies': [context['target']]})
    latest = max((str(row['Date'])[:10] for row in prices), default=None)
    closes = {float(row['Close']) for row in prices if str(row['Date'])[:10] == latest}
    if len(closes) > 1:
        raise ValueError('Conflicting base closes')
    context.update(base_date=latest, base_close=next(iter(closes), None),
        magnitude_reference=return_scales(prices), volatility_reference=volatility_reference(prices, items),
        return_unit='percent', return_formula='100 * (target_close / base_close - 1)',
        target_rule='first trading close on or after as_of + N calendar days',
        nominal_target_dates={str(n): (date.fromisoformat(context['as_of']) + timedelta(days=n)).isoformat()
                              for n in HORIZONS},
        time_check='recorded dates only; intraday availability and publication vintages require separate validation')
    return context, items, dict(excluded_source_ids=excluded, blocked_evidence=blocked)


def volatility_reference(prices, items):
    """Compare like-for-like rolling dispersions; never infer a return direction."""
    closes={str(row['Date'])[:10]:float(row['Close']) for row in prices}
    days=sorted(closes)
    result=dict(status='unavailable',current_fraction=None,prior_median_fraction=None,comparison=None,
        window_observations=20,prior_windows=0,unit='daily_return_fraction',ddof=1,
        method='Median of prior overlapping 20-observation sample standard deviations, excluding current window endpoint',
        limitation='Delivered price observations only; overlap is not independent, calendar continuity and historical vintages unverified. No calibrated risk class or direction.')
    if len(days)<41 or any(not math.isfinite(v) or v<=0 for v in closes.values()):
        return dict(result,reason='insufficient_or_invalid_price_history')
    returns=[closes[b]/closes[a]-1 for a,b in zip(days,days[1:])]
    windows=[statistics.stdev(returns[end-20:end]) for end in range(20,len(returns)+1)]
    current,median=windows[-1],statistics.median(windows[:-1])
    delivered=[item for item in items.values() if item['kind']=='metric' and
               item['source_id'].endswith(':Volatility_20D')]
    result.update(current_fraction=current,prior_median_fraction=median,prior_windows=len(windows)-1,
        as_of=days[-1],prior_first_endpoint=days[20],prior_last_endpoint=days[-2])
    if len(delivered)!=1:
        return dict(result,reason='missing_or_ambiguous_volatility_indicator')
    value=json.loads(delivered[0]['quote']).get('value')
    if (type(value) not in (int,float) or not math.isclose(value,current,rel_tol=1e-7,abs_tol=1e-10)
            or str(delivered[0]['metadata'].get('as_of',''))[:10]!=days[-1]):
        return dict(result,reason='volatility_indicator_date_or_value_mismatch')
    result.update(status='available',comparison='above' if current>median else 'below' if current<median else 'equal')
    return result


def return_scales(prices):
    """Historical calendar-horizon dispersion, never a fitted expected return."""
    closes = {}
    for row in prices:
        day, close = str(row['Date'])[:10], float(row['Close'])
        if day in closes and closes[day] != close:
            raise ValueError('Conflicting historical closes')
        closes[day] = close
    days = sorted(closes)
    result = {}
    for horizon in HORIZONS:
        returns = []
        for day in days:
            end = bisect_left(days, (date.fromisoformat(day) + timedelta(days=horizon)).isoformat())
            if end < len(days):
                returns.append(100 * (closes[days[end]] / closes[day] - 1))
        scale = statistics.stdev(returns) if len(returns) >= 20 else None
        result[str(horizon)] = dict(std_return_pct=round(scale, 6) if scale and scale > 0 else None,
            n=len(returns), first_date=days[0] if days else None, last_date=days[-1] if days else None,
            method='sample standard deviation of overlapping observed calendar-horizon returns; first observed close on/after target',
            limitation='Descriptive scale only, overlapping samples are not independent; not a calibrated expected return or confidence interval')
    return result


def technology_timeline(items):
    """Preserve dated product mentions across compression without claiming supersession."""
    groups = {}
    for key, item in items.items():
        if not item['source_id'].startswith(PREFIXES['semiconductor']):
            continue
        meta = item['metadata']
        products = set(re.findall(r'\bHBM\d+[A-Z]?\b', meta.get('title', '') + ' ' + item['quote'], re.I))
        for product in products:
            rows = groups.setdefault(product.upper(), {})
            entry = rows.setdefault(item['source_id'], dict(source_id=item['source_id'],
                published_at=meta.get('published_at'), title=meta.get('title'), url=meta.get('url'), quotes=[]))
            if len(entry['quotes']) < 2 and product.lower() in item['quote'].lower():
                entry['quotes'].append(dict(evidence_id=key, quote=item['quote']))
    return {name: sorted(rows.values(), key=lambda row: row['published_at'] or '', reverse=True)
            for name, rows in groups.items() if len(rows) > 1}


def field_prompt(role):
    role_rule = ROLE_RULES[role]
    if role == 'economy':
        role_rule = ('기업 실적·재무와 금리·환율·정책을 분석한다. 제공되지 않은 재무 항목은 missing_data에 적는다. '
                     '거시 변화가 기업 수요·비용·할인율로 전달될 조건을 설명한다. '
                     'USD/KRW 하락은 원화 강세다. 달러 매출의 원화 환산액은 감소할 수 있고 달러 수입 원가는 감소할 수 있다. '
                     '환율 하락 자체를 수출 경쟁력 상승으로 쓰지 않는다. 결제 통화·헤지·수입 원가·가격 조정·순노출이 없으면 순효과는 미확인이다. '
                     '과거 금리 발표를 현재 새 인상으로 쓰지 않는다. 발표 이후의 가격 반영은 미확인이다.')
    example = ('만약 관측된 가격 변동성 수준이 이어진다면 평가 손익의 변동폭이 이어질 수 있다.' if role == 'market' else
               '만약 반도체 수요 증가가 삼성전자의 실제 주문으로 연결된다면 매출 기대에 영향을 줄 수 있다.')
    reading_rules = MARKET_READING_RULES + RSI_RULES if role in ('market', 'generic') else ''
    return BOUNDARY + FINANCIAL_SCOPE_RULES + CONSENSUS_RULES + VOLATILITY_RULES + role_rule + reading_rules + ' 조건 형식 예: ' + example + (
        '\n당신의 일은 분야 정보 분석이며 주가 예측이 아니다. 1/7/30일 주가 방향·목표가·수익률을 쓰지 않는다. '
        '가장 중요한 서로 다른 근거를 최대 4개 findings로 압축한다. 원문 관측·회사·날짜는 코드가 evidence_ids로 붙인다. '
        '원문의 사실·수치·등락률·날짜를 본문에 재서술하지 않는다. impact_channel은 '
        '조건문으로 아직 확인되지 않은 전제와 그 전제에서 가능한 영향을 함께 쓴다. '
        '조건 어미는 다면·라면·으면·경우 등을 사용할 수 있고 영어 If ..., ... / If ... then ...도 허용한다. '
        '금리·가격·금액 수치는 evidence_ids로만 연결한다. '
        '이는 조건 형식 예시이며 실제 관측을 대신하지 않는다. '
        'impact_channel에는 해당 관측이 대상 회사의 사업 또는 시장 조건에 영향을 줄 경로와 필요한 조건을 설명한다. '
        '가능한 전달 경로를 이미 실현된 사실로 쓰지 않는다. counter_condition은 그 경로가 약해지거나 반박될 조건이다. '
        '자료의 날짜는 코드가 보존한다. 주가 반영 시차나 실현 시점을 만들어내지 않는다. '
        '같은 제품의 오래된 계획과 후속 발표를 대조한다. 후속 자료에서 이미 샘플 출하 등 실현이 확인되면 '
        '옛 계획을 아직 실현되지 않은 일정처럼 쓰지 않는다. 이 경우 두 자료를 함께 인용한다. '
        'uncertainty는 기대 대비 차이·기업 노출·실현 여부 등 실제 미확인 사항이다. '
        '시장 분석은 과거 가격이 수요·실적·심리·시장 신뢰 때문에 움직였다고 설명하지 않는다. 조건문에서도 가격 원인을 추측하지 않는다. '
        '시장 전달은 관측된 추세·모멘텀·거래량·변동성·수급과 추세 지속/반전 위험으로 한정한다. '
        '가격으로 거래량·수급·RSI·제품 수요를 만들어내지 않는다. 기술 분석은 HBM 전체와 HBM4/HBM4E를 구분한다. '
        'Volatility_20D는 일간 수익률 표준편차의 소수 비율이다. 예컨대 0.038은 3.8%이며 0.038%가 아니다. '
        '비교 가능한 과거 분포가 없으면 변동성의 높고 낮음을 단정하지 않는다. 변동성만으로 가격 방향을 정하지 않는다. '
        'missing_data는 이 분야에 전달된 자료 범위에서만 쓴다. 다른 분야에도 해당 자료가 없다고 단정하지 않는다. '
        'news_admission.usage=context_only인 뉴스도 회사 관련 관측으로 읽되, 사업 효과나 주가 방향의 근거로 승격하지 않는다. '
        '그 경우 필요한 원문·실적·수주 확인 조건과 자료의 한계를 분석하고 실제 호재/악재로 단정하지 않는다. '
        '미래 주가 방향을 입증하지 못해도 유효한 분야 관측과 조건부 영향은 전달한다. '
        '개인 손실·감상·사업과 무관한 행사는 전망 근거가 아니다. 허용 근거가 없으면 findings=[]로 하고 '
        'missing_data에 무엇이 조회됐지만 왜 유효한 사업 자료가 부족한지 설명한다. 조회 범위를 넘어 뉴스나 실적이 없다고 단정하지 않는다. '
        '원문에 없는 숫자를 만들지 않는다. '
        '한국어로 필드마다 한두 문장, 총 4개 이내 핵심 분석만 작성한다.')


FINAL_RULES = BOUNDARY + FINANCIAL_SCOPE_RULES + CONSENSUS_RULES + MARKET_READING_RULES + RSI_RULES + VOLATILITY_RULES + (
    '당신만 최종 주가를 예측한다. 네 분야의 관측과 조건부 영향·반대 근거를 함께 추론한다. '
    '전문가에게 주가 방향을 요구하거나 방향 투표를 하지 않는다. source에 전망 문장이 없어도 모델의 조건부 예측을 할 수 있다. '
    '1/7/30달력일 후의 종가를 기준 직전 종가와 비교한다. 목표일 휴장이면 이후 첫 거래일 종가다. '
    'expected_return_pct는 예상 수익률 퍼센트이며 2는 +2%, -2는 -2%다. UP은 양수, NON_UP은 0 이하, '
    'ABSTAIN은 수치 null이다. 불확실성을 0%로 대체하지 않는다. 근거에 없는 수익률을 관측 사실이나 검증된 확률로 쓰지 않는다. '
    '수치는 최종 모델의 미검증 추정이다. context.magnitude_reference의 해당 기간 std_return_pct를 크기 기준으로 사용한다. '
    'scale_multiple은 이 기준의 몇 배를 예상 수익률로 가정하는지 나타내는 부호 있는 모델 가정이다. '
    'expected_return_pct는 코드가 std_return_pct * scale_multiple을 소수 넷째 자리로 반올림해 계산한다. '
    '모델은 scale_multiple과 그 가정만 출력하며 direction과 expected_return_pct 필드는 출력하지 않는다. '
    '방향은 코드가 계산한 수익률에서 정한다. 양수이면 UP, 0 이하이면 NON_UP, null이면 ABSTAIN이다. '
    '하락을 예상하면 반드시 음수 배수(예: -0.5), 상승은 양수 배수(예: +0.5), 보합은 0을 쓴다. '
    'scale_multiple은 절댓값 크기가 아니다. 보류는 null이다. 반올림된 수익률이 0이면 NON_UP이다. '
    'magnitude_assumption에는 왜 그 배수인지 분야 근거와 연결해 설명하고 보정되지 않은 가정임을 명시한다. '
    '과거 변동성은 크기의 척도이며 기대 수익률이나 확률을 입증하지 않는다. '
    '배수는 관측을 바탕으로 한 검증 전 점추정이다. 배수의 통계적 입증이나 미래 결과의 확정을 요구하지 않는다. '
    'ABSTAIN은 scale_multiple=null이며 크기 기준이 null인 기간도 보류한다. '
    'technology_timeline의 더 늦은 발표와 초기 계획을 대조한다. 샘플 출하는 양산·수주·매출 실현과 구별한다. '
    'USD/KRW 하락은 원화 강세이며 순효과는 매출/원가 통화·헤지에 따라 달라진다. '
    'basis_ids는 basis 객체의 최상위 키(예: economy:0)다. 내부 observations의 evidence_id를 대신 넣지 않는다. '
    'basis의 analysis_status가 observation_only인 항목은 원래 관측만 남긴 것이다. 제외된 해석을 복원하거나 '
    '그 항목을 전문가의 결론으로 취급하지 않고 원문 관측 자체를 평가한다. '
    '반대 근거를 함께 검토하고 예측을 뒤집을 조건을 설명한다. '
    'counter_condition은 먼저 scale_multiple의 부호를 확인하고 작성한다. '
    '음수 예측에는 가격 상승/하락 가설 약화의 조건, 양수 예측에는 가격 하락/상승 가설 약화의 조건을 쓴다. '
    '음수 예측에 "상승 추세가 약화된다"를 반대 조건으로 쓰거나 양수 예측에 "하락 압력이 약화된다"를 쓰면 오류다. '
    '한 문장에 서로 반대 효과를 나열하지 말고 구체적 사건과 선택한 예측이 약해지는 결과를 함께 쓴다. '
    '상승과 하락을 동일한 기준으로 검토한다. 상승 증거가 부족하다는 사실은 하락 증거가 아니다. '
    '불확실성·자료 누락은 그 자체로 양수나 음수 수익률의 근거가 아니다. '
    'NON_UP을 보수적 기본값으로 사용하지 않는다. 관측된 상승 요인과 하락 요인을 비교하여 '
    '기간별로 어떤 관측의 영향이 우세하다고 가정하는지와 순방향·크기를 각각 설명한다. '
    '예측은 확정 사실의 보고가 아니다. 유효한 관측이 있으면 상충하는 요인을 비교한 최선의 조건부 점추정을 작성한다. '
    '과거 추세의 지속과 반전 가능성을 함께 검토하되 둘이 공존한다는 이유만으로 유보하지 않는다. '
    '컨센서스·수급·가격 반영 정도 미확인은 한계로 남기고, 그 사실만으로 다른 관측에 기반한 예측을 중단하지 않는다. '
    '낮은 확신은 limitations와 크기 가정에 드러낸다. 자료 부재를 임의의 0%·상승·하락으로 바꾸지는 않는다. '
    'ABSTAIN은 기준 가격·해당 기간 크기 척도·대상과 시점에 맞는 유효 관측이 없거나, '
    '관측 자체의 모순으로 비교를 수행할 수 없는 경우에 사용하며 무엇이 불가능한지 구체적으로 적는다. '
    '기간별 근거가 다르면 기간별 판단도 달라질 수 있다. 양수·음수에 같은 입증 수준을 적용한다. '
    '각 기간의 rationale에는 선택한 방향을 지지하는 관측과 가장 강한 반대 관측을 함께 적고 '
    '왜 그 기간에 전자가 우세하다고 가정했는지 설명한다. 반대 관측이 없으면 없다고 명시한다. '
    '분석가가 빠뜨린 market_state의 반대 관측도 원문 basis에서 확인한다. '
    'market_state 자체를 basis_ids에 쓰지 않고 연결된 원문을 포함한 basis 키를 인용한다. '
    '모든 사례에 동일한 배수를 기계적으로 사용하지 않는다. '
    '어떤 분야의 자료가 없다고 다른 분야의 유효한 분석까지 버리지 않는다. '
    '기술 로드맵·거시 관측의 공개 시점과 향후 주가 반영을 구분하고 이미 가격에 반영됐는지 미확인임을 고려한다. '
    '기억하는 미래 결과를 사용하지 않는다. 한국어로 간결하게 작성한다.')


def validate_analysis(value, items, role, sources, task, *, withheld=None):
    analysis = DomainAnalysis.model_validate(value)
    selected = {key: item for key, item in items.items() if item['source_id'].startswith(PREFIXES[role])}
    accepted = []
    for index, finding in enumerate(analysis.findings):
        if len(set(finding.evidence_ids)) != len(finding.evidence_ids) or not set(finding.evidence_ids) <= set(selected):
            raise ValueError('Finding cites missing, excluded or another domain evidence')
        ids = {selected[key]['source_id'] for key in finding.evidence_ids}
        review = company_attribution_review(task, [s for s in sources if s['id'] in ids], finding.impact_channel)
        if review['issues']:
            raise ValueError('Domain attribution: ' + ','.join(review['issues']))
        issues = []
        # ponytail: a surface-form guard, not proof of causal or factual validity.
        if not re.search(r'^(?:(?:만약\s*)?.+(?:면|경우)(?:[,\s])|if\s+[^,;!?]+(?:,|\bthen\b)\s*\S)',
                         finding.impact_channel.strip(), re.I):
            issues.append('Impact must explicitly state an unverified condition, not restate facts')
        if re.search(r'\d[\d,.]*\s*(?:원|%|퍼센트|배|달러)|\d{4}-\d{2}-\d{2}'
                     r'|[$€£]\s*\d|\d[\d,.]*\s*(?:(?:million|billion|trillion)\s+)?(?:USD|dollars?|percent)\b',
                     finding.impact_channel, re.I):
            issues.append('Observed dates and amounts belong in code-linked observations')
        if issues:
            if withheld is None:
                raise ValueError('; '.join(issues))
            withheld.append(dict(original_index=index, finding=finding.model_dump(), issues=issues))
        else:
            accepted.append(finding)
    if any(not text.strip() for text in analysis.missing_data):
        raise ValueError('Missing-data descriptions must not be blank')
    return analysis.model_copy(update={'findings': accepted})


def bound_analysis(items, role):
    ids = tuple(key for key, item in items.items() if item['source_id'].startswith(PREFIXES[role]))
    if not ids:
        return create_model('EmptyDomainAnalysis', __base__=DomainAnalysis,
                            findings=(list[Finding], Field(max_length=0)))
    finding = create_model('CitedDomainFinding', __base__=Finding,
                           evidence_ids=(list[Literal[ids]], Field(min_length=1, max_length=3)))
    return create_model('CitedDomainAnalysis', __base__=DomainAnalysis,
                        findings=(list[finding], Field(max_length=4)))


def direction_neutral_basis_ids(payload):
    """Measurement type only: no RSI/MACD sign inference or forced prediction."""
    result = []
    for key, entry in payload['basis'].items():
        observations = entry.get('observations', [entry])
        if observations and all(o.get('kind') == 'metric' and json.loads(o['quote']).get('indicator')
                in ('Volatility_20D', 'Volume', 'Volume_Ratio_20D') for o in observations):
            result.append(key)
    return result


def basis_observations(payload, key):
    entry = payload['basis'][key]
    return {o.get('evidence_id', key): o for o in entry.get('observations', [entry])}


def raw_forecast_basis(items):
    """Keep all A observations verbatim; let related market indicators be cited together."""
    basis = {key: item for key, item in items.items() if not item['source_id'].startswith(PREFIXES['market'])}
    market = [dict(evidence_id=key, **item) for key, item in items.items()
              if item['source_id'].startswith(PREFIXES['market'])]
    if market:
        basis['market:observations'] = dict(analysis_status='observation_only', observations=market)
    return basis


def neutral_observation(observation):
    return (observation.get('kind') == 'metric' and json.loads(observation['quote']).get('indicator')
            in ('Volatility_20D', 'Volume', 'Volume_Ratio_20D'))


def news_context_observation(observation):
    return observation.get('news_admission', {}).get('usage') == 'context_only'


MIDRANGE_RSI_REASON = '코드 제공 해석: 중립 구간 RSI는 방향을 지지하거나 반대하는 근거가 아닙니다.'
MIDRANGE_RSI_DISCLAIMER = r'방향.{0,30}(?:아니|아닙|없|못|않)'


def arithmetic_effect(payload, key, ids, interpretation):
    """Direction of a specified interpretation of cited measurements, never a price forecast.

    None means the effect needs a model assumption (business/price-window prose).
    It must not be inferred from the forecast sign or the old relative role.
    """
    selected = [basis_observations(payload, key)[oid] for oid in ids]
    if not all(o['source_id'].startswith(PREFIXES['market']) for o in selected):
        return None
    metrics = {v['indicator']: v['value'] for o in selected if o.get('kind') == 'metric'
               for v in [json.loads(o['quote'])]}
    if not metrics:
        return None
    if 'RSI14' in metrics:
        if len(selected) != 1 or interpretation != 'reversal_risk':
            raise ValueError('RSI requires a separate state/reversal interpretation')
        return 'down' if metrics['RSI14'] > 70 else 'up' if metrics['RSI14'] < 30 else 'non_directional'
    changes = []
    if 'MACD' in metrics or 'MACD_Signal' in metrics:
        if not {'MACD', 'MACD_Signal'} <= metrics.keys():
            raise ValueError('MACD effect needs both MACD and signal')
        changes.append(metrics['MACD'] - metrics['MACD_Signal'])
    if 'MACD_Hist' in metrics:
        changes.append(metrics['MACD_Hist'])
    changes.extend(payload['context']['base_close'] - metrics[name] for name in ('MA20', 'MA30', 'MA60')
                   if name in metrics and payload['context']['base_close'] is not None)
    signs = {(v > 0) - (v < 0) for v in changes}
    if len(signs) > 1:
        raise ValueError('Separate conflicting trend measurements')
    if not signs:
        return None
    sign = next(iter(signs)) * (-1 if interpretation == 'reversal_risk' else 1)
    return 'up' if sign > 0 else 'down' if sign < 0 else 'non_directional'


def relative_role(effect, number):
    if effect == 'non_directional' or number is None:
        return 'context_only'
    if number == 0:
        return 'opposing'
    return 'supporting' if (effect == 'up') == (number > 0) else 'opposing'


def derive_effect_roles(row, payload, number):
    for effect in row['evidence_roles']:
        known = arithmetic_effect(payload, effect['basis_id'], effect['observation_ids'], effect['interpretation'])
        if known is not None and effect['effect_direction'] != known:
            raise ValueError('Declared effect contradicts cited arithmetic')
        effect['role'] = relative_role(effect['effect_direction'], number)
        effect['effect_source'] = 'cited_arithmetic' if known is not None else 'model_assumption'
    return row


def effect_forecasts(payload):
    """Reuse the established reference groups, replacing model-chosen relative roles."""
    legacy = bound_forecasts(dict(payload, forecast_policy='evidence_roles_v18'))
    old_row = legacy.model_fields['d1'].annotation
    variants = []
    role_type = get_args(old_row.model_fields['evidence_roles'].annotation)[0]
    options = get_args(role_type) or (role_type,)
    for option in options if payload['basis'] else ():
        fields = option.model_fields
        if not get_args(fields['basis_id'].annotation):
            continue
        key = fields['basis_id'].annotation.__args__[0]
        ids = fields['observation_ids'].annotation.__args__[0].__args__
        if (payload.get('forecast_policy') in ('evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                and all(basis_observations(payload,key)[oid].get('kind') == 'price' for oid in ids)):
            # Keep raw points in the input, but choose a comparison observation
            # (MA/MACD or computed return endpoints) for a directional role.
            continue
        for interpretation in fields['interpretation'].annotation.__args__:
            known = arithmetic_effect(payload, key, ids, interpretation)
            context_only = all(news_context_observation(basis_observations(payload, key)[oid]) for oid in ids)
            reason_field = copy.deepcopy(fields['reason'])
            if payload.get('forecast_policy') == FORECAST_POLICY and known in ('up', 'down'):
                if guidance := market_role_reason(payload, key, ids, interpretation):
                    reason_field.description = guidance
            if context_only:
                reason_field.description = '회사 관련 관측의 내용과 한계만 설명한다. 확인되지 않은 실적·수주나 방향 효과를 만들지 않는다.'
            if payload.get('forecast_policy') == 'evidence_roles_v30':
                reason_field.description = selected_reason_scope(payload, key, ids)
            variants.append(create_model('EffectOption'+str(len(variants)), __base__=EvidenceEffect,
                basis_id=(fields['basis_id'].annotation, copy.deepcopy(fields['basis_id'])),
                observation_ids=(fields['observation_ids'].annotation, copy.deepcopy(fields['observation_ids'])),
                interpretation=(Literal[interpretation], ...),
                effect_direction=(Literal['non_directional'] if context_only else Literal[known] if known is not None
                                  else EvidenceEffect.model_fields['effect_direction'].annotation, ...),
                reason=(fields['reason'].annotation, reason_field)))
    effect_list = list[Union[tuple(variants)]] if variants else list[EvidenceEffect]
    rows = {key: (create_model('EffectForecast'+key, __base__=field.annotation,
                evidence_roles=(effect_list, copy.deepcopy(field.annotation.model_fields['evidence_roles']))), ...)
            for key, field in legacy.model_fields.items()}
    return create_model('EffectForecasts', __base__=Forecasts, **rows)


def frozen_effect_schema(row, payload=None):
    variants = []
    for role in row.evidence_roles:
        fields = {name: (Literal[getattr(role, name)], ...) for name in
                  ('basis_id', 'interpretation', 'effect_direction')}
        fields['observation_ids'] = (list[Literal[tuple(role.observation_ids)]],
                                    Field(min_length=len(role.observation_ids), max_length=len(role.observation_ids)))
        if (role.reason == MIDRANGE_RSI_REASON or
                (payload and payload.get('forecast_policy') in ('evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                 and not isolated_role_reason_issues(role, row, payload))):
            fields['reason'] = (Literal[role.reason], ...)
        variants.append(create_model('FrozenEffect'+str(len(variants)), __base__=EvidenceEffect, **fields))
    return list[Union[tuple(variants)]] if variants else list[EvidenceEffect]


def market_role_reason(payload, key, ids, interpretation):
    """Arithmetic description of cited measurements, not a model-generated forecast."""
    selected = [o for oid, o in basis_observations(payload, key).items() if oid in ids]
    if not selected or not all(o['source_id'].startswith(PREFIXES['market']) for o in selected):
        return None
    metrics = {v['indicator']: v['value'] for o in selected if o.get('kind') == 'metric'
               for v in [json.loads(o['quote'])]}
    if set(metrics) == {'RSI14'}:
        return MIDRANGE_RSI_REASON if 30 <= metrics['RSI14'] <= 70 else None
    comparisons = []
    if {'MACD', 'MACD_Signal'} <= metrics.keys():
        comparisons.append(('MACD−시그널', metrics['MACD'] - metrics['MACD_Signal']))
    if 'MACD_Hist' in metrics:
        comparisons.append(('MACD 히스토그램', metrics['MACD_Hist']))
    for name in ('MA20', 'MA30', 'MA60'):
        if name in metrics and payload['context']['base_close'] is not None:
            comparisons.append(('종가−'+name, payload['context']['base_close'] - metrics[name]))
    signs = {(v > 0) - (v < 0) for _, v in comparisons}
    if len(signs) != 1 or 0 in signs:
        return None
    up = next(iter(signs)) > 0
    observed = ', '.join(f'{name}={value:.4f}' for name, value in comparisons)
    current, reverse = ('상방', '하방') if up else ('하방', '상방')
    if interpretation == 'trend_continuation':
        return f'코드 제공 해석: {observed}. 현재 {current} 모멘텀의 지속을 가정하며, 미래 지속 여부는 미검증이다.'
    if interpretation == 'reversal_risk':
        return (f'코드 제공 해석(미검증 가정): {observed}. 현재 {current} 모멘텀과 달리 향후 지표의 부호가 '
                f'반전될 경우 {reverse} 효과를 가정한다. 반전은 아직 관측되지 않았다.')
    return None


def available_market_metrics(payload):
    """All delivered metric observations, including ones omitted from selected roles."""
    return {v['indicator']: v['value'] for key in payload['basis']
            for o in basis_observations(payload, key).values() if o.get('kind') == 'metric'
            for v in [json.loads(o['quote'])]}


CITATION_SCOPE_RULES = (
    ' 각 evidence_roles.reason의 이동평균 위치 주장은 그 역할의 observation_ids에 선택한 MA20/MA30/MA60 수치에 '
    '직접 연결해야 한다. 현재 기준 종가는 context.base_close를 사용하되 과거 종가 한 건으로 현재 이동평균 위치를 주장하지 않는다. '
    '선택 근거에 없는 지표를 다른 역할이나 전체 입력에서 빌려 설명하지 않는다. '
    'RSI의 과매수 위험과 MACD의 상승 모멘텀을 비교해 하나를 우선하는 설명은 가능하지만 둘 다 하방 신호라고 합치지 않는다. '
    '변동성은 가격 방향의 신호가 아니다. MACD와 나열해 같은 방향 효과를 주지 않는다. '
    '정상 문장과 정상 역할 이유는 그대로 보존한다. 잘못 선택한 인용은 교정 단계에서 다른 인용으로 바꾸지 않는다. '
    '방향 역할에는 비교 관측을 선택한다. 단독 종가 대신 이동평균 위치에는 MA 지표를, '
    '과거 수익률에는 observed_returns의 날짜·시작/종료 가격을 인용한다. '
)


def selected_reason_scope(payload, key, ids):
    """Describe the selected observation family, without supplying a forecast."""
    selected = [basis_observations(payload, key)[oid] for oid in ids]
    if all(o.get('kind') == 'computed_price_observation' for o in selected):
        return ('선택 인용은 과거 가격 구간별 수익률이다. reason에는 인용의 실제 시작·종료 날짜와 '
                '관측 구간 등락만 설명한다. 5/20관측 구간을 7/30달력일로 바꾸지 않는다. '
                '이동평균 위/아래 또는 RSI·MACD 상태는 이 인용에 없으므로 쓰지 않는다. '
                '미래 지속·반전 및 선택한 effect_direction은 미검증 가정으로 구분한다. '
                '이동평균 위치를 설명하려면 최초 생성에서 별도 MA 관측을 선택해야 한다.')
    names = [json.loads(o['quote'])['indicator'] for o in selected if o.get('kind') == 'metric']
    return ('이 역할에서 직접 선택한 관측만 설명한다: ' + ', '.join(names or ids)
            + '. 다른 역할이나 전체 입력의 지표를 빌려 이 인용의 근거로 쓰지 않는다.')


def role_citation_issues(role, payload):
    """Bounded MA-position grounding: a historical close is not a current MA.

    ponytail: checks explicit MA position claims, not general textual entailment.
    Other families still use the existing state checks and require AI review.
    """
    if (payload.get('forecast_policy') in ('evidence_roles_v31', 'evidence_roles_v32')
            and role.reason.strip() == selected_reason_scope(payload, role.basis_id, role.observation_ids)):
        return ['role_reason_copies_scope_instruction']
    selected = [o for oid, o in basis_observations(payload, role.basis_id).items()
                if oid in role.observation_ids]
    metrics = {json.loads(o['quote'])['indicator'] for o in selected if o.get('kind') == 'metric'}
    for clause in re.split(r'(?<=[.!?。])\s+|[;；\n]|하지만|그러나|다만', role.reason):
        if not (re.search(r'이동평균|MA(?:20|30|60)', clause, re.I)
                and re.search(r'위|아래|상회|하회|상향|하향'
                              + (r'|보다\s*(?:높|낮)' if payload.get('forecast_policy') in ('evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') else ''), clause)):
            continue
        if re.search(r'경우|다면|미확인|확인되지|알 수 없|판단할 수 없', clause):
            continue
        periods = re.findall(r'MA(20|30|60)|(?<!\d)(20|30|60)\s*일', clause, re.I)
        required = {'MA'+(a or b) for a,b in periods}
        if (required and not required <= metrics) or (not required and not metrics & {'MA20','MA30','MA60'}):
            return ['ma_position_not_grounded_in_selected_observations']
    return []


def isolated_role_reason_issues(role, row, payload):
    """Use the same semantic checks to lock a clean role reason during repair."""
    blank = row.model_copy(deep=True)
    for field in ('rationale','counter_condition','limitations','magnitude_assumption',
                  'priority_reason','opposition_review','no_opposing_reason'):
        setattr(blank, field, '')
    blank.evidence_roles = [role.model_copy(deep=True)]
    return forecast_semantic_issues(blank, payload)


def cited_market_claim_issues(text, row, payload):
    """Bounded checks of present-state assertions; conditional forecasts stay separate."""
    metrics = {v['indicator']: v['value'] for role in row.evidence_roles or []
               for oid, o in basis_observations(payload, role.basis_id).items()
               if oid in role.observation_ids and o.get('kind') == 'metric'
               for v in [json.loads(o['quote'])]}
    if payload.get('forecast_policy') in ('evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        metrics = available_market_metrics(payload)
    hist = metrics.get('MACD_Hist')
    if hist is None and {'MACD', 'MACD_Signal'} <= metrics.keys():
        hist = metrics['MACD'] - metrics['MACD_Signal']
    issues = []
    separator = r'(?<=[.!?。])\s+|[;；\n]'
    if payload.get('forecast_policy') in ('evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        separator += r'|,\s+|，'
    for clause in re.split(separator, text):
        conditional = (r'면(?:\s|[,，]|$)' if payload.get('forecast_policy') in ('evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                       else r'면(?:\s|[,，])')
        if re.search(r'미검증|미확인|아니|아닙|않|경우|가정|'+conditional, clause):
            continue
        opposite = '상승' if hist is not None and hist < 0 else '하락' if hist is not None and hist > 0 else None
        if opposite:
            if payload.get('forecast_policy') in ('evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                # The first state belongs to MACD; later trend nouns may be the
                # object of "obstruct/support", not a second MACD state.
                statement = re.search(r'MACD.{0,60}?(상승|하락)\s*(?:추세|모멘텀)(.{0,25})', clause, re.I)
                if statement:
                    direction, tail = statement.groups()
                    object_effect = re.match(r'(?:을|를|에)\s*(반대|약화|제한|저해|상쇄|방해|억제)', tail)
                    if payload.get('forecast_policy') in ('evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                        object_effect = object_effect or re.match(
                            r'(?:이|가)\s*(?:약화|제한|저해|상쇄|방해|억제)(?:될|되|된|될\s*수)', tail)
                    claim = ('하락' if direction == '상승' else '상승') if object_effect else direction
                    if claim == opposite:
                        issues.append('macd_prose_contradicts_cited_current_momentum')
                    target = re.search(r'(상승|하락)\s*(?:추세|모멘텀)(?:을|를)\s*'
                                       r'(지지|강화|반대|약화|제한|저해|상쇄|방해|억제)', clause)
                    if target and not re.search(r'이동평균|MA\d+', clause[statement.start():target.start()]):
                        effect = target[1]
                        if target[2] not in ('지지', '강화'):
                            effect = '하락' if effect == '상승' else '상승'
                        if effect == opposite:
                            issues.append('macd_prose_contradicts_cited_current_momentum')
            else:
                assertion = re.search(r'MACD.{0,60}'+opposite+r'\s*(?:추세|모멘텀)(.{0,20})', clause, re.I)
                if assertion and not (payload.get('forecast_policy') in ('evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                        and re.search(r'반대|약화|제한|저해|상쇄', assertion[1])):
                    issues.append('macd_prose_contradicts_cited_current_momentum')
        if (30 <= metrics.get('RSI14', -1) <= 70 and
                re.search(r'RSI.{0,25}과매[수도].{0,15}(?:상태|구간|위험|기회)', clause, re.I)):
            absent = (payload.get('forecast_policy') in ('evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and
                      re.search(r'과매수(?:나|와|/)\s*과매도\s*(?:신호|상태|구간)?가?\s*없', clause))
            if payload.get('forecast_policy') in ('evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                # Negate this state only; a later, separate extreme assertion
                # must not inherit this exception.
                assertions = re.findall(r'과매[수도](?:나\s*과매[수도])?\s*(?:신호|상태|구간|위험|기회)(?=(.{0,20}))', clause)
                absent = bool(assertions) and all(re.match(r'(?:가|이|는|은)?\s*(?:없|아님|아닌)', tail)
                                                  for tail in assertions)
            if not absent:
                issues.append('midrange_rsi_prose_claims_extreme_directional_state')
    return issues


def explicit_business_effect(text):
    """Recognize only an explicitly stated, unambiguous positive/negative effect."""
    if re.search(r'아니|아닙|않|미확인|불확실|상쇄|제한', text):
        return None
    positive = bool(re.search(r'긍정|주가.{0,12}상승', text))
    negative = bool(re.search(r'부정|주가.{0,12}하락', text))
    return (1 if positive else -1) if positive != negative else None


def validate_evidence_roles(row, payload):
    """Validate selected observations and bounded indicator interpretations, not their predictive merit."""
    roles = row.evidence_roles
    if roles is None:
        raise ValueError('Observation roles required')
    expected = {side: list(dict.fromkeys(r.basis_id for r in roles if r.role == side))
                for side in ('supporting', 'opposing')}
    if (expected['supporting'] != row.supporting_basis_ids or expected['opposing'] != row.opposing_basis_ids):
        raise ValueError('Role references must match derived supporting/opposing lists')
    seen = set()
    for role in roles:
        observations = basis_observations(payload, role.basis_id)
        ids = role.observation_ids
        if len(set(ids)) != len(ids) or not set(ids) <= set(observations):
            raise ValueError('Role must select distinct observations inside its basis')
        identity = (role.basis_id, tuple(sorted(ids)), role.interpretation)
        if payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES:
            identity += (role.effect_direction,)
        if payload.get('forecast_policy') in ('evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            identity += (role.role,)
        if identity in seen:
            raise ValueError('Duplicate observation interpretation, including opposite roles')
        seen.add(identity)
        selected = [observations[key] for key in ids]
        if any(news_context_observation(o) for o in selected):
            if role.role != 'context_only' or role.effect_direction not in (None, 'non_directional'):
                raise ValueError('Company news context cannot establish a directional business effect')
        if (payload.get('forecast_policy') in ('evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                and all(o.get('kind') == 'price' for o in selected)):
            raise ValueError('single_price_point_requires_comparison_observation')
        if any(neutral_observation(o) for o in selected):
            raise ValueError('Dispersion/volume observations cannot establish directional roles')
        if payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES:
            known = arithmetic_effect(payload, role.basis_id, ids, role.interpretation)
            source = 'cited_arithmetic' if known is not None else 'model_assumption'
            if (role.effect_direction is None or role.effect_source != source
                    or (known is not None and role.effect_direction != known)
                    or role.role != relative_role(role.effect_direction, row.expected_return_pct)):
                raise ValueError('Effect direction, provenance and derived relative role must agree')
            if known == 'non_directional' and len(selected) == 1 and selected[0].get('kind') == 'metric':
                if json.loads(selected[0]['quote'])['indicator'] == 'RSI14' and role.reason != MIDRANGE_RSI_REASON:
                    raise ValueError('Neutral RSI explanation must remain non-directional')
            continue
        if role.role == 'context_only':
            if (payload.get('forecast_policy') in ('evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                    and not all(o['source_id'].startswith(PREFIXES['market']) for o in selected)
                    and role.interpretation != 'business_scenario'):
                raise ValueError('Business context requires the business interpretation')
            if (payload.get('forecast_policy') in ('evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and payload.get('semantic_policy') is not None
                    and role.interpretation == 'business_scenario' and explicit_business_effect(role.reason)):
                raise ValueError('Explicit directional business effect cannot be context-only')
            if payload.get('forecast_policy') not in ('evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                raise ValueError('Context-only role requires the explicit non-directional policy')
            if (payload.get('forecast_policy') in ('evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                    and any(o['source_id'].startswith(PREFIXES['market']) for o in selected)):
                metrics = [json.loads(o['quote']) for o in selected if o.get('kind') == 'metric']
                if (len(selected) != 1 or len(metrics) != 1 or metrics[0]['indicator'] != 'RSI14'
                        or not 30 <= metrics[0]['value'] <= 70):
                    raise ValueError('Market context role is reserved for non-directional mid-range RSI')
                if (payload.get('semantic_policy') is not None and not re.search(MIDRANGE_RSI_DISCLAIMER, role.reason)):
                    raise ValueError('Mid-range RSI context must explicitly disclaim directional evidence')
            continue
        if payload.get('forecast_policy') in ('evidence_roles_v7', 'evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and payload.get('semantic_policy') is None:
            continue  # References remain hard; interpretation labels may receive one frozen-reference repair.
        metrics = {v['indicator']: v['value'] for o in selected if o.get('kind') == 'metric'
                   for v in [json.loads(o['quote'])]}
        market_only = all(o['source_id'].startswith(PREFIXES['market']) for o in selected)
        effect = None
        if market_only:
            if role.interpretation == 'business_scenario':
                raise ValueError('Market measurements require an explicit trend/reversal interpretation')
            if 'RSI14' in metrics:
                if set(metrics) != {'RSI14'} or len(selected) != 1:
                    raise ValueError('Separate RSI state from trend observations')
                if role.interpretation != 'reversal_risk':
                    raise ValueError('RSI state alone does not establish trend continuation')
                effect = -1 if metrics['RSI14'] > 70 else 1 if metrics['RSI14'] < 30 else None
                if effect is None:
                    raise ValueError('Mid-range RSI alone has no directional reversal evidence')
            else:
                effects = []
                if 'MACD' in metrics or 'MACD_Signal' in metrics:
                    if not {'MACD', 'MACD_Signal'} <= set(metrics):
                        raise ValueError('MACD role needs both MACD and signal observations')
                    effects.append(metrics['MACD'] - metrics['MACD_Signal'])
                if 'MACD_Hist' in metrics:
                    effects.append(metrics['MACD_Hist'])
                for name in ('MA20', 'MA30', 'MA60'):
                    if name in metrics and payload['context']['base_close'] is not None:
                        effects.append(payload['context']['base_close'] - metrics[name])
                signs = {(v > 0) - (v < 0) for v in effects}
                if len(signs) > 1:
                    raise ValueError('Separate conflicting trend observations into distinct roles')
                effect = next(iter(signs)) if signs else None
                if role.interpretation == 'reversal_risk' and effect is not None:
                    effect = -effect
                    if not re.search(r'미검증|미확인|관측.{0,10}(?:아니|않|없)', role.reason):
                        raise ValueError('Countertrend interpretation must disclose unobserved reversal')
            if effect and row.expected_return_pct not in (None, 0):
                expected_side = 'supporting' if (row.expected_return_pct > 0) == (effect > 0) else 'opposing'
                if role.role != expected_side:
                    raise ValueError('Observation interpretation contradicts assigned role')
        elif role.interpretation != 'business_scenario':
            raise ValueError('Business evidence requires a conditional business interpretation')
        elif (payload.get('forecast_policy') in ('evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                and (effect := explicit_business_effect(role.reason)) and row.expected_return_pct not in (None,0)
                and role.role != ('supporting' if (row.expected_return_pct>0)==(effect>0) else 'opposing')):
            raise ValueError('Explicit business effect contradicts assigned forecast-relative role')
        elif (payload.get('forecast_policy') in ('evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and role.role == 'opposing'
                and re.search(r'불확실|미확인|부족|명확하지',role.reason)
                and not re.search(r'면|경우|가능|위험|압력',role.reason)):
            raise ValueError('Uncertainty alone is not an opposing business scenario')


def neutral_rsi_repair_reason(row, payload, key, ids):
    """Preserve a valid selected RSI explanation; otherwise offer a disclosed fact."""
    if market_role_reason(payload, key, ids, 'reversal_risk') != MIDRANGE_RSI_REASON:
        return None
    normal = {r.reason for r in row.evidence_roles
              if r.basis_id == key and tuple(r.observation_ids) == tuple(ids)
              and re.search(MIDRANGE_RSI_DISCLAIMER, r.reason)
              and not rsi_role_claim_issues(r.reason, row, payload)}
    return next(iter(normal)) if len(normal) == 1 else MIDRANGE_RSI_REASON


def frozen_role_schema(row, payload):
    """Expose only validator-accepted labels for already selected observations.

    The forecast sign/number is fixed. This classifies interpretations, not prices.
    """
    if payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES:
        return frozen_effect_schema(row, payload)
    variants = []
    pairs = list(dict.fromkeys((r.basis_id, tuple(r.observation_ids)) for r in row.evidence_roles))
    for key, ids in pairs:
        metrics = {json.loads(o['quote'])['indicator'] for oid,o in basis_observations(payload,key).items()
                   if oid in ids and o.get('kind')=='metric'}
        for interpretation in ('trend_continuation', 'reversal_risk', 'business_scenario'):
            if (payload.get('forecast_policy') in ('evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and interpretation!='business_scenario'
                    and not all(o['source_id'].startswith(PREFIXES['market'])
                        for oid,o in basis_observations(payload,key).items() if oid in ids)):
                continue  # Repair must use the same business interpretation domain as initial generation.
            if (payload.get('forecast_policy') in ('evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                    and metrics & {'MACD', 'MACD_Signal', 'MACD_Hist', 'MA20', 'MA30', 'MA60'}
                    and (payload.get('forecast_policy') != 'evidence_roles_v15' or interpretation != 'trend_continuation')
                    and interpretation not in {r.interpretation for r in row.evidence_roles
                        if r.basis_id == key and tuple(r.observation_ids) == ids}):
                # Never invent a reversal to keep a mistaken supporting label.
                # Legacy v15 still permits correcting a mislabeled reversal to
                # the observed trend; newer contracts freeze both labels.
                continue
            if payload.get('forecast_policy') in ('evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and 'RSI14' in metrics and interpretation != 'reversal_risk':
                continue  # Match the initial schema even for context-only RSI.
            for side in (('supporting', 'opposing', 'context_only')
                         if payload.get('forecast_policy') in ('evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') else ('supporting', 'opposing')):
                business_reasons = []
                if payload.get('forecast_policy') in ('evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and interpretation=='business_scenario':
                    original = [r.reason for r in row.evidence_roles if r.basis_id==key and tuple(r.observation_ids)==ids]
                    if original and all(explicit_business_effect(s) for s in original) and row.expected_return_pct not in (None,0):
                        business_reasons = list(dict.fromkeys(s for s in original if side ==
                            ('supporting' if (row.expected_return_pct>0)==(explicit_business_effect(s)>0) else 'opposing')))
                        if not business_reasons:
                            continue
                role = EvidenceRole(basis_id=key, observation_ids=list(ids), role=side, interpretation=interpretation,
                    reason=business_reasons[0] if business_reasons else
                        '방향의 근거가 아닌 맥락 또는 새 반전이 관측되지 않은 미검증 조건부 해석을 검토하는 합성 문장이다.')
                candidate = row.model_copy(update=dict(evidence_roles=[role],
                    supporting_basis_ids=[key] if side=='supporting' else [],
                    opposing_basis_ids=[key] if side=='opposing' else []))
                try:
                    validate_evidence_roles(candidate, payload)
                except ValueError:
                    continue
                disclosure = {}
                if business_reasons:
                    disclosure['reason'] = (Literal[tuple(business_reasons)], Field(
                        description='모델이 이미 선택한 명시적 사업 효과를 보존하고 최종 예측 부호에 대한 역할만 바로잡는다.'))
                if (payload.get('forecast_policy') in ('evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and interpretation=='reversal_risk'
                        and metrics & {'MACD','MACD_Signal','MACD_Hist','MA20','MA30','MA60'}):
                    disclosure['reason'] = (str,Field(min_length=12,max_length=400,pattern=r'^미검증 가정:',
                        description='미검증 가정: 으로 시작하고 현재 관측과 달리 앞으로 어떤 반전 조건을 가정했는지 설명한다.'))
                if payload.get('forecast_policy') in ('evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                    reason = market_role_reason(payload, key, ids, interpretation)
                    if reason:
                        disclosure['reason'] = (Literal[reason], Field(
                            description='인용된 수치에서 코드가 제공한 관측/가정 구분이다. 독립 모델 추론이 아니다.'))
                if side == 'context_only' and metrics == {'RSI14'}:
                    reason = neutral_rsi_repair_reason(row, payload, key, ids)
                    if reason:
                        disclosure['reason'] = (Literal[reason], Field(
                            description='정상 RSI 원문을 보존한다. 오류가 있으면 코드 제공 중립 설명으로 기존 항목 안에서 교체하며 역할을 추가하지 않는다.'))
                variants.append(create_model('RoleOption'+str(len(variants)), __base__=EvidenceRole,
                    basis_id=(Literal[key], ...), observation_ids=(list[Literal[ids]], Field(min_length=len(ids),max_length=len(ids))),
                    role=(Literal[side], ...), interpretation=(Literal[interpretation], ...), **disclosure))
    return list[Union[tuple(variants)]] if variants else list[EvidenceRole]


def counter_options(row, payload):
    """Schema options from cited metrics only; not a learned counterfactual."""
    number = row.expected_return_pct
    if number is None or (number == 0 and payload.get('forecast_policy') not in ('evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')):
        return []
    metrics = {json.loads(o['quote'])['indicator'] for role in row.evidence_roles
               for oid,o in basis_observations(payload,role.basis_id).items()
               if oid in role.observation_ids and o.get('kind')=='metric'}
    # A zero point estimate is a balance assumption, distinct from its NON_UP
    # scoring label. Either directional pressure may weaken that assumption.
    sides = [('아래','하방','상승')] if number > 0 else [('위','상방','하락')]
    if number == 0:
        sides = [('위','상방','0% 보합(횡보)'), ('아래','하방','0% 보합(횡보)')]
    options=[]
    for side,pressure,target in sides:
        triggers=[]
        if {'MACD','MACD_Signal'} <= metrics:
            triggers.append('MACD가 시그널 '+side+'에 머물면')
        if 'MACD_Hist' in metrics:
            triggers.append('MACD 히스토그램이 0 '+side+'에 머물면')
        if payload['context']['base_close'] is not None:
            triggers += ['주가가 '+name[2:]+'일 이동평균 '+side+'에 머물면'
                         for name in ('MA20','MA30','MA60') if name in metrics]
        if payload.get('forecast_policy') in ('evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            for role in row.evidence_roles:
                if role.interpretation != 'business_scenario':
                    continue
                quotes = ' '.join(o['quote'] for oid, o in basis_observations(payload, role.basis_id).items()
                                  if oid in role.observation_ids)
                for event in ('양산', '출하'):
                    if event in quotes and re.search(r'계획|예정', quotes):
                        particle = '가' if event == '출하' and payload.get('forecast_policy') in ('evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') else '이'
                        trigger = event + particle + (' 지연되면' if side == '아래' else ' 조기에 성공하면')
                        if trigger not in triggers:
                            triggers.append(trigger)
        options += ['코드 제공 조건(미검증): 향후 '+trigger+' '+pressure+' 압력이 지속되어 '+
                    target+' 가설이 약해질 수 있다.' for trigger in triggers]
    return options


FINAL_COUNTER_RULES = (
    ' 최종 counter_condition의 반박 대상은 해당 기간 scale_multiple의 부호다. '
    '분석가의 counter_condition은 개별 영향 경로에 대한 반박이므로 최종 예측에 그대로 복사하지 않는다. '
    '선택한 관측의 어떤 변화가 → 어떤 가격 방향의 압력으로 이어져 → 현재 예측을 약화하는지 순서대로 쓴다. '
    '양수 예측에는 하방 압력, 음수 예측에는 상방 압력이 필요하다. '
    'MACD 상향 돌파는 상승 예측의 반박이 아니고, 하향 돌파는 하락 예측의 반박이 아니다. '
    '과거 교차 발생을 만들어내지 말고 인용된 관측에서 앞으로 확인할 조건으로 쓴다. '
    '관측 없는 시장 반응·심리 조건을 덧붙이지 않는다. 부호·배수·근거를 반박 문장에 맞춰 바꾸지 않는다.'
)


def bound_forecasts(payload):
    if payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES:
        return effect_forecasts(payload)
    neutral = direction_neutral_basis_ids(payload) if payload.get('forecast_policy') in BALANCE_POLICIES[2:] else []
    ids = tuple(key for key in payload['basis'] if key not in neutral)
    cited = list[Literal[ids]] if ids else list[str]
    balanced = payload.get('forecast_policy') in BALANCE_POLICIES
    assumption = create_model('ForecastAssumption', __config__=HorizonForecast.model_config,
        **{name: (field.annotation, copy.deepcopy(field)) for name, field in HorizonForecast.model_fields.items()
           if name not in ('direction', 'expected_return_pct', 'evidence_roles', 'explanation_normalization',
                           'opposition_review', *BALANCE_FIELDS, *(['basis_ids'] if balanced else []))})
    if payload.get('forecast_policy') == 'evidence_roles_v14':
        assumption = create_model('CounterAwareAssumption', __base__=assumption,
            counter_condition=(str, Field(min_length=12,max_length=600,description=FINAL_COUNTER_RULES)))
    references = dict(basis_ids=(cited, Field(max_length=12 if ids else 0)))
    if balanced:
        references = dict(supporting_basis_ids=(cited, Field(max_length=12 if ids else 0,
                description='선택한 수익률 부호를 지지하는 근거. RSI 과매수 자체를 상승 신호로 쓰지 않는다.')),
            opposing_basis_ids=(cited, Field(max_length=12 if ids else 0,
                description='선택 부호에 반대하는 현재 관측 또는 그 조건부 해석. 본문의 조정 위험도 해당 근거를 연결한다.')),
            priority_reason=(str, Field(min_length=12, max_length=800,
                description='반대 근거를 명시하고, 해당 기간에 지지 근거를 더 우선한 이유와 미검증 가정을 설명한다.')),
            no_opposing_reason=(str | None, Field(min_length=12, max_length=600,
                description='opposing 역할이 0개이면 검토한 관측과 반대 해석을 선택하지 않은 이유를 반드시 적는다. opposing이 1개 이상이면 null.')))
    if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        references.pop('no_opposing_reason')
        references['opposition_review'] = (str, Field(min_length=12,max_length=600,
            description='반대 역할이 있으면 그 근거와 효과를 검토한다. 없으면 선택한 관측 중 반대 해석을 선택하지 않은 이유와 검토 한계를 쓴다. 항상 문장, null 금지.'))
    if payload.get('forecast_policy') in ROLE_POLICIES:
        observation_ids = tuple(dict.fromkeys(obs_id for key in ids for obs_id, obs in basis_observations(payload, key).items()
                                             if not neutral_observation(obs)))
        role = create_model('CitedEvidenceRole', __base__=EvidenceRole,
            basis_id=(Literal[ids] if ids else str, ...),
            observation_ids=(list[Literal[observation_ids]] if observation_ids else list[str],
                             Field(min_length=1, max_length=3 if observation_ids else 0)))
        if payload.get('forecast_policy') in ('evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and ids:
            # Bind parent and children in the schema, rather than independent global enums.
            variants = []
            for key in ids:
                selected = tuple(oid for oid, obs in basis_observations(payload, key).items()
                                 if not neutral_observation(obs))
                groups = [(selected, {}, 1)]
                if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                    observations = basis_observations(payload,key)
                    if all(o['source_id'].startswith(PREFIXES['market']) for o in observations.values()):
                        groups, averages, macd = [], {}, {}
                        for oid in selected:
                            obs=observations[oid]
                            metric=json.loads(obs['quote']) if obs.get('kind')=='metric' else {}
                            name=metric.get('indicator')
                            labels={'interpretation':(Literal['trend_continuation','reversal_risk'],...)}
                            if name=='RSI14':
                                labels={'interpretation':(Literal['reversal_risk'],...)}
                                if 30 <= metric['value'] <= 70:
                                    labels['role']=(Literal['context_only'],...)
                                    if payload.get('forecast_policy') in ('evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                                        labels['reason']=(Literal[MIDRANGE_RSI_REASON],...)
                            elif name in ('MACD','MACD_Signal'):
                                macd[name]=oid
                                continue
                            elif name in ('MA20','MA30','MA60') and payload['context']['base_close'] is not None:
                                difference=payload['context']['base_close']-metric['value']
                                averages.setdefault((difference>0)-(difference<0),[]).append(oid)
                                continue
                            groups.append(((oid,),labels,1))
                        labels={'interpretation':(Literal['trend_continuation','reversal_risk'],...)}
                        groups.extend((tuple(group),labels,1) for group in averages.values())
                        if len(macd)==2:
                            groups.append((tuple(macd.values()),labels,2))
                    else:
                        business = tuple(oid for oid in selected if not news_context_observation(observations[oid]))
                        contextual = tuple(oid for oid in selected if news_context_observation(observations[oid]))
                        groups=[(business,{'interpretation':(Literal['business_scenario'],...)},1),
                                (contextual,{'interpretation':(Literal['business_scenario'],...),
                                             'role':(Literal['context_only'],...)},1)]
                for group, labels, minimum in groups:
                    if group:
                        variants.append(create_model('BasisRole'+str(len(variants)), __base__=EvidenceRole,
                            basis_id=(Literal[key], ...), **labels,
                            observation_ids=(list[Literal[group]], Field(min_length=minimum,max_length=min(3,len(group))))))
            role = Union[tuple(variants)] if variants else role
        references.pop('supporting_basis_ids')
        references.pop('opposing_basis_ids')
        references['evidence_roles'] = (list[role], Field(max_length=4 if ids else 0))
    abstain = create_model('AbstainedForecast', __base__=assumption,
        scale_multiple=(type(None), ...), magnitude_assumption=(str, Field(min_length=12, max_length=600)),
        **references)
    row = abstain
    if ids and payload['context']['base_close'] is not None:
        # One signed scalar is the source of truth; no redundant generated label.
        row = create_model('SignedForecast', __base__=assumption,
            scale_multiple=(float | None, Field(allow_inf_nan=False)),
            magnitude_assumption=(str, Field(min_length=12, max_length=600)),
            **references)
    return create_model('CitedForecasts', __base__=Forecasts, **{f'd{h}': (
        row if payload['context']['magnitude_reference'][str(h)]['std_return_pct'] is not None else abstain, ...)
        for h in HORIZONS})


def field_payload(context, items, excluded, role):
    payload = dict(context=context, role=role,
        evidence={key: item for key, item in items.items() if item['source_id'].startswith(PREFIXES[role])},
        technology_timeline=technology_timeline(items) if role == 'semiconductor' else {},
        exclusions=excluded)
    if role == 'market':
        payload['market_state'] = market_state(context, items)
    return payload


def market_state(context, items):
    """Arithmetic snapshot only; never infer a crossover or force a forecast sign."""
    metrics = {}
    for key, item in compact_market_observations(items).items():
        if item['kind'] == 'metric':
            row = json.loads(item['quote'])
            metrics[row['indicator']] = dict(value=row['value'], evidence_id=key)
    def compare(left, right):
        return 'above' if left > right else 'below' if left < right else 'equal'
    result = dict(version='market_reading_v1', as_of=context['base_date'], metrics=metrics,
        price_vs_ma={}, macd_vs_signal=None, rsi_zone=None,
        limitation='Snapshot arithmetic, not a forecast; crossover timing and reversal occurrence are not established. RSI 30/70 are descriptive conventions, not calibrated return thresholds.')
    base = context['base_close']
    for name in ('MA20', 'MA30', 'MA60'):
        if base is not None and name in metrics:
            result['price_vs_ma'][name] = compare(base, metrics[name]['value'])
    if 'MACD' in metrics and 'MACD_Signal' in metrics:
        result['macd_vs_signal'] = compare(metrics['MACD']['value'], metrics['MACD_Signal']['value'])
    if 'RSI14' in metrics:
        rsi = metrics['RSI14']['value']
        result['rsi_zone'] = 'above_70' if rsi > 70 else 'below_30' if rsi < 30 else 'between_30_and_70'
    return result


def joint_payload(context, items, records):
    basis, withheld = {}, {}
    def observations(finding, role):
        ids = finding['evidence_ids']
        if (not ids or len(set(ids)) != len(ids) or any(key not in items or
                not items[key]['source_id'].startswith(PREFIXES[role]) for key in ids)):
            raise ValueError('Observation retention requires valid same-domain evidence')
        return [dict(evidence_id=key, **items[key]) for key in finding['evidence_ids']]
    for record in records:
        for rejected in record.get('withheld_findings', []):
            key = f"{record['role']}:rejected:{rejected['original_index']}"
            withheld[key] = rejected['issues']
            basis[key] = dict(analysis_status='observation_only', observations=observations(rejected['finding'], record['role']))
        for index, finding in enumerate(record['analysis']['findings']):
            key = f"{record['role']}:{index}"
            issues = finding_review_issues(record['role'], finding, observations(finding, record['role']),
                                          volatility=context.get('volatility_reference'))
            if issues:
                withheld[key] = issues
                # Invalid interpretation must not erase its independently linked facts.
                basis[key] = dict(analysis_status='observation_only', observations=observations(finding, record['role']))
                continue
            basis[key] = dict(**finding,
                observations=observations(finding, record['role']))
    # Preserve compact measurements even when no analyst chooses to cite them.
    # Selection of a narrative must not silently remove the price/indicator context.
    cited = {row['evidence_id'] for value in basis.values() for row in value['observations']}
    remaining = [dict(evidence_id=key, **item) for key, item in compact_market_observations(items).items()
                 if key not in cited]
    if remaining:
        basis['market:observations'] = dict(analysis_status='observation_only', observations=remaining)
    # Source-linked findings plus compact market measurements; never the full raw DB packet.
    return dict(context=context, basis=basis, market_state=market_state(context, items),
                withheld_findings=withheld, technology_timeline=technology_timeline(items),
                missing_by_role={r['role']: r['analysis']['missing_data'] for r in records})


def compact_market_observations(items):
    selected = {}
    for key, item in items.items():
        if not item['source_id'].startswith(PREFIXES['market']):
            continue
        if item['kind'] == 'computed_price_observation':
            selected[key] = item
        elif item['kind'] == 'metric' and item['source_id'].startswith('market:indicator:'):
            try:
                value = json.loads(item['quote']).get('value')
            except (ValueError, AttributeError):
                continue
            if type(value) in (int, float) and math.isfinite(value):
                selected[key] = item
    return selected


def finding_review_issues(role, finding, observations=(), *, volatility=None):
    # ponytail: bounded known failure patterns, not general causal/factual verification.
    text = finding['impact_channel']
    issues = []
    if (role == 'economy' and re.search(r'환율(?:이|의)?\s*하락', text)
            and re.search(r'수출.{0,12}경쟁력.{0,12}(높|상승|개선|강화|긍정)', text)
            and not re.search(r'경쟁력[^.!?]{0,65}(?:단정할 수 없|알 수 없|판단할 수 없|의미하지 않|보장하지 않)', text)):
        issues.append('fx_decrease_export_competitiveness_channel_unjustified')
    if market_psychology_issues(' '.join(finding.get(k, '') for k in ('impact_channel', 'counter_condition', 'uncertainty'))):
        if role == 'market':
            issues.append('investor_psychology_not_observed_in_market_inputs')
        elif not observed_psychology(observations):
            issues.append('investor_psychology_not_observed_in_cited_inputs')
    for field in ('impact_channel','counter_condition','uncertainty'):
        issues.extend(consensus_claim_issues(finding.get(field,''),observations))
        issues.extend(rsi_interpretation_issues(finding.get(field,''),counter=field=='counter_condition'))
        issues.extend(volatility_claim_issues(finding.get(field,''),volatility))
    return list(dict.fromkeys(issues))


def volatility_claim_issues(text, reference=None):
    """Bounded comparative wording check; baseline arithmetic comes from code."""
    issues=[]
    for clause in re.split(r'(?<=[.!?。])\s+|[;；\n]|하지만|그러나|다만',text):
        if '변동성' not in clause or re.search(r'미확인|단정하지|알 수 없|판단할 수 없',clause):
            continue
        if (re.search(r'변동성.{0,25}(?:유지|지속|이어).{0,55}(?:위험|변동폭).{0,12}(?:증가|커질|확대)',clause)
                and not re.search(r'않|아니',clause)):
            issues.append('unchanged_volatility_does_not_establish_increased_risk')
        if (re.search(r'(?:변동성.{0,30}(?:높|낮)|(?:높은|낮은)\s*변동성).{0,35}(?:조정|주가.{0,5}(?:상승|하락)|반등)',clause)
                and not re.search(r'가정|미검증|않|아니',clause)):
            issues.append('volatility_level_does_not_establish_return_direction')
        matches=list(re.finditer(r'변동성.{0,25}?(높|낮)',clause))
        matches=[m for m in matches if not re.search(r'가능성|모멘텀|가격|주가|위험',m[0])]
        matches+=list(re.finditer(r'(높|낮)은\s*변동성',clause))
        for match in matches:
            tail=clause[match.end():]
            # A future change is a counter-condition, not an observed relative level.
            if re.match(r'아지(?:면|거나)|아질\s*경우|아진다면',tail):
                continue
            if re.search(r'높고 낮|높은지 낮|높다.{0,3}낮다',clause) and re.search(r'없|불확실|부족',clause):
                continue
            if not (reference and reference.get('status')=='available' and re.search(r'과거.{0,15}중앙값',clause)):
                issues.append('volatility_level_requires_explicit_reference')
            elif reference['comparison']!=('above' if match[1]=='높' else 'below'):
                issues.append('volatility_level_contradicts_reference')
    return list(dict.fromkeys(issues))


def rsi_interpretation_issues(text, *, counter=False):
    """Reject known joint-attribution and threshold-only counter errors, not forecast signs."""
    issues=[]
    # ponytail: bounded Korean failure phrases; this does not validate every RSI strategy.
    for clause in re.split(r'(?<=[.!?。])\s+|[;；\n]|하지만|그러나|다만',text):
        if not re.search(r'RSI|과매수|과매도',clause,re.I):
            continue
        if re.search(r'동일.{0,24}(?:아니|않)|단정하지|확정하지|보장하지|의미하지',clause):
            continue
        if (re.search(r'RSI\s*(?:와|및|,|·)\s*MACD.{0,18}(?:상승|하락).{0,8}(?:모멘텀|신호)',clause,re.I)
                and not re.search(r'각각.{0,12}(?:과매수|과매도).{0,12}모멘텀',clause)):
            issues.append('rsi_and_macd_direction_conflated')
        if (counter and re.search(r'RSI.{0,16}(?:70|30|과매수|과매도)',clause,re.I) and
                (re.search(r'RSI.{0,16}(?:70|30|과매수|과매도).{0,25}(?:거나|또는)',clause,re.I) or
                 (not re.search(r'MACD|이동평균|주가|가격',clause,re.I) and
                  re.search(r'추세|모멘텀|가설|전망',clause)))):
            issues.append('rsi_threshold_alone_is_not_invalidation')
        if (re.search(r'RSI|과매수|과매도',clause,re.I) and not re.search(r'MACD|이동평균',clause,re.I)
                and re.search(r'(?:반전|조정|반등|하락|상승).{0,10}(?:확정|입증|발생했다|발생한)',clause)
                and not re.search(r'미확인|확인되지|않|없',clause)):
            issues.append('rsi_level_does_not_establish_reversal')
        if (re.search(r'변동성.{0,8}(?:높아|낮아|높기|낮기).{0,25}(?:조정|하락|상승|반등)',clause)
                and not re.search(r'가정|미검증|미확인|않|없',clause)):
            issues.append('rsi_volatility_does_not_establish_return_direction')
    return issues


def observed_psychology(observations):
    # ponytail: require an explicit measured sentiment quote; no general causal certification.
    return any(re.search(r'심리|낙관|비관|(?:시장|투자자|소비자).{0,8}신뢰', o['quote'])
               and re.search(r'설문|응답|조사|지수', o['quote']) and re.search(r'\d', o['quote'])
               for o in observations)


def market_psychology_issues(text):
    """Bounded wording guard; allow explicit statements that psychology is unknown."""
    # ponytail: Korean observed failure patterns, not a general sentiment verifier.
    for clause in re.split(r'(?<=[.!?。])\s+|[;；\n]|하지만|그러나|다만', text):
        if not re.search(r'심리|경계심|불안감|공포|관심|낙관|비관|(?:시장|투자자).{0,8}신뢰|'
                         r'거래량.{0,45}(?:매수세|매도세)|(?:매수세|매도세).{0,45}거래량', clause):
            continue
        if re.search(r'알\s*수\s*없|확인되지|관측되지|단정하지|추론하지|미확인|'
                     r'(?:심리|관심|경계심).{0,16}(?:자료|근거).{0,8}(?:없|부족)', clause):
            continue
        return ['investor_psychology_not_observed_in_market_inputs']
    return []


def role_text_issues(text):
    # ponytail: explicit observed contradiction only, not a general entailment checker.
    if (re.search(r'RSI.{0,8}과매수.{0,8}(?:와|및|,).{0,5}MACD.{0,30}상승.{0,12}지지',text,re.I)
            and not re.search(r'아니|않',text)):
        return ['rsi_adjustment_risk_cannot_be_described_as_upward_support']
    return []


def rsi_role_claim_issues(text, row, payload):
    """Check attribution against the cited RSI state, clause by clause."""
    values = [v['value'] for role in row.evidence_roles or []
              for oid, o in basis_observations(payload, role.basis_id).items()
              if oid in role.observation_ids and o.get('kind') == 'metric'
              for v in [json.loads(o['quote'])] if v['indicator'] == 'RSI14']
    strict = payload.get('forecast_policy') in ('evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
    if strict:
        value = available_market_metrics(payload).get('RSI14')
        values = [] if value is None else [value]
    if not values:
        return (['rsi_claim_without_delivered_observation'] if strict and re.search(r'RSI', text, re.I)
                and not re.search(r'자료.{0,12}(?:없|부족)|미확인|확인되지', text) else [])
    neutral = all(30 <= value <= 70 for value in values)
    issues, previous_rsi = [], False
    separator = r'(?<=[.!?。])\s+|[;；\n,，]|하지만|그러나|다만|반면|으나|이며|이고|있어도|있지만|아니지만'
    if payload.get('forecast_policy') in ('evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        # Keep the negation with RSI when the next indicator becomes the subject.
        text = re.sub(r'(않으며|않고)\s*(?=MACD|가격|주가|이동평균)', r'\1; ', text)
    for clause in re.split(separator, text):
        explicit_rsi = bool(re.search(r'RSI|과매수|과매도', clause, re.I))
        rsi_subject = explicit_rsi or (previous_rsi and bool(re.match(r'\s*(?:이는|이것은|이러한)', clause)))
        previous_rsi = rsi_subject
        if not rsi_subject:
            continue
        if neutral and payload.get('forecast_policy') in ('evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            # A neutral state neither offsets a directional signal nor proves
            # price stability. Keep independent MACD/MA predicates separate.
            subject = (r'RSI(?:(?!MACD|이동평균|보다|[.!?;]).){0,40}?|'
                       r'RSI(?:가|는)\s*MACD의?\s*(?:하락|상승)(?:\s*모멘텀)?(?:을|를)\s*|'
                       r'RSI.{0,12}(?:와|과|및)\s*이동평균.{0,35}?')
            claim = re.search(r'(?:'+subject+r')(?:상쇄|완화|안정)', clause, re.I)
            if not explicit_rsi and re.match(r'\s*(?:이는|이것은|이러한)', clause):
                claim = re.search(r'(?:상쇄|완화|안정)', clause)
            if claim and not re.search(r'아니|아님|아닌|아닙|않|없|못|의미하지|보장하지|단정하지',
                                       clause[claim.start():claim.end()+38]):
                issues.append('neutral_rsi_cannot_support_or_oppose_direction')
        if neutral and payload.get('forecast_policy') in ('evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            # Only a magnitude predicate belonging to RSI. Stop at another
            # named indicator or a comparison, preserving its own explanation.
            magnitude = r'(?:상승|하락)\s*(?:폭|여력|강도|가능성).{0,12}(?:제한|축소|확대|약화|강화)'
            if payload.get('forecast_policy') in ('evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                magnitude = r'(?:상승|하락)\s*(?:폭|여력|강도|가능성|을|를|이|가)?.{0,12}(?:제한|축소|확대|약화|강화)'
            subject = (r'(?:RSI(?:(?!MACD|이동평균|보다|[.!?;]).){0,60}?|'
                       r'RSI.{0,12}(?:와|과|및|·)\s*MACD(?:(?!RSI|보다|[.!?;]).){0,40}?)')
            for claim in re.finditer(subject+magnitude, clause, re.I):
                if not re.search(r'아니|아닙|않|없|못|의미하지|보장하지|단정하지', clause[claim.end():claim.end()+38]):
                    issues.append('neutral_rsi_cannot_support_or_oppose_direction')
        # Negation belongs to this assertion, not an unrelated "signal is absent"
        # or "earnings did not meet expectations" elsewhere in the paragraph.
        pattern = r'지지|반대|반박|(?:상승|하락)\s*(?:추세|모멘텀|신호)'
        if strict:
            pattern += r'|조정|반등|긍정|부정|상충|상승세|하락세'
        assertion_text = clause
        if neutral and payload.get('forecast_policy') in ('evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            # A named MACD/MA predicate belongs to that subject, not a later
            # neutral-RSI comparison. Retain any joint predicate after RSI.
            assertion_text = re.sub(
                r'MACD(?:(?!RSI|과매수|과매도|[.!?;]).){0,80}?(?:상승|하락)\s*(?:모멘텀|신호|추세)',
                lambda m: m[0] if re.search(r'RSI.{0,12}(?:와|과|및|·)\s*$', clause[:m.start()], re.I) else '',
                clause, flags=re.I)
        assertions = list(re.finditer(pattern, assertion_text))
        positive_assertions = [m for m in assertions if not re.search(
            r'아니|아닙|않|없|못|의미하지|보장하지|단정하지', assertion_text[m.end():m.end()+38])]
        if neutral and positive_assertions:
            collective = (payload.get('forecast_policy') in ('evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and not explicit_rsi
                          and re.match(r'\s*이러한\s*지표들', clause))
            issues.append('rsi_collective_direction_attribution_ambiguous' if collective
                          else 'neutral_rsi_cannot_support_or_oppose_direction')
        if (explicit_rsi and re.search(r'MACD', clause, re.I) and positive_assertions
                and re.search((r'(?:MACD|RSI).{0,30}(?:와|과|및|·)\s*(?:MACD|RSI)' if strict else
                               r'(?:MACD|RSI)\s*(?:와|과|및|·)\s*(?:RSI|MACD)'), clause, re.I)):
            if payload.get('forecast_policy') in ('evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                metrics = available_market_metrics(payload)
                hist = metrics.get('MACD_Hist')
                if hist is None and all(metrics.get(k) is not None for k in ('MACD', 'MACD_Signal')):
                    hist = metrics['MACD'] - metrics['MACD_Signal']
                rsi_effect = -1 if all(v > 70 for v in values) else 1 if all(v < 30 for v in values) else 0
                state = '과매수' if rsi_effect < 0 else '과매도'
                momentum = '상승' if hist is not None and hist > 0 else '하락'
                rsi_phrase = re.search(r'RSI.{0,12}'+state+r'(?:\s*상태)?', clause, re.I)
                macd_phrase = re.search(r'MACD.{0,12}'+momentum+r'\s*(?:모멘텀|추세|신호)', clause, re.I)
                # Opposite observed effects explain conflict; they do not license
                # an additional joint directional claim or a neutral-RSI conflict.
                short_conflict = (payload.get('forecast_policy') == 'evidence_roles_v32'
                                  and all(m.group() == '상충' for m in positive_assertions))
                if hist is not None and rsi_effect * hist < 0 and ((rsi_phrase and macd_phrase) or short_conflict):
                    remainder = clause
                    for match in sorted(filter(None, (rsi_phrase, macd_phrase)), key=lambda m:m.start(), reverse=True):
                        remainder = remainder[:match.start()] + remainder[match.end():]
                    claims = re.findall(pattern, remainder)
                    if claims and all(claim == '상충' for claim in claims):
                        continue
                    if (payload.get('forecast_policy') in ('evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and not claims
                            and not re.search(r'상승|하락|상방|하방', remainder)):
                        # Both state predicates already have their own subjects.
                        # With no residual effect claim, even reversed order and
                        # "considered" prose cannot be a joint-direction claim.
                        continue
                    if payload.get('forecast_policy') in ('evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                        # Comparing two correctly attributed, opposite states is
                        # different from assigning the same effect to both.
                        joint = re.search(r'둘\s*다|모두|함께|공동|동시에|동반|두\s*지표|이들', remainder)
                        weighing = re.search(r'고려(?:하여|해)|비교(?:하여|해)|저울질|우선(?:하여|해)', remainder)
                        if weighing and not joint and not re.search(r'시사|지지|나타내|가리키|뒷받침', remainder):
                            continue
            issues.append('rsi_and_macd_joint_directional_attribution')
    return list(dict.fromkeys(issues))


def opposition_review_issues(text, row, payload):
    """Bounded checks of explicit effects, not certification of business causality."""
    if not text.strip():
        return []
    issues = []
    rsi = available_market_metrics(payload).get('RSI14')
    for sentence in re.split(r'(?<=[.!?。])\s+|[;；\n]', text):
        # Two downward risks do not conflict with each other. Allow an explicit
        # negation and leave oppositely signed/unknown business claims for review.
        risk = r'(?:출하|양산).{0,15}(?:지연|실패)'
        overbought = r'RSI.{0,12}과매수(?:\s*상태)?'
        joint = rf'(?:{risk}.{{0,4}}(?:와|과|및)\s*{overbought}|{overbought}.{{0,4}}(?:와|과|및)\s*.{{0,8}}{risk}).{{0,8}}상충'
        if (rsi is not None and rsi > 70 and re.search(joint, sentence, re.I)
                and not re.search(r'상충.{0,8}(?:아니|않)', sentence)):
            issues.append('same_direction_risks_are_not_conflicting')
    # A review may legitimately discuss both support and opposition. Only reject
    # an exclusively conditional review whose recognized events all support the
    # forecast; do not treat every mention of a positive event as an error.
    if row.expected_return_pct not in (None, 0) and any(r.role == 'opposing' for r in row.evidence_roles or []):
        clauses = [s.strip() for s in re.split(r'(?<=[.!?。])\s+|[;；\n]|그러나|하지만|다만', text) if s.strip()]
        if clauses and all(re.search(r'다면|으면|면|경우', s) for s in clauses):
            support = 'counter_condition_alternative_supports_forecast'
            forward = [atomic_counter_issues(s, row.expected_return_pct, strict=True, expanded=True, payload=payload) for s in clauses]
            inverse = [atomic_counter_issues(s, -row.expected_return_pct, strict=True, expanded=True, payload=payload) for s in clauses]
            if all(support in errors for errors in forward) and not any(support in errors for errors in inverse):
                issues.append('opposition_review_only_supports_forecast')
    if payload.get('forecast_policy') in ('evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        opposing = [r for r in row.evidence_roles or [] if r.role == 'opposing']
        if opposing and not any(re.search(role_subject(r)[1], text, re.I) for r in opposing):
            issues.append('opposition_review_omits_selected_opposition')
    return list(dict.fromkeys(issues))


def role_subject(role):
    """Readable source family and a bounded mention check, not entailment."""
    ids = ' '.join(role.observation_ids)
    if 'RSI14' in ids:
        return 'RSI', r'RSI|과매수|과매도'
    if 'MACD' in ids:
        return 'MACD', r'MACD'
    if re.search(r':MA(?:20|30|60)', ids):
        return '가격·이동평균', r'이동평균|MA(?:20|30|60)'
    if 'market:price:' in ids:
        return '과거 가격 관측', r'가격|주가|등락|수익률|(?:상승|하락)\s*추세'
    return '사업 자료', r'사업|실적|매출|이익|수요|출하|공급|판매|양산|HBM|메모리|제품'


def contextual_business_counter_effect(clause, outcome, payload):
    """Recognize bounded risks to delivered business premises, not future facts."""
    if not payload or not outcome or re.search(r'않|못|아니', outcome):
        return None
    product = r'(?:HBM(?:\d+[A-Z]?)?|서버(?:용)?\s*(?:일반\s*)?(?:SSD|메모리))'
    demand = re.fullmatch(rf'\s*[,，]?\s*({product}(?:\s*(?:와|과|및)\s*{product})*)\s*수요(?:가|는)?'
                          r'\s*(감소하지\s*않(?:는)?|정체되)\s*', clause)
    orders = re.fullmatch(r'\s*[,，]?\s*(HBM\d+[A-Z]?)\s*샘플\s*공급(?:이|은)?'
                          r'\s*(?:대량\s*)?주문으로\s*이어지지\s*않(?:는)?\s*', clause)
    costs = re.fullmatch(r'\s*[,，]?\s*일회성\s*비용(?:이|은)?\s*증가하\s*', clause)
    if not (demand or orders or costs):
        return None
    # Keep the company and source together; a peer's product or a macro quote
    # cannot supply the missing premise. Scope metadata is not causal proof.
    target = payload.get('context', {}).get('target')
    documents = {}
    for key in payload.get('basis', {}):
        for obs in basis_observations(payload, key).values():
            if (target and obs.get('kind') == 'document'
                    and obs.get('company_scope', {}).get('companies') == [target]
                    and obs.get('source_id')):
                documents.setdefault(obs['source_id'], set()).add(obs['quote'])
    weakens_growth = bool(re.search(r'(?:긍정적(?:인)?\s*영향|상승\s*추세|매출\s*(?:증가|성장)\s*(?:효과|기대)?)'
                                    r'.{0,16}(?:약화|제한|낮아)|(?:주가|매출\s*성장).{0,12}부정적', outcome))
    for quotes in documents.values():
        document = '\n'.join(sorted(quotes))
        if costs and weakens_growth and re.search(r'일회성\s*비용\s*감소', document):
            return -1
        if orders and weakens_growth:
            name = re.escape(orders[1])
            if (re.search(name + r'(?![A-Za-z0-9]).{0,25}샘플.{0,12}공급', document)
                    and re.search(name + r'(?![A-Za-z0-9]).{0,12}양산.{0,60}계획', document)
                    and re.search(r'판매.{0,25}확대', document)):
                return -1
        if demand:
            names = re.findall(product, demand[1])
            matches = [re.escape(name) + r'(?![A-Za-z0-9])' if name.startswith('HBM') else
                       r'서버(?:용)?\s*(?:일반\s*)?' + ('SSD' if 'SSD' in name else '메모리') for name in names]
            if not all(re.search(name, document) for name in matches) or '수요' not in document:
                continue
            if demand[2].startswith('감소하지'):
                # Holding demand can weaken a bearish premise, not certify a rise.
                if (re.search(r'판매\s*확대|실적\s*배경', document)
                        and re.search(r'하락\s*(?:압력|세|위험|전망).{0,12}(?:약화|약해|낮아)', outcome)):
                    return 1
            elif weakens_growth and re.search(r'실적\s*배경|판매\s*확대', document):
                return -1
    return None


def atomic_counter_issues(text, number, *, strict=False, expanded=False, zero_outcome=False, payload=None):
    """A second OR alternative cannot hide a contradictory first alternative.

    ponytail: bounded, explicit MACD/MA and company-demand events, not a general
    economic causal model. Unknown business effects still need semantic review.
    """
    if not text.strip():
        return []  # Field-isolated checks intentionally blank the other fields.
    sentences = [s for s in re.split(r'(?<=[.!?。])\s+|[;；]', text) if s.strip()]
    if zero_outcome and len(sentences) > 1:
        # Each conditional sentence owns its outcome. An OR within one
        # condition shares that outcome, but a later sentence does not.
        return list(dict.fromkeys(issue for sentence in sentences
                    for issue in atomic_counter_issues(sentence, number, strict=strict,
                                                       expanded=expanded, zero_outcome=True, payload=payload)))
    issues = []
    sign = None if number in (None, 0) else (1 if number > 0 else -1)
    outcome = None
    if zero_outcome and number == 0:
        tail = re.split(r'(?:다면|으면|면|경우)(?:에는|에도|에)?[,，\s]*', text)[-1]
        match = re.search(r'(상승|상방|하락|하방)\s*(?:가능성|압력|모멘텀|추세|신호)(?:이|가|은|는)?'
                          r'\s*(?:높아|커|강화|지속|증가)', tail)
        if match and not re.search(r'않|못|아니', tail):
            outcome = 1 if match[1] in ('상승','상방') else -1
    conditional = re.split(r'(?:다면|으면|면|경우)(?:에는|에도|에)?[,，\s]*', text)
    business_outcome = conditional[-1] if len(conditional) > 1 else ''
    business_subject = demand_subject = None
    for clause in re.split(r'거나|또는|혹은|\s+or\s+|[;；]', text, flags=re.I):
        # Only the event before "if", not the outcome (e.g. "hurts revenue growth").
        clause = re.split(r'(?:다면|으면|면|경우)(?:에는|에도|에)?[,，\s]*', clause, maxsplit=1)[0]
        if expanded:
            demand = re.fullmatch(r'\s*[,，]?\s*([^,，;；.!?]{1,70}수요)(?:가|는)?\s*(?:감소하|정체되)\s*', clause)
            if demand:
                demand_subject = demand[1]
            elif demand_subject and re.fullmatch(r'\s*정체되\s*', clause):
                clause = demand_subject + '가 ' + clause.strip()
            else:
                demand_subject = None
            subject = re.search(r'출하|샘플\s*공급|양산', clause)
            if subject:
                business_subject = subject.group()
            elif business_subject and re.match(r'\s*(?:지연|실패|성공|조기|(?:예상보다\s*)?빠르|빠르게)', clause):
                clause = business_subject + ' ' + clause
            else:
                business_subject = None
        if (re.search(r'RSI.{0,20}(?:70|30|과매수|과매도)', clause, re.I)
                and re.search(r'진입|통과|돌파|이탈|넘|내려|떨어|전환', clause)
                and not re.search(r'MACD|이동평균', clause, re.I)):
            issues.append('counter_condition_rsi_boundary_is_not_independent_invalidation')
        if sign is None and (not strict or number is None):
            continue
        effects = []
        if re.search(r'MACD', clause, re.I) and (strict or not re.search(r'않|못', clause)):
            if re.search(r'히스토그램|histogram', clause, re.I):
                up = bool(re.search(r'양수|0.{0,8}(?:위|초과|상향)', clause))
                down = bool(re.search(r'음수|0.{0,8}(?:아래|미만|하향)', clause))
            else:
                up_words = r'위|상향|상회|초과|높' if strict else r'위|상향'
                down_words = r'아래|하향|하회|미만|낮' if strict else r'아래|하향'
                up = bool(re.search(r'(?:시그널|signal).{0,12}(?:'+up_words+r')|MACD.{0,12}상향', clause, re.I))
                down = bool(re.search(r'(?:시그널|signal).{0,12}(?:'+down_words+r')|MACD.{0,12}하향', clause, re.I))
                if expanded and not re.search(r'않|못|아니', clause):
                    # A future trend-turn condition is not a claim about the
                    # currently observed MACD/signal relation or its history.
                    up |= bool(re.search(r'MACD(?:가|는)?\s*상승세로\s*전환', clause, re.I))
                    down |= bool(re.search(r'MACD(?:가|는)?\s*하락세로\s*전환', clause, re.I))
            if up != down:
                effect = 1 if up else -1
                effects.append(-effect if strict and re.search(r'않|못', clause) else effect)
        ma = r'(?:이동평균|MA(?:20|30|60))' if strict else '이동평균'
        if re.search(r'(?:주가|가격).{0,24}'+ma, clause) and not re.search(r'않|못', clause):
            up = bool(re.search(ma+r'.{0,10}(?:'+(r'위|상향|상회|초과|높' if expanded else r'위|상향')+r')', clause))
            down = bool(re.search(ma+r'.{0,10}(?:'+(r'아래|하향|하회|미만|낮' if expanded else r'아래|하향')+r')', clause))
            if up != down:
                effects.append(1 if up else -1)
        if expanded and payload and sign is not None:
            hold = re.fullmatch(r'\s*[,，]?\s*(?:만약\s*)?(?:주가|가격)(?:가|이|는|은)?\s*(?:주요\s*)?'
                r'(이동평균선?|MA(?:20|30|60))\s*아래로\s*(?:하락|이탈)하지\s*않(?:는)?\s*', clause)
            if hold:
                metrics = available_market_metrics(payload)
                names = [hold[1]] if hold[1].startswith('MA') else ['MA20', 'MA30', 'MA60']
                close = payload.get('context', {}).get('base_close')
                if close is not None and all(metrics.get(name) is not None and close > metrics[name] for name in names):
                    # Holding above the delivered MAs can weaken a bearish
                    # premise; it does not certify a price rise or a citation.
                    effects.append(1)
        if expanded and not re.search(r'않|못|아니', clause):
            if re.search(r'(?:출하|샘플\s*공급|양산).{0,18}(?:지연|실패)', clause):
                effects.append(-1)
            if re.search(r'(?:출하|샘플\s*공급|양산).{0,18}(?:성공|조기|빠르게\s*진행)', clause):
                effects.append(1)
        if expanded and sign is not None:
            effect = contextual_business_counter_effect(clause, business_outcome, payload)
            if effect is not None:
                effects.append(effect)
        # "Sales expansion is disappointing" describes a shortfall; expansion
        # is the noun phrase, not a second, upward event.
        growth_shortfall = expanded and re.fullmatch(r'\s*[,，]?\s*(?:수요|판매|매출|이익)\s*(?:증가|확대)(?:가|는)?'
                                                     r'\s*(?:예상보다\s*)?(?:부진하|저조하|미흡하)\s*', clause)
        shortfall = r'실적.{0,12}' + (r'(?:기대|잠정\s*전망치|예상)' if expanded else '기대') + r'.{0,12}미치지\s*못'
        if growth_shortfall or (re.search(r'(?:수요|판매|매출|이익).{0,18}(?:감소|부진|줄어)|(?:출하|샘플\s*공급).{0,12}지연', clause)
                and not re.search(r'않|못|아니', clause)) or (re.search(shortfall, clause)
                and not re.search(r'않|못|아니', re.sub(shortfall, '', clause))):
            effects.append(-1)
        if (re.search(r'(?:수요|판매|매출|이익).{0,18}(?:증가|확대)|실적.{0,12}기대.{0,12}초과', clause)
                and not re.search(r'않|못', clause) and not growth_shortfall):
            effects.append(1)
        if expanded and not re.search(r'않|못|아니', clause):
            if re.search(r'실적.{0,12}저조', clause):
                effects.append(-1)
            if re.search(r'수요.{0,12}급증|실적.{0,12}개선', clause):
                effects.append(1)
        if strict and re.search(r'수요.{0,12}(?:예상보다\s*)?(?:낮|높)', clause):
            effects.append(-1 if re.search(r'낮', clause) else 1)
        if strict and re.search(r'메모리\s*가격.{0,12}(?:상승|하락)', clause):
            effects.append(-1 if re.search(r'하락', clause) else 1)
        if sign in effects:
            issues.append('counter_condition_alternative_supports_forecast')
        if outcome is not None and -outcome in effects:
            issues.append('counter_condition_event_contradicts_stated_outcome')
        if strict and not effects:
            # No recognized event is not proof of a valid counter. In particular,
            # do not freeze an unknown paraphrase merely because no regex fired.
            issues.append('counter_condition_event_effect_unverified')
    return list(dict.fromkeys(issues))


def forecast_field_issues(row, payload):
    """Use the same validator on one field; no error-tag substring routing."""
    fields = ('rationale', 'counter_condition', 'limitations', 'magnitude_assumption',
              'priority_reason', 'opposition_review')
    blank = row.model_copy(deep=True)
    for field in (*fields, 'no_opposing_reason'):
        setattr(blank, field, '')
    for role in blank.evidence_roles or []:
        role.reason = ''
    result = {field: issues for field in fields if (issues := forecast_semantic_issues(
        blank.model_copy(update={field: getattr(row, field) or ''}), payload))}
    polarity = ('ABSTAIN' if row.expected_return_pct is None else 'Bullish' if row.expected_return_pct > 0
                else 'Bearish' if row.expected_return_pct < 0 else 'Neutral')
    relational = [issue for issue in counter_condition_issues(polarity, row.rationale, row.counter_condition)
                  if issue.startswith('counter_condition_')]
    if payload.get('forecast_policy') in ROLE_POLICIES:
        # Preservation requires a verified event direction, even for legacy
        # wire contracts. Unknown effects are not proof of a normal counter.
        relational += atomic_counter_issues(row.counter_condition, row.expected_return_pct,
                                            strict=True, expanded=True, zero_outcome=True, payload=payload)
    if relational:
        result['counter_condition'] = list(dict.fromkeys(result.get('counter_condition', []) + relational))
    return result


def explanation_grounding_review(row, payload):
    """Review only delivered observations; distinguish errors from missing history.

    ponytail: bounded Korean assertions, not general entailment. Ambiguous return
    matches and unrecognized paraphrases still need human review.
    """
    findings = []
    selected = {oid: o for key in row.basis_ids
                for oid, o in basis_observations(payload, key).items()}
    # Role-only checks retain their own citation scope (including context roles).
    for role in row.evidence_roles or []:
        selected.update({oid: o for oid, o in basis_observations(payload, role.basis_id).items()
                         if oid in role.observation_ids})
    intervals = []
    for oid, observation in selected.items():
        if observation.get('kind') != 'computed_price_observation':
            continue
        for match in re.finditer(r'(\d+)구간 \((\d{4}-\d{2}-\d{2}) → (\d{4}-\d{2}-\d{2})\) (-?\d+\.\d+)%', observation['quote']):
            count, start, end, change = match.groups()
            if end <= payload['context']['as_of']:
                intervals.append(dict(evidence_id=oid, start=start, end=end,
                    days=(date.fromisoformat(end)-date.fromisoformat(start)).days,
                    count=int(count), change=float(change)))
    fields = {name: getattr(row, name) or '' for name in (
        'rationale', 'counter_condition', 'limitations', 'magnitude_assumption',
        'priority_reason', 'opposition_review')}
    fields.update({f'evidence_roles.{i}.reason': role.reason for i, role in enumerate(row.evidence_roles or [])})
    # Link the percentage first. A bare period in a role may use only a unique
    # return-linked assertion in this same forecast and its own selected source.
    anchors = []
    period_claim = r'(?<![\d-])(?P<days>\d+)\s*일\s*(?:동안|간)?\s*(?:(?:주가|가격)(?:는|가|이|은)?\s*)?(?P<return>-?\d+(?:\.\d+)?)%\s*(?P<direction>상승|하락)(?:했|하였|하여)'
    def past_price_clause(text, offset):
        prefix = re.split(r'(?<=[.!?。])\s+|[;；]', text[:offset])[-1]
        clause = re.split(r'(?<=[.!?。])\s+|[;；]', text[offset:])[0]
        return (not re.search(r'향후|미래|예상|예측', prefix)
                and bool(re.search(r'주가|가격', prefix + clause)))
    for text in fields.values():
        for match in re.finditer(period_claim, text):
            if not past_price_clause(text, match.start()):
                continue
            change = abs(float(match['return'])) * (1 if match['direction'] == '상승' else -1)
            matches = [v for v in intervals if math.isclose(v['change'], change, abs_tol=.0005)]
            if len(matches) == 1:
                anchor = dict(matches[0], claimed_days=int(match['days']))
                if anchor not in anchors:
                    anchors.append(anchor)
    for field, text in fields.items():
        observations = selected
        if field.startswith('evidence_roles.'):
            role = row.evidence_roles[int(field.split('.')[1])]
            observations = {oid: selected[oid] for oid in role.observation_ids}
        revised = text
        for anchor in anchors:
            if anchor['evidence_id'] not in observations or anchor['claimed_days'] == anchor['days']:
                continue
            # Only a past price assertion. Future horizon and MA period labels
            # are never rewritten merely because they share the same number.
            pattern = (rf"(?<![\d-]){anchor['claimed_days']}\s*일\s*(?:동안|간)?\s*"
                       r"(?:(?:주가|가격)(?:는|가|이|은)?\s*)?(?:(?P<return>-?\d+(?:\.\d+)?)%\s*)?"
                       r"(?P<direction>상승|하락)(?:했|하였|하여)")
            replacement = f"{anchor['start']}부터 {anchor['end']}까지 {anchor['days']}일"
            def replace_period(match):
                if not past_price_clause(revised, match.start()):
                    return match[0]
                if match['return'] is not None:
                    change = abs(float(match['return'])) * (1 if match['direction'] == '상승' else -1)
                    if not math.isclose(change, anchor['change'], abs_tol=.0005):
                        return match[0]
                elif len([a for a in anchors if a['claimed_days'] == anchor['claimed_days']
                          and a['evidence_id'] in observations]) != 1:
                    return match[0]
                return re.sub(r'^\d+\s*일', replacement, match[0], count=1)
            changed = re.sub(pattern, replace_period, revised)
            if changed != revised:
                findings.append(dict(field=field, category='error', rule='observed_return_calendar_period_mismatch',
                    original=revised, revised=changed, evidence=anchor))
                revised = changed
        metrics = {}
        for oid, observation in observations.items():
            if observation.get('kind') == 'metric':
                metric = json.loads(observation['quote'])
                if metric['indicator'] in ('MACD', 'MACD_Signal', 'MACD_Hist'):
                    metrics[oid] = (metric, observation.get('metadata', {}).get('as_of'))
        dates = {when for _, when in metrics.values()}
        values = {m['indicator']: m['value'] for m, _ in metrics.values()}
        hist = values.get('MACD_Hist')
        if hist is None and {'MACD', 'MACD_Signal'} <= values.keys():
            hist = values['MACD'] - values['MACD_Signal']
        if hist is None or hist == 0 or len(dates) != 1 or None in dates:
            continue
        direction, position = ('상승', '높') if hist > 0 else ('하락', '낮')
        # A conditional continuation or an explicit uncertainty disclosure is
        # not a claim that past persistence has already been observed.
        persistence = (rf'(?:[가-힣A-Za-z0-9]+의 주가는 )?MACD(?:가 시그널보다 {position}아|의)?\s*'
                       rf'{direction} 모멘텀이 지속되고 (있다|있습니다|있으며|있어)(?![가-힣])')
        def qualify_persistence(match):
            prefix = re.split(r'(?<=[.!?。])\s+|[;；]', revised[:match.start()])[-1]
            if re.search(r'미검증|가정|미확인', prefix):
                return match[0]
            present = '' if re.search(r'현재(?:는)?\s*$', prefix) else '현재 '
            return (f'{present}MACD가 시그널보다 {position}다는 관측은 '
                    f'{direction} 모멘텀으로 해석할 수 {match[1]}')
        changed = re.sub(persistence, qualify_persistence, revised)
        if changed != revised:
            changed += f' MACD가 시그널보다 {position}은 관계가 이전부터 지속됐는지는 제공된 한 시점 지표로 확인할 수 없다.'
            findings.append(dict(field=field, category='unverifiable', rule='macd_persistence_requires_history',
                original=revised, revised=changed, evidence=dict(observation_ids=list(metrics), dates=sorted(dates))))
            revised = changed
        if hist < 0:
            changed = revised.replace('MACD가 시그널보다 낮아 하락 압력이 존재한다.',
                                      'MACD가 시그널보다 낮은 상태는 하방 위험으로 해석할 수 있다.')
            if changed != revised:
                findings.append(dict(field=field, category='wording', rule='macd_pressure_is_interpretation',
                    original=revised, revised=changed, evidence=dict(observation_ids=list(metrics))))
    return findings


def grounded_explanation(row, payload):
    """Apply auditable local prose corrections without changing numerical fields."""
    result = row.model_copy(deep=True)
    changes = explanation_grounding_review(row, payload)
    for change in changes:
        field = change['field']
        if field.startswith('evidence_roles.'):
            result.evidence_roles[int(field.split('.')[1])].reason = change['revised']
        else:
            setattr(result, field, change['revised'])
    if changes:
        if not result.opposing_basis_ids:
            result.no_opposing_reason = result.opposition_review
        result.explanation_normalization = (result.explanation_normalization or []) + changes
    return result


def role_prose_direction_issues(role, row):
    """Check explicit effect conclusions, including conditional effects."""
    if row.expected_return_pct in (None, 0) or role.role == 'context_only':
        return []
    # Read the conclusion after the condition, not its premise. A disclaimer
    # does not turn a downward effect into an upward one.
    conclusion = re.split(r'경우|다면|으면|면[,，\s]|있지만|으나|하지만|그러나|반면|다만', role.reason)[-1]
    if re.search(r'않|못|아니|약화|감소|제한|상쇄', conclusion):
        return []  # These require a richer causal reading.
    effects = {1 if m in ('상승', '상방') else -1 for m in re.findall(
        r'(상승|상방|하락|하방)\s*(?:압력|위험|모멘텀|효과)', conclusion)}
    expected = (1 if row.expected_return_pct > 0 else -1) * (1 if role.role == 'supporting' else -1)
    return ['role_reason_effect_contradicts_forecast_role'] if len(effects) == 1 and expected not in effects else []


def news_context_direction_issues(row, payload):
    """Bounded entity-linked check; a context citation must not become a business catalyst in prose."""
    contextual, directional_business = [], []
    for role in row.evidence_roles or []:
        for oid in role.observation_ids:
            obs = basis_observations(payload, role.basis_id).get(oid)
            if not obs:
                continue
            if news_context_observation(obs):
                contextual.append(obs['quote'])
            elif not obs['source_id'].startswith(PREFIXES['market']) and role.effect_direction in ('up', 'down'):
                directional_business.append(obs['quote'])
    if not contextual:
        return []
    text = ' '.join(contextual)
    # ponytail: explicit product identifiers and named business subjects only;
    # paraphrases/implicit pronouns still require independent content review.
    terms = set(re.findall(r'\b[A-Z][A-Z0-9]{2,}\b|협력|신제품|신규\s*제품', text)) - {'CEO', 'USD'}
    terms = {term for term in terms if term not in ' '.join(directional_business)}
    fields = ('rationale', 'priority_reason', 'opposition_review', 'magnitude_assumption')
    for field in fields:
        for clause in re.split(r'(?<=[.!?。])\s+|[;；\n]|그러나|하지만|반면', getattr(row, field) or ''):
            if not any(term in clause for term in terms):
                continue
            effect = re.search(r'긍정적|부정적|(?:상승|하락|상방|하방)\s*(?:요인|효과|압력|근거)', clause)
            if effect and not re.search(r'아니|않|없|미확인|확인되지|입증되지|단정할 수 없', clause[effect.end():]):
                return ['context_news_directional_claim_in_final_prose']
    return []


def bounded_explanation_corrections(row, payload):
    """Preserve clean sentences; disclose narrow code repairs without new reasoning.

    ponytail: only recognized failures with a checkable replacement. Unknown
    claims stay with the model repair and validator, never get silently erased.
    """
    permitted = {
        'rsi_collective_direction_attribution_ambiguous',
        'neutral_rsi_cannot_support_or_oppose_direction',
        'opposition_review_only_supports_forecast', 'opposition_review_omits_selected_opposition',
        'same_direction_risks_are_not_conflicting',
        'volatility_level_requires_explicit_reference', 'volatility_level_contradicts_reference',
        'volatility_change_not_observed', 'relative_volatility_does_not_justify_direction_or_multiplier',
        'volatility_level_does_not_establish_return_direction',
        'volatility_joint_directional_attribution',
    }
    if payload.get('forecast_policy') in ('evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        permitted |= {'rsi_and_macd_direction_conflated', 'rsi_and_macd_joint_directional_attribution',
                      'rsi_adjustment_risk_cannot_be_described_as_upward_support'}
    corrections = {}
    for field, errors in forecast_field_issues(row, payload).items():
        if field == 'counter_condition' or not set(errors) <= permitted:
            continue
        original = getattr(row, field)
        parts = re.split(r'(?<=[.!?。])(?=\s)', original)
        kept, removed = [], []
        for index, part in enumerate(parts):
            isolated = forecast_field_issues(row.model_copy(update={field: part}), payload).get(field, [])
            if (not isolated and index and re.match(r'\s*(?:이는|이것은|이러한)', part)):
                prior = parts[index-1]
                if not rsi_role_claim_issues(prior, row, payload):
                    isolated = rsi_role_claim_issues(prior + part, row, payload)
            if isolated and set(isolated) <= permitted:
                removed.append(part)
            else:
                kept.append(part)
        if not removed:
            continue
        if field == 'opposition_review':
            roles = [r for r in row.evidence_roles or [] if r.role == 'opposing']
            if roles:
                subjects = ', '.join(dict.fromkeys(role_subject(r)[0] for r in roles))
                effect = '하방' if row.expected_return_pct > 0 else '상방' if row.expected_return_pct < 0 else '방향성'
                replacement = (f'코드 제공 검토(미검증): 선택된 {subjects}의 {effect} 해석은 고정된 예측의 반대 영향입니다. '
                    '이미 선택된 역할만 요약했으며 실제 영향이나 새로운 반전 사실을 입증하지 않습니다.')
            else:
                replacement = ('코드 제공 검토(미검증): 선택된 역할 중 방향성 반대 항목은 없습니다. '
                    '비방향성 항목을 반대로 바꾸지 않았으며 다른 반대 근거의 전반적 부재를 확인한 것은 아닙니다.')
        elif all(error == 'rsi_collective_direction_attribution_ambiguous' for error in errors):
            replacement = '코드 교정: 모호한 집합 요약을 제외했으며 개별 관측의 앞선 설명만 보존했습니다.'
        elif any('volatility' in error for error in errors):
            if field in ('magnitude_assumption', 'priority_reason'):
                replacement = (f'코드 제공 한계: 선택 배수 {row.scale_multiple}는 보존했지만 변동성으로 방향이나 배수 크기를 '
                    '정당화하지 않습니다. 제거된 주장 대신 새로운 우선 이유를 만들어내지 않았습니다.')
            else:
                reference = payload['context'].get('volatility_reference') or {}
                comparison = {'above':'보다 높습니다', 'below':'보다 낮습니다', 'equal':'과 같습니다'}.get(reference.get('comparison'))
                replacement = (f'코드 제공 관측: 변동성은 과거 중앙값{comparison}.'
                    if reference.get('status') == 'available' and comparison else
                    '코드 제공 한계: 변동성의 상대 수준은 현재 자료에서 미확인입니다.')
                replacement += ' 이 비교로 방향이나 배수 크기를 정당화하지 않습니다.'
        else:
            rsi = available_market_metrics(payload).get('RSI14')
            if rsi is None:
                continue
            if 30 <= rsi <= 70:
                replacement = '코드 제공 관측: 중립 RSI는 방향을 지지하거나 반대하는 근거가 아닙니다.'
            elif payload.get('forecast_policy') in ('evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                state, risk = ('과매수', '하방 조정') if rsi > 70 else ('과매도', '상방 반등')
                replacement = f'코드 제공 관측: RSI는 {state} 상태이며 {risk} 위험은 미검증 해석입니다.'
                metrics = available_market_metrics(payload)
                hist = metrics.get('MACD_Hist')
                if hist is None and all(metrics.get(k) is not None for k in ('MACD','MACD_Signal')):
                    hist = metrics['MACD'] - metrics['MACD_Signal']
                if hist is not None:
                    momentum = '상승' if hist > 0 else '하락' if hist < 0 else '방향 미정'
                    replacement += f' MACD의 현재 관계는 {momentum} 모멘텀을 나타냅니다.'
                if field in ('priority_reason', 'magnitude_assumption'):
                    replacement += ' 기존 공동 방향 귀속은 제외했으며 선택 부호나 배수를 우선할 새 이유는 만들지 않았습니다.'
            else:
                continue
        clarified = []
        revised = ''.join(kept).strip() + (' ' if kept else '') + replacement
        disclaimer = (r'\s*이는 (?:(?![.!?;]).){0,40}미검증 (?:가정|추정)(?:이다|입니다)\.\s*'
                      if payload.get('forecast_policy') == 'evidence_roles_v32'
                      else r'\s*이는 미검증 가정이다\.\s*')
        if (payload.get('forecast_policy') in ('evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and field == 'magnitude_assumption'
                and kept and re.fullmatch(disclaimer, kept[0])
                and any('volatility' in error for error in errors)):
            # Keep the normal disclaimer verbatim, anchoring its pronoun to the
            # already frozen number rather than to the removed causal claim.
            revised = (f'코드 제공 한계: 선택 배수 {row.scale_multiple}를 보존했습니다. '
                       + ''.join(kept).strip() + ' ' + replacement)
        if payload.get('forecast_policy') in ('evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and re.match(r'(?:이는|이것은|이러한)', revised):
            # Resolve only the explicit "these technical indicators" reference
            # from named subjects in the removed sentence; otherwise leave it.
            names = [name for name in ('RSI','MACD','이동평균')
                     if re.search(name, ''.join(removed), re.I)]
            pointer = r'^\s*이러한\s*(?:기술적\s*)?지표들(?:은|이)'
            if not names or not kept or not re.match(pointer, kept[0]):
                continue
            explicit = re.sub(pointer, '·'.join(names)+' 지표는', kept[0], count=1)
            clarified = [dict(original=kept[0], revised=explicit)]
            revised = explicit + ''.join(kept[1:]) + ' ' + replacement
            revised += ' 코드 교정: 남은 지시어를 원문에 명시된 지표명으로 풀어 썼습니다.'
            kept = kept[1:]
        # Do not offer a schema-locked candidate that still fails this field.
        if not forecast_field_issues(row.model_copy(update={field: revised}), payload).get(field):
            corrections[field] = dict(original=original, revised=revised, removed_sentences=removed,
                                      preserved_sentences=kept, rule='bounded_code_explanation_v1')
            if clarified:
                corrections[field]['clarified_sentences'] = clarified
    return corrections


def normalize_role_explanation(row, *, deduplicate=False):
    """Disclose narrowly detected prose defects; never invent a model's priority or change its number."""
    changes = []
    for role in row['evidence_roles']:
        if (role['role']=='opposing' and role['interpretation']=='business_scenario'
                and re.search(r'불확실|미확인|부족|명확하지',role['reason'])
                and not re.search(r'면|경우|가능|위험|압력',role['reason'])):
            changes.append(dict(field='evidence_roles',rule='uncertainty_is_context_not_negative_evidence',original=copy.deepcopy(role)))
            role['role']='context_only'
    if changes and not any(r['role']=='opposing' for r in row['evidence_roles']):
        changes.append(dict(field='no_opposing_reason',original=row['no_opposing_reason']))
        row['no_opposing_reason']='선택된 관측의 불확실성은 방향 미정으로 보존했다. 이를 하방 근거로 볼 수 없으며, 다른 반대 근거의 부재까지 확인한 것은 아니다.'
    if deduplicate:
        unique = []
        for role in row['evidence_roles']:
            if role in unique:
                changes.append(dict(field='evidence_roles',rule='exact_duplicate_role_removed',original=copy.deepcopy(role)))
            else:
                unique.append(role)
        row['evidence_roles'] = unique
    if role_text_issues(row['priority_reason']):
        changes.append(dict(field='priority_reason',rule='contradictory_prose_replaced_with_disclosed_role_summary',original=row['priority_reason']))
        support='; '.join(r['reason'] for r in row['evidence_roles'] if r['role']=='supporting')
        oppose='; '.join(r['reason'] for r in row['evidence_roles'] if r['role']=='opposing') or '선택된 방향성 반대 해석 없음'
        row['priority_reason']=('코드 생성 역할 요약: 지지 — '+support+' 반대 — '+oppose+
            ' 원래 우선 이유는 역할과 모순되어 채택하지 않았다. 모델의 선택 부호는 보존하지만, 왜 지지를 더 우선했는지에 대한 일관된 추가 이유는 제공되지 않았다.')
    if changes:
        row['explanation_normalization']=changes
    return row


def forecast_semantic_issues(row, payload):
    polarity = ('ABSTAIN' if row.expected_return_pct is None else 'Bullish' if row.expected_return_pct > 0
                else 'Bearish' if row.expected_return_pct < 0 else 'Neutral')
    issues = counter_condition_issues(polarity, row.rationale, row.counter_condition,
        limited_outcomes=payload.get('forecast_policy') in ('evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'))
    if payload.get('forecast_policy') in ROLE_POLICIES:
        issues.extend(news_context_direction_issues(row, payload))
        issues.extend(change['rule'] for change in explanation_grounding_review(row, payload)
                      if change['category'] != 'wording')
        for role in row.evidence_roles or []:
            issues.extend(role_prose_direction_issues(role, row))
    selected = [payload['basis'][key] for key in row.basis_ids if key in payload['basis']]
    observations = [o for value in selected for o in value.get('observations', [value])]
    market_only = bool(observations) and all(o['source_id'].startswith(PREFIXES['market']) for o in observations)
    texts = [row.rationale, row.counter_condition, row.magnitude_assumption or '']
    if payload.get('forecast_policy') in BALANCE_POLICIES:
        texts += [row.priority_reason or '', row.no_opposing_reason or '']
    if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        texts.append(row.opposition_review or '')
    if payload.get('forecast_policy') in ROLE_POLICIES:
        texts += [role.reason for role in row.evidence_roles or []]
        if payload.get('forecast_policy') in ('evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            for role in row.evidence_roles or []:
                issues.extend(role_citation_issues(role, payload))
        if payload.get('forecast_policy') in ('evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            for text in texts + [row.limitations]:
                issues.extend(cited_market_claim_issues(text, row, payload))
        for text in [row.rationale, row.priority_reason or '', row.magnitude_assumption or '',
                     row.counter_condition, *[role.reason for role in row.evidence_roles or []]]:
            if payload.get('forecast_policy') == 'evidence_roles_v6' and re.search(r'변동성|거래량', text):
                issues.append('dispersion_volume_belongs_in_limitations_not_direction_or_multiplier')
            elif payload.get('forecast_policy') in ('evidence_roles_v7', 'evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                separator = r'(?<=[.!?。])\s+|[;；\n]|하지만|그러나|다만'
                if payload.get('forecast_policy') in ('evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                    separator += r'|있지만|으나|[，,]'
                for clause in re.split(separator, text):
                    if (re.search(r'변동성.{0,25}(?:높|낮)|(?:높은|낮은)\s*변동성', clause)
                            and re.search(r'조정|반등|주가.{0,8}(?:상승|하락)|보수|배수|제한', clause)
                            and not re.search(r'입증하지|정당화하지|도출하지|근거가 아니', clause)):
                        issues.append('relative_volatility_does_not_justify_direction_or_multiplier')
                    if (re.search(r'변동성(?:이|의|은)?\s*(?:증가|감소)', clause)
                            and not re.search(r'다면|경우|미확인|확인되지|관측되지', clause)):
                        issues.append('volatility_change_not_observed')
        if payload.get('forecast_policy') in ('evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            for text in texts:
                issues.extend(role_text_issues(text))
    for text in texts:
        # Adding a document citation cannot justify price/volume -> psychology.
        for clause in re.split(r'(?<=[.!?。])\s+|[;；\n]|하지만|그러나|다만', text):
            if market_only or re.search(r'변동성|거래량|RSI|MACD|이동평균|과매수|과매도', clause, re.I):
                issues.extend(market_psychology_issues(clause))
            elif payload.get('semantic_policy') in SEMANTIC_POLICIES[1:] and not observed_psychology(observations):
                if market_psychology_issues(clause):
                    issues.append('investor_psychology_not_observed_in_cited_inputs')
    if payload.get('semantic_policy') in SEMANTIC_POLICIES[2:]:
        fields = ('rationale','counter_condition','limitations','magnitude_assumption')
        if payload.get('forecast_policy') in BALANCE_POLICIES:
            fields += ('priority_reason', 'no_opposing_reason')
        if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            fields += ('opposition_review',)
        for field in fields:
            text=getattr(row,field) or ''
            issues.extend(consensus_claim_issues(text,observations))
            issues.extend(rsi_interpretation_issues(text,counter=field=='counter_condition'))
            if payload.get('semantic_policy') == SEMANTIC_POLICY:
                issues.extend(volatility_claim_issues(text,payload['context'].get('volatility_reference')))
                if field=='counter_condition' and not re.search(r'않|못',text):
                    side='아래' if polarity=='Bearish' else '위' if polarity=='Bullish' else None
                    if side and re.search(r'MACD.{0,15}시그널.{0,8}'+side+r'.{0,15}(?:내려|떨어|머물|유지)',text,re.I):
                        issues.append('counter_condition_macd_supports_forecast')
                    crossing='상향' if polarity=='Bullish' else '하향' if polarity=='Bearish' else None
                    if (payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and crossing and
                            re.search(r'MACD.{0,15}시그널.{0,8}'+crossing+r'.{0,5}(?:돌파|교차)',text,re.I)):
                        issues.append('counter_condition_macd_supports_forecast')
    if payload.get('forecast_policy') in ('evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        for text in texts + [row.limitations]:
            issues.extend(rsi_role_claim_issues(text, row, payload))
    if payload.get('forecast_policy') in ROLE_POLICIES:
        # Direct acceptance and repair preservation must use the same counter
        # contract; removing an unrelated false positive must not admit an
        # unresolved counter through the no-repair path of a legacy envelope.
        issues.extend(atomic_counter_issues(row.counter_condition, row.expected_return_pct,
                                           strict=True, expanded=True, zero_outcome=True, payload=payload))
    if payload.get('forecast_policy') in ('evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        issues.extend(opposition_review_issues(row.opposition_review or '', row, payload))
    if payload.get('forecast_policy') in ('evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        for text in texts + [row.limitations]:
            for sentence in re.split(r'(?<=[.!?。])\s+|[;；\n]', text):
                if payload.get('forecast_policy') in ('evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                    # Preserve independent predicates; only a shared subject
                    # followed by a directional effect is a joint attribution.
                    joint = (r'(?:MACD(?:의)?\s*(?:상승|하락|상방|하방)\s*(?:모멘텀|신호|추세)'
                             r'(?:과|와|및)\s*(?:시장\s*)?변동성|'
                             r'(?:시장\s*)?변동성(?:과|와|및)\s*MACD(?:의)?\s*'
                             r'(?:상승|하락|상방|하방)\s*(?:모멘텀|신호|추세))')
                    if payload.get('forecast_policy') == 'evidence_roles_v32':
                        momentum = r'MACD(?:의)?\s*(?:상승|하락|상방|하방)\s*(?:모멘텀|신호|추세)(?:\s*(?:지속|강화|약화))?'
                        dispersion = r'(?:(?:시장|높은|낮은|큰|작은)\s*)*변동성'
                        joint = rf'(?:{momentum}\s*(?:과|와|및)\s*{dispersion}|{dispersion}\s*(?:과|와|및)\s*{momentum})'
                    for clause in re.split(r'하지만|그러나|다만|[;；]', sentence):
                        match = re.search(joint+r'(?:(?!RSI|이동평균|[.!?;]).){0,40}?'
                                          r'(?:주가\s*(?:상승|하락)|긍정|부정)', clause, re.I)
                        if match and not re.search(r'아니|아님|않|못|도출하지|정당화하지|근거가 아니',
                                                    clause[match.start():match.end()+45]):
                            issues.append('volatility_joint_directional_attribution')
                if (re.search(r'변동성(?:과|와).{0,30}(?:모멘텀|신호).{0,30}(?:긍정|부정)', sentence)
                        and not re.search(r'아니|않|도출하지|정당화하지', sentence)):
                    issues.append('volatility_joint_directional_attribution')
                if payload.get('forecast_policy') in ('evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                    subject = r'(?:MACD(?:\s*지표)?(?:와|과|및|·)\s*변동성|변동성(?:\s*지표)?(?:과|와|및|·)\s*MACD)'
                    for match in re.finditer(subject+r'(?:\s*지표)?(?:가|는|이|은)?\s*.{0,15}?'
                                             r'(?:상승|하락|상방|하방)\s*(?:모멘텀|신호|추세)', sentence, re.I):
                        tail = sentence[match.end():match.end()+35]
                        if re.match(r'(?:을|를|이|가)?\s*(?:시사|나타내|나타낸|가리키|지지|의미)', tail) and not re.search(
                                r'아니|않|못|의미하지|도출하지|정당화하지', tail):
                            issues.append('volatility_joint_directional_attribution')
    return list(dict.fromkeys(issues))


def validate_forecasts(value, payload):
    forecasts = Forecasts.model_validate(value)
    for days in HORIZONS:
        row = getattr(forecasts, f'd{days}')
        validate_forecast(row, payload, days)
    return forecasts


def validate_forecast(value, payload, days):
    row = HorizonForecast.model_validate(value)
    semantic_errors = []
    if not set(row.basis_ids) <= set(payload['basis']):
        raise ValueError('Unknown final basis ID')
    if payload.get('forecast_policy') in BALANCE_POLICIES:
        support, oppose = row.supporting_basis_ids, row.opposing_basis_ids
        if support is None or oppose is None or not row.priority_reason or len(row.priority_reason.strip()) < 12:
            raise ValueError('Evidence balance requires two reference lists and a priority reason')
        if any(len(ids) != len(set(ids)) for ids in (support, oppose)):
            raise ValueError('Duplicate evidence balance reference')
        if set(support) | set(oppose) != set(row.basis_ids):
            raise ValueError('Evidence balance must match the cited basis union')
        for key in direction_neutral_basis_ids(payload) if payload.get('forecast_policy') in BALANCE_POLICIES[1:] else []:
            if key in row.basis_ids:
                raise ValueError('Dispersion/volume-only basis cannot support or oppose a return direction: ' + key)
        if row.direction != 'ABSTAIN' and not support and not (
                payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES and row.expected_return_pct == 0 and oppose):
            # Retain the failure, but report the conflicting effect/reason too.
            # Never flip the model's effect or forecast to manufacture support.
            semantic_errors.append('Numerical forecast requires supporting evidence')
        if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and (
                not row.opposition_review or len(row.opposition_review.strip()) < 12
                or row.no_opposing_reason != (None if oppose else row.opposition_review)):
            raise ValueError('Opposition review and derived absence reason must match selected roles')
        if ((oppose and row.no_opposing_reason is not None) or (not oppose and
                (not row.no_opposing_reason or len(row.no_opposing_reason.strip()) < 12))) and not (
                payload.get('forecast_policy') in ('evidence_roles_v7', 'evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and payload.get('semantic_policy') is None):
            semantic_errors.append('Empty opposing evidence requires an explicit reason; otherwise use null')
            if payload.get('forecast_policy') not in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                raise ValueError(semantic_errors[0])
    if payload.get('forecast_policy') in ROLE_POLICIES:
        try:
            validate_evidence_roles(row, payload)
        except ValueError as exc:
            if payload.get('forecast_policy') not in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                raise
            semantic_errors.append(str(exc))
    if row.direction != 'ABSTAIN' and payload['context']['base_close'] is None:
        raise ValueError('A numerical price forecast requires an observed base close')
    scale = payload['context']['magnitude_reference'][str(days)]['std_return_pct']
    if row.direction == 'ABSTAIN':
        if row.scale_multiple is not None:
            raise ValueError('Abstention has no magnitude multiplier')
    elif (scale is None or row.scale_multiple is None or not row.magnitude_assumption
          or not math.isclose(row.expected_return_pct, scale * row.scale_multiple, abs_tol=0.000051, rel_tol=0)):
        raise ValueError('Numerical forecast must disclose and match its historical scale multiplier')
    if payload.get('semantic_policy') in SEMANTIC_POLICIES:
        semantic_errors.extend(forecast_semantic_issues(row, payload))
    if semantic_errors:
        raise ValueError('; '.join(dict.fromkeys(semantic_errors)))
    return row


def normalize_forecasts(value, payload):
    """Reject ambiguous envelopes; isolate each decoded horizon's schema/semantic errors."""
    if not isinstance(value, dict) or set(value) - {f'd{h}' for h in HORIZONS}:
        raise ValueError('Expected only the 1/7/30 horizon object')
    schema, rows, errors = bound_forecasts(payload), {}, {}
    for days in HORIZONS:
        key = f'd{days}'
        try:
            row = schema.model_fields[key].annotation.model_validate(value.get(key)).model_dump()
            scale = payload['context']['magnitude_reference'][str(days)]['std_return_pct']
            multiple = row['scale_multiple']
            if multiple is not None and scale is None:
                raise ValueError('Numerical forecast requires a historical scale')
            number = None if multiple is None else round(scale * multiple, 4)
            if payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES:
                row = derive_effect_roles(row, payload, number)
            if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                row['no_opposing_reason'] = None
            if payload.get('forecast_policy') in ('evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18'):
                row = normalize_role_explanation(row, deduplicate=payload.get('forecast_policy') in ('evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'))
            if payload.get('forecast_policy') in ROLE_POLICIES:
                for side in ('supporting', 'opposing'):
                    row[side + '_basis_ids'] = list(dict.fromkeys(r['basis_id'] for r in row['evidence_roles'] if r['role'] == side))
            if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                row['no_opposing_reason'] = None if row['opposing_basis_ids'] else row['opposition_review']
            if payload.get('forecast_policy') in BALANCE_POLICIES:
                row['basis_ids'] = list(dict.fromkeys(row['supporting_basis_ids'] + row['opposing_basis_ids']))
            row.update(expected_return_pct=number,
                       direction='ABSTAIN' if number is None else 'UP' if number > 0 else 'NON_UP')
            if payload.get('semantic_policy') in SEMANTIC_POLICIES and payload.get('forecast_policy') in ROLE_POLICIES:
                row = grounded_explanation(HorizonForecast.model_validate(row), payload).model_dump()
            rows[key] = validate_forecast(row, payload, days)
        except (ValueError, TypeError, OverflowError) as exc:
            rows[key] = None
            errors[str(days)] = [str(exc)]
    return Forecasts(**rows), errors


def calculate_forecasts(value, payload):
    """Strict convenience entry point; the pipeline uses per-horizon normalization."""
    forecasts, errors = normalize_forecasts(value, payload)
    if errors:
        raise ValueError(json.dumps(errors, ensure_ascii=False))
    return forecasts


async def repair_forecast_explanations(value, payload, ask):
    """One explanation-only correction; freeze numbers/IDs and keep valid horizons."""
    forecasts, errors = normalize_forecasts(value, payload)
    if not errors or payload.get('semantic_policy') not in SEMANTIC_POLICIES:
        return forecasts, errors, None
    # Only semantic failures qualify: never repair schema, arithmetic or evidence IDs.
    structural, _ = normalize_forecasts(value, dict(payload, semantic_policy=None))
    keys = [f'd{h}' for h in HORIZONS if str(h) in errors and getattr(structural, f'd{h}') is not None]
    if not keys:
        return forecasts, errors, None
    text_fields = ('rationale', 'counter_condition', 'limitations', 'magnitude_assumption')
    if payload.get('forecast_policy') in BALANCE_POLICIES:
        text_fields += ('priority_reason', 'opposition_review' if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
                        else 'no_opposing_reason')
    role_repair = payload.get('forecast_policy') in ('evidence_roles_v7', 'evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32')
    patch_fields = text_fields + (('evidence_roles',) if role_repair else ())
    row_type = bound_forecasts(payload).model_fields[keys[0]].annotation
    patch_type = create_model('ExplanationPatch', __config__=HorizonForecast.model_config,
        **{k: (row_type.model_fields[k].annotation, copy.deepcopy(row_type.model_fields[k])) for k in patch_fields})
    patch_types = {key: patch_type for key in keys}
    if payload.get('forecast_policy') in ('evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        patch_types = {key: create_model('RolePatch'+key, __base__=patch_type,
            evidence_roles=(frozen_role_schema(getattr(structural,key),payload),
                Field(min_length=1,max_length=len(value[key]['evidence_roles'])))) for key in keys}
    if payload.get('forecast_policy') == 'evidence_roles_v14':
        # Bind the explanation to this period's already chosen sign, not an
        # analyst's independent impact channel. Numbers and references stay frozen.
        for key in keys:
            row = getattr(structural, key)
            target = ('상승' if row.expected_return_pct > 0 else '하락' if row.expected_return_pct < 0 else '횡보'
                      ) if row.expected_return_pct is not None else '유보'
            patch_types[key] = create_model('SignedCounterPatch'+key, __base__=patch_types[key],
                counter_condition=(str, Field(min_length=12,max_length=600,
                    description=f'{key}: 고정 수익률 {row.expected_return_pct}%, 반박 대상 {target} 가설. '
                    + FINAL_COUNTER_RULES + ' 기존 문장: '+row.counter_condition)))
    schema = create_model('ExplanationRepairs', __config__=HorizonForecast.model_config,
                          **{key: (patch_types[key], ...) for key in keys})
    audit = dict(policy='one_explanation_patch_v1', initial_errors=copy.deepcopy(errors),
                 initial_forecasts={key: copy.deepcopy(value[key]) for key in keys},
                 requested_horizons=keys, accepted_horizons=[], attempts=1)
    if role_repair:
        audit['policy'] = 'one_frozen_observation_role_patch_v2'
    field_errors = ({key: forecast_field_issues(getattr(structural, key), payload) for key in keys}
                    if payload.get('forecast_policy') in ROLE_POLICIES else {})
    if payload.get('forecast_policy') in ('evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['constrained_counter_options'] = {}
        for key in keys:
            options = counter_options(getattr(structural,key),payload)
            needs_counter = (bool(field_errors[key].get('counter_condition')) if field_errors
                             else any('counter_condition_' in issue for issue in errors[key[1:]]))
            if not options or not needs_counter:
                continue
            audit['constrained_counter_options'][key] = options
            patch_types[key] = create_model('GroundedCounterPatch'+key,__base__=patch_types[key],
                counter_condition=(Literal[tuple(options)],Field(
                    description='실제 인용된 관측과 고정 부호에서 코드가 제공한 미검증 반박 조건 중 하나를 선택한다. 독립적으로 생성한 근거가 아니다.')))
        schema = create_model('ExplanationRepairs',__config__=HorizonForecast.model_config,
                              **{key:(patch_types[key],...) for key in keys})
    if field_errors:
        audit['field_errors'] = copy.deepcopy(field_errors)
        audit['preserved_counter_conditions'] = {}
        for key in keys:
            if not field_errors[key].get('counter_condition'):
                original = value[key]['counter_condition']
                audit['preserved_counter_conditions'][key] = original
                patch_types[key] = create_model('PreservedCounterPatch'+key, __base__=patch_types[key],
                    counter_condition=(Literal[original], Field(description='현재 검증을 통과한 반박 원문. 다른 설명 교정 중 변경 금지.')))
        schema = create_model('ExplanationRepairs',__config__=HorizonForecast.model_config,
                              **{key:(patch_types[key],...) for key in keys})
    if payload.get('forecast_policy') in ('evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['preserved_fields'], audit['code_explanation_corrections'] = {}, {}
        for key in keys:
            corrections = bounded_explanation_corrections(getattr(structural, key), payload)
            audit['code_explanation_corrections'][key] = corrections
            clean = {field: value[key][field] for field in text_fields if not field_errors[key].get(field)}
            audit['preserved_fields'][key] = clean
            locked = dict(clean, **{field: change['revised'] for field, change in corrections.items()})
            patch_types[key] = create_model('PreservedExplanationPatch'+key, __base__=patch_types[key],
                **{field: (Literal[text], Field(description='검증된 원문 또는 공개된 코드 교정문. 변경 금지.'))
                   for field, text in locked.items()})
        schema = create_model('ExplanationRepairs', __config__=HorizonForecast.model_config,
                              **{key:(patch_types[key],...) for key in keys})
    repair_input = dict(input=payload, invalid_forecasts={key: getattr(structural, key).model_dump() for key in keys},
                        errors={key: errors[key[1:]] for key in keys})
    repair_input['counter_corrections'] = {}
    for key in keys:
        # Every failed period needs its own sign reminder, including RSI-threshold
        # errors which do not contain the old counter_condition_ prefix.
        if payload.get('forecast_policy') in ROLE_POLICIES or any('counter_condition_' in issue for issue in errors[key[1:]]):
            row = getattr(structural, key)
            repair_input['counter_corrections'][key] = dict(
                frozen_return_pct=row.expected_return_pct, rejected_counter=row.counter_condition,
                required_change=('현재 음수 수익률, 즉 하락 예측이다. 상승 모멘텀/추세 약화는 하락 예측을 반박하지 않는다. '
                    '인용된 지표나 사업 관측을 이용해 상승 모멘텀 지속·강화 등 하락 가설을 약화시킬 조건으로 다시 써라.'
                    if row.expected_return_pct is not None and row.expected_return_pct < 0 else
                    '현재 예측 방향을 강화하는 조건이 아니라, 인용된 관측에 기반해 그 전망을 약화시킬 조건으로 다시 써라.'))
            repair_input['counter_corrections'][key]['macd_example'] = (
                '인용된 MACD가 시그널 위에 머물면 하락 가설은 약해질 수 있다.'
                if row.expected_return_pct is not None and row.expected_return_pct<0 else
                '인용된 MACD가 시그널 아래로 내려가면 상승 가설은 약해질 수 있다.')
            if payload.get('forecast_policy') in ('evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and row.expected_return_pct == 0:
                repair_input['counter_corrections'][key].update(
                    required_change='고정 수익률은 0%다. NON_UP 이진 분류와 별개로 0% 보합 점추정의 균형 가정을 반박한다. '
                        '인용 관측에 기반한 상방 또는 하방 압력이 보합 가정을 약화시키는 조건을 쓴다. '
                        '숫자를 바꾸거나 RSI 경계 통과만으로 반전을 단정하지 않는다.',
                    macd_example='인용된 MACD가 시그널 위에 머물면 상방 압력이 지속되어 0% 보합 가정은 약해질 수 있다.')
    if any('investor_psychology_not_observed' in issue for key in keys for issue in errors[key[1:]]):
        repair_input['correction_instructions'] = (
            'investor_psychology_not_observed_in_market_inputs는 거래량/변동성으로 심리나 매수세를 만들어낸 오류다. '
            '특히 "거래량 비율이 높아 매수세가 강하다/유지된다"는 근거 없는 주장이다. '
            '이 인과 주장을 rationale에서 삭제하고 거래량 비율 등 직접 관측만 남겨라. '
            '매수세·매도세·관심·경계심으로 바꾸어 반복하지 마라. '
            '사업 실적이 기대치를 넘으면 투자자 신뢰가 높아진다는 문장도 심리 관측 없이 만들 수 없다. '
            '기업 실적·기술·수요 관측과 조건부 사업 영향으로 설명하고, 심리·매수 주체 자료의 부재는 limitations에 명시하라.')
    if payload.get('semantic_policy') in SEMANTIC_POLICIES[2:]:
        repair_input['claim_corrections'] = dict(
            consensus='기대 초과/미달 관측이 인용문에 없으면 해당 단정을 삭제하고 미확인으로 명시한다. 다른 문장의 조건부 표현으로 사실 단정을 덮지 않는다.',
            rsi='RSI와 MACD의 상승/하락 신호라는 묶음 표현을 분리한다. 과매수/과매도는 상태일 뿐이다. 반대 조건에서 RSI 경계의 단독 변화는 삭제하고 인용된 가격/MA 또는 MACD 변화 조건을 쓴다.',
            rejected_fields={key:{field:dict(text=getattr(getattr(structural,key),field),issues=issues)
                for field in text_fields if (issues:=rsi_interpretation_issues(
                    getattr(getattr(structural,key),field) or '',counter=field=='counter_condition'))} for key in keys})
    rules = BOUNDARY + FINANCIAL_SCOPE_RULES + CONSENSUS_RULES + MARKET_READING_RULES + RSI_RULES + (
        ' 이번 호출은 설명 교정이다. 수치·배수·방향·근거 ID는 고정이며 변경할 수 없다. '
        '반환 필드는 스키마에 명시한 오류 기간의 설명뿐이다. 새 사실·근거·심리를 만들어내지 않는다. '
        'errors와 counter_corrections는 이미 검출된 오류다. 원래 오류 문장을 그대로 복사하면 교정 실패다. '
        '음수 전망의 반대 조건은 하락 가설을 약화시키는 조건, 양수 전망의 반대 조건은 상승 가설을 약화시키는 조건으로 쓴다. '
        '수치가 맞는지 또는 실제 정답을 판단하는 단계가 아니다. 미관측 정보는 한계에 명시한다.')
    if payload.get('semantic_policy') in SEMANTIC_POLICIES[2:]:
        rules += (
            ' 반드시 claim_corrections.rejected_fields의 각 문장을 고쳐라. '
            'RSI 경계 오류가 있는 counter_condition에서는 RSI 조건절을 삭제한다. '
            '예를 들어 양수 전망은 "MACD가 시그널 아래로 내려가면 상승 가설이 약해질 수 있다", '
            '음수 전망은 "MACD가 시그널 위에 머물면 하락 가설이 약해질 수 있다"처럼 인용에 있는 독립 지표만 쓴다. '
            '"RSI와 MACD의 상승 모멘텀"은 "RSI는 과매수 상태이고, MACD는 시그널 위에 있다"로 지표를 분리한다. '
            '변동성이 높아서 조정한다는 방향 인과는 삭제한다. 음수 배수는 추세 지속보다 조정을 우세하게 놓은 '
            '미검증 역추세 가정임을 명시하며 관측된 반전이나 통계적 확률로 정당화하지 않는다. '
            '단일 RSI 값에서 과매수 구간에 새로 진입했다고 쓰지 말고 현재 구간만 기술한다.')
    if payload.get('semantic_policy') == SEMANTIC_POLICY:
        repair_input['volatility_correction'] = dict(reference=payload['context'].get('volatility_reference'),
            rejected_fields={key:{field:dict(text=getattr(getattr(structural,key),field),issues=issues)
                for field in text_fields if (issues:=volatility_claim_issues(getattr(getattr(structural,key),field) or '',
                    payload['context'].get('volatility_reference')))} for key in keys},
            required_change='변동성의 높다/낮다 문구를 삭제하거나 과거 중앙값과의 코드 비교로 바꾼다. '
                '예: "변동성은 과거 중앙값보다 높다". 비교가 unavailable이면 수준 비교는 미확인이다. '
                '유지되면 위험이 증가한다는 설명은 유지되면 변동폭이 이어질 수 있다는 설명으로 고친다. '
                '변동성 높음에서 하락 방향을 도출하지 않는다. 수치 배수는 고정이다.')
        rules += VOLATILITY_RULES + (
            ' volatility_correction.rejected_fields의 문장은 반드시 수정한다. '
            '변동성 문장은 rationale의 과거 중앙값 비교와 양방향 가격 변동폭 설명으로 한정한다. '
            'magnitude_assumption에서는 변동성 단어와 그로부터 상승·하락·조정을 도출하는 절을 삭제한다. '
            '가격/MA·MACD 추세와 RSI 조정 가정 중 왜 현재 부호를 선택했는지만 미검증 가정으로 쓴다. '
            '"높은 변동성은 조정 위험" 또는 "이러한 지표들은 조정 가능성을 높인다"라는 문장을 반복하지 않는다. '
            '각 기간 counter_corrections.macd_example의 방향을 따라라. 음수 예측에 MACD 아래 이탈을 반박 조건으로 쓰지 않는다.')
    if payload.get('forecast_policy') in BALANCE_POLICIES:
        rules += BALANCE_RULES + ' 이번 교정에서 두 근거 목록도 고정이다. 설명만 교정하며 목록은 반환하지 않는다.'
    if payload.get('forecast_policy') == 'evidence_roles_v6':
        rules += (
            ' evidence_roles의 개별 관측·해석·역할도 고정이다. 목록이나 역할은 반환하지 않는다. '
            '모든 오류 기간에 counter_corrections의 부호가 제공된다. 그 기간의 예시 방향을 사용한다. '
            '변동성·거래량 언급은 limitations에만 남긴다. 나머지 설명에서는 해당 절을 삭제하고 '
            '선택한 관측별 조건부 해석으로 설명한다. 숫자와 역할을 바꾸어 성능을 높이는 단계가 아니다.')
    if role_repair:
        repair_input['role_corrections'] = (
            '예측 수치/부호/배수 및 evidence_roles의 항목 수·순서·basis_id·observation_ids는 고정이다. '
            '오직 role·interpretation·reason과 설명 필드를 교정한다. 양수 예측에서 과매수 조정 위험은 opposing, '
            '음수 예측에서는 supporting이다. MACD 위 지속은 그 반대다. 사업 자료의 interpretation은 business_scenario다. '
            '관측/수치 고정을 지키면서 교정할 수 없으면 원래 주장을 유지해 실패를 기록한다.')
        rules += (
            ' 이번 계약은 근거 ID와 수치를 고정한 관측 역할 교정이다. 앞선 두 목록 고정 지시 대신 '
            'role_corrections를 따른다. ID는 그대로 두고 잘못된 역할·해석 명칭·설명을 교정한다. '
            '반대 역할이 있으면 no_opposing_reason=null이다. counter_corrections는 각 기간 부호에 맞춘 안내다. '
            '과거 표준편차를 크기 단위로 설명해도 되지만 상대 변동성에서 방향·배수나 미관측 증가를 도출하지 않는다.')
    if payload.get('forecast_policy') in ('evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        repair_input['role_corrections'] = (
            '예측 수치/부호/배수와 선택한 고유 basis_id+observation_ids 묶음은 고정이다. '
            '스키마에 허용된 role/interpretation만 선택한다. 중복된 잘못된 해석을 제거하거나 '
            '잘못된 reason을 기존 항목 안에서 교체한다. 원래 항목 수를 넘겨 역할을 추가하지 않는다. '
            '고유 관측 묶음을 추가/삭제하지 않는다. '
            '음수 전망을 양수로 바꾸거나 그 반대는 금지한다. reason은 선택한 해석을 설명해야 한다.')
        rules += ' 역할 항목 수·순서 고정 대신 최신 role_corrections를 따른다. 허용된 고유 관측 묶음은 모두 보존한다.'
    if payload.get('forecast_policy') in ('evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        repair_input['role_text_corrections'] = {key:{field:getattr(getattr(structural,key),field)
            for field in text_fields if role_text_issues(getattr(getattr(structural,key),field) or '')} for key in keys}
        rules += (
            ' role_text_corrections의 문장도 반드시 교정한다. RSI 과매수와 MACD가 함께 상승을 지지한다는 문장을 '
            'MACD는 추세 지속, RSI는 하방 조정 위험으로 분리한다. priority_reason도 두 역할과 일치시킨다. '
            '사업 자료의 불확실성 자체는 반대 방향이 아니다. opposing reason에는 어떤 조건이 실현되면 '
            '매출/비용 등에 어떤 반대 효과가 가능한지 명시하고 관측된 악재인 것처럼 쓰지 않는다.')
    if payload.get('forecast_policy') in ('evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        rules += REFERENCE_ROLE_RULES
        repair_input['balance_corrections'] = {
            key: dict(
                selected_opposing_roles=sum(r.role == 'opposing' for r in getattr(structural,key).evidence_roles),
                no_opposing_reason=getattr(structural,key).no_opposing_reason,
                required_change='교정 후 opposing이 없으면 검토한 자료에 대한 부재 이유를 작성한다. '
                    '중립 RSI의 ID는 삭제하지 않고 context_only로 보존하며 방향 근거가 아니라고 명시한다. '
                    '억지로 반전 역할을 추가하지 않는다. 실제로 역추세를 가정한다면 reason에 미검증이라고 명시한다.')
            for key in keys}
    if payload.get('forecast_policy') in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        rules += OPPOSITION_REVIEW_RULES
    if payload.get('forecast_policy') == 'evidence_roles_v14':
        rules += FINAL_COUNTER_RULES
    if payload.get('forecast_policy') in ('evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        repair_input['constrained_counter_options'] = audit['constrained_counter_options']
        rules += (' counter_condition에 선택지가 있으면 인용된 지표와 고정 부호에서 코드가 제공한 문장 하나를 정확히 선택한다. '
                  '역추세 해석 reason은 스키마의 미검증 가정: 접두사로 시작한다. '
                  '잘못된 역할을 유지하려고 기존 기술 추세를 새 반전 가정으로 바꾸지 않는다. '
                  '이는 조건부 설명의 형식 교정이며 예측 성능 개선이나 관측된 반전이 아니다.')
    if payload.get('forecast_policy') in ('evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['policy'] = 'one_frozen_observation_interpretation_patch_v3'
        rules += (
            ' 최신 계약에서는 기술 지표의 trend_continuation/reversal_risk 선택도 고정이다. '
            '잘못된 supporting을 유지하려고 reversal_risk로 바꾸지 않는다. '
            '스키마의 코드 제공 해석과 본문 rationale·priority_reason·opposition_review를 일치시킨다. '
            '음수 MACD 히스토그램은 현재 하방 모멘텀이다. 상승 예측이라면 이 관측은 반대 근거이며 '
            '본문에서도 상승 추세라고 부르지 않는다. 사업 호재를 더 우선하는 이유는 모델이 설명한다. '
            '양수 히스토그램과 하락 예측은 대칭으로 처리한다. 코드 제공 문장을 독립적인 전문 분석으로 주장하지 않는다.')
    if payload.get('forecast_policy') in ('evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['policy'] = 'one_frozen_effect_role_patch_v4'
        rules += (
            ' 사업 효과의 긍정/부정은 기업 효과의 방향이고 supporting/opposing은 최종 수익률 부호에 대한 역할이다. '
            '하락 예측에서 긍정적 사업 효과는 opposing, 상승 예측에서는 supporting이다. 부정적 효과는 반대다. '
            '스키마에 고정된 기존 사업 효과 문장을 바꾸어 부호를 뒤집지 않는다. 동일 역할을 중복 출력하지 않는다.')
    if payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES:
        audit['policy'] = 'one_frozen_explicit_effect_patch_v1'
        for name in ('role_corrections', 'role_text_corrections', 'balance_corrections'):
            repair_input.pop(name, None)
        repair_input['rejected_market_fields'] = {
            key: {field: dict(text=getattr(getattr(structural, key), field), issues=issues)
                  for field in text_fields if (issues := cited_market_claim_issues(
                      getattr(getattr(structural, key), field) or '', getattr(structural, key), payload))}
            for key in keys}
        rules = (BOUNDARY + FINANCIAL_SCOPE_RULES + CONSENSUS_RULES + MARKET_READING_RULES + RSI_RULES
                 + VOLATILITY_RULES + EFFECT_RULES
                 + ' 이번 호출은 실패 기간의 설명만 한 번 교정한다. 수익률·배수·인용 묶음·interpretation·effect_direction은 고정이다. '
                 'effect_source와 role은 코드 출력이므로 반환하지 않는다. 역할에 맞추기 위해 영향 방향이나 해석을 바꿀 수 없다. '
                 'errors, rejected_market_fields, volatility_correction.rejected_fields, claim_corrections.rejected_fields를 확인한다. '
                 '현재 MACD 모멘텀과 미래 역추세 가정을 구분하고, 변동성 비교 대상은 해당 문장에 명시한다. '
                 'constrained_counter_options가 있으면 코드 제공 조건 하나를 그대로 사용한다. '
                 '정답이나 예측 수치를 고치는 단계가 아니며 관측되지 않은 사실을 만들지 않는다.')
    if field_errors:
        repair_input['field_errors'] = field_errors
        repair_input['preserved_counter_conditions'] = audit['preserved_counter_conditions']
        repair_input['counter_corrections'] = {key: correction for key, correction in
            repair_input['counter_corrections'].items() if key not in audit['preserved_counter_conditions']}
        rules += (' preserved_counter_conditions의 반박은 원문 그대로 반환한다. '
                  'counter_condition_event_effect_unverified는 오류 확정이 아니라 조건의 영향 방향을 확인하지 못했다는 뜻이다. '
                  '판정 불가를 정상으로 고정하지 말고, 제공된 근거에 연결한 조건부 반박으로 교정한다.')
    if payload.get('forecast_policy') in ('evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['policy'] = 'one_frozen_effect_preserved_counter_patch_v1'
        rules += (
            ' preserved_counter_conditions에 있는 정상 반박은 원문 그대로 반환한다. 다른 기간의 반박을 복사하지 않는다. '
            'field_errors에서 지적된 필드를 교정한다. 중립 RSI는 지지/반대 모두 아닌 맥락이다. '
            'RSI를 방향성 설명에 묶지 말고 별도 문장으로 상태·한계를 쓴다. '
            '과매수 RSI의 조정 위험과 MACD의 추세 모멘텀도 별도 문장으로 설명한다. '
            '반박의 각 대안은 각각 현재 예측을 약화해야 한다. MACD 양수 전환과 사업 악재를 한 반박으로 섞지 않는다.')
    if payload.get('forecast_policy') in ('evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['policy'] = 'one_verified_counter_preservation_patch_v1'
        repair_input['delivered_market_metrics'] = available_market_metrics(payload)
        rules += (
            ' RSI를 역할에서 선택하지 않아도 본문에서 언급하면 전달된 관측값과 대조한다. '
            '중립 RSI는 상충 신호·조정 가능성·반대 근거가 아니다. 과매수 RSI를 MACD와 함께 상승의 원인으로 쓰지 않는다. '
            'RSI 상태와 MACD 영향을 각각 독립 문장으로 설명한다. '
            'counter_condition_event_effect_unverified는 조건 사건의 효과를 확인하지 못했다는 뜻이며 정상으로 고정하지 않는다. '
            'MACD가 시그널을 상회/초과하는 것은 상방, 하회/미만은 하방 사건이다. '
            'MACD의 하락 모멘텀이 상승 추세를 방해한다는 문장은 하방 모멘텀 설명이므로 그대로 쓸 수 있다. '
            '검출된 변동성 오류는 비교 기준만 덧붙여 덮지 말고 관측되지 않은 증가 및 방향 인과를 삭제한다.')
    if payload.get('forecast_policy') in ('evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['policy'] = 'one_observed_conflict_preserved_counter_patch_v1'
        rules += (
            ' 과매수 RSI의 조정 위험과 상승 MACD처럼 관측상 반대 효과가 명확할 때 상충 설명은 정상이다. '
            '중립 RSI의 상충이나 두 지표를 공동 상승 원인으로 쓰는 것은 허용하지 않는다. '
            '주가의 이동평균 상회는 상방, 하회는 하방 조건이다. 출하 조기 진행·양산 성공은 상방 사업 가정, '
            '출하·양산 지연/실패는 하방 사업 가정이며 현재 예측의 반대 효과인지 대안마다 검토한다. '
            '정상으로 보존된 반박은 다른 문장 교정 중에도 그대로 둔다.')
    if payload.get('forecast_policy') in ('evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['policy'] = 'one_attribution_review_preserved_counter_patch_v1'
        repair_input['opposing_observations'] = {
            key: [role.model_dump() for role in getattr(structural, key).evidence_roles if role.role == 'opposing']
            for key in keys}
        rules += ATTRIBUTION_REVIEW_RULES
    if payload.get('forecast_policy') in ('evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        audit['policy'] = 'one_bounded_explanation_preserved_fields_patch_v1'
        repair_input['preserved_fields'] = audit['preserved_fields']
        repair_input['code_explanation_corrections'] = audit['code_explanation_corrections']
        rules += (' preserved_fields의 원문과 code_explanation_corrections의 revised는 그대로 반환한다. '
                  '코드 표시를 삭제하거나 새 모델 추론으로 주장하지 않는다. 나머지 오류 필드만 교정한다.')
    if payload.get('forecast_policy') in ('evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        rules += ZERO_RSI_RULES
    if payload.get('forecast_policy') in ('evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        rules += CITATION_SCOPE_RULES
    if payload.get('forecast_policy') in ('evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        repair_input['role_citation_corrections'] = {
            key: [dict(role_index=index, errors=issues, original_reason=role.reason,
                       selected_observations=[dict(evidence_id=oid, quote=o['quote'])
                           for oid, o in basis_observations(payload, role.basis_id).items()
                           if oid in role.observation_ids],
                       required_change=selected_reason_scope(payload, role.basis_id, role.observation_ids))
                  for index, role in enumerate(getattr(structural, key).evidence_roles)
                  if (issues := role_citation_issues(role, payload))]
            for key in keys}
        rules += (' role_citation_corrections의 오류 reason은 선택 인용에 실제 있는 관측으로 고친다. '
                  'observed_returns를 골랐으면 MA 위치를 반복하지 말고 해당 날짜 구간 등락과 미검증 가정을 분리한다. '
                  '교정 중 관측 ID·효과·해석은 바꾸지 않는다. 다른 정상 reason은 그대로 둔다. '
                  '중립 RSI의 과매수·과매도 상태가 아님은 정상 부정이다. '
                  '중립 RSI가 하락을 상쇄하거나 가격 안정을 시사한다는 주장은 삭제한다. '
                  'MACD 하락 모멘텀과 시장 변동성을 공동 하락 원인으로 쓰지 않는다.')
        if payload.get('forecast_policy') in ('evidence_roles_v31', 'evidence_roles_v32'):
            rules += (' role_reason_copies_scope_instruction은 분석 대신 작성 지침을 복사한 오류다. '
                      'required_change를 복사하지 말고 selected_observations의 실제 사실과 고정 효과의 미검증 해석을 작성한다.')
    try:
        patches = await ask('final_semantic_repair', rules, repair_input, schema)
        if payload.get('forecast_policy') in ('evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
            if not isinstance(patches, dict) or set(patches)-set(keys):
                raise ValueError('Explanation repair must contain only requested horizons')
        else:
            patches = schema.model_validate(patches).model_dump()
        audit['patches'] = patches
        revised = copy.deepcopy(value)
        for key in keys:
            try:
                patch = patch_types[key].model_validate(patches.get(key)).model_dump()
            except (ValueError, TypeError) as exc:
                audit.setdefault('rejected_patch_errors', {})[key] = [str(exc)]
                continue
            before_refs = [(r['basis_id'], tuple(r['observation_ids'])) for r in value[key].get('evidence_roles', [])]
            after_refs = [(r['basis_id'], tuple(r['observation_ids'])) for r in patch.get('evidence_roles', [])]
            if payload.get('forecast_policy') in ('evidence_roles_v8', 'evidence_roles_v9', 'evidence_roles_v10', 'evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                before_refs, after_refs = set(before_refs), set(after_refs)
            if role_repair and before_refs != after_refs:
                audit.setdefault('rejected_patch_errors', {})[key] = ['Role repair changed frozen observation references']
                continue
            if role_repair and len(patch['evidence_roles']) > len(value[key]['evidence_roles']):
                audit.setdefault('rejected_patch_errors', {})[key] = ['Explanation repair added an evidence role']
                continue
            candidate_roles = copy.deepcopy(patch.get('evidence_roles', []))
            if payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES:
                for role in candidate_roles:
                    role['role'] = relative_role(role['effect_direction'], getattr(structural, key).expected_return_pct)
            candidate = getattr(structural, key).model_copy(update={
                'evidence_roles': [EvidenceRole(**r) for r in candidate_roles]})
            prose_errors = [issue for role in candidate.evidence_roles
                            for issue in role_prose_direction_issues(role, candidate)]
            if prose_errors:
                audit.setdefault('rejected_patch_errors', {})[key] = list(dict.fromkeys(prose_errors))
                continue
            if payload.get('forecast_policy') in EXPLICIT_EFFECT_POLICIES:
                identity = lambda r: (r['basis_id'], tuple(r['observation_ids']), r['interpretation'], r['effect_direction'])
                if sorted(map(identity, value[key]['evidence_roles'])) != sorted(map(identity, patch['evidence_roles'])):
                    audit.setdefault('rejected_patch_errors', {})[key] = ['Repair changed frozen effects or interpretations']
                    continue
            revised[key].update(patch)
        corrected, remaining = normalize_forecasts(revised, payload)
        for key in keys:
            if getattr(corrected, key) is not None:
                if changes := audit.get('code_explanation_corrections', {}).get(key):
                    getattr(corrected, key).explanation_normalization = (
                        getattr(corrected, key).explanation_normalization or []) + [
                            dict(field=field, **change) for field, change in changes.items()]
                setattr(forecasts, key, getattr(corrected, key))
                del errors[key[1:]]
                audit['accepted_horizons'].append(key)
            else:
                audit.setdefault('rejected_patch_errors', {}).setdefault(key, remaining[key[1:]])
    except Exception as exc:
        # A transport/schema failure in this optional stage must not erase valid periods.
        audit['failure'] = dict(type=type(exc).__name__, detail=str(exc)[:1000])
    audit['remaining_errors'] = copy.deepcopy(errors)
    return forecasts, errors, audit


async def run_pipeline(sources, task, ask, *, condition='specialist_panel', emit=None, prior_records=None,
                       semantic_repair=True, forecast_policy=FORECAST_POLICY, shared_facts=False):
    """ask(phase, system, payload, response_type) is shared by live and evaluation callers."""
    if condition not in ('single_llm', 'generic_panel', 'specialist_panel'):
        raise ValueError('Unsupported domain comparison condition')
    if forecast_policy not in ('signed_scalar_partial_v2', *BALANCE_POLICIES):
        raise ValueError('Unsupported generation forecast policy')
    context, items, excluded = prepare(sources, task)
    records = []
    if prior_records is not None and (condition != 'specialist_panel' or
            [r['role'] for r in prior_records] != list(ROLES) or any(r['context'] != context for r in prior_records)):
        raise ValueError('Reused analyses must match the complete current source context')
    if condition != 'single_llm':
        for index, role in enumerate(ROLES):
            value = prior_records[index]['analysis'] if prior_records is not None else await ask(
                              'analysis_' + role, field_prompt('generic' if condition == 'generic_panel' else role),
                              field_payload(context, items, excluded, role), bound_analysis(items, role))
            withheld = []
            analysis = validate_analysis(value, items, role, sources, task, withheld=withheld)
            record = dict(role=role, context=context, analysis=analysis.model_dump(),
                          finding_review={str(i):finding_review_issues(role, f.model_dump(), [items[k] for k in f.evidence_ids],
                                                                     volatility=context.get('volatility_reference'))
                                          for i,f in enumerate(analysis.findings)},
                          withheld_findings=(prior_records[index].get('withheld_findings', [])
                                             if prior_records is not None else withheld))
            records.append(record)
            if emit:
                emit(record)
        payload = joint_payload(context, items, records)
    else:
        payload = dict(context=context, basis=raw_forecast_basis(items) if forecast_policy in ('evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') else items, exclusions=excluded,
                       market_state=market_state(context, items), technology_timeline=technology_timeline(items))
    if shared_facts:
        # Matched-input experiment: analyst selection must not remove raw facts.
        # Keep the normal production path unchanged unless explicitly selected.
        payload = dict(context=context, basis=raw_forecast_basis(items), exclusions=excluded,
                       market_state=market_state(context, items), technology_timeline=technology_timeline(items),
                       analyst_notes=records)
    payload['semantic_policy'] = SEMANTIC_POLICY
    payload['forecast_policy'] = forecast_policy
    if forecast_policy == FORECAST_POLICY:
        payload['direction_neutral_basis_ids'] = direction_neutral_basis_ids(payload)
    payload['basis_by_role'] = {
        role: [key for key in payload['basis'] if any(o['source_id'].startswith(PREFIXES[role])
                for o in basis_observations(payload, key).values())] for role in ROLES}
    final_rules = (FINAL_RULES + (BALANCE_RULES if forecast_policy in BALANCE_POLICIES else '')
                    + (OBSERVATION_ROLE_RULES if forecast_policy in ROLE_POLICIES else '')
                    + (REFERENCE_ROLE_RULES if forecast_policy in ('evidence_roles_v11', 'evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') else '')
                    + (OPPOSITION_REVIEW_RULES if forecast_policy in ('evidence_roles_v12', 'evidence_roles_v13', 'evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') else '')
                    + (FINAL_COUNTER_RULES if forecast_policy == 'evidence_roles_v14' else ''))
    if forecast_policy in EXPLICIT_EFFECT_POLICIES:
        final_rules = FINAL_RULES + EFFECT_RULES
    if forecast_policy in ('evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        final_rules += (
            ' RSI 설명은 다른 지표와 별도 문장으로 쓴다. 중립 RSI는 방향성 맥락일 뿐 지지나 반대 근거가 아니다. '
            '과매수 RSI의 조정 위험과 MACD의 상승 모멘텀을 모두 상승 지지라고 묶지 않는다. '
            '반박 조건은 가능한 한 인용된 지표의 한 사건으로 쓰고, 각 대안이 각각 현재 예측을 약화하는지 확인한다. '
            '양수 MACD 전환은 상승 전망의 반박이 아니며, 출하 지연·수요 감소는 하락 전망의 반박이 아니다. '
            'RSI 경계 진입만으로 전망의 반박 조건을 만들지 않는다.')
    if forecast_policy in ('evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        final_rules += (
            ' 본문의 RSI도 전달된 관측 상태에 근거해야 하며, 중립 RSI를 MACD와 상충된 신호라고 쓰지 않는다. '
            '반박의 각 사건은 가격/이동평균 또는 MACD의 명시적 비교 상태, 수요·판매·출하·실적의 변화로 쓴다. '
            '모호한 지표 변화만으로는 반박 효과가 확인되지 않는다. 상회/초과는 위, 하회/미만은 아래와 같은 비교다.')
    if forecast_policy in ('evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        final_rules += (
            ' 관측된 RSI의 반전 위험과 MACD 모멘텀이 실제 반대 방향이면 그 상충을 설명할 수 있다. '
            '중립 RSI와 MACD의 상충은 주장하지 않는다. 출하 조기 진행/양산 성공과 지연/실패의 효과는 반대이며, '
            '반박의 모든 OR 대안이 예측 부호의 반대 효과인지 확인한다.')
    if forecast_policy in ('evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        final_rules += ATTRIBUTION_REVIEW_RULES
    if forecast_policy in ('evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        final_rules += ZERO_RSI_RULES
    if forecast_policy in ('evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        final_rules += CITATION_SCOPE_RULES
    if forecast_policy in ('evidence_roles_v31', 'evidence_roles_v32'):
        final_rules += (
            ' reason에는 선택 관측에서 확인한 사실과 선택 effect_direction의 미검증 해석을 직접 작성한다. '
            '출력 작성법·스키마 안내·인용 규칙 자체를 reason으로 복사하지 않는다. '
            'observed_returns는 실제 날짜 구간의 과거 등락이지 MA 위치가 아니다. '
            '현재 MA 위치를 설명할 역할에는 최초 선택부터 MA 지표를 인용한다.')
    final_rules += (
        ' basis_by_role의 네 분야를 검토하고 분석의 impact_channel·counter_condition·uncertainty와 원문 관측을 함께 확인한다. '
        '선택한 분야 분석을 사용했다면 그 분석의 basis_id와 실제 observation_ids를 연결한다. '
        '관련 없는 분야를 개수만 채우려고 인용하지 않는다. 쓰지 않은 분야의 자료 부족·기간 연결 한계는 limitations에 명시한다. '
        'news_admission.usage=context_only인 관측은 effect_direction=non_directional로만 인용한다. '
        '회사 관련 기사나 공시 목록의 존재를 실제 수주·매출·주가 방향의 근거로 바꾸지 않는다.')
    if shared_facts:
        final_rules += (' analyst_notes는 같은 관측을 검토한 모델의 해석이며 새로운 사실이 아니다. '
                        '원문 basis 전체가 직접 제공되므로 분석가가 선택하지 않은 관측도 검토할 수 있다. '
                        '근거 ID는 원문 basis에서 선택하고 분석가 의견 자체를 독립된 사실로 세지 않는다.')
    raw = await ask('final', final_rules, payload, bound_forecasts(payload))
    initial = copy.deepcopy(raw)
    repair = None
    if semantic_repair:
        forecasts, errors, repair = await repair_forecast_explanations(raw, payload, ask)
    else:
        forecasts, errors = normalize_forecasts(raw, payload)
    from evidence_lineage import evidence_trace
    trace = evidence_trace(sources, items, excluded, records, payload, initial, forecasts, condition)
    return DomainReport(contract_version=VERSION, context=context, analyses=records, forecasts=forecasts,
                        forecast_policy=forecast_policy, semantic_policy=SEMANTIC_POLICY, forecast_errors=errors,
                        semantic_repair=repair, evidence_trace=trace)


def records_from_messages(messages):
    records = []
    for message in messages:
        if message.source == 'user':
            records = []
        if message.source.startswith(NOTE_PREFIX):
            record = json.loads(message.content)
            if message.source != NOTE_PREFIX + record['role']:
                raise ValueError('Domain analyst identity mismatch')
            records.append(record)
    return records


def report_issues(report, sources, task, records):
    try:
        context, items, _ = prepare(sources, task)
        if report.context != context or report.analyses != records or [r['role'] for r in records] != list(ROLES):
            raise ValueError('Domain analysis context or four-role coverage mismatch')
        for record in records:
            if record['context'] != context:
                raise ValueError('Stale domain analysis')
            validate_analysis(record['analysis'], items, record['role'], sources, task)
        DomainReport.model_validate(report.model_dump())
        payload = joint_payload(context, items, records)
        payload['forecast_policy'] = report.forecast_policy
        if report.semantic_policy is not None:
            payload['semantic_policy'] = report.semantic_policy
        for days in HORIZONS:
            row = getattr(report.forecasts, f'd{days}')
            if row is not None:
                validate_forecast(row, payload, days)
    except (ValueError, KeyError, TypeError) as exc:
        return [str(exc)]
    return []


def make_integrator(client, get_sources, get_task, prior_records=None):
    from autogen_agentchat.agents import BaseChatAgent
    from autogen_agentchat.base import Response
    from autogen_agentchat.messages import StructuredMessage, TextMessage
    from autogen_core.models import SystemMessage, UserMessage

    class DomainIntegrator(BaseChatAgent):
        def __init__(self):
            super().__init__('Integrator', 'Four domain analyses followed by joint return prediction')

        @property
        def produced_message_types(self):
            return (StructuredMessage[DomainReport],)

        async def on_reset(self, cancellation_token):
            pass

        async def on_messages(self, messages, cancellation_token):
            inner = []
            async for item in self.on_messages_stream(messages, cancellation_token):
                if isinstance(item, Response):
                    return Response(chat_message=item.chat_message, inner_messages=inner)
                inner.append(item)

        async def on_messages_stream(self, messages, cancellation_token):
            records = []
            async def ask(phase, system, payload, response_type):
                reply = await client.create([SystemMessage(content=system), UserMessage(source='user',
                    content=json.dumps(payload, ensure_ascii=False))], json_output=response_type,
                    extra_create_args={'max_tokens': 6000 if phase.startswith('final') else 3000},
                    cancellation_token=cancellation_token)
                if reply.finish_reason != 'stop' or not isinstance(reply.content, str):
                    raise ValueError('Incomplete domain response: ' + phase)
                # The shared normalizer validates final rows independently.
                return (json.loads(reply.content) if phase.startswith('final')
                        else response_type.model_validate_json(reply.content).model_dump())

            try:
                report = await run_pipeline(copy.deepcopy(get_sources()), get_task(), ask, emit=records.append,
                                            prior_records=prior_records)
            finally:
                for record in records:
                    yield TextMessage(source=NOTE_PREFIX + record['role'], content=json.dumps(record, ensure_ascii=False))
            yield Response(chat_message=StructuredMessage[DomainReport](source='Integrator', content=report))
    return DomainIntegrator()


def report_markdown(check, report):
    from html import escape
    safe = lambda value: escape(str(value)).replace('|', '\\|').replace('\n', ' ')
    lines = ['## 분야 분석과 최종 예측', f"구조 검사: **{check['status']}** · 사실 해석·예측력 미검증"]
    if check['issues'] or report is None:
        return '\n'.join(lines + [f'- {safe(issue)}' for issue in check['issues']])
    context = report.context
    lines += [f"기준 관측: {context['base_date']} 종가 {context['base_close']} · 예상 수익률 단위: %",
              '달력일 목표가 휴장일이면 이후 첫 거래일 종가. 수치는 모델의 미검증 추정이다.',
              '| 기간 | 방향 | 예상 수익률(%) |', '|---|---|---:|']
    for days in HORIZONS:
        row = getattr(report.forecasts, f'd{days}')
        lines.append(f"| {days}일 | 검증 실패 | — |" if row is None else
                     f"| {days}일 | {row.direction} | {row.expected_return_pct if row.expected_return_pct is not None else '유보'} |")
    for days in HORIZONS:
        row = getattr(report.forecasts, f'd{days}')
        if row is None:
            lines += [f'\n### {days}일 검증 실패', safe('; '.join(report.forecast_errors[str(days)]))]
            continue
        lines += [f'\n### {days}일 최종 추론', safe(row.rationale),
                  '크기 산정 가정: ' + safe(row.magnitude_assumption),
                  '과거 변동폭 × 모델 가정 배수: ' + safe(context['magnitude_reference'][str(days)]['std_return_pct']) + ' × ' + safe(row.scale_multiple),
                  '근거: ' + safe(', '.join(row.basis_ids)), '반대 조건: ' + safe(row.counter_condition),
                  '한계: ' + safe(row.limitations)]
        if report.forecast_policy in BALANCE_POLICIES:
            lines += ['지지 근거: ' + safe(', '.join(row.supporting_basis_ids or [])),
                      '반대 근거: ' + safe(', '.join(row.opposing_basis_ids or []) or '없음'),
                      '우선 선택 이유: ' + safe(row.priority_reason)]
            if row.no_opposing_reason:
                lines.append('반대 근거 없음의 이유: ' + safe(row.no_opposing_reason))
            for role in row.evidence_roles or []:
                if role.effect_direction is not None:
                    lines.append('조건부 영향 방향: ' + safe(role.effect_direction + ' / ' + role.effect_source)
                                 + ' · 지지/반대 역할은 예측 부호와 비교해 코드가 계산함')
                lines.append('관측별 역할: ' + safe(role.role + ' / ' + role.interpretation + ' / '
                    + role.basis_id + ' / ' + ', '.join(role.observation_ids) + ' — ' + role.reason))
            if row.explanation_normalization:
                lines.append('설명 처리 주의: 코드가 근거 범위에 맞춰 설명을 정리했다. 원문·수정 이유는 explanation_normalization에 보존하며 모델 추론 개선으로 간주하지 않는다.')
                if any(change.get('category') == 'unverifiable' for change in row.explanation_normalization):
                    lines.append('판정 불가: 지표의 과거 지속 여부는 제공 자료로 확인되지 않았다. 현재 관측과 구분해 표시했다.')
    for record in report.analyses:
        lines += [f"\n### {record['role']} 분야 분석"]
        for index, finding in enumerate(record['analysis']['findings']):
            issues = record.get('finding_review', {}).get(str(index), finding_review_issues(record['role'], finding))
            if issues:
                lines.append(f"- [{record['role']}:{index}] 최종 근거 제외·의미 검수 필요: " + safe(', '.join(issues)))
                continue
            lines += [f"- [{record['role']}:{index}] {safe(finding['impact_channel'])}",
                      '  근거: ' + safe(', '.join(finding['evidence_ids'])),
                      '  반대 조건: ' + safe(finding['counter_condition']),
                      '  미확인: ' + safe(finding['uncertainty'])]
        lines += ['- 자료 한계: ' + safe(text) for text in record['analysis']['missing_data']]
        lines += ['- 전달 제외: ' + safe('; '.join(row['issues']))
                  for row in record.get('withheld_findings', [])]
    return '\n'.join(lines)
