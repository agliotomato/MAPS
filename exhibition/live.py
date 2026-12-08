"""Run one exhibition question through MAPS' four analysts and integrator."""
import json

from benchmarks.db_abc import request
from benchmarks.final80_wire import encode
from benchmarks.request_runner import PRICING_4O, usage_cost
from domain_reasoning import run_pipeline
from exhibition.cases import agent_view, evidence_catalog, load_packet, report_view


async def analyze(code, question, client, emit, log):
    packet = load_packet(code)
    catalog = evidence_catalog(packet)
    direct_answer = {}

    async def ask(phase, rules, payload, response_type):
        role = phase.removeprefix('analysis_') if phase.startswith('analysis_') else 'integrator'
        emit({'type': 'started', 'role': role, 'checking': phase == 'final_semantic_repair'})
        rules += ('\n전시 관람객의 질문은 visitor_question에 있다. 자료 기준일과 선택 회사는 context를 따른다. '
                  '질문의 초점을 반영하고, 해당 분야 근거가 부족하면 그 이유를 구체적으로 적는다. '
                  '모든 설명은 관람객이 읽기 쉬운 한국어로 쓴다.')
        raw = request(phase, rules, payload, response_type)
        schema = raw['response_format']['json_schema']['schema']
        if phase.startswith('analysis_'):
            finding = schema['$defs']['CitedDomainFinding']['properties']
            finding['impact_channel']['pattern'] = '^만약 '
            for key in ('counter_condition', 'uncertainty'):
                finding[key]['pattern'] = '^[가-힣]'
            raw['messages'][0]['content'] += (
                ' 전시 답변은 한국어로 작성한다. impact_channel은 “만약 …한다면, …할 수 있습니다.” 형식으로 짧게 쓴다. '
                '영어 원문을 인용할 때는 evidence_ids로 연결하고 해석은 관람객에게 한국어로 설명한다.')
        if phase == 'final':
            raw['messages'][0]['content'] += (
                '\nvisitor_answer에는 관람객의 질문에 직접 답하는 2~3문장을 쓰고, '
                'visitor_evidence_ids에는 그 답에서 사용한 실제 원문 observation_id를 넣는다. '
                '이 답은 근거에 대한 설명으로 쓰며 수익률 예측은 기간별 필드에만 적는다. '
                '주가의 기술적 지표로 제품 수요나 수주 사실을 추정하지 않는다. '
                '근거가 부족하면 부족한 내용을 밝힌다.')
            schema['properties'].update(visitor_answer={'type': 'string'},
                                        visitor_evidence_ids={'type': 'array', 'items': {'type': 'string'}})
            schema['required'] = [*schema['required'], 'visitor_answer', 'visitor_evidence_ids']
        wire = encode(raw)
        # Keep arbitrary visitor text outside the lossless references for repeated source objects.
        packed = json.loads(wire['messages'][1]['content'])
        packed['visitor_question'] = question
        wire['messages'][1]['content'] = json.dumps(packed, ensure_ascii=False, separators=(',', ':'))
        receipt = {'phase': phase, 'status': 'attempted'}
        log.append(receipt)
        reply = await client.chat.completions.create(**wire)
        usage = reply.usage.model_dump() if reply.usage else None
        receipt.update(status='received', usage=usage,
                       cost_usd=str(usage_cost(usage, wire['max_tokens'], PRICING_4O)) if usage else None)
        choice = reply.choices[0]
        if choice.finish_reason != 'stop' or not choice.message.content or choice.message.refusal:
            raise ValueError('Incomplete model answer')
        result = json.loads(choice.message.content)
        if phase == 'final':
            direct_answer['text'] = result.pop('visitor_answer')
            direct_answer['ids'] = result.pop('visitor_evidence_ids')
        elif phase.startswith('analysis_'):
            response_type.model_validate(result)
        receipt['status'] = 'complete'
        return result

    def completed(record):
        emit({'type': 'agent', 'role': record['role'], 'analysis': agent_view(record, catalog)})

    report = await run_pipeline(packet['S1'], packet['task'], ask, emit=completed,
                                shared_facts=True, semantic_repair=True)
    view = report_view(code, question, 'live', report.model_dump(), catalog)
    ids = direct_answer['ids']
    if direct_answer['text'].strip() and all(oid in catalog for oid in ids):
        view['answer'] = direct_answer['text']
        view['answer_citations'] = [catalog[oid] for oid in dict.fromkeys(ids)]
    else:
        view['answer'] = '이 질문의 종합 답변과 원문 근거를 연결하지 못했습니다. 아래 전문가별 분석을 확인해 주세요.'
        view['answer_citations'] = []
    view['forecast_checks'] = report.forecast_errors
    return view
