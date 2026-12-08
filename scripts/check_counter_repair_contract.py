"""Controlled local repair replay: archived patches with only selected counters changed.

This is a contract probe, not saved model output or a model generation experiment.
"""
import argparse
import asyncio
from collections import Counter, defaultdict
import copy
import json
from pathlib import Path
import socket
from unittest.mock import patch

from recheck_full_explanations import INPUT, ROOT, current, decode, digest, save


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assessment',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    assessment=json.loads(args.assessment.read_text(encoding='utf-8'))
    selected={r['review_id']:r for r in assessment['counter_preservation']['rows']
              if r['target'] or r['after_locked']}
    assert selected and sum(r['target'] for r in selected.values())==13
    packet=json.loads((INPUT/'packet.json').read_text(encoding='utf-8'))
    texts={r['id']:r['text'] for r in packet['texts']}
    groups=defaultdict(list)
    for case in packet['rows']:
        if case['review_id'] in selected:groups[case['context_key']].append(case)
    paths=[INPUT/'packet.json',args.assessment,ROOT/'domain_reasoning.py',Path(__file__)]
    hashes={str(p.resolve().relative_to(ROOT)):digest(p) for p in paths}
    records=[];calls=[]
    connect=socket.socket.connect
    def offline(sock,address):
        if isinstance(address,tuple) and address[0] in ('127.0.0.1','::1'):return connect(sock,address)
        raise AssertionError('External network forbidden')
    with patch.object(socket.socket,'connect',offline):
        for key,cases in groups.items():
            payload=dict(packet['contexts'][key],forecast_policy='evidence_roles_v15',semantic_policy=current.SEMANTIC_POLICY)
            raw={'d'+c['horizon']:decode(c['original'],texts) for c in cases}
            snapshot=copy.deepcopy(raw)
            controlled={}
            async def replay(phase,rules,request,schema):
                calls.append(phase)
                answer={}
                for case in cases:
                    h='d'+case['horizon']
                    if h not in request['invalid_forecasts']:continue
                    candidate=decode(case['repair_attempt'],texts)
                    candidate.pop('scale_multiple')
                    if selected[case['review_id']]['after_locked']:
                        counter=request['preserved_counter_conditions'][h]
                        assert counter==raw[h]['counter_condition']
                    else:
                        assert h not in request['preserved_counter_conditions']
                        counter=request['constrained_counter_options'][h][0]
                    candidate['counter_condition']=counter
                    controlled[h]=counter
                    answer[h]=candidate
                return answer
            result,errors,audit=asyncio.run(current.repair_forecast_explanations(raw,payload,replay))
            assert raw==snapshot
            for case in cases:
                h='d'+case['horizon'];returned=getattr(result,h)
                locked=selected[case['review_id']]['after_locked']
                if returned is not None:assert returned.counter_condition==controlled[h]
                rejection=(audit or {}).get('rejected_patch_errors',{}).get(h,[])
                assert not any('counter_condition' in e and 'literal_error' in e for e in rejection)
                records.append(dict(review_id=case['review_id'],kind='protected_conditional_counter' if locked else 'known_bad_or_unknown',
                    counter_schema_passed=True,period_accepted=returned is not None,
                    original_counter=raw[h]['counter_condition'],controlled_counter=controlled[h],
                    returned_counter=returned.counter_condition if returned is not None else None,
                    remaining_rejection=rejection,errors=errors.get(h[1:],[])))
    assert all(digest(ROOT/p)==sha for p,sha in hashes.items())
    summary={kind:dict(periods=sum(r['kind']==kind for r in records),
        counter_schema_passed=sum(r['kind']==kind and r['counter_schema_passed'] for r in records),
        period_accepted=sum(r['kind']==kind and r['period_accepted'] for r in records))
        for kind in ('protected_conditional_counter','known_bad_or_unknown')}
    save(args.output,dict(method=__doc__,summary=summary,rows=records,hashes=hashes,
        local_mock_invocations=len(calls),new_model_responses=0,new_experiment_api_calls=0,
        new_model_cost_usd=0,future_outcomes_used=False))
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
