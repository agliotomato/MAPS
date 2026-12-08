"""Offline MAPS direction metrics for already validated, normalized final outputs.

Adapted from All_Agent benchmarks/score.py and domestic/score_forecasts.py.
Optional primary date-block statistics; no inference, price labeling or raw-response validation.
See docs/EVALUATION_SCORING.md for the frozen reference and result contract.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import random
import re

HORIZONS = ('1', '7', '30')
CLASSES = ('UP', 'NON_UP')
LABELS = (*CLASSES, 'INVALID')
INVALID_REASONS = ('abstained', 'generation_failed', 'malformed_report',
                   'validation_failed', 'missing_response', 'generation_or_validation_failed')
PROTOCOL = Path(__file__).with_name('contribution_protocol_v2.json')
PAIRED_METRICS = ('mcc_all', 'accuracy_all', 'coverage')


def metrics(golds, rows):
    """All rows count equally; undefined values are None (JSON null / display NA)."""
    if len(golds) != len(rows) or any(g not in CLASSES for g in golds):
        raise ValueError('Expected matching gold/row lengths and UP/NON_UP gold labels')
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Expected normalized prediction objects')
        prediction, reason = row.get('prediction'), row.get('reason')
        if not ((prediction in CLASSES and reason == 'valid') or
                (prediction == 'INVALID' and reason in INVALID_REASONS)):
            raise ValueError('Invalid prediction or inconsistent final reason')
    preds = [row['prediction'] for row in rows]
    n = len(golds)
    g, p = Counter(golds), Counter(preds)
    reasons = Counter(row['reason'] for row in rows)
    confusion = Counter(zip(golds, preds))
    correct = sum(confusion[label, label] for label in CLASSES)
    valid = reasons['valid']
    na_reasons = []
    if not n:
        na_reasons.append('no_cases')
    else:
        if p['INVALID'] == n:
            na_reasons.append('all_invalid')
        elif len(p) == 1:
            na_reasons.append('constant_prediction')
        if len(g) == 1:
            na_reasons.append('single_gold_class')
    denominator_squared = (n*n - sum(v*v for v in g.values())) * (n*n - sum(v*v for v in p.values()))
    mcc = ((correct*n - sum(g[k]*p[k] for k in LABELS)) / math.sqrt(denominator_squared)
           if denominator_squared else None)
    return dict(n=n, correct_n=correct, valid_n=valid,
        mcc_all=mcc, mcc_na_reasons=na_reasons,
        accuracy_all=correct/n if n else None,
        accuracy_valid=correct/valid if valid else None,
        coverage=valid/n if n else None,
        abstention_rate=reasons['abstained']/n if n else None,
        failure_rate=(n-valid-reasons['abstained'])/n if n else None,
        invalid_counts={k: reasons[k] for k in INVALID_REASONS},
        invalid_rates={k: reasons[k]/n if n else None for k in INVALID_REASONS},
        gold_counts={k: g[k] for k in CLASSES},
        prediction_counts={k: p[k] for k in LABELS},
        confusion={actual: {pred: confusion[actual, pred] for pred in LABELS} for actual in LABELS})


def failure_summary(results):
    """Count period failures separately from valid abstentions and full-flow failures."""
    counts = {h: Counter() for h in HORIZONS}
    full, partial, details = 0, 0, []
    for result in results:
        rows = result['predictions']
        if set(rows) != set(HORIZONS):
            raise ValueError('Failure tally needs all three normalized horizons')
        metrics(['UP'] * len(HORIZONS), [rows[h] for h in HORIZONS])
        failed = [h for h in HORIZONS if rows[h]['reason'] not in ('valid', 'abstained')]
        full += len(failed) == len(HORIZONS)
        partial += 0 < len(failed) < len(HORIZONS)
        for h in HORIZONS:
            counts[h][rows[h]['reason']] += 1
        if failed:
            details.append(dict(case_id=result['case_id'], condition=result['condition'],
                scope='full' if len(failed) == len(HORIZONS) else 'partial', failed_horizons=failed,
                errors=result.get('final_validation', {}).get('errors', {}),
                failure=result.get('failure'), detail=result.get('failure_detail')))
    return dict(workflows=len(results), complete_workflows=len(results)-full-partial,
        fully_failed_workflows=full, partially_failed_workflows=partial, workflows_with_failures=full+partial,
        horizons={h:dict(n=len(results), valid_n=count['valid'], abstained_n=count['abstained'],
            failed_n=len(results)-count['valid']-count['abstained'],
            failure_reasons={k:v for k,v in count.items() if k not in ('valid','abstained')})
            for h,count in counts.items()}, failure_details=details)


def return_metrics(golds_pct, rows):
    """Numeric errors on valid forecasts, always accompanied by full denominator coverage."""
    finite = lambda x: type(x) in (int, float) and math.isfinite(x)
    if len(golds_pct) != len(rows) or not all(finite(x) for x in golds_pct):
        raise ValueError('Expected aligned finite returns in percent')
    direction = metrics(['UP' if x > 0 else 'NON_UP' for x in golds_pct], rows)
    errors = []
    for gold, row in zip(golds_pct, rows):
        value = row.get('expected_return_pct')
        if row['reason'] == 'valid':
            if not finite(value) or value < -100 or (value > 0) != (row['prediction'] == 'UP'):
                raise ValueError('Invalid numerical forecast or direction mismatch')
            errors.append(value - gold)
        elif value is not None:
            raise ValueError('Invalid/abstained output cannot carry a return estimate')
    count = len(errors)
    return dict(n=len(rows), numeric_n=count, numeric_coverage=direction['coverage'],
                mae_percentage_points=sum(abs(e) for e in errors)/count if count else None,
                rmse_percentage_points=math.sqrt(sum(e*e for e in errors)/count) if count else None,
                error_scope='valid numerical forecasts only; missing forecasts are not zero returns')


def score_domain_run(cases, results, conditions):
    from domain_reasoning import VERSION
    if any(r.get('contract_version') != VERSION for r in results):
        raise ValueError('Use original-plan domain results, not legacy hypothesis outputs')
    aligned = align(cases, results, conditions)
    return {condition: {h: dict(
        direction=metrics([c['targets'][h]['gold'] for c in cases], [aligned[c['id'], condition][h] for c in cases]),
        magnitude=return_metrics([100 * float(Fraction(int(c['targets'][h]['price_return']['numerator']),
                                                       int(c['targets'][h]['price_return']['denominator']))) for c in cases],
                                 [aligned[c['id'], condition][h] for c in cases]))
        for h in HORIZONS} for condition in conditions}


def align(cases, results, conditions):
    """Join by frozen case and condition, never by position or surviving responses."""
    from benchmarks.price_labels import validate_cases
    validate_cases(cases)
    if (not conditions or any(not isinstance(c, str) or not c.strip() for c in conditions)
            or len(set(conditions)) != len(conditions)):
        raise ValueError('Freeze a nonempty, unique list of expected conditions')
    by_id, identities = {}, set()
    for case in cases:
        if not isinstance(case, dict) or not {'id', 'company_code', 'as_of', 'input_sha256', 'targets'} <= case.keys():
            raise ValueError('Incomplete frozen reference case')
        case_id = case['id']
        if not isinstance(case_id, str) or not case_id.strip() or case_id in by_id:
            raise ValueError('Empty or duplicate reference ID')
        if case['company_code'] not in ('005930', '000660'):
            raise ValueError('Reference company outside the agreed universe')
        as_of = datetime.fromisoformat(case['as_of'])
        if as_of.utcoffset() is None:
            raise ValueError('Reference cutoff must include a timezone')
        local = as_of.astimezone(timezone(timedelta(hours=9)))
        if (local.hour, local.minute, local.second, local.microsecond) != (9, 0, 0, 0):
            raise ValueError('Reference cutoff must be timezone-aware 09:00 KST')
        identity = case['company_code'], local.isoformat()
        if identity in identities:
            raise ValueError('Duplicate company/cutoff under different IDs')
        identities.add(identity)
        if not isinstance(case['input_sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', case['input_sha256']):
            raise ValueError('Expected canonical input SHA-256')
        targets = case['targets']
        if (not isinstance(targets, dict) or set(targets) != set(HORIZONS)
                or any(not isinstance(t, dict) or t.get('gold') not in CLASSES for t in targets.values())):
            raise ValueError('Every frozen case needs valid gold for 1/7/30 calendar days')
        by_id[case_id] = case
    aligned = {}
    for result in results:
        if not isinstance(result, dict) or not {'case_id', 'condition', 'original_input_sha256', 'failure', 'predictions'} <= result.keys():
            raise ValueError('Incomplete normalized result record')
        case_id, condition = result['case_id'], result['condition']
        if not isinstance(case_id, str) or not isinstance(condition, str):
            raise ValueError('Result IDs must be strings')
        key = case_id, condition
        if key in aligned or case_id not in by_id or condition not in conditions:
            raise ValueError('Duplicate, foreign case or unexpected condition')
        if result['original_input_sha256'] != by_id[case_id]['input_sha256']:
            raise ValueError('Result input hash differs from frozen reference')
        predictions = result['predictions']
        if not isinstance(predictions, dict) or set(predictions) != set(HORIZONS):
            raise ValueError('Normalized result must contain exactly 1/7/30 horizons')
        metrics([by_id[case_id]['targets'][h]['gold'] for h in HORIZONS],
                [predictions[h] for h in HORIZONS])  # Validate before aggregation.
        failure = result['failure']
        if failure is not None:
            if not isinstance(failure, str) or not failure.strip():
                raise ValueError('Failure must be null or a nonempty diagnostic string')
            if any(p['prediction'] != 'INVALID' or p['reason'] == 'abstained' for p in predictions.values()):
                raise ValueError('Failed workflow cannot contain valid or abstained outcomes')
        if 'final_validation' in result:
            validation = result['final_validation']
            failed = [h for h in HORIZONS if predictions[h]['reason'] not in ('valid', 'abstained')]
            status = 'failed' if len(failed) == len(HORIZONS) else 'partial_failure' if failed else 'complete'
            if (not isinstance(validation, dict) or validation.get('policy_version') != 'maps_final_response_v1'
                    or validation.get('status') != status or validation.get('failed_horizons') != failed
                    or not isinstance(validation.get('errors'), dict) or set(validation['errors']) != set(failed)
                    or any(not isinstance(issues, list) or not issues
                           or any(not isinstance(issue, str) or not issue.strip() for issue in issues)
                           for issues in validation['errors'].values())
                    or (failure is not None) != (status == 'failed')):
                raise ValueError('Final validation summary disagrees with normalized horizon outcomes')
        if condition == 'arima' and 'arima_audit' in result:
            # New ARIMA records must prove they predict the same endpoint as the gold.
            # A realized suspension/calendar revision cannot silently shift the scored target.
            case = by_id[case_id]
            for h in HORIZONS:
                if predictions[h]['reason'] != 'valid':
                    continue
                forecast = result.get('forecasts', {}).get(h, {})
                target = case['targets'][h]
                if (not case.get('base_session') or not target.get('nominal_date') or not target.get('session')
                        or forecast.get('base_session') != case['base_session']
                        or forecast.get('nominal_date') != target['nominal_date']
                        or forecast.get('target_session') != target['session']):
                    raise ValueError('ARIMA endpoint differs from frozen gold or date metadata is missing')
        aligned[key] = predictions
    for case_id in by_id:
        for condition in conditions:
            aligned.setdefault((case_id, condition), {
                h: dict(prediction='INVALID', reason='missing_response') for h in HORIZONS})
    return aligned


def circular_date_indices(n_dates, block, rng):
    """Uniform starts, circular consecutive dates, concatenate then trim; keep duplicates."""
    if not isinstance(block, int) or isinstance(block, bool) or not 1 <= block < n_dates:
        raise ValueError('Need more dates than the positive integer block length')
    indices = []
    while len(indices) < n_dates:
        start = rng.randrange(n_dates)
        indices.extend((start + offset) % n_dates for offset in range(block))
    return indices[:n_dates]


def delta_intervals(values, observed):
    """One undefined draw invalidates the interval; never discard or replace draws."""
    if not values:
        raise ValueError('Expected at least one bootstrap draw')
    undefined = sum(value is None for value in values)
    reasons = []
    if observed is None:
        reasons.append('full_sample_undefined')
    if undefined:
        reasons.append('undefined_replicate')
    ordered = sorted(values) if not reasons else []

    def percentile(q):
        position = (len(ordered) - 1) * q
        low, high = math.floor(position), math.ceil(position)
        return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

    return dict(observed=observed,
        ci_975=[percentile(.0125), percentile(.9875)] if ordered else None,
        ci_95=[percentile(.025), percentile(.975)] if ordered else None,
        na_replicates=undefined, na_rate=undefined/len(values), na_reasons=reasons)


def paired_bootstrap(groups, block, replicates, seed, contrasts):
    """Date groups contain (gold, {condition: normalized prediction}) for both companies.

    Low-level diagnostic calculator. score_run(with_statistics=True) enforces the v2 cohort/settings.
    The same sampled rows are used by all contrasts and metrics in each replicate.
    """
    if (not isinstance(replicates, int) or isinstance(replicates, bool) or replicates < 1
            or not groups or not groups[0] or any(len(g) != len(groups[0]) for g in groups)):
        raise ValueError('Expected positive integer replicates and balanced nonempty date groups')
    pairs = {pair: pair.split('-') for pair in contrasts}
    variants = sorted({variant for pair in pairs.values() for variant in pair})

    def differences(sampled):
        golds = [row[0] for row in sampled]
        scores = {v: metrics(golds, [row[1][v] for row in sampled]) for v in variants}
        return {pair: {m: (scores[left][m] - scores[right][m]
                          if scores[left][m] is not None and scores[right][m] is not None else None)
                       for m in PAIRED_METRICS} for pair, (left, right) in pairs.items()}

    observed = differences([row for group in groups for row in group])
    samples = {pair: {m: [] for m in PAIRED_METRICS} for pair in pairs}
    rng = random.Random(seed)  # Restart for each block length; never touch global RNG state.
    for _ in range(replicates):
        selected = circular_date_indices(len(groups), block, rng)
        deltas = differences([row for index in selected for row in groups[index]])
        for pair in pairs:
            for metric in PAIRED_METRICS:
                samples[pair][metric].append(deltas[pair][metric])
    return dict(block_dates=block, replicates=replicates, seed=seed,
        contrasts={pair: {m: delta_intervals(values, observed[pair][m])
                          for m, values in measures.items()} for pair, measures in samples.items()})


def superiority_decision(observed, adjusted_mcc_intervals):
    """Numerical decision only; no historical eligibility or broad-market claim approval."""
    if set(adjusted_mcc_intervals) != {'4', '2', '6'}:
        raise ValueError('All three prespecified block lengths (4/2/6 dates) are required')
    block_pass = {block: interval is not None and interval[0] > 0
                  for block, interval in adjusted_mcc_intervals.items()}
    checks = dict(full_sample_mcc_defined=observed['mcc_all'] is not None,
                  all_adjusted_lower_bounds_positive=all(block_pass.values()),
                  mcc_gain_at_least_005=observed['mcc_all'] is not None and observed['mcc_all'] >= .05,
                  accuracy_all_not_lower=observed['accuracy_all'] is not None and observed['accuracy_all'] >= 0,
                  coverage_not_lower=observed['coverage'] is not None and observed['coverage'] >= 0)
    statistical = checks['full_sample_mcc_defined'] and checks['all_adjusted_lower_bounds_positive']
    return dict(statistical_superiority=statistical, better_overall_in_cohort=all(checks.values()),
                checks=checks, block_lower_bound_positive=block_pass,
                unmet_requirements=[name for name, passed in checks.items() if not passed])


def _primary_statistics(cases, aligned, conditions):
    protocol_bytes = PROTOCOL.read_bytes()
    protocol = json.loads(protocol_bytes)
    rules = protocol['evaluation']['statistics']
    contrasts = rules['primary_contrasts']
    required = {v for pair in contrasts for v in pair.split('-')}
    if not required <= set(conditions):
        raise ValueError('Statistics require frozen single_llm, generic_panel and specialist_panel conditions')
    by_date = {}
    for case in cases:
        day = datetime.fromisoformat(case['as_of']).astimezone(timezone(timedelta(hours=9))).date().isoformat()
        by_date.setdefault(day, []).append(case)
    dates = sorted(by_date)
    if (dates != sorted(protocol['cases']['analysis_dates'])
            or any(sorted(c['company_code'] for c in group) != sorted(protocol['companies'])
                   for group in by_date.values())):
        raise ValueError('Statistics require every frozen v2 date and both companies; no cohort reduction/substitution')
    grouped_cases = [sorted(by_date[day], key=lambda c: c['company_code']) for day in dates]
    horizon = str(rules['primary_horizon'])
    groups = [[(c['targets'][horizon]['gold'], {v: aligned[c['id'], v][horizon] for v in conditions})
               for c in group] for group in grouped_cases]
    block_lengths = [rules['main_block_dates'], *rules['sensitivity_block_dates']]
    blocks = {str(block): paired_bootstrap(groups, block, rules['replicates'], rules['seed'], contrasts)
              for block in block_lengths}
    observed = {pair: {m: blocks[str(rules['main_block_dates'])]['contrasts'][pair][m]['observed']
                      for m in PAIRED_METRICS} for pair in contrasts}
    decisions = {pair: superiority_decision(observed[pair], {
                    block: result['contrasts'][pair]['mcc_all']['ci_975'] for block, result in blocks.items()})
                 for pair in contrasts}
    return dict(scope='primary_7d_statistics_on_supplied_labels', primary_horizon=horizon,
        protocol_sha256=hashlib.sha256(protocol_bytes).hexdigest(),
        dates=dates, case_ids_by_date=[[c['id'] for c in group] for group in grouped_cases],
        paired_conditions=list(conditions), primary_contrasts=contrasts,
        method='paired circular date-block bootstrap; linear percentile at (B-1)*q',
        main_block_dates=rules['main_block_dates'], sensitivity_block_dates=rules['sensitivity_block_dates'],
        replicates=rules['replicates'], seed=rules['seed'],
        adjusted_ci_level=.975, descriptive_ci_level=.95, family_alpha=.05,
        observed_deltas=observed, blocks=blocks, decisions=decisions,
        statistical_superiority_over_both=all(d['statistical_superiority'] for d in decisions.values()),
        better_than_both_in_cohort=all(d['better_overall_in_cohort'] for d in decisions.values()),
        limitations=rules['limitations'])


def score_run(cases, results, conditions, *, with_statistics=False):
    """Period/company summaries; reference defines N even if every response is absent."""
    aligned = align(cases, results, conditions)

    def group(selected, horizon):
        return {condition: metrics([c['targets'][horizon]['gold'] for c in selected],
                    [aligned[c['id'], condition][horizon] for c in selected]) for condition in conditions}

    report = dict(scope='basic_metrics_only', final_evaluation_eligible=False,
        superiority_claim_allowed=False, cases=len(cases), conditions=list(conditions),
        recorded_workflows=len(results), expected_workflows=len(cases)*len(conditions),
        missing_workflows=len(cases)*len(conditions)-len(results),
        horizons={h: dict(primary=h == '7', conditions=group(cases, h),
            per_company={code: group([c for c in cases if c['company_code'] == code], h)
                         for code in sorted({c['company_code'] for c in cases})}) for h in HORIZONS},
        limits=['Scores trust normalized final states; raw-response/source validation belongs upstream.',
                'Input hashes detect mismatched recorded versions, not authenticity or historical eligibility.',
                'Historical eligibility and source authenticity are not approved by this scorer.'])
    if with_statistics:
        report['statistics'] = _primary_statistics(cases, aligned, conditions)
        report['scope'] = 'basic_metrics_and_primary_statistics'
        report['limits'].append('Statistical decisions apply only to supplied labels; they do not authorize a performance claim.')
    else:
        report['limits'].append('Confidence intervals and superiority decisions require --statistics.')
    return report


def score_labels(labels, results, *, with_statistics=False):
    """Validate generated gold artifacts; legacy diagnostic {conditions,cases} still works."""
    from benchmarks.price_labels import validate_artifact
    if (not isinstance(labels, dict) or not isinstance(labels.get('conditions'), list)
            or not isinstance(labels.get('cases'), list) or not isinstance(results, list)):
        raise ValueError('Expected labels {conditions: [...], cases: [...]} and a results array')
    generated = 'version' in labels or 'status' in labels or any(
        isinstance(c, dict) and 'price_label_audit' in c for c in labels['cases'])
    if generated:
        validate_artifact(labels)
    report = score_run(labels['cases'], results, labels['conditions'], with_statistics=with_statistics)
    report['price_labels'] = dict(validation='recomputed' if generated else 'legacy_diagnostic_only',
        version=labels.get('version'), data_kind=labels.get('reference', {}).get('data_kind'),
        provenance_authenticated=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels', type=Path, required=True,
                        help='JSON object with frozen conditions and cases (gold is kept outside model inputs)')
    parser.add_argument('--results', type=Path, required=True,
                        help='JSON array of normalized run_condition results, not raw model text')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--statistics', action='store_true',
                        help='Compute fixed v2 primary 7-day block intervals and numerical superiority decisions')
    args = parser.parse_args()
    from benchmarks.price_labels import read_json
    labels, results = read_json(args.labels), read_json(args.results)
    report = score_labels(labels, results, with_statistics=args.statistics)
    report['sha256'] = {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (args.labels, args.results, Path(__file__), Path(__file__).with_name('price_labels.py'))}
    serialized = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8', newline='\n') as handle:
        handle.write(serialized)
    print(json.dumps(dict(cases=report['cases'], recorded_workflows=report['recorded_workflows'],
        missing_workflows=report['missing_workflows'], output=str(args.output)), ensure_ascii=False))


if __name__ == '__main__':
    main()
