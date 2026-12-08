"""Run all 80 frozen cases through mock transport without decoding their golds."""
import argparse
from collections import Counter
import json
import ipaddress
from pathlib import Path
import socket
from unittest.mock import patch

from benchmarks import final80 as f, contribution as c
from scripts import run_final80 as run
from scripts.prepare_historical_development import read, save


def local_only_connect(original, attempts, local_connections):
    def connect(sock, address):
        # Windows asyncio builds its wake-up pipe with a loopback socket pair.
        if isinstance(address, tuple) and ipaddress.ip_address(address[0]).is_loopback:
            local_connections.append('asyncio_loopback')
            return original(sock, address)
        attempts.append('external_network_connect')
        raise AssertionError('No external network in mock rehearsal')
    return connect


def rehearse(plan_path, output):
    original_loads=json.loads
    attempts=[]
    local_connections=[]
    def guarded_loads(value,*args,**kwargs):
        text=value.decode('utf-8') if isinstance(value,(bytes,bytearray)) else value
        if '"maps_price_labels_v1"' in text and '"price_return"' in text:
            attempts.append('gold_json_decode')
            raise AssertionError('Real gold decoding forbidden during rehearsal')
        return original_loads(value,*args,**kwargs)
    network_guard=local_only_connect(socket.socket.connect,attempts,local_connections)
    with patch('json.loads',guarded_loads), patch.object(socket.socket,'connect',network_guard):
        run.execute(plan_path,output,mock=True)
    assert not attempts
    plan=read(plan_path);manifest=read(run.checked(plan['input_manifest']))
    results=read(output/'predictions.json');initial=read(output/'initial_predictions.json')
    complete=read(output/'generation_complete.json');summary=read(output/'summary.json')
    expected={(x['id'],v) for x in manifest['cases'] for v in f.CONDITIONS}
    index={(r['case_id'],r['condition']):r for r in results}
    assert len(results)==len(initial)==len(index)==880 and set(index)==expected
    assert summary['actual_api_calls']==0 and summary['actual_api_cost_usd']=='0'
    assert summary['blocked_requests']==0 and summary['halted_reason'] is None
    assert complete['mock'] is True and complete['generation_frozen'] is True
    swaps=0;preserved=0;role_payload_checks=0
    for case in manifest['cases']:
        cid=case['id']
        for condition in (*f.PRIMARY,*f.HYBRIDS):
            result=index[cid,condition]
            assert result['original_input_sha256']==case['input_audit']['input_sha256']
            assert result['input_audit']==case['input_audit']
            for call in result['calls']:
                assert 'maps_price_labels_v1' not in call['request']['messages'][1]['content']
                phase=call['phase']
                if phase.startswith('analysis_'):
                    assert c.sha(json.loads(call['request']['messages'][1]['content']))==case['input_audit']['role_input_sha256'][phase[9:]]
                    role_payload_checks+=1
        for condition,role in f.HYBRIDS.items():
            hybrid=index[cid,condition]
            assert hybrid['reuse']['generalized_role']==role
            assert not any(x['phase'].startswith('analysis_') for x in hybrid['calls'])
            for position,current in enumerate(c.ROLES):
                parent=index[cid,'generic_panel' if current==role else 'specialist_panel']
                assert hybrid['analyses'][position]==parent['analyses'][position]
                if current!=role:preserved+=1
            swaps+=1
    assert swaps==320 and preserved==960 and role_payload_checks==640
    failures=Counter(str(r['failure']) for r in results)
    audit=dict(status='passed_mock_only',case_count=80,date_count=40,workflows=880,
        plan=run.ref(plan_path),mock_completion=run.ref(output/'generation_complete.json'),
        guard_attempts=attempts,gold_decoded=False,real_network_calls=0,actual_model_calls=0,actual_cost_usd='0',
        permitted_local_loopback_connections=len(local_connections),
        model_transport_mock_requests=summary['attempted_requests'],role_payload_checks=role_payload_checks,
        one_role_swaps_checked=swaps,unchanged_other_role_analyses=preserved,
        failure_counts=dict(failures),all_cases_and_conditions_retained=True,
        scope='Mock execution and reuse/isolation checks; no predictive performance or real-model quality claim',
        validator=run.ref(Path(__file__)))
    save(output/'validation.json',audit)
    print(json.dumps(audit,ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();rehearse(args.plan.resolve(),args.output.resolve())
