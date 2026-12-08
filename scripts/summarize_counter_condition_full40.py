"""Supplement the unchanged full40 comparison with v10 and repair provenance."""
import argparse
from collections import Counter
from decimal import Decimal
from pathlib import Path
import shutil

from scripts.compare_latest_full40 import numerical_rows, paired_rows, table
from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import ref
from benchmarks.magnitude_calibration import actual_return


def summarize(folder, output):
    previous=ROOT/'benchmarks/runs/latest_full40_live_20261020_v1'
    rows=read(folder/'predictions.json');old=read(previous/'predictions.json')
    audit=read(folder/'latest_audit.json')
    cases=read(ROOT/read(folder/'plan.json')['gold']['path'])['cases']
    identity=lambda xs:{(r['case_id'],r['condition'],r['original_input_sha256'],
                         r['effective_source_sha256']) for r in xs}
    if identity(rows)!=identity(old):raise ValueError('Prior full40 input identity differs')
    paired=paired_rows(numerical_rows(cases,old),numerical_rows(cases,rows))
    constrained=[];accepted=0;initial_failures=Counter()
    for r in rows:
        patch=r.get('report',{}).get('semantic_repair') or {}
        accepted+=len(patch.get('accepted_horizons',[]))
        for h,errors in patch.get('initial_errors',{}).items():
            initial_failures[h]+=1
        for h,choices in patch.get('constrained_counter_options',{}).items():
            if h in patch['accepted_horizons']:
                forecast=r['report']['forecasts'][h]
                if forecast['counter_condition'] not in choices:
                    raise ValueError('Adopted constrained counter not among schema choices')
                constrained.append(dict(case_id=r['case_id'],condition=r['condition'],horizon=h[1:],
                    text=forecast['counter_condition'],source='code_options_selected_by_model'))
    common_BC=[]
    indexed={(r['case_id'],r['condition'],r['horizon']):r
             for r in numerical_rows(cases,rows)}
    for r in indexed.values():
        if r['condition'] not in ('generic_panel','specialist_panel'):continue
        if all(indexed[r['case_id'],cond,r['horizon']]['raw']['reason']=='valid'
               for cond in ('generic_panel','specialist_panel')):
            common_BC.append(r)
    runs=[ROOT/'benchmarks/runs/counter_condition_smoke_live_20261020_v1',
          ROOT/'benchmarks/runs/counter_condition_smoke_live_20261020_v2',folder]
    ledgers=[read(p/'summary.json') for p in runs]
    for before,after in zip(ledgers,ledgers[1:]):
        if Decimal(before['accounted_usd'])!=Decimal(after['opening_accounted_usd']):
            raise ValueError('Current-turn ledger chain broken')
    calls=sum(x['actual_api_calls'] for x in ledgers)
    cost=sum(Decimal(x['known_usage_cost_usd']) for x in ledgers)
    value=dict(policy=read(folder/'plan.json')['forecast_policy'],
        run=ref(folder/'summary.json'),comparison=ref(folder/'latest_comparison.json'),
        audit=ref(folder/'latest_audit.json'),script=ref(Path(__file__).resolve()),
        previous_v10=ref(previous/'predictions.json'),
        versus_v10=table(paired,['old_raw','new_raw']),
        versus_v10_common_valid=table([r for r in paired if r['old_raw']['reason']==r['new_raw']['reason']=='valid'],
                                      ['old_raw','new_raw']),
        new_BC_common_valid=table(common_BC,['raw']),
        descriptive_constant_direction_baselines={h:{
            'n':len(cases),'always_up_hits':sum(actual_return(c,h)>0 for c in cases),
            'always_non_up_hits':sum(actual_return(c,h)<=0 for c in cases),
            'scope':'Post-run descriptive class-imbalance diagnostic, not a new primary test'}
            for h in ('1','7','30')},
        accepted_repair_periods=accepted,initial_semantic_failed_periods=dict(initial_failures),
        accepted_code_provided_counters=constrained,
        code_normalizations=audit['explanation_normalizations'],
        current_turn=dict(actual_api_calls=calls,known_usage_cost_usd=str(cost),
            runs=[ref(p/'summary.json') for p in runs],
            reuse=0,retries=0,unknown_cost_requests=sum(x['unknown_cost_requests'] for x in ledgers)),
        day_20261020=dict(actual_api_calls=764+calls,known_usage_cost_usd=str(Decimal('21.7675175')+cost),
            prior_day_record=ref(ROOT/'docs/results/reference_role_contract_fix_20261020.json')),
        final_accounted_usd=ledgers[-1]['accounted_usd'],human_reviews=0,untouched_holdout=False,
        caveat='Constrained counter wording is code supplied, not independent model reasoning. Raw predictions and calibration remain separate. All labels were previously exposed.')
    save(output,value)
    target=folder/'source_code/scripts'/Path(__file__).name
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():raise ValueError('Do not overwrite archived source')
    shutil.copy2(__file__,target)
    print(dict(current_turn=value['current_turn'],day=value['day_20261020'],
               constrained_counter_periods=len(constrained),accepted_repair_periods=accepted))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    summarize(args.run.resolve(),args.output.resolve())
