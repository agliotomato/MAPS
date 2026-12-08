"""Bounded, predeclared synthetic schema/prompt controls; not a prediction benchmark."""
import argparse
from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path

from benchmarks import contribution as c
from benchmarks.request_runner import RequestRunner, PRICING_4O, reservation
from scripts.prepare_historical_development import ROOT, read, save, sha_file

BALANCED = (
    '\n상승과 하락을 동일한 기준으로 검토한다. 상승 증거가 부족하다는 사실은 하락 증거가 아니다. '
    '불확실성·자료 누락은 그 자체로 양수나 음수 수익률의 근거가 아니다. '
    'NON_UP을 보수적 기본값으로 사용하지 않는다. 관측된 상승 요인과 하락 요인을 비교하여 '
    '순방향과 크기를 각각 설명하고, 순방향이나 배수를 뒷받침할 수 없으면 ABSTAIN/null로 둔다. '
    '기간별 근거가 다르면 기간별 판단도 달라질 수 있다. 양수·음수에 같은 입증 수준을 적용한다. '
    '모든 사례에 동일한 배수를 기계적으로 사용하지 않는다.'
)


def flat_schema(schema):
    """Same fields and order, one object with enum instead of direction-specific unions."""
    row = deepcopy(schema['$defs']['NonPositiveForecast'])
    row['title'] = 'SignedForecast'
    row['properties']['direction'] = dict(type='string', enum=['UP', 'NON_UP', 'ABSTAIN'])
    row['properties']['scale_multiple'] = dict(anyOf=[dict(type='number'), dict(type='null')])
    row['properties']['basis_ids'].pop('minItems', None)
    row['required'] = list(row['properties'])
    return dict(type='object', additionalProperties=False,
                properties={f'd{h}': deepcopy(row) for h in (1, 7, 30)}, required=['d1', 'd7', 'd30'])


def prepare(output):
    old_result = next(r for r in read(ROOT/'benchmarks/runs/retrospective_full40_live_20261019_v1/predictions.json')
                      if r['case_id'] == 'MAPS-V2-20251103-005930' and r['condition'] == 'specialist_panel')
    original = old_result['calls'][-1]['request']
    old_schema = deepcopy(original['response_format']['json_schema']['schema'])
    for definition in old_schema['$defs'].values():
        if 'basis_ids' in definition.get('properties', {}):
            definition['properties']['basis_ids']['items'] = dict(type='string', enum=['synthetic:0'])
    old_prompt = original['messages'][0]['content']
    opening = Decimal('17.52523523')
    context = dict(target='삼성전자', as_of='2020-01-02', base_close=100, base_date='2019-12-31',
        magnitude_reference={str(h): dict(std_return_pct=2.0, n=100) for h in (1, 7, 30)},
        diagnostic_only='Invented counterfactual observations; no real stock performance claim')
    observations = {
        'positive': '합성 관측: 가격이 세 이동평균선을 모두 상회하며 각 평균선이 상승하고 MACD 히스토그램은 양수다. '
                    '회사는 당일 공시에서 고객 확정 주문과 제품 마진이 이전 계획을 웃돌아 향후 출하 계획을 상향했다고 발표했다.',
        'negative': '합성 관측: 가격이 세 이동평균선을 모두 하회하며 각 평균선이 하락하고 MACD 히스토그램은 음수다. '
                    '회사는 당일 공시에서 고객 확정 주문과 제품 마진이 이전 계획을 밑돌아 향후 출하 계획을 하향했다고 발표했다.'}
    requests = []
    for sign, observation in observations.items():
        payload = dict(context=context, basis={'synthetic:0': dict(quote=observation,
            caveat='가상 진단 자료이며 미래 가격·주가 반영·추정 배수는 검증되지 않았다.')})
        old = deepcopy(old_schema)
        for prompt_name, prompt in [('old', old_prompt), ('balanced', old_prompt + BALANCED)]:
            for schema_name, schema in [('union', old), ('flat', flat_schema(old))]:
                requests.append(dict(id=f'{sign}_{prompt_name}_{schema_name}', sign=sign, prompt=prompt_name,
                    schema=schema_name, request=make_request(prompt, payload, schema)))
    # Explicit signed copying isolates schema compliance from financial reasoning.
    for sign, direction, multiple in [('positive', 'UP', .5), ('negative', 'NON_UP', -.5)]:
        payload = dict(context=context, basis={'synthetic:0': dict(quote=observations[sign])})
        prompt = (f'합성 출력 계약 검사다. 실제 주가 예측을 하지 않는다. 모든 기간 direction={direction}, '
                  f'scale_multiple={multiple}, basis_ids=["synthetic:0"]로 출력한다. '
                  '다른 문자열은 합성 검사임을 한국어로 12자 이상 설명한다.')
        requests.append(dict(id=f'{sign}_explicit_union', sign=sign, prompt='explicit', schema='union',
            request=make_request(prompt, payload, deepcopy(old_schema))))
    cap = opening + len(requests) * reservation(3000, PRICING_4O)
    plan = dict(version='direction_diagnostic_v1', execution_enabled=True, diagnostic_only=True,
        untouched_holdout=False, cases=dict(eligible_packets=2, company_date_packets=2),
        generation=dict(model_snapshot=PRICING_4O['model'], temperature=0, seed=20260929, retries=0,
            initial_token_limit=3000, final_token_limit=3000, monetary_budget=str(cap)),
        max_requests=len(requests), opening_accounted_usd=str(opening),
        design='2 synthetic signs x 2 prompts x 2 schemas + 2 explicit union copying controls; one fixed seed, no retry',
        acceptance='Response sensitivity only; no predictive accuracy or causal generalization from n=1 per cell',
        selected_real_case='MAPS-V2-20251103-005930; first chronological Samsung case, fixed before controls',
        source_code_sha256={p:sha_file(ROOT/p) for p in ('domain_reasoning.py', 'role_prompts.py', __file__.replace(str(ROOT)+'\\','').replace('\\','/'))},
        request_sha256={row['id']:c.sha(row['request']) for row in requests})
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    save(output/'requests.json', requests)
    (output/'domain_reasoning_before.py.txt').write_bytes((ROOT/'domain_reasoning.py').read_bytes())
    print(c.canonical(dict(prepared=len(requests), output=str(output))))


