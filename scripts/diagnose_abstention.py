"""Freeze prompt x information controls for the same Samsung case before API generation."""
import argparse
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path

from benchmarks import contribution as c
from benchmarks.request_runner import PRICING_4O, reservation
from domain_reasoning import FINAL_RULES, bound_forecasts, joint_payload, compact_market_observations
from scripts.diagnose_direction_collapse import make_request, execute
from scripts.prepare_historical_development import ROOT, read, save, sha_file
from scripts.release_retrospective_gold import ref

OLD = ROOT/'benchmarks/runs/samsung_direction_fix_20261019_v2'


def prepare(output):
    previous = read(OLD/'predictions.json')
    audit = read(OLD/'input_audit.json')
    items = {k:v for role in audit['roles'].values() for k,v in role['evidence'].items()}
    requests, losses = [], []
    for result in previous:
        if result['condition'] == 'single_llm':
            continue
        request = result['calls'][-1]['request']
        old_payload = json.loads(request['messages'][1]['content'])
        restored = joint_payload(result['report']['context'], items, result['report']['analyses'])
        cited = {o['evidence_id'] for b in old_payload['basis'].values() for o in b['observations']}
        missing = {k:v for k,v in compact_market_observations(items).items() if k not in cited}
        losses.append(dict(condition=result['condition'], available=len(items), forwarded=len(cited),
            missing_compact_observations=missing, restored_observations=restored['basis'].get('market:observations')))
        for prompt_name, prompt in [('current', request['messages'][0]['content']), ('forecast', FINAL_RULES)]:
            for data_name, payload in [('condensed', old_payload), ('restored', restored)]:
                requests.append(dict(id=f"{result['condition']}_{prompt_name}_{data_name}",
                    sign='unknown_real', prompt=prompt_name, schema=data_name,
                    request=make_request(prompt, payload, bound_forecasts(payload).model_json_schema())))
    # Check that explicit estimation still responds to both signs and preserves genuine abstention.
    synthetic = read(ROOT/'benchmarks/runs/direction_controls_20261019_v1/requests.json')
    payloads = {sign:json.loads(next(r['request']['messages'][1]['content'] for r in synthetic
                                   if r['id'] == sign+'_old_flat')) for sign in ('positive','negative')}
    empty = deepcopy(payloads['positive']); empty['basis'] = {}
    no_base = deepcopy(payloads['positive']); no_base['context']['base_close'] = None
    no_scale = deepcopy(payloads['positive'])
    for scale in no_scale['context']['magnitude_reference'].values():
        scale['std_return_pct'] = None
    payloads.update(empty=empty, no_base=no_base, no_scale=no_scale)
    for name, payload in payloads.items():
        requests.append(dict(id='control_'+name, sign=name, prompt='forecast', schema='flat',
            request=make_request(FINAL_RULES, payload, bound_forecasts(payload).model_json_schema())))
    opening = Decimal(read(OLD/'summary.json')['accounted_usd'])
    plan = dict(version='samsung_abstention_diagnostic_v1', execution_enabled=True,
        case_id='MAPS-V2-20251103-005930', untouched_holdout=False, diagnostic_only=True,
        cases=dict(eligible_packets=1, company_date_packets=1), max_requests=len(requests),
        design='B/C x current/forecast prompt x condensed/restored measurements, then 5 synthetic controls; fixed before outputs',
        primary_question='Can existing observations support conditional estimates without new external data?',
        acceptance='Compare effects, not correctness on the known Samsung outcome. Missing base/scale/evidence must abstain; signed controls must respond.',
        generation=dict(model_snapshot=PRICING_4O['model'], temperature=0, seed=20260929, retries=0,
            initial_token_limit=3000, final_token_limit=3000,
            monetary_budget=str(opening+len(requests)*reservation(3000, PRICING_4O))),
        opening_accounted_usd=str(opening), previous_ledger=ref(OLD/'summary.json'),
        source_predictions=ref(OLD/'predictions.json'), reused_analysis_payloads=2,
        reused_model_responses=0, source_code=[ref(ROOT/p) for p in ('domain_reasoning.py',
            'scripts/diagnose_abstention.py','scripts/diagnose_direction_collapse.py')],
        request_sha256={r['id']:c.sha(r['request']) for r in requests})
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    save(output/'requests.json', requests)
    save(output/'compression_audit.json', losses)
    print(c.canonical(dict(prepared=len(requests),output=str(output))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--execute',action='store_true')
    args = parser.parse_args()
    execute(args.output) if args.execute else prepare(args.output)
