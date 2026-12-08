"""Audit a completed ACL18 run's receipts and bound observations without API calls."""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from benchmarks import acl18_compare as a


def main(run, output):
    plan,cases=a.verify(run)
    state=a.verified_state(run/'live',plan,cases,mock=False)
    assert len(state['completed'])==len(cases)==300
    comparison=a.read(run/'comparison.json')
    result=dict(checked_at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        scope='Local receipt/usage/contract audit; not a human factual review',
        events=Counter(),http_status=Counter(),provider_models=Counter(),variants={},
        prompt_tokens=0,cached_tokens=0,completion_tokens=0,receipt_matches=0,
        retries=0,reused=0,refusals=0,source_bound_observation_matches=0,
        cost_usd=Decimal(0),no_cache_cost_usd=Decimal(0))
    timestamps=[]
    for i,case in enumerate(cases):
        folder=run/'live'/f'case-{i:04d}'
        journal=[a.json.loads(line) for line in (folder/'requests.jsonl').read_text('utf-8').splitlines()]
        result['events'].update(r['event'] for r in journal)
        timestamps.extend(r['recorded_at'] for r in journal)
        reserved={r['request_number']:r['request'] for r in journal if r['event']=='reserved'}
        settled={r['request_number']:r['response'] for r in journal if r['event']=='settled'}
        assert set(reserved)==set(settled)==set(range(1,12))
        refs=a.evidence(case)
        seen=[]
        for row in a.read(folder/'results.json'):
            stats=result['variants'].setdefault(row['variant'],dict(normalized=Counter(),issues=Counter(),
                warnings=Counter(),outer_errors=Counter(),analysis_errors=Counter(),finish_reasons=Counter(),calls=0,
                raw_directions=Counter(),note_directions=Counter(),note_issues=Counter(),excluded_notes=Counter()))
            stats['normalized'][row['normalized']['reason']]+=1
            stats['raw_directions'][a.c.decode_json(row['calls'][-1]['response']['content'])['direction']]+=1
            stats['issues'].update(row.get('review',{}).get('issues',[]))
            stats['warnings'].update(row.get('review',{}).get('warnings',[]))
            stats['analysis_errors'].update(f['error'] for f in row['analysis_failures'])
            for note in row['notes']:
                stats['note_directions'][note['role']+':'+note['analysis']['dtarget']['direction']]+=1
                stats['note_issues'].update(note['review']['issues'])
            stats['excluded_notes'].update(row['excluded'])
            if row.get('error'):stats['outer_errors'][row['error']]+=1
            if row.get('observation_origin')=='source_bound':
                expected=[refs[k]['original'] for k in row['final']['source_ids']]
                assert row['bound_observations']==expected
                text='\n'.join(f"{x['source_id']} [{x['kind']}]: {x['text']}" for x in expected) or '인용한 원자료 없음.'
                assert row['final']['observation']==text
                result['source_bound_observation_matches']+=1
            for call in row['calls']:
                resp=call['response'];transport=resp['transport'];number=transport['request_number'];seen.append(number)
                assert resp==settled[number]
                wire=reserved[number]
                if call['phase']=='final':
                    expected_request=a.request(case,notes=row['notes'],excluded=row['excluded'],failures=row['analysis_failures'])
                    assert wire==expected_request
                assert (wire['model'],wire['seed'],wire['temperature'])==(a.GENERATION['model_snapshot'],20260929,0)
                assert wire['max_tokens']==(10000 if call['phase']=='final' else 2200)
                provider=a.json.loads(resp['provider_response_text']);usage=resp['usage']
                assert provider['usage']==usage
                result['provider_models'][provider['model']]+=1
                result['http_status'][str(resp.get('http_status'))]+=1
                result['receipt_matches']+=1;stats['calls']+=1
                stats['finish_reasons'][call['phase']+':'+str(resp['finish_reason'])]+=1
                result['retries']+=transport['sdk_max_retries']+transport['http_retries']
                result['reused']+=bool(resp.get('reused'));result['refusals']+=bool(resp.get('refusal'))
                inp=usage['prompt_tokens'];cached=(usage.get('prompt_tokens_details') or {}).get('cached_tokens',0)
                out=usage['completion_tokens']
                cost=(Decimal(inp-cached)*Decimal('.15')+Decimal(cached)*Decimal('.075')+Decimal(out)*Decimal('.60'))/1000000
                assert cost==Decimal(transport['cost_usd'])
                result['cost_usd']+=cost
                result['no_cache_cost_usd']+=(Decimal(inp)*Decimal('.15')+Decimal(out)*Decimal('.60'))/1000000
                result['prompt_tokens']+=inp;result['cached_tokens']+=cached;result['completion_tokens']+=out
        assert sorted(seen)==list(range(1,12))
    opening=Decimal(plan['budget']['opening_accounted_usd'])
    assert result['cost_usd']==sum(Decimal(x['usage_cost_usd']) for x in comparison['costs'].values())
    assert opening+result['cost_usd']==Decimal(state['accounted_usd'])
    auth=a.read(run/'live/authorization.json')
    result.update(started_at_utc=min(timestamps),finished_at_utc=max(timestamps),
        opening_accounted_usd=str(opening),closing_accounted_usd=state['accounted_usd'],
        allocated_run_limit_usd=auth['additional_budget_usd'],
        remaining_allocated_usd=str(Decimal(auth['additional_budget_usd'])-result['cost_usd']),
        prior_unresolved_reserve_usd=plan['budget']['unresolved_prior_reserved_usd'],
        new_unknown_requests=sum(x['ledger']['unknown_cost_requests'] for x in state['completed']),
        new_blocked_requests=sum(x['ledger']['blocked_requests'] for x in state['completed']),
        elapsed_seconds=(datetime.fromisoformat(max(timestamps))-datetime.fromisoformat(min(timestamps))).total_seconds(),
        artifacts_sha256={name:a.digest(run/name) for name in ('plan.json','inputs.json','comparison.json','live/state.json')})
    for name in ('cost_usd','no_cache_cost_usd'):result[name]=str(result[name])
    a.write_new(output,result)
    print(a.json.dumps({k:result[k] for k in ('receipt_matches','source_bound_observation_matches','cost_usd','closing_accounted_usd')},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    main(args.run,args.output)
