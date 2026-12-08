"""Audit two fresh, frozen-version diagnostic repetitions without selecting a winner."""
import argparse
from collections import Counter
from decimal import Decimal
from pathlib import Path
import shutil

from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import ref
from scripts.summarize_counter_condition_smoke import summarize


def main(first, second, output, prior_summary=None):
    folders = [first, second]
    plans = [read(folder/'plan.json') for folder in folders]
    for key in ('code', 'generation', 'execution_order', 'diagnostic_case_ids',
                'original_input_manifest', 'pricing', 'forecast_policy', 'semantic_policy'):
        left, right = plans[0][key], plans[1][key]
        if key == 'generation':
            left = {k:v for k,v in left.items() if k != 'monetary_budget'}
            right = {k:v for k,v in right.items() if k != 'monetary_budget'}
        if left != right:
            raise ValueError('Repetition contract drift: '+key)
    summaries = [read(folder/'summary.json') for folder in folders]
    if (plans[1]['previous_ledger'] != ref(first/'summary.json') or
            summaries[1]['opening_accounted_usd'] != summaries[0]['accounted_usd']):
        raise ValueError('Broken actual-spend ledger chain')
    audits = []
    for i, folder in enumerate(folders, 1):
        destination = output.with_name(output.stem+f'_run{i}.json')
        summarize(folder, destination)
        audits.append(read(destination))
    runs = [read(folder/'predictions.json') for folder in folders]
    indexes = [{(r['case_id'],r['condition']):r for r in rows} for rows in runs]
    old = {(r['case_id'],r['condition']):r for r in read(
        ROOT/'benchmarks/runs/counter_condition_full40_live_20261020_v1/predictions.json')}
    if indexes[0].keys() != indexes[1].keys():
        raise ValueError('Different cohorts')
    periods, request_pairs, disclosures = [], [], []
    for identity, a in indexes[0].items():
        b = indexes[1][identity]
        for h in ('1','7','30'):
            periods.append(dict(case_id=identity[0],condition=identity[1],horizon=h,
                baseline=old[identity]['predictions'][h],
                first=a['predictions'][h],second=b['predictions'][h]))
        calls = {c['phase']:c for c in b['calls']}
        for call in a['calls']:
            other = calls.get(call['phase'])
            if other:
                request_pairs.append(dict(case_id=identity[0],condition=identity[1],phase=call['phase'],
                    identical_request=call['request_sha256']==other['request_sha256'],
                    identical_response=call['response']['content']==other['response']['content']))
        for repetition, result in enumerate((a,b),1):
            for h,row in result['report']['forecasts'].items():
                if row:
                    roles=[r for r in row['evidence_roles'] if r['reason'].startswith('코드 제공 해석')]
                    if roles:
                        disclosures.append(dict(repetition=repetition,case_id=identity[0],
                            condition=identity[1],horizon=h,roles=roles))
    common = [p for p in periods if p['first']['reason']==p['second']['reason']=='valid']
    preserved = [p for p in periods if p['baseline']['reason']=='valid']
    cost = sum(Decimal(s['known_usage_cost_usd']) for s in summaries)
    calls = sum(s['actual_api_calls'] for s in summaries)
    prior = read(prior_summary) if prior_summary else {}
    if prior and plans[0]['previous_ledger'] != prior['latest_ledger']:
        raise ValueError('Earlier diagnostic spend does not connect to this pair')
    turn_calls = prior.get('turn_actual_api_calls',prior.get('new_actual_api_calls',0))+calls
    turn_cost = Decimal(prior.get('turn_known_usage_cost_usd',prior.get('new_known_usage_cost_usd','0')))+cost
    value = dict(
        scope='Two exposed three-case A/B/C output-contract repetitions; not an untouched predictive evaluation.',
        policy=plans[0]['forecast_policy'], sources=[ref(f/'predictions.json') for f in folders],
        audits=audits, periods=periods, request_pairs=request_pairs, code_supplied_role_explanations=disclosures,
        baseline_valid=len(preserved),
        baseline_valid_preserved=[sum(p[k]['reason']=='valid' for p in preserved) for k in ('first','second')],
        final_status=[dict(Counter(p[k]['reason'] for p in periods)) for k in ('first','second')],
        common_valid_periods=len(common),
        direction_changes=sum(p['first']['prediction']!=p['second']['prediction'] for p in common),
        numerical_return_changes=sum(p['first']['expected_return_pct']!=p['second']['expected_return_pct'] for p in common),
        stable_automatic_output=(len(common)==27 and all(p[k]['reason']=='valid' for p in preserved for k in ('first','second'))),
        new_actual_api_calls=calls, new_known_usage_cost_usd=str(cost),
        prior_diagnostic_summary=ref(prior_summary) if prior_summary else None,
        turn_actual_api_calls=turn_calls,turn_known_usage_cost_usd=str(turn_cost),
        day_actual_api_calls=1373+turn_calls, day_known_usage_cost_usd=str(Decimal('40.4536725')+turn_cost),
        latest_ledger=ref(second/'summary.json'), latest_accounted_usd=summaries[1]['accounted_usd'],
        api_response_reuse=0,human_reviews=0,calibration_fitted=False,
        limit='Automatic acceptance and code-provided wording do not certify all prose or specialist forecasting superiority.')
    save(output,value)
    for folder in folders:
        shutil.copy2(__file__,folder/'source_code/scripts'/Path(__file__).name)
    print({k:value[k] for k in ('final_status','baseline_valid_preserved','direction_changes',
        'numerical_return_changes','stable_automatic_output','new_actual_api_calls','new_known_usage_cost_usd')})


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--first',type=Path,required=True)
    parser.add_argument('--second',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--prior-summary',type=Path)
    args=parser.parse_args()
    main(args.first.resolve(),args.second.resolve(),args.output.resolve(),
         args.prior_summary.resolve() if args.prior_summary else None)
