"""DB evidence adapter to the actual production reasoning core.

Collection tools are executed and frozen once, then shared by all conditions.
Generated tool summaries are deliberately not substituted for source evidence.
This is not a replay of main.py's conversational tool-selection turns.
"""
from copy import deepcopy
import json

from domain_reasoning import run_pipeline, FORECAST_POLICY
from retrieval_time import digest
from benchmarks.final80_wire import encode

CONDITIONS=('single_llm','generic_panel','specialist_panel')
ROLES=('news','economy','market','semiconductor')


def source_union(tools):
    if set(tools)!={'news','economy','market','technology'}:
        raise ValueError('All four actual production tool outputs required')
    sources=[]
    from rag_quality import body_key
    for role in ('news','economy','market','technology'):
        payload=tools[role]
        if 'evidence_handoff' not in payload:raise ValueError('Missing production evidence ledger')
        bodies={}
        for row in payload['evidence_handoff']['sources']:
            # Native technology market-check selects company intervals using its
            # generated beneficiaries. Use the shared market history instead.
            if row['id']=='technology:prices':continue
            key=body_key(row['text']) if row['kind']=='document' else ''
            if key and key in bodies:
                bodies[key]['metadata'].setdefault('duplicate_source_aliases',[]).append(
                    {'id':row['id'],'source_id':row.get('metadata',{}).get('source_id'),
                     'url':row.get('metadata',{}).get('url')})
                continue
            item=deepcopy(row);sources.append(item)
            if key:bodies[key]=item
    if len({s['id'] for s in sources})!=len(sources):raise ValueError('Conflicting source IDs')
    return sources


def request(phase,system,payload,response_type):
    return dict(model='gpt-4o-2024-08-06',temperature=0,seed=20260929,
        max_tokens=6000 if phase.startswith('final') else 3000,
        messages=[dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False,allow_nan=False))],
        response_format=dict(type='json_schema',json_schema=dict(name=phase,strict=True,schema=response_type.model_json_schema())))


async def run(sources,task,condition,generate,*,semantic_repair=True,prior_records=None,shared_facts=False):
    if condition not in CONDITIONS:raise ValueError('Unknown DB A/B/C condition')
    original=digest(sources);calls=[];analyses=[]
    async def ask(phase,system,payload,response_type):
        raw=request(phase,system,payload,response_type)
        wire=encode(raw)
        call=dict(phase=phase,request_sha256=digest(wire),payload_sha256=digest(payload),status='failed')
        call['original_request_sha256']=digest(raw)
        call['lossless_wire_encoding']=True
        calls.append(call)
        value=generate(wire)
        if hasattr(value,'__await__'):value=await value
        call['response']={k:deepcopy(value.get(k)) for k in ('content','finish_reason','refusal','usage','cost_usd','transport')} if isinstance(value,dict) and 'content' in value else dict(content=json.dumps(value,ensure_ascii=False),finish_reason='stop',mock=True)
        if isinstance(value,dict) and 'content' in value:
            if value.get('finish_reason')!='stop' or value.get('refusal'):raise ValueError('Incomplete generation')
            value=json.loads(value['content'])
        # Production final normalization isolates invalid horizons; do not discard
        # valid horizons by validating the entire final envelope here first.
        if not phase.startswith('final'):response_type.model_validate(value)
        call['status']='complete'
        return value
    try:
        report=await run_pipeline(deepcopy(sources),task,ask,condition=condition,
            semantic_repair=semantic_repair,forecast_policy=FORECAST_POLICY,prior_records=prior_records,
            emit=analyses.append,shared_facts=shared_facts)
    except Exception as exc:
        return dict(condition=condition,source_sha256=original,report=None,calls=calls,analyses=analyses,failure=type(exc).__name__,
            predictions={str(h):dict(prediction='INVALID',reason='generation_or_validation_failed') for h in (1,7,30)})
    if digest(sources)!=original:raise AssertionError('Sources mutated')
    predictions={str(h):dict(prediction='INVALID',reason='validation_failed') if getattr(report.forecasts,f'd{h}') is None else
        dict(prediction='INVALID' if getattr(report.forecasts,f'd{h}').direction=='ABSTAIN' else getattr(report.forecasts,f'd{h}').direction,
             reason='abstained' if getattr(report.forecasts,f'd{h}').direction=='ABSTAIN' else 'valid',
             expected_return_pct=getattr(report.forecasts,f'd{h}').expected_return_pct) for h in (1,7,30)}
    return dict(condition=condition,source_sha256=original,report=report.model_dump(),calls=calls,analyses=analyses,
        predictions=predictions,failure='ValidationError' if len(report.forecast_errors)==3 else None,
        scope='Actual production domain_reasoning core on four actual DB tool source ledgers; shared collection; no conversational routing replay')


def mock_response(wire):
    """Schema-valid null forecast; exercises withholding without inventing accuracy."""
    if wire['response_format']['json_schema']['name'].startswith('analysis_'):
        return dict(findings=[],missing_data=['연결 모의 검증이며 실제 모델 해석은 실행하지 않았습니다.'])
    row=dict(scale_multiple=None,magnitude_assumption='실제 생성이 없는 연결 모의 검증이므로 크기 가정을 만들지 않습니다.',
        rationale='실제 모델 해석을 실행하지 않은 모의 검증이므로 방향 예측을 유보합니다.',
        counter_condition='이 모의 응답은 투자 전망이 아니며 실제 분석 이후에만 조건을 평가합니다.',
        limitations='실제 모델 예측이나 성능 결과가 아닌 스키마와 연결 검증 전용 응답입니다.',
        evidence_roles=[],priority_reason='실제 분석을 수행하지 않아 관측 간 우선순위를 결정하지 않았습니다.',
        opposition_review='모의 연결 검증으로 실제 지지 및 반대 효과를 판단하지 않았습니다.')
    return {f'd{h}':deepcopy(row) for h in (1,7,30)}
