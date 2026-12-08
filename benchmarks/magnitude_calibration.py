"""Frozen, chronological, sign-preserving magnitude calibration. No model calls.

This is a separate offline candidate: raw LLM reports keep their original
std * scale_multiple contract. Calibration is not a new model explanation.
"""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime
from fractions import Fraction
import math
from pathlib import Path
import shutil

from benchmarks.score_forecasts import align, metrics, return_metrics
from scripts.prepare_historical_development import ROOT, read, save
from scripts.release_retrospective_gold import ref
from scripts.run_retrospective_evaluation import check_ref, ledger_opening

PROTOCOL = ROOT / 'benchmarks/magnitude_calibration_protocol_v1.json'
FULL = ROOT / 'benchmarks/runs/retrospective_full40_live_20261019_v3'
LATEST = ROOT / 'benchmarks/runs/observation_roles_three_cases_20261020_v5'
GOLD = ROOT / 'outputs/retrospective_gold_20261019_v1/labels.json'


def timestamp(value):
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError('Cutoff must have a timezone')
    return result


def actual_return(case, horizon):
    value = case['targets'][horizon]['price_return']
    return 100 * float(Fraction(int(value['numerator']), int(value['denominator'])))


def training_rows(cases, results, cutoff, protocol, horizon):
    """Filter dates/maturity before accessing target values; complete paired cases."""
    before = timestamp(cutoff)
    indexed = {(r['case_id'], r['condition']): r for r in results}
    if len(indexed) != len(results):
        raise ValueError('Duplicate result')
    rows = []
    for case in cases:
        available = case['targets'][horizon]['session'] + 'T15:30:00+09:00'
        if (case['as_of'][:10] in protocol['quarantined_dates'] or
                timestamp(case['as_of']) >= before or timestamp(available) >= before):
            continue
        forecasts = [indexed.get((case['id'], condition), {}).get('predictions', {}).get(horizon)
                     for condition in protocol['conditions']]
        if any(not row or row['reason'] != 'valid' for row in forecasts):
            continue
        for condition, row in zip(protocol['conditions'], forecasts):
            return_metrics([actual_return(case, horizon)], [row])
            rows.append(dict(case_id=case['id'], as_of=case['as_of'], condition=condition,
                horizon=horizon, label_available_at=available,
                raw=row['expected_return_pct'], actual=actual_return(case, horizon)))
    return rows


def fit_factor(rows, cutoff, protocol):
    """Exact bounded least-absolute-error slope via weighted median, no search."""
    lower, upper = protocol['fit']['factor_bounds']
    if not 0 < lower <= 1 <= upper or not all(math.isfinite(x) for x in (lower, upper)):
        raise ValueError('Invalid sign-preserving factor bounds')
    before = timestamp(cutoff)
    identities = set()
    for row in rows:
        identity = row['case_id'], row['condition'], row['horizon']
        if identity in identities:
            raise ValueError('Duplicate training row')
        identities.add(identity)
        if (timestamp(row['as_of']) >= before or timestamp(row['label_available_at']) >= before
                or row['as_of'][:10] in protocol['quarantined_dates']):
            raise ValueError('Future, immature or quarantined training label')
        if any(type(row[k]) not in (int, float) or not math.isfinite(row[k]) or row[k] < -100
               for k in ('raw', 'actual')):
            raise ValueError('Invalid training return')
    informative = [r for r in rows if r['raw'] != 0]
    cases = {r['case_id'] for r in informative}
    dates = {r['as_of'] for r in informative}
    factor, status, interval = 1.0, 'identity_insufficient_training', None
    if len(cases) >= protocol['fit']['min_cases'] and len(dates) >= protocol['fit']['min_dates']:
        points = sorted((r['actual'] / r['raw'], abs(r['raw'])) for r in informative)
        total, running = math.fsum(w for _, w in points), 0.0
        for i, (ratio, weight) in enumerate(points):
            running += weight
            if running >= total / 2 or math.isclose(running, total / 2, rel_tol=1e-12):
                end = points[i + 1][0] if i + 1 < len(points) and math.isclose(
                    running, total / 2, rel_tol=1e-12) else ratio
                interval = [ratio, end]
                factor = max(lower, min(upper, max(ratio, min(end, 1.0))))
                break
        status = 'fitted'
    return dict(factor=factor, status=status, cutoff=cutoff, unconstrained_optimum_interval=interval,
        at_bound=factor in (lower, upper), informative_case_n=len(cases), date_n=len(dates),
        row_n=len(rows), latest_label_available_at=max((r['label_available_at'] for r in rows), default=None),
        training_mae_raw=sum(abs(r['raw'] - r['actual']) for r in rows) / len(rows) if rows else None,
        training_mae_unrounded_calibrated=sum(abs(factor*r['raw'] - r['actual']) for r in rows) / len(rows) if rows else None,
        training_rows=rows)


