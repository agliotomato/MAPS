"""Offline seven-condition comparison; no model transport, retrieval or input mutation."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
from fractions import Fraction
import json
import math
from pathlib import Path
import platform
import time

from benchmarks import arima, contribution as c, score_forecasts as sf
from scripts.prepare_historical_development import ROOT, read, save, sha_file

CONTRACT = ROOT / 'benchmarks/evaluation_layers_contract_20261021.json'
BASELINES = ('hold_price', 'always_up', 'momentum_20', 'arima')
LLMS = ('single_llm', 'generic_panel', 'specialist_panel')
CODE = [
    'scripts/compare_frozen_baselines_20261021.py', 'benchmarks/arima.py',
    'benchmarks/contribution.py', 'benchmarks/score_forecasts.py',
    'scripts/prepare_historical_development.py',
    'semiconductor_agent_design/app/forecast/price_forecast.py',
    'tests/test_frozen_baselines.py',
]


def reference(path):
    path = Path(path)
    path = path if path.is_absolute() else ROOT / path
    return dict(path=path.relative_to(ROOT).as_posix(), sha256=sha_file(path))


def checked(ref):
    path = ROOT / ref['path']
    if sha_file(path) != ref['sha256']:
        raise ValueError(f"Changed source: {ref['path']}")
    return read(path)


def retrospective_context(packet, calendar, audit):
    """Uncertified reconstruction only; strict arima.prepare is deliberately unchanged."""
    c.validate_packet(packet, development=True)
    required = {'version', 'company_code', 'available_at', 'historical_version_verified',
                'eligible', 'derivation', 'coverage_start', 'coverage_end', 'sessions',
                'excluded_holidays', 'limitations'}
    if (set(calendar) not in (required, required | {'source_hashes'})
            or calendar['version'] != 'maps_calendar_draft_v1'
            or calendar['company_code'] != packet['company_code']
            or calendar['available_at'] is not None
            or calendar['historical_version_verified'] is not False or calendar['eligible'] is not False
            or 'NOT_EVALUATION_ELIGIBLE' not in packet['limitations']):
        raise ValueError('Only explicitly uncertified, unmodified calendar drafts are supported')
    sessions = calendar['sessions']
    start, end = date.fromisoformat(calendar['coverage_start']), date.fromisoformat(calendar['coverage_end'])
    day = c.timestamp(packet['as_of']).astimezone(c.KST).date()
    if (not sessions or sessions != sorted(set(sessions)) or start > end
            or day.isoformat() not in sessions
            or any(not start <= date.fromisoformat(s) <= end for s in sessions)):
        raise ValueError('Invalid draft calendar order, coverage or analysis session')
    price = next(s for s in packet['evidence'] if s['kind'] == 'price')
    prior = [s for s in sessions if s < day.isoformat()]
    rows = price['payload']['rows'][-arima.POLICY['training_sessions']:]
    if (len(rows) != 252 or len(prior) < 252
            or [r['trade_date'] for r in rows] != prior[-252:]):
        raise ValueError('Need exact last 252 pre-cutoff calendar sessions; no fill or shorter fallback')
    closes = [float(r['close']) for r in rows]
    if not all(math.isfinite(v) and v > 0 for v in closes):
        raise ValueError('Nonfinite or nonpositive training price')
    audit.update(policy=deepcopy(arima.POLICY), input_policy='maps_retrospective_arima_input_v1',
        strict_point_in_time_eligible=False, final_evaluation_eligible=False,
        calendar_sha256=c.sha(calendar), candidates=[],
        unknown_price_availability_rows=sum(r['available_at'] is None for r in rows),
        calendar_version=calendar['version'], historical_calendar_verified=False,
        training=dict(n=len(rows), start=rows[0]['trade_date'], end=rows[-1]['trade_date'],
            rows_sha256=c.sha(rows), source_id=price['id'], adjustment=price['payload']['adjustment'],
            base_close=closes[-1]),
        effective_input_sha256=c.sha(dict(rows=rows, calendar=calendar, policy=arima.POLICY)))
    return dict(closes=closes, base_close=closes[-1], base_session=rows[-1]['trade_date'],
        analysis_date=day, future_sessions=[s for s in sessions if s > rows[-1]['trade_date']],
        coverage_end=end)


def baseline_record(packet, calendar, condition):
    started = time.perf_counter()
    result = dict(case_id=packet['id'], condition=condition, original_input_sha256=c.sha(packet),
        predictions={}, forecasts={}, failure=None, actual_api_calls=0, model_cost_usd='0',
        strict_point_in_time_eligible=False, execution='local_retrospective_reconstruction')
    errors = {}
    fitted = context = None
    if condition == 'arima':
        result['arima_audit'] = {}
        try:
            context = retrospective_context(packet, calendar, result['arima_audit'])
        except ValueError as exc:
            errors = {h:[str(exc)] for h in sf.HORIZONS}
            result['predictions'] = {h:dict(prediction='INVALID', reason='validation_failed') for h in sf.HORIZONS}
        if not errors:
            try:
                fitted = arima.fit(context, result['arima_audit'])
            except Exception as exc:
                errors = {h:[f'{type(exc).__name__}: {exc}'] for h in sf.HORIZONS}
                result['predictions'] = {h:dict(prediction='INVALID', reason='generation_failed') for h in sf.HORIZONS}
    elif condition not in BASELINES:
        raise ValueError('Offline runner accepts only the four frozen baselines')
    if not errors:
        for h in sf.HORIZONS:
            try:
                row, forecast = (arima.forecast_row(fitted, arima.target(context, int(h)))
                    if condition == 'arima' else c.deterministic_row(packet, condition, int(h)))
                c.validate_deterministic_row(row, condition)
                row['expected_return_pct'] = None if row['expected_return'] is None else 100 * row['expected_return']
                result['predictions'][h] = row
                if forecast is not None:
                    result['forecasts'][h] = forecast
            except Exception as exc:
                result['predictions'][h] = dict(prediction='INVALID',
                    reason='validation_failed' if isinstance(exc, ValueError) else 'generation_failed')
                errors[h] = [f'{type(exc).__name__}: {exc}']
    result['failure'] = 'BaselineFailure' if len(errors) == 3 else None
    result['final_validation'] = c.final_validation(result['predictions'], errors)
    result['local_elapsed_seconds'] = time.perf_counter() - started
    return result


def initial_record(record):
    result = {k:deepcopy(record[k]) for k in ('case_id', 'condition', 'original_input_sha256')}
    result.update(predictions={}, failure=None, execution='saved_initial_numeric_diagnostic_only')
    calls = [call for call in record['calls'] if call['phase'] == 'final']
    if len(calls) != 1:
        raise ValueError('Expected exactly one saved initial final call')
    response = calls[0]['response']
    raw = json.loads(response['content'])
    if response['finish_reason'] != 'stop' or response.get('refusal'):
        raise ValueError('Incomplete saved response; do not score truncated content as a forecast')
    for h in sf.HORIZONS:
        try:
            multiple = raw[f'd{h}']['scale_multiple']
            if multiple is None:
                row = dict(prediction='INVALID', reason='abstained', expected_return_pct=None)
            else:
                scale = record['report']['context']['magnitude_reference'][h]['std_return_pct']
                if not c.finite(multiple) or not c.finite(scale) or scale <= 0:
                    raise ValueError('Invalid scale/multiplier')
                number = round(multiple * scale, 4)
                if not math.isfinite(number) or number < -100:
                    raise ValueError('Impossible or nonfinite return')
                row = dict(prediction='UP' if number > 0 else 'NON_UP', reason='valid', expected_return_pct=number)
        except (KeyError, TypeError, ValueError):
            row = dict(prediction='INVALID', reason='malformed_report')
        result['predictions'][h] = row
    return result


def layer_scores(cases, records, conditions):
    aligned = sf.align(cases, records, conditions)
    output = {}
    for condition in conditions:
        output[condition] = {}
        for h in sf.HORIZONS:
            rows = [aligned[case['id'], condition][h] for case in cases]
            golds = [case['targets'][h]['gold'] for case in cases]
            magnitude = (dict(status='not_applicable', numeric_n=None, numeric_coverage=None,
                mae_percentage_points=None, rmse_percentage_points=None)
                if condition in ('always_up', 'momentum_20') else dict(status='measured',
                    **sf.return_metrics([gold_pct(case, h) for case in cases], rows)))
            output[condition][h] = dict(direction=sf.metrics(golds, rows), magnitude=magnitude)
    return output


def gold_pct(case, h):
    value = case['targets'][h]['price_return']
    return 100 * float(Fraction(int(value['numerator']), int(value['denominator'])))


def explanation_queue(records, source):
    queue, counts = [], {condition:Counter() for condition in LLMS}
    for record in records:
        repair = record['report'].get('semantic_repair') or {}
        for h in sf.HORIZONS:
            key = f'd{h}'
            accepted = record['predictions'][h]['reason'] in ('valid', 'abstained')
            revised = key in repair.get('accepted_horizons', [])
            final = record['report']['forecasts'].get(key)
            options = repair.get('constrained_counter_options', {}).get(key, [])
            n = counts[record['condition']]
            n['periods'] += 1
            n['initial_accepted'] += accepted and not revised
            n['repair_accepted'] += accepted and revised
            n['rejected'] += not accepted
            n['code_counter_selected_from_offered_options'] += bool(final and final['counter_condition'] in options)
            n['code_counter_prefix_present'] += bool(final and final['counter_condition'].startswith('코드 제공'))
            queue.append(dict(review_id=f'review_{len(queue)+1:04d}', case_id=record['case_id'],
                condition=record['condition'], horizon=h, source=source,
                record_selector=dict(case_id=record['case_id'], condition=record['condition']),
                original_location=f'calls[phase=final].response.content.{key}',
                evidence_location='calls[phase=final].request.messages[user].content.basis',
                final_location=f'report.forecasts.{key}',
                repair_location=f'report.semantic_repair.patches.{key}',
                acceptance=record['predictions'][h]['reason'], review_status='unreviewed',
                ai_reviews=[], human_reviews=[]))
    return queue, {condition:dict(count) for condition,count in counts.items()}


def common_magnitude(cases, records):
    aligned = sf.align(cases, records, list(BASELINES + LLMS))
    compared = ('hold_price', 'arima', 'single_llm', 'generic_panel')
    output = {}
    for h in sf.HORIZONS:
        output[h] = {}
        for other in compared:
            selected = [case for case in cases if all(
                aligned[case['id'], condition][h]['reason'] == 'valid'
                and c.finite(aligned[case['id'], condition][h].get('expected_return_pct'))
                for condition in ('specialist_panel', other))]
            output[h][f'specialist_panel-{other}'] = dict(n=len(selected),
                case_ids=[case['id'] for case in selected],
                metrics={condition:sf.return_metrics([gold_pct(case, h) for case in selected],
                    [aligned[case['id'], condition][h] for case in selected])
                    for condition in ('specialist_panel', other)})
    return output


def run(output):
    import numpy, scipy, statsmodels
    contract = read(CONTRACT)
    if contract['model_api_calls_allowed'] != 0 or contract['model_cost_budget_usd'] != 0:
        raise ValueError('This runner is restricted to zero-model-call evaluation')
    if statsmodels.__version__ != arima.POLICY['statsmodels_version']:
        raise ValueError('Pinned ARIMA runtime mismatch')
    manifest = read(ROOT / contract['input_manifest'])
    llm_dir = ROOT / contract['saved_llm_run']
    llm_plan = read(llm_dir / 'plan.json')
    if llm_plan['forecast_policy'] != contract['saved_llm_policy']:
        raise ValueError('Saved LLM policy mismatch')
    checked(llm_plan['original_input_manifest'])
    if reference(contract['input_manifest']) != llm_plan['original_input_manifest']:
        raise ValueError('LLM and baseline manifests must be identical')
    gold_ref = reference(contract['gold'])
    if gold_ref != llm_plan['gold']:
        raise ValueError('Frozen gold identity differs')
    if len(manifest['cases']) != 40 or len({e['as_of'][:10] for e in manifest['cases']}) != 20:
        raise ValueError('Expected all 40 cases and 20 date clusters')
    prepared = []
    for entry in manifest['cases']:
        packet, calendar = checked(entry['packet']), checked(entry['calendar'])
        if c.sha(packet) != entry['input_sha256']:
            raise ValueError('Canonical packet identity mismatch')
        retrospective_context(packet, calendar, {})
        prepared.append((packet, calendar))
    sources = [reference(CONTRACT), reference(contract['input_manifest']), gold_ref,
        *[reference(llm_dir / name) for name in ('plan.json', 'predictions.json', 'scores.json', 'summary.json')],
        *[ref for e in manifest['cases'] for ref in (e['packet'], e['calendar'])],
        *[reference(name) for name in CODE]]
    plan = dict(contract=contract, sources=sources, arima_policy=arima.POLICY,
        runtime=dict(python=platform.python_version(), numpy=numpy.__version__, scipy=scipy.__version__,
            statsmodels=statsmodels.__version__), baseline_workflows=160, baseline_periods=480,
        candidate_attempt_cap=360, model_call_cap=0, execution_passes=1,
        existing_llm_workflows_reused=120, original_scores_overwritten=False)
    output.mkdir(parents=True, exist_ok=False)
    save(output / 'plan.json', plan)
    for name in CODE:
        dest = output / 'source_code' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / name).read_bytes())
    generated = []
    started = time.perf_counter()
    for index, (packet, calendar) in enumerate(prepared, 1):
        for condition in BASELINES:
            record = baseline_record(packet, calendar, condition)
            save(output / 'results' / f"{packet['id']}__{condition}.json", record)
            generated.append(record)
        print(f'{index}/40 {packet["id"]} ARIMA {generated[-1]["final_validation"]["status"]}', flush=True)
    save(output / 'baseline_predictions.json', generated)
    save(output / 'generation_complete.json', dict(predictions=reference(output / 'baseline_predictions.json'),
        plan=reference(output / 'plan.json'), local_elapsed_seconds=time.perf_counter()-started,
        model_api_calls=0, model_cost_usd='0', gold_contents_loaded=False))
    # Only this phase reads outcome labels; fitting functions never receive them.
    for ref in sources:
        if sha_file(ROOT / ref['path']) != ref['sha256']:
            raise ValueError('Source changed during run')
    gold = checked(gold_ref)
    cases = gold['cases']
    llms = read(llm_dir / 'predictions.json')
    initials = [initial_record(record) for record in llms]
    accepted = generated + llms
    prediction = generated + initials
    layers = dict(prediction=layer_scores(cases, prediction, contract['conditions']),
                  acceptance=layer_scores(cases, accepted, contract['conditions']))
    old = read(llm_dir / 'scores.json')['domain_direction_and_magnitude']
    for condition in LLMS:
        for h in sf.HORIZONS:
            assert layers['acceptance'][condition][h]['direction'] == old[condition][h]['direction']
            magnitude = dict(layers['acceptance'][condition][h]['magnitude'])
            magnitude.pop('status')
            assert magnitude == old[condition][h]['magnitude']
    assert len(llms) == 120 and len(accepted) == 280
    queue, explanations = explanation_queue(llms, reference(llm_dir / 'predictions.json'))
    save(output / 'explanation_review_queue.json', dict(scope='Outcome-hidden pointers; unreviewed, not condition-blinded',
        dimensions=contract['layers']['explanation']['dimensions'], rows=queue,
        human_reviewed_periods=0, ai_reviewed_periods=0, semantic_quality=None))
    costs = {condition:dict(historical_calls=sum(len(r['calls']) for r in llms if r['condition']==condition),
        historical_usage_cost_usd=str(sum((Decimal(call['response']['transport']['cost_usd'])
            for r in llms if r['condition']==condition for call in r['calls']), Decimal(0)))) for condition in LLMS}
    assert sum(Decimal(v['historical_usage_cost_usd']) for v in costs.values()) == Decimal(read(llm_dir/'summary.json')['known_usage_cost_usd'])
    candidate_counts = Counter(candidate['status'] for r in generated if r['condition']=='arima'
        for candidate in r['arima_audit']['candidates'])
    summary = dict(scope=contract['scope'], contract=reference(CONTRACT), model_api_calls=0,
        model_cost_usd='0', human_reviews=0, untouched_holdout=False, strict_point_in_time_eligible=False,
        local_baseline_workflows=160, local_baseline_periods=480, saved_llm_workflows_reused=120,
        saved_llm_periods_reused=360, conditions=contract['conditions'], cases=40, date_clusters=20,
        historical_llm_accounting=costs, arima_candidate_status=dict(candidate_counts),
        selected_arima_orders=dict(Counter(str(r['arima_audit']['selected']['order']) for r in generated
            if r['condition']=='arima' and 'selected' in r['arima_audit'])),
        local_elapsed_seconds=sum(r['local_elapsed_seconds'] for r in generated),
        baseline_failures=sf.failure_summary(generated), explanation_interventions=explanations,
        explanation_quality=dict(status='unreviewed', semantic_accuracy=None, validator_fp_rate=None,
            validator_fn_rate=None, review_queue_periods=len(queue)),
        verified_saved_score_groups=9, layers=layers,
        paired_numeric_support={name:common_magnitude(cases, rows)
            for name,rows in [('prediction', prediction), ('acceptance', accepted)]},
        generation_complete=reference(output / 'generation_complete.json'))
    save(output / 'comparison.json', summary)
    lines = ['# 기존40건 기준 모델 비교 — 2026-10-21', '',
        '노출된 사후 재현 자료. A/B/C는 저장v15 재사용, 기준4조건은 새 로컬 계산. 실제 모델 호출0/$0.',
        '숫자 진단은 설명·인용의 정당성을 보증하지 않는다. 설명 검수360기간은 미검수이며 품질 점수NA.', '']
    for layer in ('prediction', 'acceptance'):
        lines += [f'## {layer}', '', '| 기간 | 조건 | 적중/40 | 유효방향/40 | MCC | 수치n/40 | MAE %p |',
            '|---|---|---:|---:|---:|---:|---:|']
        for h in ('7','1','30'):
            for condition in contract['conditions']:
                row=layers[layer][condition][h]; d,m=row['direction'],row['magnitude']
                fmt=lambda value:'NA' if value is None else f'{value:.4f}'
                lines.append(f'| {h} | {condition} | {d["correct_n"]}/40 | {d["valid_n"]}/40 | '
                    f'{fmt(d["mcc_all"])} | {m["numeric_n"] if m["numeric_n"] is not None else "비적용"} | {fmt(m["mae_percentage_points"])} |')
        lines.append('')
    lines += ['공통 수치 사례 비교·실패·후보선택·과거비용은 comparison.json, 예측/달력 감사는 results/에 보존했다.',
        '후보 실패는 재시도하지 않았고 새 모델 생성·사람 검수·당시 판본 인증·미노출 평가를 수행하지 않았다.', '']
    (output / 'RESULTS.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps(dict(output=str(output), candidate_status=dict(candidate_counts), model_api_calls=0), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.output.resolve())
