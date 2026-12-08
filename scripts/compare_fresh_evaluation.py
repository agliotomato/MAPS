"""Freeze an outcome-free explanation comparison, then score frozen responses.

No generation, repair, calibration fitting or network calls. Checker warnings
are diagnostics; the separately saved AI sample is not a human ground truth.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import domain_reasoning as d
from scripts.prepare_historical_development import ROOT, read, sha_file
from scripts.recheck_full_explanations import save, field_issues
from scripts.compare_frozen_baselines_20261021 import initial_record, layer_scores, gold_pct, LLMS, BASELINES
from scripts.run_retrospective_evaluation import check_ref
from scripts.release_retrospective_gold import ref

STAGES = ('original', 'repair_attempt', 'final')


def analysis_plan(folder):
    plan = read(folder/'analysis_plan.json')
    addendum = folder/'continuation_analysis_addendum.json'
    if addendum.exists():
        extra = read(addendum)
        assert check_ref(extra['original_analysis_plan']) == folder/'analysis_plan.json'
        assert extra['sample_selection_unchanged'] is True
        plan['after'] = extra['after']
    return plan


def final_call(record):
    calls = [c for c in record['calls'] if c['phase'] == 'final']
    if len(calls) != 1:
        return {}, {}, 'missing_or_duplicate_final_response'
    call = calls[0]
    payload = json.loads(next(m['content'] for m in call['request']['messages'] if m['role'] == 'user'))
    response = call['response']
    try:
        if response.get('finish_reason') != 'stop' or response.get('refusal'):
            raise ValueError('incomplete_response')
        raw = json.loads(response['content'])
        if not isinstance(raw, dict):
            raise ValueError('non_object_response')
        return raw, payload, None
    except (KeyError, TypeError, ValueError) as exc:
        return {}, payload, type(exc).__name__


def initial_numbers(record):
    raw, payload, error = final_call(record)
    safe = deepcopy(record)
    if error:
        return dict(case_id=record['case_id'], condition=record['condition'],
                    original_input_sha256=record['original_input_sha256'], failure=error,
                    predictions={h:dict(prediction='INVALID', reason='generation_or_validation_failed') for h in ('1','7','30')})
    safe.setdefault('report', {})['context'] = payload['context']
    return initial_record(safe)


def text_row(wire, payload, horizon):
    """Derive numeric/relative-role metadata only; never rewrite the prose."""
    value = deepcopy(wire)
    if 'expected_return_pct' in value:
        return d.HorizonForecast.model_validate(value)
    multiple = value['scale_multiple']
    number = None if multiple is None else round(multiple * payload['context']['magnitude_reference'][horizon]['std_return_pct'], 4)
    for role in value['evidence_roles']:
        if 'role' not in role:
            role['role'] = d.relative_role(role['effect_direction'], number)
            try:
                known = d.arithmetic_effect(payload, role['basis_id'], role['observation_ids'], role['interpretation'])
            except (ValueError, KeyError):
                known = None
            role['effect_source'] = 'cited_arithmetic' if known is not None else 'model_assumption'
    for side in ('supporting', 'opposing'):
        value[side+'_basis_ids'] = list(dict.fromkeys(r['basis_id'] for r in value['evidence_roles'] if r['role'] == side))
    # Keep context-only citations for an abstention/zero diagnosis as metadata.
    value['basis_ids'] = list(dict.fromkeys(r['basis_id'] for r in value['evidence_roles']))
    value['no_opposing_reason'] = None if value['opposing_basis_ids'] else value.get('opposition_review')
    value.update(expected_return_pct=number, direction='ABSTAIN' if number is None else 'UP' if number > 0 else 'NON_UP')
    return d.HorizonForecast.model_validate(value)


def check_text(wire, payload, horizon):
    if wire is None:
        return dict(present=False, schema_error=None, fields={}, tags=[])
    try:
        row = text_row(wire, payload, horizon)
        fixed = dict(payload, forecast_policy=d.FORECAST_POLICY, semantic_policy=d.SEMANTIC_POLICY)
        fields = field_issues(d, row, fixed)
        return dict(present=True, schema_error=None, fields=fields,
                    tags=d.forecast_semantic_issues(row, fixed), text=row.model_dump())
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return dict(present=True, schema_error=str(exc), fields={}, tags=[])


def freeze(folder):
    plan = analysis_plan(folder)
    assert sha_file(ROOT/'domain_reasoning.py') == plan['product_code_sha256']
    packet = dict(contexts={}, rows=[], future_outcomes_included=False)
    numeric, accepted, refs = {}, {}, []
    for version in ('before', 'after'):
        run = ROOT/plan[version]
        done = read(run/'generation_complete.json')
        assert not done['mock'] and done['plan_sha256'] == sha_file(run/'plan.json')
        path = check_ref(done['predictions'])
        records = read(path)
        assert len(records) == 120
        refs.extend([ref(path), ref(run/'plan.json'), ref(run/'generation_complete.json')])
        numeric[version] = [initial_numbers(r) for r in records]
        accepted[version] = [{k:r[k] for k in ('case_id','condition','original_input_sha256','failure','predictions')} for r in records]
        for record in records:
            raw, payload, error = final_call(record)
            key = version+'__'+record['case_id']+'__'+record['condition']
            packet['contexts'][key] = {k:payload[k] for k in ('basis','context','market_state','technology_timeline') if k in payload}
            report = record.get('report') or {}
            repair = report.get('semantic_repair') or {}
            for horizon in ('1','7','30'):
                h = 'd'+horizon
                original = raw.get(h)
                patch = repair.get('patches', {}).get(h)
                attempted = {**original, **patch} if isinstance(original, dict) and isinstance(patch, dict) else None
                final = report.get('forecasts', {}).get(h)
                preserved = repair.get('preserved_counter_conditions', {}).get(h)
                if preserved is not None and final is not None:
                    assert final['counter_condition'] == preserved
                if final is not None and isinstance(original, dict):
                    assert final['scale_multiple'] == original['scale_multiple']
                packet['rows'].append(dict(version=version,case_id=record['case_id'],condition=record['condition'],
                    horizon=horizon,context_key=key,response_error=error,
                    sample=horizon=='7' and record['case_id'] in plan['sample_case_ids'],
                    original=original,repair_attempt=attempted,final=final,
                    check={s:check_text(w,payload,horizon) for s,w in zip(STAGES,(original,attempted,final))},
                    accepted_reason=record['predictions'][horizon]['reason'],
                    repaired=h in repair.get('accepted_horizons',[]),
                    preservation=dict(counter_frozen=preserved, final_counter=final.get('counter_condition') if final else None),
                    repair_rejections=repair.get('rejected_patch_errors',{}).get(h,[])))
    def keys(value):
        if isinstance(value,dict):
            for k,v in value.items():yield k;yield from keys(v)
        elif isinstance(value,list):
            for v in value:yield from keys(v)
    assert not set(keys(packet)) & {'gold','gold_label','hit','actual_return_pct','realized_return_pct','scores','target_close'}
    identity = [{(r['case_id'],r['condition']):r['original_input_sha256'] for r in accepted[v]} for v in ('before','after')]
    assert identity[0] == identity[1] and len(identity[0]) == 120
    assert Counter(r['condition'] for r in accepted['after']) == {c:40 for c in LLMS}
    baseline_folder=ROOT/'benchmarks/runs/frozen_baselines_20261021_v1'
    baseline_complete=read(baseline_folder/'generation_complete.json')
    refs.extend([ref(check_ref(baseline_complete['predictions'])),ref(baseline_folder/'generation_complete.json')])
    summaries = {}
    for version in ('before','after'):
        rows = [r for r in packet['rows'] if r['version']==version]
        summaries[version] = {}
        for stage in STAGES:
            states = [r['check'][stage] for r in rows]
            present = [x for x in states if x['present']]
            summaries[version][stage] = dict(total_periods=360,present=len(present),absent=360-len(present),
                schema_errors=sum(x['schema_error'] is not None for x in present),
                warning_periods=sum(bool(x['tags'] or x['fields']) for x in present),
                no_warning_periods=sum(not x['schema_error'] and not x['tags'] and not x['fields'] for x in present),
                warning_tags=dict(Counter(tag for x in present for tag in set(x['tags']) | {t for ts in x['fields'].values() for t in ts})))
        summaries[version]['acceptance'] = dict(Counter(r['accepted_reason'] for r in rows))
        summaries[version]['repaired_periods'] = sum(r['repaired'] for r in rows)
        summaries[version]['frozen_counter_periods'] = sum(r['preservation']['counter_frozen'] is not None for r in rows)
        summaries[version]['frozen_counter_accepted'] = sum(r['preservation']['counter_frozen'] is not None and r['final'] is not None for r in rows)
    save(folder/'review_packet.json',packet)
    save(folder/'frozen_numbers.json',dict(initial=numeric,final=accepted))
    save(folder/'explanation_diagnostics.json',dict(summary=summaries,method='Same current text checks on untouched original, attempted repair, and delivered final; warnings are not semantic labels.',human_reviews=0))
    outputs=[ref(folder/name) for name in ('analysis_plan.json','review_packet.json','frozen_numbers.json','explanation_diagnostics.json')]
    if (folder/'continuation_analysis_addendum.json').exists():
        outputs.append(ref(folder/'continuation_analysis_addendum.json'))
    save(folder/'freeze_complete.json',dict(sources=refs,outputs=outputs,gold_contents_read=False,code=ref(Path(__file__))))
    print(json.dumps(summaries,ensure_ascii=False))


def score(folder):
    plan = analysis_plan(folder); frozen = read(folder/'freeze_complete.json')
    for source in frozen['sources']+frozen['outputs']+[frozen['code']]:check_ref(source)
    review = read(folder/'ai_sample_review.json')
    assert review['future_outcomes_used'] is False
    assert review['packet_sha256'] == sha_file(folder/'review_packet.json')
    packet = read(folder/'review_packet.json')
    sample = {(r['version'],r['case_id'],r['condition']):r for r in packet['rows'] if r['sample']}
    assert {(r['version'],r['case_id'],r['condition']) for r in review['rows']} == sample.keys()
    assert len(review['rows']) == len(sample) == 36
    for r in review['rows']:
        source=sample[r['version'],r['case_id'],r['condition']]
        for stage in ('original','final'):
            assert r[stage]['label'] in ('correct','incorrect','unverifiable','not_applicable')
            assert (r[stage]['label']=='not_applicable') == (source[stage] is None)
    review_ref = ref(folder/'ai_sample_review.json')
    # The first label-content read in this comparison is below this boundary.
    run = ROOT/plan['after']; run_plan = read(run/'plan.json')
    labels = read(check_ref(run_plan['gold']))['cases']
    rows = read(folder/'frozen_numbers.json')
    results = {layer:{version:layer_scores(labels,records,LLMS) for version,records in variants.items()} for layer,variants in rows.items()}
    from benchmarks import score_forecasts as sf
    paired = {}
    for layer,variants in rows.items():
        left={(r['case_id'],r['condition']):r for r in variants['before']}
        right={(r['case_id'],r['condition']):r for r in variants['after']}
        assert left.keys()==right.keys()
        paired[layer]={}
        for condition in LLMS:
            paired[layer][condition]={}
            for h in ('1','7','30'):
                pairs=[(case,left[case['id'],condition]['predictions'][h],right[case['id'],condition]['predictions'][h]) for case in labels]
                common=[x for x in pairs if all(p.get('reason')=='valid' for p in x[1:])]
                paired[layer][condition][h]=dict(n=40,both_valid=len(common),
                    lost_valid=sum(a['reason']=='valid' and b['reason']!='valid' for _,a,b in pairs),
                    gained_valid=sum(a['reason']!='valid' and b['reason']=='valid' for _,a,b in pairs),
                    common_same_number=sum(a.get('expected_return_pct')==b.get('expected_return_pct') for _,a,b in common),
                    common_changed_direction=sum(a['prediction']!=b['prediction'] for _,a,b in common),
                    common_before=sf.return_metrics([gold_pct(c,h) for c,_,_ in common],[a for _,a,_ in common]),
                    common_after=sf.return_metrics([gold_pct(c,h) for c,_,_ in common],[b for _,_,b in common]))
    baselines = read(ROOT/'benchmarks/runs/frozen_baselines_20261021_v1/baseline_predictions.json')
    results['baselines'] = layer_scores(labels,baselines,BASELINES)
    from scripts.compare_latest_full40 import audit_run
    audit = audit_run(run)
    save(folder/'live_receipt_audit.json',audit)
    summary=read(run/'summary.json')
    from decimal import Decimal
    assert summary['actual_api_calls']<=560
    assert Decimal(summary['known_usage_cost_usd'])+Decimal(summary['unknown_reserved_usd'])<=Decimal('25')
    save(folder/'comparison.json',dict(metrics=results,paired=paired,explanation=read(folder/'explanation_diagnostics.json'),
        ai_sample_review=review_ref,source_freeze=ref(folder/'freeze_complete.json'),
        live_cost=summary,limitations=['Development-exposed 40 cases, not independent holdout.',
          'Bundled generation and validation changes, not an explanation-only causal ablation.',
          'Automatic warnings are not semantic accuracy; AI sample is descriptive and is not human review.']))
    for source in frozen['sources']+frozen['outputs']+[frozen['code'],review_ref]:check_ref(source)
    save(folder/'validation.json',dict(frozen_files_unchanged_after_scoring=True,receipt_audit=ref(folder/'live_receipt_audit.json'),
        scoring_calls=0,new_paid_judge_calls=0,actual_calls=summary['actual_api_calls'],
        comparison=ref(folder/'comparison.json'),future_outcomes_used_only_for_scoring=True))
    print(json.dumps(dict(metrics=results,actual_calls=summary['actual_api_calls'],cost=summary['actual_api_cost_usd']),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',choices=['freeze','score'],required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    (freeze if args.phase=='freeze' else score)(args.output.resolve())
