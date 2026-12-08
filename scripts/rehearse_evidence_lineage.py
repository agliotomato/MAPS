"""Offline A/B/C delivery rehearsal on frozen DB sources, with synthetic responses."""
import argparse
import asyncio
from collections import Counter
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks import db_abc as abc
from benchmarks.final80_wire import TABLE, expand
from independent_reasoning import PREFIXES, ROLES
from retrieval_time import digest

ROOT = Path(__file__).resolve().parents[1]


def unpack(wire):
    packed = json.loads(wire['messages'][1]['content'])
    return expand(packed, packed.pop(TABLE, {}))


def synthetic_response(wire, *, omit_roles=()):
    """Deterministic plumbing fixture; no model reasoning or predictive measurement."""
    phase = wire['response_format']['json_schema']['name']
    payload = unpack(wire)
    if phase.startswith('analysis_'):
        role = phase.removeprefix('analysis_')
        ids = list(payload['evidence'])
        if role == 'market':
            ids = [k for k in ids if k.endswith('@observed_returns')]
        finding = dict(evidence_ids=ids[:1],
            impact_channel='제공된 관측을 추가 원문으로 확인할 수 있다면, 해당 분야의 해석과 한계를 검토할 수 있다는 모의 조건이다.',
            counter_condition='추가 원문에서 이 관측의 관련성이 확인되지 않으면 해당 해석을 보류해야 한다.',
            uncertainty='실제 모델 해석이 아닌 전달 검증용 문장이며 사업 효과와 예측 성능은 검증하지 않았다.')
        return dict(findings=[finding] if ids else [], missing_data=['모의 응답이며 실제 모델 해석과 미래 가격 반영 여부를 확인하지 않았다.'])
    response = abc.mock_response(wire)
    selections = []
    for role in ROLES:
        if role in omit_roles:
            continue
        groups = payload['basis_by_role'][role]
        groups = sorted(groups, key=lambda k: not bool(payload['basis'][k].get('impact_channel')))
        for key in groups:
            value = payload['basis'][key]
            observations = value.get('observations', [dict(evidence_id=key, **value)])
            candidates = [o for o in observations if o['source_id'].startswith(PREFIXES[role])
                          and (role != 'market' or o['evidence_id'].endswith('@observed_returns'))]
            if not candidates:
                continue
            obs = candidates[0]
            contextual = obs.get('news_admission', {}).get('usage') == 'context_only'
            selections.append(dict(basis_id=key, observation_ids=[obs['evidence_id']],
                interpretation='trend_continuation' if role == 'market' else 'business_scenario',
                effect_direction='non_directional' if contextual else 'up',
                reason='회사 관련 관측의 존재와 자료 한계만 확인하는 모의 인용이며 방향 근거가 아니다.' if contextual else
                       '선택한 관측과 조건부 분석의 전달을 확인하는 모의 상방 가정이며 실제 예측이 아니다.'))
            break
    for h in ('1', '7', '30'):
        response['d'+h].update(evidence_roles=deepcopy(selections),
            scale_multiple=0.5 if payload['context']['magnitude_reference'][h]['std_return_pct'] is not None else None,
            rationale='분야별 관측과 분석의 전달을 점검하기 위한 합성 상승 가정이며 실제 모델 예측이 아니다.',
            counter_condition='향후 고객 수요가 감소하면 하방 압력이 커져 이 상승 가정이 약화될 수 있다.',
            magnitude_assumption='관측된 수익률 척도의 절반을 연결 검사용으로 설정한 합성 값이며 예측 성능을 주장하지 않는다.',
            priority_reason='네 분야의 출처 연결을 점검하기 위한 모의 선택이며 근거의 예측력을 비교한 결과가 아니다.',
            opposition_review='이 모의 응답에서는 방향성 반대 역할을 구성하지 않았으며 실제 반대 근거의 부재를 주장하지 않는다.')
    return response


