"""Verify the preserved Samsung diagnostic and paired error traces without API calls."""
import argparse
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import json

from benchmarks import contribution as c, score_forecasts as sf
from benchmarks.request_runner import usage_cost, PRICING_4O
from domain_reasoning import prepare, compact_market_observations, market_state, normalize_forecasts
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.run_retrospective_evaluation import check_ref
from scripts.release_retrospective_gold import ref, INPUT, CONDITIONS
from scripts.diagnose_seven_day_errors import OLD, CASE, payload


def audit(folder):
    plan, new, summary, done = (read(folder/p) for p in ('plan.json','predictions.json','summary.json','generation_complete.json'))
    baseline=ROOT/plan.get('comparison_run',str(OLD.relative_to(ROOT)))
    old={r['condition']:r for r in read(baseline/'predictions.json') if r['case_id']==CASE}
    for record in plan['code']+plan['comparison_baseline']+[plan['previous_ledger'],plan['packet'],plan['gold']]:
        check_ref(record)
    assert done['plan_sha256']==sha_file(folder/'plan.json') and done['gold_read'] is False
    check_ref(done['predictions'])
    labels=read(folder/'development_labels.json')['cases']
    assert len(labels)==1 and labels[0]['id']==CASE
    gold=labels[0]
    assert read(folder/'scores.json')['scores']==sf.score_domain_run(labels,new,CONDITIONS)
    journal=[json.loads(line) for line in (folder/'transport/requests.jsonl').read_text(encoding='utf-8').splitlines()]
    reserved={r['request_number']:r for r in journal if r['event']=='reserved'}
    settled={r['request_number']:r for r in journal if r['event']=='settled'}
    assert len(reserved)==len(settled)==summary['actual_api_calls']<=plan['max_requests'] and set(reserved)==set(settled)
    costs, comparisons, numbers = {}, {}, []
    for result in new:
        cond=result['condition']; cost=Decimal(0); tokens=Counter(); comparisons[cond]={}
        assert result['case_id']==CASE
        for key in ('original_input_sha256','effective_source_sha256'):
            assert result[key]==old[cond][key]
        for call in result['calls']:
            receipt=call['response']; n=receipt['transport']['request_number']; numbers.append(n)
            assert settled[n]['response']==receipt and reserved[n]['request_sha256']==call['request_sha256']
            assert receipt['http_status']==200 and receipt['finish_reason']=='stop' and not receipt['reused']
            assert reserved[n]['request']['model']==plan['generation']['model_snapshot']
            amount=usage_cost(receipt['usage'],3000,PRICING_4O)
            assert amount==Decimal(receipt['transport']['cost_usd'])
            cost+=amount
            tokens.update({k:receipt['usage'][k] for k in ('prompt_tokens','completion_tokens','total_tokens')})
            tokens['cached_tokens']+=receipt['usage']['prompt_tokens_details']['cached_tokens']
        for h in ('1','7','30'):
            value=gold['targets'][h]['price_return']
            actual=float(Fraction(value['numerator'])/Fraction(value['denominator'])*100)
            prev,cur=old[cond]['predictions'][h],result['predictions'][h]
            comparisons[cond][h]=dict(actual_return_pct=actual,gold=gold['targets'][h]['gold'],old=prev,new=cur,
                old_absolute_error_pp=abs(prev['expected_return_pct']-actual) if prev.get('expected_return_pct') is not None else None,
                new_absolute_error_pp=abs(cur['expected_return_pct']-actual) if cur.get('expected_return_pct') is not None else None,
                old_correct=prev['prediction']==gold['targets'][h]['gold'],new_correct=cur['prediction']==gold['targets'][h]['gold'])
        costs[cond]=dict(calls=len(result['calls']),cost_usd=str(cost),tokens=dict(tokens))
    assert sorted(numbers)==list(range(1,len(reserved)+1))
    assert sum(Decimal(v['cost_usd']) for v in costs.values())==Decimal(summary['known_usage_cost_usd'])
    assert Decimal(summary['opening_accounted_usd'])+Decimal(summary['known_usage_cost_usd'])==Decimal(summary['accounted_usd'])
    packet=read(check_ref(plan['packet'])); sources,_=c.domain_sources(packet)
    context,items,_=prepare(sources,f"005930 기준일: {packet['as_of'][:10]}, 1/7/30달력일")
    state=market_state(context,items)
    by={r['condition']:r for r in new}; b,cp=(by[k] for k in ('generic_panel','specialist_panel'))
    assert {x['phase']:payload(x) for x in b['calls'] if x['phase'].startswith('analysis_')}=={
        x['phase']:payload(x) for x in cp['calls'] if x['phase'].startswith('analysis_')}
    semantic_checks={}
    for result in new:
        final_call=next((v for v in result['calls'] if v['phase']=='final'),None)
        if final_call is None:
            semantic_checks[result['condition']]={'generation_failed_before_final':True}
            continue
        final=payload(final_call); assert final['market_state']==state
        raw=c.decode_json(final_call['response']['content'])
        before,initial_errors=normalize_forecasts(raw,final)
        repair=result['report'].get('semantic_repair')
        if repair:
            assert len([v for v in result['calls'] if v['phase']=='final_semantic_repair'])==1
            for key in repair['accepted_horizons']:
                assert set(repair['patches'][key])=={'rationale','counter_condition','limitations','magnitude_assumption'}
                raw[key].update(repair['patches'][key])
        normalized,errors=normalize_forecasts(raw,final)
        assert normalized.model_dump()==result['report']['forecasts'] and errors==result['report']['forecast_errors']
        for h in (1,7,30):
            if getattr(before,f'd{h}') is not None:
                assert getattr(before,f'd{h}')==getattr(normalized,f'd{h}')
        semantic_checks[result['condition']]=dict(initial=initial_errors,final=errors)
        if result['condition']!='single_llm':
            linked={o['evidence_id'] for v in final['basis'].values() for o in v['observations']}
            assert set(compact_market_observations(items))<=linked
    return dict(scope='N=1 exposed diagnostic, not a causal ablation or new 40-case evaluation',case_id=CASE,human_reviews=0,
        summary=summary,cost_by_condition=costs,comparisons=comparisons,failure_summary=sf.failure_summary(new),
        input_audit=read(folder/'input_audit.json'),same_paired_role_inputs=True,compact_market_facts_preserved_B_C=11,
        frozen_code_unchanged_after_run=len(plan['code']),baseline_artifacts_preserved=plan['comparison_baseline'],
        semantic_checks=semantic_checks,semantic_scope='Bounded code checks only; human/AI meaning review and general forecast quality remain separate.',
        sources=[ref(folder/p) for p in ('plan.json','input_audit.json','predictions.json','scores.json','summary.json','generation_complete.json','transport/requests.jsonl')]+[ref(ROOT/'docs/results/seven_day_error_audit_20261020.json')])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=audit(args.run)
    save(args.output,result)
    print(c.canonical(dict(costs=result['cost_by_condition'],comparisons=result['comparisons'],
        semantic_checks=result['semantic_checks'],failures=result['failure_summary'])))