def calibrate_row(row, factor):
    """Never turn invalid/abstained into a number or erase a nonzero sign."""
    if type(factor) not in (int, float) or not math.isfinite(factor) or factor <= 0:
        raise ValueError('Factor must be finite and positive')
    return_metrics([0.0], [row])
    result = deepcopy(row)
    if row['reason'] == 'valid':
        raw = row['expected_return_pct']
        value = raw * factor
        if not math.isfinite(value):
            raise ValueError('Calibrated return overflow')
        value = round(max(-100.0, value), 4)
        if raw != 0 and value == 0:
            value = math.copysign(0.0001, raw)
        result['expected_return_pct'] = value
    return_metrics([0.0], [result])
    return result


def fit_models(cases, results, protocol):
    cutoffs = [protocol['evaluation_start']] + [c['as_of'] for c in cases if c['id'] in protocol['regression_ids']]
    return {cutoff: {h: fit_factor(training_rows(cases, results, cutoff, protocol, h), cutoff, protocol)
                    for h in protocol['horizons']} for cutoff in sorted(set(cutoffs))}


def summarize(rows):
    gold = [r['actual'] for r in rows]
    result = {key: dict(direction=metrics(['UP' if x > 0 else 'NON_UP' for x in gold], [r[key] for r in rows]),
                       magnitude=return_metrics(gold, [r[key] for r in rows]))
              for key in ('raw', 'calibrated')}
    result.update(zero_return_mae=sum(abs(x) for x in gold)/len(gold) if gold else None,
        direction_changed_n=sum(r['raw']['prediction'] != r['calibrated']['prediction'] for r in rows),
        reason_changed_n=sum(r['raw']['reason'] != r['calibrated']['reason'] for r in rows))
    return result


def evaluate(cases, results, latest, models, protocol):
    indexed = {c['id']: c for c in cases}
    all_rows, summaries = {}, {}
    selected = [c['id'] for c in cases if timestamp(c['as_of']) >= timestamp(protocol['evaluation_start'])]
    for scope, inputs, ids in [('time_split', results, selected), ('diagnostic_regression', latest, protocol['regression_ids'])]:
        rows = []
        for result in inputs:
            if result['case_id'] not in ids:
                continue
            case = indexed[result['case_id']]
            cutoff = protocol['evaluation_start'] if scope == 'time_split' else case['as_of']
            for h in protocol['horizons']:
                model, raw = models[cutoff][h], result['predictions'][h]
                adjusted = calibrate_row(raw, model['factor'])
                forecast = result['report']['forecasts'].get('d'+h)
                rows.append(dict(case_id=case['id'], as_of=case['as_of'], condition=result['condition'], horizon=h,
                    source_policy=result['report']['forecast_policy'], original_input_sha256=case['input_sha256'],
                    fit_cutoff=cutoff, factor=model['factor'], fit_status=model['status'], actual=actual_return(case, h),
                    raw=deepcopy(raw), calibrated=adjusted,
                    raw_scale_multiple=forecast.get('scale_multiple') if forecast else None,
                    transformed_model_multiple=forecast['scale_multiple']*model['factor'] if forecast and forecast.get('scale_multiple') is not None else None))
        all_rows[scope] = rows
        summaries[scope] = {condition: {h: summarize([r for r in rows if r['condition'] == condition and
            (h == 'all' or r['horizon'] == h)]) for h in protocol['horizons'] + ['all']}
            for condition in sorted({r['condition'] for r in rows})}
    date_blocks = [{"date": day, "condition": condition,
                    **summarize([r for r in all_rows['time_split'] if r['as_of'][:10] == day and r['condition'] == condition])}
                   for day in sorted({r['as_of'][:10] for r in all_rows['time_split']}) for condition in protocol['conditions']]
    distributions = {condition: {h: dict(Counter(str(r['report']['forecasts']['d'+h]['scale_multiple'])
        for r in results if r['condition'] == condition)) for h in protocol['horizons']} for condition in protocol['conditions']}
    primary = summaries['time_split']['specialist_panel']['7']
    return dict(summaries=summaries, rows=all_rows, evaluation_case_ids=selected, date_blocks=date_blocks,
        raw_full40_multiple_distributions=distributions,
        primary_mae_delta=primary['calibrated']['magnitude']['mae_percentage_points'] - primary['raw']['magnitude']['mae_percentage_points'],
        production_enabled=False, inference_calls=0, new_cost_usd='0',
        reused_prediction_workflows=len(results)+len(latest), reused_api_calls=0,
        untouched_holdout=False, historical_vintages_verified=False,
        interpretation='Positive deterministic scaling preserves direction by construction, not improved reasoning. Time-split reuse of exposed historical predictions, not new live model generation. Latest3 transfer uses older-policy training; not validation of the new policy on 40 cases.')