async def rehearse(plan, output):
    output.mkdir(parents=True, exist_ok=False)
    code = {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
            ('domain_reasoning.py', 'independent_reasoning.py', 'evidence_lineage.py', 'benchmarks/db_abc.py',
             'main.py', 'scripts/rehearse_evidence_lineage.py')}
    manifest = json.loads((plan/'candidate_manifest.json').read_text(encoding='utf-8'))
    totals = Counter()
    coverage, source_refs = [], []
    with gzip.open(output/'mock_requests_responses.jsonl.gz', 'wt', encoding='utf-8') as journal:
        for case in manifest['cases']:
            case_id = case['id']
            path = plan/case_id/'sources.json'
            source_bytes = path.read_bytes()
            source = json.loads(source_bytes)
            source_refs.append(dict(case_id=case_id, path=str(path), sha256=hashlib.sha256(source_bytes).hexdigest()))
            per_condition = {}
            for condition in abc.CONDITIONS:
                requests = {}
                def generate(wire):
                    phase = wire['response_format']['json_schema']['name']
                    payload = unpack(wire)
                    requests[phase] = payload
                    response = synthetic_response(wire)
                    journal.write(json.dumps(dict(mock=True, case_id=case_id, condition=condition,
                        phase=phase, request=wire, response=response), ensure_ascii=False)+'\n')
                    totals['mock_calls'] += 1
                    return response
                result = await abc.run(source['sources'], source['task'], condition, generate, semantic_repair=False)
                assert result['failure'] is None, (case_id, condition, result['report'] and result['report']['forecast_errors'])
                assert all(r['reason'] == 'valid' for r in result['predictions'].values())
                trace = result['report']['evidence_trace']
                assert trace['final_payload_sha256'] == digest(requests['final'])
                for role in ROLES:
                    item = trace['roles'][role]
                    assert item['admitted_observation_ids'], (case_id, role)
                    if condition != 'single_llm':
                        assert item['admitted_observation_ids'] == list(requests['analysis_'+role]['evidence'])
                    for h in ('1', '7', '30'):
                        citations = item['horizons'][h]['accepted_citations']
                        assert citations and all(c['reference_valid'] for c in citations)
                        if condition != 'single_llm':
                            assert any(c['analyst_interpretation_available'] for c in citations)
                    coverage.append(dict(case_id=case_id, condition=condition, role=role,
                        source_n=len(item['sources']), admitted_n=len(item['admitted_observation_ids']),
                        blocked_n=len(item['blocked_observations']), final_basis_n=len(item['final_basis']),
                        d7_cited_sources=sorted({c['source_id'] for c in item['horizons']['7']['accepted_citations']}),
                        d7_effects=sorted({c['effect_direction'] for c in item['horizons']['7']['accepted_citations']})))
                destination = output/case_id
                destination.mkdir(exist_ok=True)
                (destination/(condition+'_trace.json')).write_text(json.dumps(dict(mock=True, **trace), ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
                per_condition[condition] = requests
                totals['workflows'] += 1
            for role in ROLES:
                assert per_condition['generic_panel']['analysis_'+role] == per_condition['specialist_panel']['analysis_'+role]
                totals['identical_B_C_field_inputs'] += 1
            assert hashlib.sha256(path.read_bytes()).hexdigest() == source_refs[-1]['sha256']
            totals['cases'] += 1
            print('MOCK', case_id, 'A/B/C complete', flush=True)
    assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == value for name, value in code.items())
    for filename, value in [('coverage.json', coverage), ('source_refs.json', source_refs),
        ('validation.json', dict(mock=True, **totals, model_calls=0, new_cost_usd=0, labels_loaded=False,
            source_files_unchanged=True, network_connect_blocked=True, code_sha256=code,
            scope='Frozen real DB retrieval receipts + synthetic analyst/final responses; delivery/citation validation only'))]:
        (output/filename).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=ROOT/'outputs/db_evaluation_plan_20261023_v1')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    # Windows event-loop initialization uses a local socketpair before the guard.
    with asyncio.Runner() as runner:
        with patch('socket.socket.connect', side_effect=AssertionError('No network allowed in offline rehearsal')):
            runner.run(rehearse(args.plan, args.output))
