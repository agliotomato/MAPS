"""Offline paired evaluation: freeze all explanations before loading scoring labels.

Saved v15 responses are replayed through the pre-review and current validators.
No generation client or new response; missing stored repairs remain failures.
"""
import argparse
import asyncio
from collections import Counter, defaultdict
import copy
import importlib.util
import json
from pathlib import Path
import socket
from unittest.mock import patch

from scripts.recheck_full_explanations import ROOT, INPUT, current, decode, forecast, field_issues, digest, save
from scripts.compare_frozen_baselines_20261021 import layer_scores, gold_pct, LLMS, BASELINES
from benchmarks import score_forecasts as sf


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def rate(n, total):
    return dict(count=n, denominator=total, rate=n / total if total else None)


def prediction(row):
    if row is None:
        return dict(prediction='INVALID', reason='validation_failed')
    number = row.expected_return_pct
    return (dict(prediction='INVALID', reason='abstained') if number is None else
            dict(prediction='UP' if number > 0 else 'NON_UP', reason='valid', expected_return_pct=number))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    paths = {name: ROOT / value for name, value in dict(
        packet='outputs/explanation_review_20261021_v1/packet.json',
        ai='outputs/explanation_review_20261021_v1/ai_review.json',
        human='outputs/explanation_human_review_20261021_v1/human_decisions_20261021_v4.json',
        before_code='outputs/explanation_fix_20261021_v1/before/domain_reasoning.py',
        after_code='domain_reasoning.py',
        first_recheck='outputs/explanation_full_recheck_20261021_v1/results.json',
        latest_recheck='outputs/explanation_counter_six_20261021_v1/full/results.json',
        preservation='outputs/explanation_counter_six_20261021_v1/validation.json',
        review21='outputs/explanation_counter_disagreements_20261021_v1/review/review.json',
        review14='outputs/explanation_counter_review14_20261021_v1/review_v2/review.json',
        citation_copy='outputs/explanation_citation_repair_20261021_v1/review_v3/results.json',
        direction_copies='outputs/explanation_direction_repairs_20261021_v1/review/results.json',
        contract='benchmarks/evaluation_layers_contract_20261021.json',
        manifest='outputs/retrospective_evaluation_inputs_20261019_v3/manifest.json',
        gold='outputs/retrospective_gold_20261019_v1/labels.json',
        baseline_predictions='benchmarks/runs/frozen_baselines_20261021_v1/baseline_predictions.json',
        baseline_complete='benchmarks/runs/frozen_baselines_20261021_v1/generation_complete.json',
        previous_plan='benchmarks/runs/frozen_baselines_20261021_v1/plan.json',
        previous_scores='benchmarks/runs/frozen_baselines_20261021_v1/comparison.json',
        scoring_code='benchmarks/score_forecasts.py',
        scoring_helper='scripts/compare_frozen_baselines_20261021.py',
        replay_helper='scripts/recheck_full_explanations.py').items()}
    paths['runner'] = Path(__file__)
    hashes = {name: dict(path=str(path.relative_to(ROOT)), sha256=digest(path)) for name, path in paths.items()}
    # Hashing labels fixes their identity; parsing them is deferred until all
    # numeric forecasts, texts, reviews and accepted outputs have been saved.
    plan = dict(date_kst='2026-10-22', authorization='User permits future labels for scoring only; no paid calls.',
        sources=hashes, cases=40, date_clusters=20, conditions=list(LLMS), horizons=list(sf.HORIZONS), primary_horizon='7',
        numeric_layer='Identical saved initial responses before/after; no regenerated predictions.',
        acceptance_layer='Pre-review vs current code, both using saved v15 wire and identical stored repair candidates.',
        separate_diagnostic='Three previously AI-reviewed copies overlaid; never mixed into automated result.',
        explanation_layer='Frozen AI-reference warning coverage, preservation, and fixed-current-checker text comparison.',
        model_api_call_cap=0, untouched_holdout=False, strict_point_in_time_eligible=False,
        invalids='Keep all 40 cases per condition/horizon; missing saved repair is not synthesized.',
        policy_addendum='Local replay evaluation only; original evaluation contract and experiment scores remain unchanged.')
    save(out/'plan.json', plan)
    data = {name: read(paths[name]) for name in ('packet', 'ai', 'human', 'first_recheck', 'latest_recheck',
        'preservation', 'review21', 'review14', 'citation_copy', 'direction_copies', 'manifest', 'baseline_complete', 'previous_plan')}
    packet = data['packet']
    checks = []
    def check(name, condition):
        assert condition, name
        checks.append(dict(name=name, passed=True))
    for key, data_key, code_path in [('before', 'first_recheck', paths['before_code']), ('after', 'latest_recheck', paths['after_code'])]:
        source = data[data_key]['inputs_and_code_hashes']
        stored = source[str(code_path.relative_to(ROOT))] if key == 'before' else source['domain_reasoning.py']
        check(key+' code matches saved recheck', digest(code_path) == stored)
        check(key+' recheck uses same outcome-free packet and AI labels', all(
            source[str(paths[n].relative_to(ROOT))] == hashes[n]['sha256'] for n in ('packet', 'ai')))
    check('baseline prediction snapshot unchanged', data['baseline_complete']['predictions']['sha256'] == hashes['baseline_predictions']['sha256'])
    check('same gold identity as earlier frozen comparison', any(
        r == dict(path=str(paths['gold'].relative_to(ROOT)).replace('\\', '/'), sha256=hashes['gold']['sha256']) for r in data['previous_plan']['sources']))
    cases = {r['case_id'] for r in packet['rows']}
    check('complete original cohort', len(cases) == 40 and cases == {r['id'] for r in data['manifest']['cases']}
          and len(packet['rows']) == 360 and len(packet['contexts']) == 120)
    spec = importlib.util.spec_from_file_location('before_explanation_evaluation', paths['before_code'])
    before = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(before)
    texts = {r['id']: r['text'] for r in packet['texts']}
    groups = defaultdict(dict)
    input_hashes = {r['id']: r['input_sha256'] for r in data['manifest']['cases']}
    for r in packet['rows']:
        groups[r['context_key']][r['horizon']] = r
    overlays = {data['citation_copy']['review_id']: data['citation_copy']['ai_reviewed_candidate'],
                **{r['review_id']: r['ai_reviewed_candidate'] for r in data['direction_copies']['rows']}}
    frozen = dict(raw=[], before=[], after=[], after_reviewed_copies=[])
    workflows, text_rows, call_counts = [], [], Counter()
    connect = socket.socket.connect
    def offline(sock, address):
        if isinstance(address, tuple) and address[0] in ('127.0.0.1', '::1'):
            return connect(sock, address)
        raise AssertionError('External network forbidden')
    with patch.object(socket.socket, 'connect', offline):
        for i, (context_key, group) in enumerate(groups.items(), 1):
            case = group['1']
            identity = dict(case_id=case['case_id'], condition=case['condition'],
                            original_input_sha256=input_hashes[case['case_id']], failure=None)
            payload = dict(packet['contexts'][context_key], forecast_policy='evidence_roles_v15', semantic_policy=current.SEMANTIC_POLICY)
            raw = {'d'+h: decode(r['original'], texts) for h, r in group.items()}
            patches = {'d'+h: decode(r['repair_attempt'], texts) for h, r in group.items() if r['repair_attempt']}
            raw_rows = {h: forecast(raw['d'+h], payload['context'], h) for h in sf.HORIZONS}
            frozen['raw'].append(dict(identity, predictions={h: prediction(r) for h, r in raw_rows.items()}))
            for h, r in group.items():
                strict = dict(payload, forecast_policy=current.FORECAST_POLICY)
                normalized = current.grounded_explanation(raw_rows[h], strict)
                reviewed = forecast(overlays[r['review_id']], payload['context'], h) if r['review_id'] in overlays else normalized
                text_rows.append(dict(review_id=r['review_id'], horizon=h, condition=r['condition'],
                    raw_issues=field_issues(current, raw_rows[h], strict),
                    normalized_issues=field_issues(current, normalized, strict),
                    reviewed_issues=field_issues(current, reviewed, strict),
                    numbers_unchanged=raw_rows[h].expected_return_pct == normalized.expected_return_pct == reviewed.expected_return_pct))
            for version, module in [('before', before), ('after', current), ('after_reviewed_copies', current)]:
                if version == 'after_reviewed_copies' and not any(r['review_id'] in overlays for r in group.values()):
                    frozen[version].append(copy.deepcopy(frozen['after'][-1]))
                    continue
                values = {key: copy.deepcopy(overlays.get(group[key[1:]]['review_id'], row) if version == 'after_reviewed_copies' else row) for key, row in raw.items()}
                async def replay(phase, rules, request, schema):
                    call_counts[version] += 1
                    return {h: {k: v for k, v in patches[h].items() if k != 'scale_multiple'}
                            for h in request['invalid_forecasts'] if h in patches}
                result, errors, audit = asyncio.run(module.repair_forecast_explanations(values, payload, replay))
                normalized = {h: prediction(getattr(result, 'd'+h)) for h in sf.HORIZONS}
                frozen[version].append(dict(identity, predictions=normalized))
                workflows.append(dict(identity, version=version, final=result.model_dump(), errors=errors,
                    requested=(audit or {}).get('requested_horizons', []), accepted_repairs=(audit or {}).get('accepted_horizons', []),
                    missing_saved_candidates=[h for h in (audit or {}).get('requested_horizons', []) if h not in patches],
                    rejected_repairs=(audit or {}).get('rejected_patch_errors', {})))
                if version == 'before':
                    check('baseline final presence/numbers '+context_key, all(
                        (getattr(result, 'd'+h) is not None) == (group[h]['final'] is not None)
                        and (group[h]['final'] is None or getattr(result, 'd'+h).expected_return_pct ==
                             forecast(decode(group[h]['final'], texts), payload['context'], h).expected_return_pct) for h in sf.HORIZONS))
            if i % 30 == 0:
                print(f'Frozen {i}/120 workflows; no scoring labels loaded', flush=True)
    check('all 360 numeric predictions unchanged by explanation work', len(text_rows) == 360 and all(r['numbers_unchanged'] for r in text_rows))
    old = {(r['review_id'], r['stage']): r for r in data['first_recheck']['rows']}
    latest = {(r['review_id'], r['stage']): r for r in data['latest_recheck']['rows']}
    check('paired 911-stage comparison uses identical AI references', len(old) == len(latest) == 911 and old.keys() == latest.keys()
          and all(old[k]['prior_ai_fields'] == latest[k]['prior_ai_fields'] for k in old))
    deferred = {r['review_id'] for name in ('review21', 'review14') for r in data[name]['rows'] if r['ai_review']['decision'] == 'unverifiable_grounding'}
    warning_metrics = {}
    for adjusted in (False, True):
        counts = defaultdict(Counter)
        for key, r in latest.items():
            for field, decision in r['prior_ai_fields'].items():
                label = decision['label']
                if adjusted and key[1] == 'original' and field == 'counter_condition' and key[0] in deferred:
                    label = 'unverifiable'
                c = counts[key[1]+'__'+label]
                c['n'] += 1
                c['before_flagged'] += bool(old[key]['before_field_issues'].get(field))
                c['after_flagged'] += bool(r['after_field_issues'].get(field))
        warning_metrics['adjudicated_original_counters' if adjusted else 'frozen_ai_reference'] = {
            k: dict(before=rate(v['before_flagged'], v['n']), after=rate(v['after_flagged'], v['n']),
                    delta_percentage_points=100*(v['after_flagged']-v['before_flagged'])/v['n']) for k, v in counts.items()}
    direct_acceptance = {}
    for stage in ('original', 'repair_attempt', 'final'):
        first = [r for r in data['first_recheck']['legacy_validation'] if r['stage'] == stage]
        last = [r for r in data['latest_recheck']['legacy_validation'] if r['stage'] == stage]
        direct_acceptance[stage] = dict(before=rate(sum(r['before_accepted'] for r in first), len(first)),
                                        after=rate(sum(r['after_accepted'] for r in last), len(last)))
    protected = data['preservation']
    explanation = dict(warning_metrics=warning_metrics, original_deferred_counter_overrides=sorted(deferred),
        direct_saved_envelope_acceptance=direct_acceptance,
        current_checker_fixed_text_comparison={key: rate(sum(not r[key] for r in text_rows), 360)
            for key in ('raw_issues', 'normalized_issues', 'reviewed_issues')},
        current_normal_counters=rate(sum(r['preserved'] for r in protected['prior_protected']+protected['new_normal']), 84),
        known_bad_or_unknown_counters_locked=rate(sum(r['locked_for_repair'] for r in protected['original_thirteen']), 13),
        unresolved_counters_accepted=rate(sum(r['direct_acceptance'] for r in protected['new_deferred']+protected['old_deferred']), 14),
        human_focus_reviews=data['human']['human_confirmed_focus_cases'], human_full_period_reviews=0,
        unchanged_numeric_periods=sum(r['numbers_unchanged'] for r in text_rows),
        text_rows=text_rows, local_mock_invocations=dict(call_counts),
        limits=['AI references are fallible and development-exposed; a warning on an incorrect field need not catch its exact defect.',
                'No post-rewrite human semantic accuracy inferred from automatic acceptance.',
                'The three AI-reviewed copies are a separate, selected diagnostic, not general automatic improvement.'])
    save(out/'explanation_evaluation.json', explanation)
    save(out/'frozen_predictions.json', frozen)
    save(out/'workflow_replays.json', workflows)
    save(out/'freeze_complete.json', dict(gold_contents_loaded=False,
        artifacts={name: digest(out/name) for name in ('plan.json', 'explanation_evaluation.json', 'frozen_predictions.json', 'workflow_replays.json')},
        numeric_rows=360, explanation_rows=360, new_model_responses=0))
    # Scoring boundary: nothing below can change predictions or explanations.
    gold = read(paths['gold'])
    cases = gold['cases']
    previous = read(paths['previous_scores'])
    baselines = read(paths['baseline_predictions'])
    scores = {name: layer_scores(cases, records, LLMS) for name, records in frozen.items()}
    baseline_scores = layer_scores(cases, baselines, BASELINES)
    check('baseline scores reproduce all nine archived LLM groups', all(
        scores['before'][c][h] == previous['layers']['acceptance'][c][h] for c in LLMS for h in sf.HORIZONS))
    check('raw scores reproduce all nine previous numeric diagnostics', all(
        scores['raw'][c][h] == previous['layers']['prediction'][c][h] for c in LLMS for h in sf.HORIZONS))
    check('saved price baselines reproduce previous metrics', all(
        baseline_scores[c][h] == previous['layers']['prediction'][c][h] for c in BASELINES for h in sf.HORIZONS))
    paired = {}
    before_lookup = {(r['case_id'], r['condition']): r for r in frozen['before']}
    after_lookup = {(r['case_id'], r['condition']): r for r in frozen['after']}
    for condition in LLMS:
        paired[condition] = {}
        for h in sf.HORIZONS:
            common = [c for c in cases if all(lookup[c['id'], condition]['predictions'][h]['reason'] == 'valid' for lookup in (before_lookup, after_lookup))]
            rows = {name: [lookup[c['id'], condition]['predictions'][h] for c in common] for name, lookup in [('before', before_lookup), ('after', after_lookup)]}
            paired[condition][h] = dict(n=len(common), cases=[c['id'] for c in common],
                before=sf.metrics([c['targets'][h]['gold'] for c in common], rows['before']),
                after=sf.metrics([c['targets'][h]['gold'] for c in common], rows['after']),
                magnitude={name: sf.return_metrics([gold_pct(c, h) for c in common], r) for name, r in rows.items()})
            check(condition+' '+h+' common accepted predictions unchanged', rows['before'] == rows['after'])
    totals = {version: dict(valid=sum(r['reason'] == 'valid' for row in records for r in row['predictions'].values()),
        failed=sum(r['reason'] == 'validation_failed' for row in records for r in row['predictions'].values()), denominator=360)
        for version, records in frozen.items()}
    check('all source files unchanged', all(digest(paths[name]) == ref['sha256'] for name, ref in hashes.items()))
    check('frozen artifacts remain unchanged after scoring', all(digest(out/name) == sha for name, sha in read(out/'freeze_complete.json')['artifacts'].items()))
    result = dict(date_kst='2026-10-22', scope='Exposed retrospective 40-case development replay; no new model generation.',
        scores=scores, saved_price_baselines=baseline_scores, paired_common_accepted=paired, totals=totals,
        primary_deltas={c: {metric: scores['after'][c]['7']['direction'][metric]-scores['before'][c]['7']['direction'][metric]
                           for metric in ('accuracy_all', 'coverage')} for c in LLMS},
        prediction_accuracy_delta_on_fixed_raw_outputs=0, explanation_reference=hashes['ai'],
        future_outcomes_used_for_scoring_only=True, new_model_responses=0, new_experiment_api_calls=0,
        new_model_cost_usd=0, external_requests=0, local_mock_invocations=dict(call_counts),
        checks=checks, failures={name: sf.failure_summary(records) for name, records in frozen.items()},
        limitations=explanation['limits'] + ['Legacy v15 replay, not full v32 effect-wire generation performance.',
            'Missing new repairs cannot be generated without paid calls; coverage loss is a replay result.',
            'Same predictions on common accepted cases; score changes arise from acceptance selection.',
            'No untouched holdout, authenticated historical vintages or new human blind review.'])
    save(out/'comparison.json', result)
    source = out/'source_code'
    source.mkdir()
    (source/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    save(out/'artifact_hashes.json', {str(p.relative_to(out)): digest(p) for p in out.rglob('*') if p.is_file()})
    print(json.dumps(dict(totals=totals, primary_deltas=result['primary_deltas'], checks=len(checks), local_mock_invocations=dict(call_counts)), ensure_ascii=False))


if __name__ == '__main__':
    main()
