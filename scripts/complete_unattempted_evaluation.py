"""First attempts for never-sent workflows after a reconciled transport halt.

Never retries an attempted workflow. All unknown reservations carry forward.
The original frozen run remains intact; the combined folder is an audit view.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import shutil

from scripts.run_latest_full40 import (ROOT,read,save,ref,check_ref,check_inputs,
    max_calls,shard_budgets,aggregate,RequestRunner,c,sf,load_key,sha_file,score)

BASE=ROOT/'benchmarks/runs/latest_evaluation_live_20261022_v1'
OUT=ROOT/'benchmarks/runs/latest_evaluation_remaining_20261022_v1'
COMBINED=ROOT/'benchmarks/runs/latest_evaluation_combined_20261022_v1'


def pending_workflows(rows):
    return [(r['case_id'],r['condition']) for r in rows if r['calls'] and
            all(not call['response']['transport']['attempted'] for call in r['calls'])]


def main():
    original=read(BASE/'plan.json');previous=read(BASE/'summary.json')
    complete=read(BASE/'generation_complete.json')
    assert not complete['mock'] and complete['plan_sha256']==sha_file(BASE/'plan.json')
    rows=read(check_ref(complete['predictions']))
    for source in original['code']+original['comparison_baseline']:
        check_ref(source)
    for key in ('input_manifest','original_input_manifest','gold','previous_ledger'):
        check_ref(original[key])
    order=pending_workflows(rows)
    cap=max_calls(order)
    spent=Decimal(previous['known_usage_cost_usd'])+Decimal(previous['unknown_reserved_usd'])
    remaining=Decimal('25')-spent
    assert order and cap+previous['actual_api_calls']<=560 and remaining>0
    assert Decimal(previous['accounted_usd'])==Decimal(original['opening_accounted_usd'])+spent
    packets=check_inputs(read(check_ref(original['input_manifest'])))
    plan=deepcopy(original)
    plan.update(execution_order=order,max_requests=cap,expected_workflows=len(order),expected_predictions=3*len(order),
        opening_accounted_usd=previous['accounted_usd'],previous_ledger=ref(BASE/'summary.json'),
        run_budget_usd=str(remaining),technical_run_bound_usd=str(Decimal('.38')*cap),
        scope='first_attempts_for_never_sent_workflows_only',
        continuation_of=ref(BASE/'generation_complete.json'),
        authorization=original['authorization']+' Reconciled first attempts only for workflows with zero prior HTTP attempts; no retry of the three 520 workflows.',
        request_accounting=dict(original_actual=previous['actual_api_calls'],remaining_cap=cap,combined_maximum=previous['actual_api_calls']+cap),
        original_unknown_reservations_carried_usd=previous['unknown_reserved_usd'])
    plan['code'].append(ref(Path(__file__)))
    plan['generation']['monetary_budget']=str(Decimal(previous['accounted_usd'])+remaining)
    budgets=shard_budgets(plan)
    assert sum(budgets)+spent==Decimal('25')
    OUT.mkdir(parents=True,exist_ok=False)
    save(OUT/'plan.json',plan)
    load_key()
    slots=[]
    for i in range(3):
        part=deepcopy(plan);assigned=order[i::3]
        part.update(execution_order=assigned,max_requests=max_calls(assigned),opening_accounted_usd='0')
        part['generation']['monetary_budget']=str(budgets[i])
        path=OUT/f'shard_{i+1}';save(path/'plan.json',part);slots.append((path,part))
    def worker(path,part):
        runner=RequestRunner(path/'transport',max_requests=part['max_requests'],
            max_cost_usd=part['generation']['monetary_budget'],opening_accounted_usd='0',
            timeout_seconds=90,protocol_path=path/'plan.json')
        completed=[]
        try:
            for cid,condition in part['execution_order']:
                row=asyncio.run(c.run_domain_condition(packets[cid],condition,runner,development=True,generation=plan['generation']))
                row.update(execution='first_attempt_after_reconciled_halt',transport_shard=path.name)
                save(OUT/'results'/f'{cid}__{condition}.json',row);completed.append(row)
                print(f'{path.name} [{len(completed)}/{len(part["execution_order"])}] {cid} {condition} failure={row["failure"]}',flush=True)
        finally:
            runner.close();save(path/'summary.json',dict(runner.snapshot(),workflows_finished=len(completed)))
        return completed
    additions=[]
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures=[pool.submit(worker,*part) for part in slots]
            for future in futures:additions.extend(future.result())
        indexed={(r['case_id'],r['condition']):r for r in additions}
        additions=[indexed[tuple(pair)] for pair in order]
        save(OUT/'predictions.json',additions)
        save(OUT/'generation_complete.json',dict(predictions=ref(OUT/'predictions.json'),plan_sha256=sha_file(OUT/'plan.json'),mock=False,workflows=len(additions)))
    finally:
        summaries=[read(path/'summary.json') for path,_ in slots if (path/'summary.json').exists()]
        summary=aggregate(summaries,plan,False)
        summary.update(workflows_finished=len(list((OUT/'results').glob('*.json'))),shards_completed=len(summaries))
        save(OUT/'summary.json',summary)
    assert len(additions)==len(order)
    COMBINED.mkdir(parents=True,exist_ok=False)
    merged_plan=deepcopy(original)
    merged_plan.update(status='completed_audit_view',execution_enabled=False,shard_n=6,
        lineage=[ref(BASE/'generation_complete.json'),ref(OUT/'generation_complete.json')],
        continuation_selection='Only 37 workflows whose prior calls were all blocked before HTTP; attempted/unknown workflows were never retried.',
        original_closed_actual_calls=previous['actual_api_calls'],remaining_run_cap=cap)
    merged_plan['code'].append(ref(Path(__file__)))
    save(COMBINED/'plan.json',merged_plan)
    replacement={}
    for r in additions:
        r=deepcopy(r);r['transport_shard']='shard_'+str(int(r['transport_shard'].split('_')[1])+3)
        replacement[r['case_id'],r['condition']]=r
    merged=[replacement.get((r['case_id'],r['condition']),r) for r in rows]
    save(COMBINED/'predictions.json',merged)
    for offset,source in ((0,BASE),(3,OUT)):
        for i in range(1,4):shutil.copytree(source/f'shard_{i}',COMBINED/f'shard_{i+offset}')
    summaries=[read(COMBINED/f'shard_{i}/summary.json') for i in range(1,7)]
    total=aggregate(summaries,merged_plan,False)
    total.update(workflows_finished=120,shards_completed=6,failure_summary=sf.failure_summary(merged),
        by_condition_failures={cond:sf.failure_summary([r for r in merged if r['condition']==cond]) for cond in original['primary_conditions']},
        lineage=merged_plan['lineage'],administrative_replacement_of_never_sent_workflows=len(order),
        retries_of_attempted_workflows=0)
    assert total['actual_api_calls']<=560 and Decimal(total['known_usage_cost_usd'])+Decimal(total['unknown_reserved_usd'])<=Decimal('25')
    save(COMBINED/'summary.json',total)
    save(COMBINED/'generation_complete.json',dict(predictions=ref(COMBINED/'predictions.json'),plan_sha256=sha_file(COMBINED/'plan.json'),mock=False,workflows=120))
    for source in merged_plan['code']+[merged_plan['calibration_protocol']]:
        dest=COMBINED/'source_code'/source['path'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(check_ref(source),dest)
    score(COMBINED,merged_plan)
    print(c.canonical({k:total[k] for k in ('actual_api_calls','known_usage_cost_usd','unknown_reserved_usd','accounted_usd','halted_reasons')}),flush=True)


if __name__=='__main__':main()