def prepare(output):
    protocol = read(PROTOCOL)
    cases = read(GOLD)['cases']
    # Only identifiers/date metadata enter the frozen partition, never target returns.
    partition = {h: {role: [] for role in ('train', 'purged_immature', 'quarantined', 'evaluation')}
                 for h in protocol['horizons']}
    for case in cases:
        for h in protocol['horizons']:
            role = ('quarantined' if case['as_of'][:10] in protocol['quarantined_dates'] else
                    'evaluation' if timestamp(case['as_of']) >= timestamp(protocol['evaluation_start']) else
                    'purged_immature' if timestamp(case['targets'][h]['session']+'T15:30:00+09:00') >= timestamp(protocol['evaluation_start']) else 'train')
            partition[h][role].append(case['id'])
    code = [Path(__file__), ROOT/'tests/test_magnitude_calibration.py', ROOT/'benchmarks/score_forecasts.py',
            ROOT/'benchmarks/price_labels.py', ROOT/'scripts/prepare_historical_development.py',
            ROOT/'scripts/release_retrospective_gold.py', ROOT/'scripts/run_retrospective_evaluation.py']
    plan = dict(version=protocol['version'], protocol=ref(PROTOCOL), full=ref(FULL/'predictions.json'),
        full_plan=ref(FULL/'plan.json'), latest=ref(LATEST/'predictions.json'), latest_plan=ref(LATEST/'plan.json'),
        gold=ref(GOLD), ledger=ref(LATEST/'summary.json'), code=[ref(p) for p in code], partition=partition,
        opening_accounted_usd=str(ledger_opening(LATEST/'summary.json')),
        status='protocol_and_partitions_frozen_before_fit', production_enabled=False)
    output.mkdir(parents=True, exist_ok=False)
    save(output/'plan.json', plan)
    for source in plan['code']+[plan['protocol']]:
        dest = output/'source_code'/source['path']
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(check_ref(source), dest)
    return {h: {k: len(v) for k, v in groups.items()} for h, groups in partition.items()}


def inputs(output):
    plan = read(output/'plan.json')
    for source in plan['code'] + [plan[k] for k in ('protocol','full','full_plan','latest','latest_plan','gold','ledger')]:
        check_ref(source)
    protocol, cases = read(check_ref(plan['protocol'])), read(check_ref(plan['gold']))['cases']
    results, latest = read(check_ref(plan['full'])), read(check_ref(plan['latest']))
    align(cases, results, protocol['conditions'])
    # Keep the audited gold cohort intact. align permits missing rows; we require
    # exactly the declared regression pairs below, without rewriting gold audits.
    align(cases, latest, ['generic_panel', 'specialist_panel'])
    if {(r['case_id'], r['condition']) for r in latest} != {
            (cid, condition) for cid in protocol['regression_ids'] for condition in ('generic_panel','specialist_panel')}:
        raise ValueError('Unexpected regression pairs')
    if len(results) != len(cases)*len(protocol['conditions']) or len(latest) != len(protocol['regression_ids'])*2:
        raise ValueError('Incomplete input workflows')
    for rows in (results, latest):
        for result in rows:
            for h, row in result['predictions'].items():
                if row['reason'] == 'valid':
                    forecast = result['report']['forecasts']['d'+h]
                    std = result['report']['context']['magnitude_reference'][h]['std_return_pct']
                    if row['expected_return_pct'] != round(std*forecast['scale_multiple'], 4):
                        raise ValueError('Raw return differs from frozen scale arithmetic')
    return plan, protocol, cases, results, latest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--phase', choices=['prepare','fit','evaluate','audit'], required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if args.phase == 'prepare':
        print(prepare(output))
        return
    plan, protocol, cases, results, latest = inputs(output)
    if args.phase == 'fit':
        models = fit_models(cases, results, protocol)
        save(output/'models.json', models)
        save(output/'fit_receipt.json', dict(plan=ref(output/'plan.json'), models=ref(output/'models.json'),
             status='all_time_split_and_regression_models_frozen_before_evaluation', inference_calls=0, cost_usd='0'))
        print({cutoff: {h: (m['factor'], m['informative_case_n']) for h, m in hs.items()} for cutoff, hs in models.items()})
        return
    receipt = read(output/'fit_receipt.json')
    check_ref(receipt['plan'])
    models = read(check_ref(receipt['models']))
    if models != fit_models(cases, results, protocol):
        raise ValueError('Frozen models differ from training-only reconstruction')
    report = evaluate(cases, results, latest, models, protocol)
    report.update(plan=ref(output/'plan.json'), models=receipt['models'],
                  accounted_usd=plan['opening_accounted_usd'])
    if args.phase == 'evaluate':
        save(output/'evaluation.json', report)
    elif report != read(output/'evaluation.json'):
        raise ValueError('Evaluation differs from exact reconstruction')
    print(dict(phase=args.phase, primary_mae_delta=report['primary_mae_delta'],
               evaluation_n=len(report['evaluation_case_ids']), inference_calls=0, cost_usd='0'))


if __name__ == '__main__':
    main()
