"""Freeze one exposed Samsung diagnostic; reuse the audited 11-call executor."""
import argparse
import asyncio
from pathlib import Path

from benchmarks import contribution as c
from benchmarks.request_runner import PRICING_4O, reservation
from domain_reasoning import prepare as prepare_domain, field_payload, SEMANTIC_POLICY
from scripts.check_direction_fix import execute, CODE
from scripts.diagnose_seven_day_errors import OLD, CASE, payload
from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import INPUT, CONDITIONS, ref
from scripts.run_retrospective_evaluation import GOLD, check_ref, ledger_opening


def prepare(output, baseline, previous_ledger=None):
    entry=next(row for row in read(INPUT)['cases'] if row['id']==CASE)
    packet=read(check_ref(entry['packet']))
    sources, excluded=c.domain_sources(packet)
    context,items,blocked=prepare_domain(sources,f"005930 기준일: {packet['as_of'][:10]}, 1/7/30달력일")
    if c.sha(packet)!=entry['input_sha256'] or c.sha(sources)!=entry['effective_source_sha256']:
        raise ValueError('Underlying frozen inputs changed')
    old=next(r for r in read(baseline/'predictions.json') if r['case_id']==CASE and r['condition']=='specialist_panel')
    original={call['phase'].removeprefix('analysis_'):payload(call) for call in old['calls'] if call['phase'].startswith('analysis_')}
    revised={role:field_payload(context,items,blocked,role) for role in c.ROLES}
    for role in c.ROLES:
        for key in set(original[role]) | set(revised[role]):
            if key == 'exclusions' or (role == 'news' and key == 'evidence'):
                continue
            if key == 'context':
                before={k:v for k,v in original[role][key].items() if k!='volatility_reference'}
                after={k:v for k,v in revised[role][key].items() if k!='volatility_reference'}
                if before!=after:
                    raise ValueError('Unexpected context change outside volatility reference')
                continue
            if original[role].get(key)!=revised[role].get(key):
                raise ValueError('Unexpected non-news payload change')
    old_news,new_news=original['news']['evidence'],revised['news']['evidence']
    if not old_news.keys() <= new_news.keys() or any(new_news[k]!=v for k,v in old_news.items()):
        raise ValueError('Previously delivered news was changed or lost')
    ledger=previous_ledger or baseline/'summary.json'
    opening=ledger_opening(ledger)
    code=list(dict.fromkeys(CODE+['scripts/check_market_reading.py','scripts/diagnose_seven_day_errors.py',
        'tests/test_market_reading.py','tests/test_volatility_reference.py','tests/test_domain_semantics.py','tests/test_consensus_rsi.py','evidence_contract.py',
        'scripts/audit_market_reading.py','scripts/run_retrospective_evaluation.py']))
    plan=dict(version='samsung_volatility_reference_v4',semantic_policy=SEMANTIC_POLICY,execution_enabled=True,case_id=CASE,
        scope='One gold-exposed diagnostic; coupled analyst/integrator change, not a causal ablation or performance benchmark.',
        untouched_holdout=False,human_reviews=0,strict_point_in_time_eligible=False,
        max_requests=14,cases=dict(company_date_packets=1,eligible_packets=1),
        generation=dict(model_snapshot=PRICING_4O['model'],temperature=0,seed=20260929,retries=0,semantic_repair_attempts=1,
            initial_token_limit=3000,final_token_limit=3000,monetary_budget=str(opening+14*reservation(3000,PRICING_4O))),
        opening_accounted_usd=str(opening),previous_ledger=ref(ledger),packet=entry['packet'],gold=ref(GOLD),
        execution_order=CONDITIONS,fresh_analyses=True,reuse_prior_model_responses=False,
        selection=read(ROOT/'docs/results/seven_day_error_audit_20261020.json')['selection'],
        comparison_run=str(baseline.resolve().relative_to(ROOT)).replace('\\','/'),
        code=[ref(ROOT/p) for p in code],comparison_baseline=[ref(baseline/p) for p in ('predictions.json','scores.json','summary.json','plan.json','input_audit.json','generation_complete.json','transport/requests.jsonl')],
        expected_workflows=3,expected_initial_calls=11,max_explanation_repairs=3,
        acceptance='No prescribed direction or score. Check source-supported consensus assertions, separate RSI/MACD interpretations and preserve original observations. Run A/B/C once with at most one explanation patch per condition; no retry-until-correct.')
    output.mkdir(parents=True,exist_ok=False)
    save(output/'plan.json',plan)
    save(output/'input_audit.json',dict(original_input_sha256=c.sha(packet),effective_source_sha256=c.sha(sources),
        same_underlying_frozen_sources=True,allowed_payload_changes=['news_evidence','exclusions','context.volatility_reference'],
        restored_news={k:v for k,v in new_news.items() if k not in old_news},
        prior_news_n=len(old_news),new_news_n=len(new_news),
        old_role_hashes={r:c.sha(p) for r,p in original.items()},new_role_hashes={r:c.sha(p) for r,p in revised.items()},
        new_market_state=revised['market']['market_state'],volatility_reference=context['volatility_reference'],excluded_derived_ids=excluded,
        new_future_market_data=False,historical_vintages_verified=False))
    print(c.canonical(dict(prepared=CASE,output=str(output),max_calls=14,opening=str(opening))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--baseline',type=Path,default=ROOT/'benchmarks/runs/samsung_market_reading_20261020_v1')
    parser.add_argument('--previous-ledger',type=Path)
    args=parser.parse_args()
    asyncio.run(execute(args.output)) if args.execute else prepare(args.output,args.baseline,args.previous_ledger)
