"""Offline replay of the four stored live responses; never calls a model or opens labels."""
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
from domain_reasoning import basis_observations
from scripts.rehearse_evidence_lineage import unpack

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT/'outputs/rag_lineage_live_probe_20261024_v1'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def ref(path):
    return dict(path=str(path.resolve()), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def save(path, value):
    with path.open('x', encoding='utf-8') as f:
        f.write(json.dumps(value, ensure_ascii=False, indent=2)+'\n')


async def replay(output):
    output.mkdir(exist_ok=False)
    protocol = read(LIVE/'protocol.json')
    inputs, results, coverage = [], [], []
    code = [ref(ROOT/name) for name in ('domain_reasoning.py','evidence_lineage.py',
                                       'scripts/replay_lineage_probe.py')]
    with gzip.open(output/'replayed_requests.jsonl.gz','xt',encoding='utf-8') as journal:
        for case in protocol['selected_cases']:
            source_path = Path(case['source']['path'])
            assert ref(source_path)==case['source']
            source = read(source_path)
            record_path=LIVE/'live'/(case['id']+'.json')
            stored=read(record_path)
            inputs += [ref(source_path), ref(record_path)]
            calls = {c['phase']:c for c in stored['calls']}
            captured = {}
            def generate(wire):
                phase=wire['response_format']['json_schema']['name']
                payload=unpack(wire)
                captured[phase]=payload
                original=calls.get(phase)
                journal.write(json.dumps(dict(case_id=case['id'],phase=phase,request=wire,
                    original_response_available=bool(original),replayed=True,actual_api_calls=0),ensure_ascii=False)+'\n')
                if original is None:
                    raise ValueError('No stored response for this phase; no new generation permitted')
                response=deepcopy(original['response'])
                response.update(usage=None,cost_usd=0,reused=True,transport=dict(mode='offline_saved_response',attempted=False))
                return response
            result=await abc.run(source['sources'],source['task'],'specialist_panel',generate)
            result.update(case_id=case['id'],response_replay=True,actual_api_calls=0,new_cost_usd='0',
                          original_record=ref(record_path))
            save(output/(case['id']+'.json'),result)
            results.append(dict(case_id=case['id'],failure=result['failure'],predictions=result['predictions'],
                                errors=result['report']['forecast_errors'] if result['report'] else None))
            if result['report']:
                payload=captured['final']
                save(output/(case['id']+'_final_payload.json'),payload)
                for role,entry in result['report']['evidence_trace']['roles'].items():
                    basis={k:payload['basis'][k] for k in entry['final_basis']}
                    coverage.append(dict(case_id=case['id'],role=role,input_n=len(entry['admitted_observation_ids']),
                        retained_n=len(entry['retained_analyst_findings']),withheld=entry['withheld_analyst_findings'],
                        reviewed=entry['analyst_review'],final_interpretations=sum(bool(b.get('impact_channel')) for b in basis.values()),
                        basis=list(basis),horizons=entry['horizons']))
            print(case['id'],'failure',result['failure'],flush=True)
    assert all(ref(Path(item['path']))==item for item in inputs+code)
    save(output/'coverage.json',coverage)
    save(output/'summary.json',dict(actual_api_calls=0,new_cost_usd='0',labels_loaded=False,
        network_connect_blocked=True,original_responses_unchanged=True,inputs=inputs,code=code,
        scope='Stored model outputs replayed against current code; changed requests were not sent to a model',cases=results))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with asyncio.Runner() as runner:
        with patch('socket.socket.connect',side_effect=AssertionError('No network during saved-response replay')):
            runner.run(replay(args.output.resolve()))
