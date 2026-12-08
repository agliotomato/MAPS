"""Audit the fresh counter-condition smoke and its predeclared full40 gate."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
import shutil

from domain_reasoning import normalize_forecasts
from scripts.compare_latest_full40 import audit_run, numerical_rows, paired_rows, table
from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import ref
from benchmarks.contribution import decode_json


def summarize(folder, output):
    audit=audit_run(folder,allow_diagnostic=True)
    current=read(folder/'predictions.json')
    previous=ROOT/'benchmarks/runs/reference_role_smoke_live_20261020_v2'
    old=read(previous/'predictions.json')
    identity=lambda rows:{(r['case_id'],r['condition'],r['original_input_sha256'],
                           r['effective_source_sha256']) for r in rows}
    if identity(old)!=identity(current):raise ValueError('Different diagnostic inputs')
    index={(r['case_id'],r['condition']):r for r in old}
    preserved=[];periods=[];initial_valid=accepted=0
    for result in current:
        initial=next(c for c in result['calls'] if c['phase']=='final')
        payload=decode_json(initial['request']['messages'][1]['content'])
        raw=decode_json(initial['response']['content'])
        first,errors=normalize_forecasts(deepcopy(raw),payload)
        initial_valid+=3-len(errors)
        repair=result['report'].get('semantic_repair')
        accepted+=len(repair['accepted_horizons']) if repair else 0
        for h,pred in result['predictions'].items():
            before=index[result['case_id'],result['condition']]['predictions'][h]
            final=result['report']['forecasts']['d'+h]
            if final:
                scale=payload['context']['magnitude_reference'][h]['std_return_pct']
                multiple=raw['d'+h]['scale_multiple']
                number=None if multiple is None else round(scale*multiple,4)
                if final['expected_return_pct']!=number or final['scale_multiple']!=multiple:
                    raise ValueError('Repair changed a numeric prediction')
                if str(h) not in errors and final!=getattr(first,'d'+h).model_dump():
                    raise ValueError('Repair changed an initially valid period')
            entry=dict(case_id=result['case_id'],condition=result['condition'],horizon=h,
                previous_prediction=before,new_prediction=pred,
                initial_counter=raw['d'+h]['counter_condition'],
                final_counter=final['counter_condition'] if final else None,
                errors=result['report']['forecast_errors'].get(h,[]))
            periods.append(entry)
            if before['reason']=='valid':preserved.append(entry)
    status=Counter(r['new_prediction']['reason'] for r in periods)
    gate=len(periods)==27 and status['valid']==27 and all(
        r['new_prediction']['reason']=='valid' for r in preserved)
    cases=read(folder/'development_labels.json')['cases']
    pairs=paired_rows(numerical_rows(cases,old),numerical_rows(cases,current))
    value=dict(scope='Exposed three-case fresh output-contract smoke; no superiority claim',
        policy=read(folder/'plan.json')['forecast_policy'],gate_passed=gate,
        gate_rule='All 27 periods valid, including both Nov21 SK one-day B/C and every previously valid period; numeric/reference invariants and wire/receipt audit pass.',
        audit=audit,previous=ref(previous/'predictions.json'),current=ref(folder/'predictions.json'),
        source=ref(Path(__file__).resolve()),initial_valid_periods=initial_valid,
        accepted_repaired_periods=accepted,final_status=dict(status),
        previous_valid_periods=len(preserved),
        previous_valid_still_valid=sum(r['new_prediction']['reason']=='valid' for r in preserved),
        previous_valid_direction_changes=sum(r['previous_prediction']['prediction']!=r['new_prediction']['prediction']
                                             for r in preserved),
        comparison=table(pairs,['old_raw','new_raw']),
        common_valid_comparison=table([r for r in pairs if r['old_raw']['reason']==r['new_raw']['reason']=='valid'],
                                     ['old_raw','new_raw']),periods=periods,
        numeric_predictions_changed_by_repair=0,initial_valid_periods_changed_by_repair=0,
        human_reviews=0,api_response_reuse=0,calibration_fitted=False)
    save(output,value)
    target=folder/'source_code/scripts'/Path(__file__).name
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():raise ValueError('Do not overwrite archived analysis source')
    shutil.copy2(__file__,target)
    print({k:value[k] for k in ('gate_passed','initial_valid_periods','accepted_repaired_periods',
                               'final_status','previous_valid_still_valid','previous_valid_direction_changes')})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    summarize(args.run.resolve(),args.output.resolve())
