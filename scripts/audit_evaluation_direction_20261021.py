"""Read-only reassessment of saved runs; no inference or acceptance-policy changes."""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path

from benchmarks.score_forecasts import HORIZONS, metrics, return_metrics

ROOT = Path(__file__).resolve().parents[1]
RUNS = (
    'retrospective_full40_live_20261019_v3',
    'latest_full40_live_20261020_v1',
    'counter_condition_full40_live_20261020_v1',
    'conflict_counter_live_20261021_v1',
    'conflict_counter_live_20261021_v2',
)
CONDITIONS = ('single_llm', 'generic_panel', 'specialist_panel')


def audit():
    sources = {}

    def read(name):
        data = (ROOT / name).read_bytes()
        sources[name] = hashlib.sha256(data).hexdigest()
        return json.loads(data.decode('utf-8-sig'))

    gold_path = 'outputs/retrospective_gold_20261019_v1/labels.json'
    gold_document = read(gold_path)
    gold = {case['id']: case for case in gold_document['cases']}
    runs = []
    checked_metrics = checked_numbers = 0
    for name in RUNS:
        directory = f'benchmarks/runs/{name}'
        records = read(f'{directory}/predictions.json')
        saved_scores = read(f'{directory}/scores.json')['domain_direction_and_magnitude']
        plan = read(f'{directory}/plan.json')
        summary = read(f'{directory}/summary.json')
        assert plan['gold']['sha256'] == sources[gold_path]
        case_ids = {r['case_id'] for r in records}
        assert {(r['case_id'], r['condition']) for r in records} == {
            (case_id, condition) for case_id in case_ids for condition in CONDITIONS}
        assert len(records) == len(case_ids) * len(CONDITIONS)
        counters, phases = Counter(), Counter()
        initial, selected_domains = {}, {c: Counter() for c in CONDITIONS}
        for record in records:
            calls = record['calls']
            phases.update(call['phase'] for call in calls)
            final_calls = [call for call in calls if call['phase'] == 'final']
            assert len(final_calls) == 1
            raw = json.loads(final_calls[0]['response']['content'])
            repair = record['report'].get('semantic_repair') or {}
            for horizon in HORIZONS:
                key = f'd{horizon}'
                multiple = raw[key]['scale_multiple']
                scale = record['report']['context']['magnitude_reference'][horizon]['std_return_pct']
                if multiple is None:
                    numeric = dict(prediction='INVALID', reason='abstained', expected_return_pct=None)
                else:
                    assert type(multiple) in (int, float) and math.isfinite(multiple)
                    assert type(scale) in (int, float) and math.isfinite(scale) and scale > 0
                    number = round(scale * multiple, 4)
                    numeric = dict(prediction='UP' if number > 0 else 'NON_UP',
                                   reason='valid', expected_return_pct=number)
                initial[record['case_id'], record['condition'], horizon] = numeric
                result = record['predictions'][horizon]
                counters['periods'] += 1
                counters['initial_numeric'] += numeric['reason'] == 'valid'
                accepted = result['reason'] in ('valid', 'abstained')
                repaired = key in repair.get('accepted_horizons', [])
                counters['initially_accepted'] += accepted and not repaired
                counters['repair_accepted'] += accepted and repaired
                if result['reason'] == 'valid':
                    assert result == numeric, (name, record['case_id'], horizon)
                    checked_numbers += 1
                    counters['accepted_numeric'] += 1
                    forecast = record['report']['forecasts'][key]
                    counters['code_counter_prefix_accepted'] += forecast['counter_condition'].startswith('코드 제공')
                    for role in forecast.get('evidence_roles') or []:
                        selected_domains[record['condition']][role['basis_id'].split(':')[0]] += 1
                else:
                    counters[result['reason']] += 1
        by_condition = {}
        for condition in CONDITIONS:
            subset = [r for r in records if r['condition'] == condition]
            by_condition[condition] = {}
            for horizon in HORIZONS:
                labels = [gold[r['case_id']]['targets'][horizon]['gold'] for r in subset]
                returns = [100 * float(Fraction(
                    int(gold[r['case_id']]['targets'][horizon]['price_return']['numerator']),
                    int(gold[r['case_id']]['targets'][horizon]['price_return']['denominator']))) for r in subset]
                final_rows = [r['predictions'][horizon] for r in subset]
                raw_rows = [initial[r['case_id'], condition, horizon] for r in subset]
                direction = metrics(labels, final_rows)
                magnitude = return_metrics(returns, final_rows)
                assert direction == saved_scores[condition][horizon]['direction']
                assert magnitude == saved_scores[condition][horizon]['magnitude']
                checked_metrics += 1
                compact = lambda row: {k: row[k] for k in
                    ('n', 'correct_n', 'valid_n', 'accuracy_all', 'coverage', 'mcc_all')}
                by_condition[condition][horizon] = dict(
                    accepted=compact(direction),
                    initial_numeric_only=compact(metrics(labels, raw_rows)),
                    accepted_mae_pct_points=magnitude['mae_percentage_points'])
        runs.append(dict(run=name, policy=plan.get('forecast_policy'),
            cases=len(case_ids), date_clusters=len({gold[k]['as_of'][:10] for k in case_ids}),
            conditions=plan['primary_conditions'], counts=dict(counters), phases=dict(phases),
            actual_calls=summary['actual_api_calls'], usage_cost_usd=summary['known_usage_cost_usd'],
            selected_role_entries_by_domain={c:dict(v) for c,v in selected_domains.items()},
            metrics=by_condition))
    protocol = read('benchmarks/contribution_protocol_v2.json')
    validation = read('docs/results/conflict_counter_validation_20261021_v1.json')
    repeated = read('docs/results/conflict_counter_repeat_20261021_v1.json')
    daily = read('docs/results/conflict_counter_daily_costs_20261021_v1.json')
    for run, source in zip(runs[-2:], validation['sources']):
        for measured, expected in [('initially_accepted', 'initial_accepted'),
                                   ('repair_accepted', 'repaired_accepted'),
                                   ('code_counter_prefix_accepted', 'code_counter_accepted')]:
            assert run['counts'][measured] == source['counts'][expected]
    for filename in ('domain_reasoning.py', 'benchmarks/score_forecasts.py', __file__):
        path = Path(filename)
        path = path if path.is_absolute() else ROOT / path
        sources[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return dict(scope='Saved-run descriptive reassessment; never changes historical acceptance or scores',
        model_api_calls=0, model_cost_usd=0,
        saved_workflows_read=sum(r['cases'] * len(CONDITIONS) for r in runs),
        saved_periods_read=sum(r['counts']['periods'] for r in runs),
        supersedes_audit='evaluation_direction_reassessment_20261021_v1.json: repair keys are d1/d7/d30; initial acceptance must also require a final accepted row. Only audit counters were corrected; original runs and metric recomputation are unchanged.',
        raw_diagnostic_limit='Initial signed scalar x supplied scale only. Citations, prose, semantics and historical eligibility are NOT certified. Not an alternative deployable score.',
        verification=dict(saved_direction_and_magnitude_groups_matched=checked_metrics,
            accepted_numeric_predictions_unchanged=checked_numbers, human_reviews=0),
        gold_status={k:gold_document[k] for k in ('final_evaluation_eligible','provenance_authenticated')},
        planned_conditions=protocol['primary_condition_ids'], runs=runs,
        constant_baselines={h:dict(n=len(gold), always_up_hits=sum(c['targets'][h]['gold']=='UP' for c in gold.values()),
            always_non_up_hits=sum(c['targets'][h]['gold']=='NON_UP' for c in gold.values())) for h in HORIZONS},
        latest_pair=dict(common_valid_periods=repeated['common_valid_periods'],
            direction_changes=repeated['direction_changes'], numeric_changes=repeated['numerical_return_changes'],
            code_corrected_periods=sum(s['counts']['code_corrected_periods'] for s in validation['sources']),
            code_corrected_fields=sum(s['counts']['code_corrected_fields'] for s in validation['sources'])),
        latest_kst_daily_costs=daily, source_sha256=sources)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; preserve it and choose a new path.')
    result = audit()
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(dict(output=str(args.output), **result['verification']), ensure_ascii=False))