def make_request(prompt, payload, schema):
    return dict(model=PRICING_4O['model'], temperature=0, seed=20260929, max_tokens=3000,
        messages=[dict(role='system', content=prompt), dict(role='user', content=c.canonical(payload))],
        response_format=dict(type='json_schema', json_schema=dict(name='final', strict=True, schema=schema)))


def load_key():
    if not os.environ.get('OPENAI_API_KEY'):
        from dotenv import dotenv_values
        key = dotenv_values(Path('C:/Users/skht0/All_Agent/.env')).get('OPENAI_API_KEY')
        if not key:
            raise ValueError('Missing API credential')
        os.environ['OPENAI_API_KEY'] = key


def prepare_real(output):
    """Four fixed final-only controls reuse one old Samsung analysis payload, never its label."""
    original = ROOT/'benchmarks/runs/retrospective_full40_live_20261019_v1/predictions.json'
    result = next(r for r in read(original) if r['case_id'] == 'MAPS-V2-20251103-005930'
                  and r['condition'] == 'specialist_panel')
    old = result['calls'][-1]['request']
    controls = []
    for prompt_name in ('old', 'balanced'):
        for schema_name in ('union', 'flat'):
            request = deepcopy(old)
            if prompt_name == 'balanced':
                request['messages'][0]['content'] += BALANCED
            if schema_name == 'flat':
                spec = request['response_format']['json_schema']
                spec['schema'] = flat_schema(spec['schema'])
            controls.append(dict(id=f'samsung_{prompt_name}_{schema_name}', sign='unknown_real',
                                 prompt=prompt_name, schema=schema_name, request=request))
    earlier = ROOT/'benchmarks/runs/direction_controls_20261019_v1'
    plan = deepcopy(read(earlier/'plan.json'))
    opening = Decimal(read(earlier/'summary.json')['accounted_usd'])
    plan.update(version='direction_real_controls_v1', max_requests=4, opening_accounted_usd=str(opening),
        cases=dict(eligible_packets=1, company_date_packets=1),
        design='One previously selected Samsung final payload x 2 prompts x 2 schemas; frozen before generation',
        reused_analysis_payloads=1, reused_model_responses=0, gold_loaded=False,
        source_predictions_sha256=sha_file(original),
        request_sha256={r['id']:c.sha(r['request']) for r in controls})
    plan['generation']['monetary_budget'] = str(opening + 4 * reservation(3000, PRICING_4O))
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    save(output/'requests.json', controls)
    print(c.canonical(dict(prepared=4, output=str(output))))


def execute(output):
    from jsonschema import Draft202012Validator
    plan, requests = read(output/'plan.json'), read(output/'requests.json')
    if {row['id']:c.sha(row['request']) for row in requests} != plan['request_sha256']:
        raise ValueError('Diagnostic requests changed')
    for path,checksum in plan.get('source_code_sha256',{}).items():
        if sha_file(ROOT/path)!=checksum:
            raise ValueError('Diagnostic code changed: '+path)
    from scripts.run_retrospective_evaluation import check_ref
    for record in plan.get('frozen_refs',[]):
        check_ref(record)
    load_key()
    runner = RequestRunner(output/'transport', max_requests=plan['max_requests'],
        max_cost_usd=plan['generation']['monetary_budget'], opening_accounted_usd=plan['opening_accounted_usd'],
        protocol_path=output/'plan.json', timeout_seconds=90)
    results = []
    try:
        for row in requests:
            response = runner(row['request'])
            item = dict(id=row['id'], sign=row['sign'], prompt=row['prompt'], schema=row['schema'], response=response)
            if response['finish_reason'] == 'stop' and response.get('content'):
                value = json.loads(response['content'])
                item['schema_errors'] = [e.message for e in Draft202012Validator(
                    row['request']['response_format']['json_schema']['schema']).iter_errors(value)]
                item['value'] = value
            results.append(item)
            save(output/'results'/f"{row['id']}.json", item)
            print(c.canonical(dict(id=row['id'], directions={k:v.get('direction',v.get('scale_multiple')) for k,v in item.get('value',{}).items()},
                cost=response.get('cost_usd'))), flush=True)
            if runner.snapshot()['halted_reason']:
                break
    finally:
        runner.close()
        save(output/'summary.json', dict(**runner.snapshot(), completed=len(results), expected=len(requests)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--real-control', action='store_true')
    args = parser.parse_args()
    if args.execute:
        execute(args.output)
    elif args.real_control:
        prepare_real(args.output)
    else:
        prepare(args.output)
