"""Offline SDK rehearsal on the archived dev20 inputs, never labels or real HTTP.

python -X utf8 -m scripts.validate_acl18_guard_revision --output <new folder>
The deterministic mock directions are NOT model predictions or performance.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import httpx

from benchmarks import acl18_compare as a
from benchmarks.request_runner import RequestRunner


def mock(req):
    wire=json.loads(req.content)
    name=wire['response_format']['json_schema']['name']
    schema=wire['response_format']['json_schema']['schema']
    props=schema['properties']
    prose=dict(mechanism='관측된 흐름이 유지된다는 미검증 가정 아래 상승을 예상한다.',
               counter_condition='수요가 약화되면 상승 가설이 무효화된다.',
               missing='예측력과 수요 가정은 검증되지 않았다.')
    if name=='final':
        ids=props['source_ids']['items']['enum']
        payload=json.loads(wire['messages'][1]['content'])
        chosen=payload['eligible_hypotheses_by_direction']['UP'][:1]
        value=dict(direction='UP',source_ids=[max(x for x in ids if x.endswith(':close'))],
                   selected_hypotheses=chosen,hypothesis=prose['mechanism'],
                   counter_condition=prose['counter_condition'],limitations=prose['missing'])
    else:
        ids=props['primary_evidence_id']['anyOf'][0]['enum']
        active=name=='analysis_market' or a.ROLE_RULES['generic'] in wire['messages'][0]['content']
        value=dict(primary_evidence_id=max(x for x in ids if x.endswith(':close')) if active else None,
                   supporting_evidence_ids=[],direction='Bullish' if active else '판단 유보',**prose)
        if not active:
            value.update(mechanism='해당 전문 분야의 방향 근거가 없어 판단을 유보한다.',
                         counter_condition='해당 분야의 근거를 추가로 확인해야 한다.')
    return httpx.Response(200,json=dict(id='offline-mock',object='chat.completion',created=0,
        model=a.GENERATION['model_snapshot'],service_tier='default',
        choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content=json.dumps(value,ensure_ascii=False)))],
        usage=dict(prompt_tokens=1000,completion_tokens=100,total_tokens=1100)))


def main(output):
    read_text=Path.read_text
    def no_labels(path,*args,**kwargs):
        if 'labels' in path.parts:
            raise AssertionError('Labels must not be read by this development rehearsal')
        return read_text(path,*args,**kwargs)
    with patch.object(Path,'read_text',no_labels):
        _,cases=a.legacy()[1].load_plan('graduation_acl18_dev20_v1')
        frozen=a.read(a.ROOT/'benchmarks/runs/acl18_maps_compare_20261018_v2/inputs.json')
        assert len(cases)==20 and not ({r['id'] for r in cases}&{r['id'] for r in frozen})
        output.mkdir(parents=True,exist_ok=False)
        a.write_new(output/'protocol.json',dict(generation=a.GENERATION,evidence_policy=a.POLICY_VERSION))
        counts=Counter()
        for index,case in enumerate(cases):
            runner=RequestRunner(output/f'case-{index:04d}',max_requests=11,max_cost_usd='1',
                opening_accounted_usd='0',mock_handler=mock,protocol_path=output/'protocol.json')
            try:
                rows=[a.run_case(case,v,runner) for v in a.VARIANTS]
                assert all(r['normalized']['reason']=='valid' and r['observation_origin']=='source_bound' for r in rows)
                assert not any(r['analysis_failures'] for r in rows)
                assert all('predictive_validity_not_established' in r['review']['warnings'] for r in rows)
                assert runner.snapshot()['actual_api_calls']==0
                a.write_new(output/f'case-{index:04d}'/'results.json',rows)
                counts.update(mock_requests=runner.sent,finals=len(rows),cases=1)
            finally:
                runner.close()
        summary=dict(scope='20 real development inputs, deterministic fake responses; no prediction quality measured',
            policy_version=a.POLICY_VERSION,counts=dict(counts),test300_id_overlap=0,labels_read=0,
            actual_api_calls=0,actual_api_cost_usd='0',development_input_sha256=a.c.sha(cases),
            code_sha256={name:a.digest(a.ROOT/name) for name in [*a.CODE,'scripts/validate_acl18_guard_revision.py']})
        a.write_new(output/'summary.json',summary)
        print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    main(parser.parse_args().output)
