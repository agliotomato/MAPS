"""Predeclared four-cell C final-prompt diagnostic; no new data or outcome-selected retries."""
import argparse
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

from benchmarks import contribution as c
from benchmarks.request_runner import PRICING_4O, reservation, usage_cost
from domain_reasoning import RSI_RULES, SEMANTIC_POLICY, normalize_forecasts
from financial_claims import CONSENSUS_RULES
from scripts.diagnose_direction_collapse import execute as execute_controls
from scripts.prepare_historical_development import ROOT,read,save,sha_file
from scripts.release_retrospective_gold import ref
from scripts.run_retrospective_evaluation import ledger_opening

BASE=ROOT/'benchmarks/runs/samsung_semantic_repair_20261020_v5'


def prepare(output):
    baseline=read(BASE/'predictions.json')
    original=next(c for r in baseline if r['condition']=='specialist_panel' for c in r['calls'] if c['phase']=='final')['request']
    requests=[]
    for consensus,rsi in ((False,False),(True,False),(False,True),(True,True)):
        request=deepcopy(original)
        request['messages'][0]['content'] += (CONSENSUS_RULES if consensus else '')+(RSI_RULES if rsi else '')
        requests.append(dict(id=f'consensus{int(consensus)}_rsi{int(rsi)}',sign='unknown_real',
            prompt=f'consensus={consensus};rsi={rsi}',schema='same_signed_scalar',request=request))
    opening=ledger_opening(BASE/'summary.json')
    code=['domain_reasoning.py','financial_claims.py','scripts/check_consensus_rsi.py','scripts/diagnose_direction_collapse.py',
          'benchmarks/request_runner.py','benchmarks/contribution.py','independent_reasoning.py','tests/test_consensus_rsi.py']
    plan=dict(version='samsung_consensus_rsi_controls_v1',execution_enabled=True,max_requests=4,
        cases=dict(eligible_packets=1,company_date_packets=1),opening_accounted_usd=str(opening),
        generation=dict(model_snapshot=PRICING_4O['model'],temperature=0,seed=20260929,retries=0,
            initial_token_limit=3000,final_token_limit=3000,monetary_budget=str(opening+4*reservation(3000,PRICING_4O))),
        scope='Four prompt cells on exactly one prior C final input. One sample per cell, exposed case; sensitivity only.',
        gold_loaded=False,untouched_holdout=False,human_reviews=0,source=ref(BASE/'predictions.json'),
        reused_analysis_payloads=1,reused_model_responses=0,automatic_repairs=0,
        frozen_refs=[ref(BASE/p) for p in ('predictions.json','summary.json','plan.json','audit.json')],
        source_code_sha256={p:sha_file(ROOT/p) for p in code},request_sha256={r['id']:c.sha(r['request']) for r in requests},
        acceptance='No prescribed direction or score. Initial responses are kept even if semantics fail. No retry until correct.')
    output.mkdir(parents=True,exist_ok=False)
    save(output/'plan.json',plan);save(output/'requests.json',requests)
    print(c.canonical(dict(output=str(output),max_calls=4,opening=str(opening))))


def audit(output):
    requests=read(output/'requests.json');summary=read(output/'summary.json')
    rows=[];cost=Decimal(0)
    payload_text=requests[0]['request']['messages'][1]['content']
    schema=requests[0]['request']['response_format']
    for request in requests:
        assert request['request']['messages'][1]['content']==payload_text
        assert request['request']['response_format']==schema
        result=read(output/'results'/f"{request['id']}.json")
        response=result['response'];assert response['http_status']==200 and not result['schema_errors']
        amount=usage_cost(response['usage'],3000,PRICING_4O);cost+=amount
        assert amount==Decimal(response['transport']['cost_usd'])
        payload=c.decode_json(payload_text)
        structural,errors=normalize_forecasts(result['value'],dict(payload,semantic_policy=None))
        checked,semantic_errors=normalize_forecasts(result['value'],dict(payload,semantic_policy=SEMANTIC_POLICY))
        rows.append(dict(id=request['id'],initial_predictions=structural.model_dump(),structural_errors=errors,
            current_semantic_errors=semantic_errors,cost_usd=str(amount)))
    assert len(rows)==summary['actual_api_calls']==4 and cost==Decimal(summary['known_usage_cost_usd'])
    return dict(scope=read(output/'plan.json')['scope'],rows=rows,same_input_and_schema=True,
        no_automatic_repairs=True,usage_cost_verified=True,cost_usd=str(cost),human_reviews=0)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--execute',action='store_true')
    args=parser.parse_args()
    if args.execute:
        execute_controls(args.output)
        save(args.output/'generation_complete.json',dict(gold_read=False,summary=ref(args.output/'summary.json')))
        result=audit(args.output);save(args.output/'audit.json',result)
        print(c.canonical(dict(cost=result['cost_usd'],predictions={r['id']:r['initial_predictions']['d1'] for r in result['rows']})))
    else:
        prepare(args.output)
