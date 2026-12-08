"""One-shot paired B/C volatility wording swap; all observed facts stay fixed."""
import argparse
from copy import deepcopy
from pathlib import Path

from benchmarks import contribution as c
from benchmarks.request_runner import PRICING_4O, reservation
from scripts.diagnose_direction_collapse import execute
from scripts.prepare_historical_development import ROOT,read,save,sha_file
from scripts.release_retrospective_gold import ref
from scripts.run_retrospective_evaluation import ledger_opening

BASE=ROOT/'benchmarks/runs/samsung_consensus_rsi_repair_20261020_v3'


def prepare(output):
    rows={r['condition']:r for r in read(BASE/'predictions.json')}
    requests={k:next(x['request'] for x in rows[k]['calls'] if x['phase']=='final')
              for k in ('generic_panel','specialist_panel')}
    payloads={k:c.decode_json(v['messages'][1]['content']) for k,v in requests.items()}
    fields=('impact_channel','counter_condition','uncertainty')
    for p in payloads.values():
        assert p['basis']['market:2']['evidence_ids']==['market:indicator:005930:Volatility_20D@0']
    assert payloads['generic_panel']['basis']['market:2']['observations']==payloads['specialist_panel']['basis']['market:2']['observations']
    controls=[]
    for condition, donor in (('generic_panel','specialist_panel'),('specialist_panel','generic_panel')):
        for swapped in (False,True):
            request=deepcopy(requests[condition]);data=deepcopy(payloads[condition])
            if swapped:
                data['basis']['market:2'].update({k:payloads[donor]['basis']['market:2'][k] for k in fields})
                request['messages'][1]['content']=c.canonical(data)
            controls.append(dict(id=f'{condition}_swap{int(swapped)}',sign='unknown_real',prompt='same_old_system',
                schema='same_signed_scalar',request=request))
    opening=ledger_opening(BASE/'summary.json')
    plan=dict(version='volatility_wording_swap_v1',execution_enabled=True,max_requests=4,
        cases=dict(eligible_packets=1,company_date_packets=1),opening_accounted_usd=str(opening),
        generation=dict(model_snapshot=PRICING_4O['model'],temperature=0,seed=20260929,retries=0,
            initial_token_limit=3000,final_token_limit=3000,monetary_budget=str(opening+4*reservation(3000,PRICING_4O))),
        scope='B/C original final inputs, with/without only market:2 interpretation swap; one sample per cell, exposed case.',
        changed_fields=list(fields),gold_loaded=False,human_reviews=0,reused_analysis_payloads=2,reused_model_responses=0,
        frozen_refs=[ref(BASE/p) for p in ('predictions.json','summary.json','audit.json')],
        source_code_sha256={p:sha_file(ROOT/p) for p in ('scripts/check_volatility_priority.py','scripts/diagnose_direction_collapse.py','benchmarks/request_runner.py')},
        request_sha256={r['id']:c.sha(r['request']) for r in controls},
        acceptance='No preferred sign, no semantic repair, no retry until correct. Inspect initial response sensitivity only.')
    output.mkdir(parents=True,exist_ok=False);save(output/'plan.json',plan);save(output/'requests.json',controls)
    print(c.canonical(dict(output=str(output),opening=str(opening),calls=4)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--execute',action='store_true')
    args=parser.parse_args()
    execute(args.output) if args.execute else prepare(args.output)
