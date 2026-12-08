"""Frozen retrospective ACL18 comparison. prepare/mock never read gold or call APIs.

Reuse the archived inputs/feature interpretation and current MAPS validators.
Live runs require a separately authorized added budget; no retry or partial-case replay.
"""
import argparse
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import importlib
import json
import os
from pathlib import Path
import random
import re
import sys

import httpx
from benchmarks import contribution as c
from benchmarks.request_runner import RequestRunner, PRICING, money, usage_cost, reservation
from benchmarks.score_forecasts import metrics
import independent_reasoning as ir
from evidence_contract import COMPANY_ALIASES
from role_prompts import BOUNDARY, ROLE_RULES
from financial_claims import FINANCIAL_SCOPE_RULES

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT.parent / 'All_Agent'
OLD_RUN = 'graduation_acl18_test300_v1'
PREVIOUS_RUN = ROOT/'benchmarks/runs/acl18_maps_compare_20261018_v2'
VARIANTS = dict(A='single_direct', B='single_review_budget_control', C='adapted_specialist_panel')
GENERATION = dict(model_snapshot=PRICING['model'], temperature=0, seed=20260929,
                  retries=0, initial_token_limit=2200, final_token_limit=10000)
POLICY_VERSION = 'acl18_forecast_contract_v2'
TEXT_LIMIT = 480
CODE = ['benchmarks/acl18_compare.py', 'benchmarks/request_runner.py', 'benchmarks/contribution.py',
        'benchmarks/score_forecasts.py', 'independent_reasoning.py', 'role_prompts.py',
        'evidence_contract.py', 'evidence_claims.py', 'financial_claims.py', 'evidence_time.py']


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())


def legacy():
    # Keep the current benchmarks package; archived helpers use top-level imports.
    before = list(sys.path)
    try:
        sys.path.insert(0, str(ARCHIVE / 'benchmarks'))
        bound = importlib.import_module('acl18_bound_facts')
        runner = importlib.import_module('run_evaluation')
        scoring = importlib.import_module('score')
    finally:
        sys.path[:] = before
    for module in (bound, runner, scoring):
        if not Path(module.__file__).resolve().is_relative_to(ARCHIVE):
            raise ValueError('Unexpected legacy module origin')
    return bound, runner, scoring


def load_inputs():
    bound, runner, _ = legacy()
    plan, cases = runner.load_plan(OLD_RUN)
    identities = set()
    for case in cases:
        header = case['prompt'].splitlines()[0]
        if (re.findall(r'\b\d{4}-\d{2}-\d{2}\b', header) != [case['target_date']]
                or [x.lower() for x in re.findall(r'\$([A-Za-z][A-Za-z0-9_.-]*)', header)] != [case['ticker'].lower()]):
            raise ValueError('Input header/metadata mismatch')
        bound.facts(case)  # Includes strict dates, feature columns and field allowlist.
        identities.add((case['target_date'], case['ticker']))
    if len(cases) != 300 or len(identities) != 300:
        raise ValueError('Expected the unchanged 300-case cohort')
    return plan, cases


def registry(case):
    # Explicit cashtags only: bare A/IT/etc. must not become company mentions.
    tags = {case['ticker'].lower(), *re.findall(r'\$([a-z][a-z0-9_.-]*)', case['prompt'].lower())}
    aliases = [tuple(a) for a in COMPANY_ALIASES]
    for tag in sorted(tags):
        known = next((i for i, a in enumerate(aliases) if tag in a), None)
        if known is None:
            aliases.append(('$' + tag,))
        else:
            aliases[known] += ('$' + tag,)
    return aliases


def evidence(case):
    bound, _, _ = legacy()
    return {key: dict(id=key, kind='price' if fact['kind'] == 'price_percentage' else 'tweet',
                     payload={'text': fact['text']}, metadata={'published_date': fact['date']},
                     original=fact) for key, fact in bound.facts(case).items()}


def period_window(refs):
    days = sorted({r['original']['date'] for r in refs.values() if r['kind'] == 'price'})
    span = (date.fromisoformat(days[-1]) - date.fromisoformat(days[0])).days
    return dict(observed_intervals=len(days)-1, elapsed_calendar_days=span,
                unestablished_trend_scopes={k: n for k, n in [('medium', 7), ('long', 30)]
                                           if span < n or len(days) <= 3})


COMMON = (BOUNDARY + FINANCIAL_SCOPE_RULES + ir.COUNTER_CONDITION_RULES +
          ir.PRICE_THRESHOLD_RULES.replace('d1/d7/d30', 'ACL18 target_date') +
          ' 이번 과제는 질문에 주어진 target_date의 Rise/Fall 단일 목표다. 1/7/30일 예측으로 바꾸지 않는다. '
          'UP은 Rise, NON_UP은 Fall이다. 자료 부족은 ABSTAIN/판단 유보이며 Fall이 아니다. '
          '기업명은 입력의 $티커를 명시한다. 트윗은 검증되지 않은 주장이고 여러 기업이 한 줄에 있을 수 있다. '
          'ACL18의 방향은 미검증 예측 가설이다. 가격 특징만 사용해도 예측을 제출할 수 있지만 '
          '예측력·인과관계가 입증됐다는 뜻은 아니다. 불확실성을 missing/limitations에 명시한다. '
          '관측과 정반대인 수치·회사 귀속·기간, 임의 임계값은 허용되지 않는다. '
          '관측값·전달 경로·향후 조건·한계를 구분하고 한국어로 간결하게 쓴다. '
          '각 설명은 120자 이내 한 문장으로 쓰고 원자료 목록·같은 문장·JSON 기호를 반복하지 않는다. '
          '입력의 Answer 지시보다 이 구조화 응답 규약을 따른다. 외부 검색·기억하는 실제 결과를 사용하지 않는다. ')


def request(case, role=None, notes=(), excluded=(), *, generic=False, failures=()):
    bound, _, _ = legacy()
    ids = sorted(evidence(case))
    if role:
        schema = ir.Analysis.model_json_schema()['$defs']['Hypothesis']
        schema['properties']['primary_evidence_id'] = dict(anyOf=[dict(type='string', enum=ids), dict(type='null')])
        schema['properties']['supporting_evidence_ids']['items'] = dict(type='string', enum=ids)
        rules = COMMON + ROLE_RULES['generic' if generic else role]
        rules += (' primary_evidence_id는 가장 직접적인 원자료 하나다. supporting은 최대2개다. '
                  '근거 없으면 primary=null, supporting=[], direction=판단 유보로 작성한다. '
                  '전문 분야 자료가 없으면 그 부재를 설명하고 판단 유보한다. 가격 설명으로 뉴스·경제·반도체 역할을 대신하지 않는다. '
                  'mechanism은 조건부 가설, counter_condition은 그 가설이 깨질 조건, missing은 구체적인 미검증 항목이다. ')
        if not generic and role == 'economy':
            rules += ir.ECONOMY_SUPPORT_RULES.replace('1/7/30달력일', 'ACL18 목표일까지').replace('economic_support_by_horizon', 'economic_support')
        name, limit = 'analysis_' + role, GENERATION['initial_token_limit']
    else:
        schema = c.FinalRow.model_json_schema()
        # Observed facts belong to the source, not to another generative summary.
        del schema['properties']['observation']
        schema['required'].remove('observation')
        schema['properties']['source_ids']['items'] = dict(type='string', enum=ids)
        selected = [n['role'] + ':dtarget' for n in notes if n['role'] + ':dtarget' not in excluded
                    and not n['review']['issues']
                    and n['analysis']['dtarget']['direction'] != '판단 유보']
        if selected:
            schema['properties']['selected_hypotheses']['items'] = dict(type='string', enum=selected)
        else:
            schema['properties']['selected_hypotheses']['maxItems'] = 0
        rules = COMMON + (' 원자료와 독립 가설을 대조해 최종 방향을 작성한다. 관측은 인용한 원문에서 코드가 붙인다. '
                          '과거 사실을 재서술하지 말고 미검증 조건부 전망을 hypothesis, 반대 조건을 counter_condition, 한계를 limitations에 쓴다. '
                          'UP/NON_UP에는 실제 source_ids가 반드시 필요하다. 인용할 근거가 없으면 ABSTAIN이다. '
                          'selected_hypotheses는 실제 채택한 role:dtarget만 적고 그 primary를 source_ids에도 넣는다. '
                          'eligible_hypotheses_by_direction에서 최종 방향과 같은 가설만 선택한다. '
                          '분석이 없으면 []다. 제외된 가설은 채택하지 않는다. 유보는 표결에서 Fall이 아니다. ')
        name, limit = 'final', GENERATION['final_token_limit']
    payload = dict(case_id=case['id'], target_ticker='$'+case['ticker'], target_date=case['target_date'],
                   supplied_input=bound.render_input(case))
    if not role:
        admitted = [n for n in notes if n['role']+':dtarget' not in excluded and not n['review']['issues']]
        payload.update(independent_notes=[dict(role=n['role'], analysis=n['analysis'],
                           warnings=n['review'].get('warnings', [])) for n in admitted],
                       excluded_hypotheses=[dict(id=n['role']+':dtarget', issues=n['review']['issues'])
                           for n in notes if n not in admitted], analysis_failures=list(failures),
                       eligible_hypotheses_by_direction={direction:[n['role']+':dtarget' for n in admitted
                           if n['analysis']['dtarget']['direction'] in kinds] for direction,kinds in
                           [('UP', ('Bullish',)), ('NON_UP', ('Bearish','Neutral'))]})
    return dict(model=GENERATION['model_snapshot'], temperature=0, seed=GENERATION['seed'], max_tokens=limit,
                messages=[dict(role='system', content=rules), dict(role='user', content=json.dumps(payload, ensure_ascii=False))],
                response_format=dict(type='json_schema', json_schema=dict(name=name, strict=True, schema=schema)))


def checks(case, ids, direction, mechanism, counter, missing, *, role=None, observation='', economy=False):
    sources = evidence(case)
    refs = [sources[key] for key in ids]
    review = ir.company_attribution_review('$'+case['ticker'], refs, mechanism, observation,
                                            company_aliases=registry(case))
    issues = review['issues']
    issues += ir.limitation_issues(missing)
    issues += ir.counter_condition_issues(direction, mechanism, counter)
    # ACL18 tests predictive hypotheses. Lack of validated forecasting skill is
    # uncertainty to report, not evidence of a malformed/contradictory answer.
    # Keep the domestic/production gate unchanged in independent_reasoning.py.
    warnings = ([] if direction in ('판단 유보', 'ABSTAIN') else
                ['predictive_validity_not_established', *ir.price_only_forecast_issues(refs)])
    if role in (None, 'market'):
        issues += ir.price_threshold_issues(mechanism, counter, missing)
    if role == 'market' and direction == 'Neutral' and ir.price_claim_denied(mechanism):
        issues.append('uncertainty_is_not_neutral')
    if (economy or role == 'economy') and direction not in ('판단 유보', 'ABSTAIN'):
        anchor = max(s['original']['date'] for s in sources.values())
        days = (date.fromisoformat(case['target_date']) - date.fromisoformat(anchor)).days
        issues += ir.economy_support_issues('$'+case['ticker'], refs, days, anchor, company_aliases=registry(case))
    if any(s['kind'] == 'price' for s in refs):
        for text in (observation, mechanism):
            issues += ir.price_history_issues(text, {}, window=period_window(sources))
    return dict(review, issues=sorted(set(issues)), warnings=warnings,
                status='needs_review' if issues else 'contract_checked', policy_version=POLICY_VERSION)


def validate_note(case, raw, role, *, generic=False):
    row = ir.Hypothesis.model_validate(c.decode_json(raw), strict=True).model_dump()
    ids = ([row['primary_evidence_id']] if row['primary_evidence_id'] else []) + row['supporting_evidence_ids']
    if (not set(ids) <= evidence(case).keys() or len(ids) != len(set(ids))
            or any(ir.limitation_issues(row[k]) for k in ('mechanism', 'counter_condition', 'missing'))
            or any(len(row[k]) > TEXT_LIMIT for k in ('mechanism', 'counter_condition', 'missing'))
            or (row['primary_evidence_id'] is None and (ids or row['direction'] != '판단 유보'))):
        raise ValueError('Invalid analysis source or text')
    review = checks(case, ids, row['direction'], row['mechanism'], row['counter_condition'], row['missing'],
                    role='generic' if generic else role)
    return dict(role=role, role_instruction='generic' if generic else role, analysis={'dtarget': row},
                bound_observations=[evidence(case)[key]['original'] for key in ids], review=review)


def validate_output(case, raw, notes):
    decoded = c.decode_json(raw)
    if not isinstance(decoded, dict) or 'observation' in decoded:
        raise ValueError('Observation must be bound from sources by code')
    row = c.FinalRow.model_validate(dict(decoded, observation='Source binding pending'), strict=True).model_dump()
    if any(len(row[k]) > TEXT_LIMIT for k in ('hypothesis', 'counter_condition', 'limitations')):
        raise ValueError('Final text exceeds contract limit')
    adjustments = c.bind_final_row('target', row, set(evidence(case)), notes)
    c.validate_final_row('target', row, set(evidence(case)), notes)
    observations = [evidence(case)[key]['original'] for key in row['source_ids']]
    row['observation'] = '\n'.join(f"{x['source_id']} [{x['kind']}]: {x['text']}" for x in observations) or '인용한 원자료 없음.'
    review = checks(case, row['source_ids'], row['direction'], row['hypothesis'], row['counter_condition'],
                    row['limitations'],
                    economy=any(k.startswith('economy:') for k in row['selected_hypotheses']) and
                            any(n['role_instruction'] == 'economy' for n in notes))
    for note in notes:
        if note['role']+':dtarget' in row['selected_hypotheses']:
            review['issues'] += note['review']['issues']
            review['warnings'] += note['review'].get('warnings', [])
    review['issues'] = sorted(set(review['issues']))
    review['warnings'] = sorted(set(review['warnings']))
    if review['issues']:
        normalized = dict(prediction='INVALID', reason='validation_failed')
    elif row['direction'] == 'ABSTAIN':
        normalized = dict(prediction='INVALID', reason='abstained')
    else:
        normalized = dict(prediction=row['direction'], reason='valid')
    return dict(final=row, bound_observations=observations, observation_origin='source_bound',
                binding_adjustments=adjustments, review=review, normalized=normalized)


def run_case(case, variant, generate):
    notes, failures, calls = [], [], []
    def call(req):
        response = generate(req)
        calls.append(dict(phase=req['response_format']['json_schema']['name'], response=response))
        if response.get('transport', {}).get('blocked_reason'):
            raise RuntimeError('Transport blocked; partial case cannot be replayed')
        return response
    for role in (() if variant == 'A' else ir.ROLES):
        response = call(request(case, role, generic=variant == 'B'))
        try:
            if response.get('finish_reason') != 'stop' or response.get('refusal'):
                raise ValueError('Generation failed or truncated')
            notes.append(validate_note(case, response.get('content'), role, generic=variant == 'B'))
        except (ValueError, TypeError) as exc:
            failures.append(dict(role=role, error=str(exc)))
    excluded = [n['role']+':dtarget' for n in notes if n['review']['issues']]
    response = call(request(case, notes=notes, excluded=excluded, failures=failures))
    try:
        if response.get('finish_reason') != 'stop' or response.get('refusal'):
            outcome = dict(normalized=dict(prediction='INVALID', reason='generation_failed'))
        else:
            outcome = validate_output(case, response.get('content'), notes)
    except (ValueError, TypeError) as exc:
        outcome = dict(normalized=dict(prediction='INVALID', reason='malformed_report'), error=str(exc))
    return dict(id=case['id'], variant=variant, input_sha256=c.sha(case), notes=notes, analysis_failures=failures,
                excluded=excluded, calls=calls, **outcome)


def mock_http(req):
    wire = json.loads(req.content)
    name = wire['response_format']['json_schema']['name']
    note = dict(primary_evidence_id=None, supporting_evidence_ids=[], direction='판단 유보',
                mechanism='제공 자료만으로 목표일 방향 가설을 확정할 수 없다.',
                counter_condition='채택한 방향 가설이 없으며 추가 기업 근거를 확인해야 한다.',
                missing='트윗 주장의 진위와 목표일 가격에 전달되는 경로는 검증되지 않았다.')
    final = dict(direction='ABSTAIN', source_ids=[], selected_hypotheses=[], hypothesis=note['mechanism'],
                 counter_condition=note['counter_condition'], limitations=note['missing'])
    return httpx.Response(200, json=dict(id='mock', object='chat.completion', created=0, model=PRICING['model'],
        service_tier='default', choices=[dict(index=0, finish_reason='stop', message=dict(role='assistant',
        content=json.dumps(final if name == 'final' else note, ensure_ascii=False)))],
        usage=dict(prompt_tokens=1000, completion_tokens=100, total_tokens=1100)))


def budget_receipt():
    handoff = read(ROOT/'docs/results/budget_handoff.json')
    folder = ARCHIVE / handoff['prior_run']
    hashes = read(folder/'result_hashes.json')
    for name, expected in hashes.items():
        if digest(folder/name) != expected:
            raise ValueError('Prior budget receipt hash mismatch: '+name)
    manifest = read(folder/'input_manifest.json')
    plan_path = ARCHIVE/'benchmarks/runs/peer_review_20261016_prepare_v2/plan.json'
    # The manifest pins the preparation plan which carries forward all older reserves.
    if digest(plan_path) not in json.dumps(manifest):
        raise ValueError('Prior preparation plan not pinned')
    plan = read(plan_path)
    for name, expected in plan['prior_hashes'].items():
        if digest(Path(plan['prior_run'])/name) != expected:
            raise ValueError('Earlier budget receipt mismatch')
    journal = read(folder/'api_journal.json')
    total = sum((usage_cost(row['usage'], 10000) for row in journal), Decimal(0))
    opening = money(str(handoff['accounted_usd']))
    carried = Decimal(str(plan['prior_cost_and_unknown_reservations_usd']))
    if abs(carried + total - opening) > Decimal('0.000000000001'):
        raise ValueError('Prior budget reconciliation failed')
    receipt = dict(opening_accounted_usd=str(opening), existing_cap_usd=str(handoff['shared_cap_usd']),
                remaining_usd=str(handoff['remaining_usd']), unresolved_prior_reserved_usd=str(handoff['unknown_reserved_usd']),
                prior_journal_cost_usd=str(total), prior_journal_calls=len(journal),
                source_hashes={str(folder/name): value for name, value in hashes.items()},
                handoff_sha256=digest(ROOT/'docs/results/budget_handoff.json'),
                reconciliation='Prior unknown reserves remain charged to the opening balance; no budget reset.')
    # Carry the completed 10/18 experiment forward; its old opening receipt is
    # preserved, but it must never become the opening balance of a new run.
    completed_audit = ROOT/'docs/results/acl18_compare_audit_20261018.json'
    if completed_audit.exists():
        audit = read(completed_audit)
        prior = ROOT/'benchmarks/runs/acl18_maps_compare_20261018_v2'
        for name, expected in audit['artifacts_sha256'].items():
            if digest(prior/name) != expected:
                raise ValueError('Completed ACL18 receipt changed: '+name)
        state = read(prior/'live/state.json')
        known = sum((money(row['ledger']['known_usage_cost_usd']) for row in state['completed']), Decimal(0))
        if (len(state['completed']) != 300 or money(audit['opening_accounted_usd']) != opening
                or opening + known != money(state['accounted_usd'])
                or known != money(audit['cost_usd']) or state['accounted_usd'] != audit['closing_accounted_usd']
                or any(row['ledger']['unknown_cost_requests'] for row in state['completed'])):
            raise ValueError('Completed ACL18 cost reconciliation failed')
        receipt.update(opening_accounted_usd=state['accounted_usd'],
                       existing_cap_usd=str(opening + money(audit['approved_additional_usd'])),
                       remaining_usd=audit['additional_unused_usd'], available_for_new_run_usd='0',
                       completed_acl18_cost_usd=str(known), completed_audit_sha256=digest(completed_audit),
                       completed_state_sha256=digest(prior/'live/state.json'),
                       reconciliation='Completed ACL18 cost and prior unknown reserves carried forward; unused approval is scoped to the completed run.')
    return receipt


def prepare(folder):
    old_plan, cases = load_inputs()
    previous_plan, previous_cases = read(PREVIOUS_RUN/'plan.json'), read(PREVIOUS_RUN/'inputs.json')
    previous_state = verified_state(PREVIOUS_RUN/'live', previous_plan, previous_cases, mock=False)
    if c.sha(previous_cases) != c.sha(cases) or len(previous_state['completed']) != 300:
        raise ValueError('Previous MAPS cohort must be complete and identical')
    bound, _, _ = legacy()
    archive_manifest = read(ARCHIVE/'benchmarks/runs/acl18_test300_analysis_v1/manifest.json')['inputs']
    original = {name: value for name, value in archive_manifest.items()
                if name in ['benchmarks/plans/'+OLD_RUN+'.json', 'benchmarks/prepared/inputs/finben_acl18/test.jsonl']
                or name.startswith('benchmarks/runs/'+OLD_RUN+'/') and name.endswith('.jsonl')}
    for name, value in original.items():
        if digest(ARCHIVE/name) != value:
            raise ValueError('Archived original changed: '+name)
    summary_name = 'benchmarks/evaluation_results/'+OLD_RUN+'.json'
    original[summary_name] = digest(ARCHIVE/summary_name)
    encoder = bound.old.encoding()
    counts = []
    for case in cases:
        # Final input estimate excludes not-yet-generated notes; add the maximum below.
        requests = [request(case)] + [request(case, r, generic=g) for g in (True, False) for r in ir.ROLES]
        requests += [request(case), request(case)]
        counts.extend(len(encoder.encode(json.dumps(req, ensure_ascii=False))) + 64 for req in requests)
    input_estimate = sum(counts)
    added_notes = 600 * 4 * (GENERATION['initial_token_limit'] + 1800)
    max_output = 2400*GENERATION['initial_token_limit'] + 900*GENERATION['final_token_limit']
    plan = dict(version='maps_acl18_retrospective_v2', evidence_policy=POLICY_VERSION, created_at=datetime.now(timezone.utc).isoformat(),
        previous_run=dict(folder=str(PREVIOUS_RUN.relative_to(ROOT)), hashes={name:digest(PREVIOUS_RUN/name)
                          for name in ('plan.json','inputs.json','live/state.json','comparison.json')}),
        execution_enabled=False, cases=dict(eligible_packets=300, company_date_packets=300, ids=[x['id'] for x in cases]),
        generation=dict(GENERATION, monetary_budget=None), variants=VARIANTS, planned_calls=3300,
        old_selected_inputs_sha256=old_plan['selected_inputs_sha256'], inputs_sha256=c.sha(cases),
        current_code_sha256={name:digest(ROOT/name) for name in CODE}, original_sha256=original,
        helper_sha256={name:digest(ARCHIVE/'benchmarks'/name) for name in
                      ('acl18_bound_facts.py', 'acl18_contract_development.py', 'run_evaluation.py', 'run_pilot.py', 'score.py')},
        gold_sha256_expected=archive_manifest['benchmarks/prepared/labels/finben_acl18/test.jsonl'],
        budget=budget_receipt(), cost_estimate=dict(method='local o200k serialized request estimate; not provider billing or a guarantee',
            input_tokens_without_generated_notes=input_estimate, maximum_note_allowance_tokens=added_notes,
            maximum_output_tokens=max_output,
            no_cache_estimate_with_max_outputs_usd=str((Decimal(input_estimate+added_notes)*Decimal('.15')+Decimal(max_output)*Decimal('.60'))/1000000),
            conservative_transport_reservation_total_usd=str(2400*reservation(2200)+900*reservation(10000))),
        statistics=dict(primary='C_new-C_previous', secondary=['A_new-A_previous','B_new-B_previous',
                        'C_new-A_new','C_new-B_new','C_new-C_old'],
                        blocks=[20,10,40], replicates=2000, seed=20260929,
                        sampling='non-circular observed-date blocks; retain all tickers and paired variants',
                        strict_degenerate_mcc='NA; any undefined draw makes strict interval NA',
                        official_degenerate_mcc='0, following archived scorer',
                        interpretation='Report paired deltas and uncertainty. Lower coverage or higher failures is a tradeoff, not unqualified improvement. No claim based solely on Fall fallback.',
                        claim='Exploratory paired retrospective comparison; not a new held-out evaluation.'),
        scope=dict(target='Original ACL18 question/gold only; no domestic 1/7/30-day relabeling',
                   exposure='The old test300 scores and diagnostics were already exposed before this run.',
                   equal='Original 300 input IDs, dates, tickers, prompt evidence, gold, model snapshot, seed, temperature, A/B/C topology.',
                   changed='ACL18 v2 distinguishes unvalidated prediction warnings from contract errors; source-bound observations, admitted notes only, bounded prose; zero retries.',
                   source_allocation='Each analyst receives all original evidence, as in the old ACL18 adapter.',
                   unsupported='Cashtag matching is not issuer verification. Financial semantic parser still covers only its existing entities/phrases; tweet truth and free-text causal validity are not certified.',
                   normalized_prices='Original percentage semantics; current temporal guard receives dates only, never fabricated raw closes.',
                   scoring='Contract-admissible predictions, not certified facts/skill. Price-only forecasting remains a warning. Coverage/failures retained; separate Fall fallback.',
                   production_equivalence=False, human_review=False, labels_read_in_preparation=False))
    folder.mkdir(parents=True, exist_ok=False)
    write_new(folder/'plan.json', plan)
    write_new(folder/'inputs.json', cases)
    return plan


def verify(folder):
    plan, cases = read(folder/'plan.json'), read(folder/'inputs.json')
    if c.sha(cases) != plan['inputs_sha256'] or [x['id'] for x in cases] != plan['cases']['ids']:
        raise ValueError('Frozen inputs changed')
    for base, key in ((ROOT, 'current_code_sha256'), (ARCHIVE, 'original_sha256'), (ARCHIVE/'benchmarks', 'helper_sha256')):
        for name, expected in plan[key].items():
            if digest(base/name) != expected:
                raise ValueError('Frozen dependency changed: '+name)
    if budget_receipt() != plan['budget']:
        raise ValueError('Opening budget receipt changed')
    if plan.get('previous_run'):
        for name, expected in plan['previous_run']['hashes'].items():
            if digest(ROOT/plan['previous_run']['folder']/name) != expected:
                raise ValueError('Previous MAPS baseline changed: '+name)
    return plan, cases


def verified_state(target, plan, cases, *, mock):
    opening = plan['budget']['opening_accounted_usd']
    state_path = target/'state.json'
    state = read(state_path) if state_path.exists() else dict(completed=[], accounted_usd=opening)
    expected_dirs = {f'case-{i:04d}' for i in range(len(state['completed']))}
    if {p.name for p in target.glob('case-*')} != expected_dirs or (target/'halt.json').exists():
        raise ValueError('Incomplete/unknown case exists: do not replay; inspect the durable journal first')
    for i, entry in enumerate(state['completed']):
        for name, expected in entry['hashes'].items():
            if digest(target/name) != expected:
                raise ValueError('Completed case receipt changed')
        journal = [json.loads(line) for line in (target/f'case-{i:04d}/requests.jsonl').read_text(encoding='utf-8').splitlines()]
        ledger = entry['ledger']
        if (entry['id'] != cases[i]['id'] or ledger['opening_accounted_usd'] != opening
                or journal[-1].get('event') != 'run_closed' or journal[-1].get('ledger') != ledger
                or ledger['mode'] != ('mock_http' if mock else 'live') or ledger['attempted_requests'] != 11
                or ledger['actual_api_calls'] != (0 if mock else 11) or ledger['halted_reason']
                or ledger['unknown_cost_requests'] or ledger['blocked_requests']):
            raise ValueError('Checkpoint, execution mode or cost chain mismatch')
        opening = ledger['accounted_usd']
    if state['accounted_usd'] != opening:
        raise ValueError('Resume opening balance differs from the durable ledger')
    return state


def run(folder, *, mock=False, additional_budget=None, authorization=None):
    plan, cases = verify(folder)
    target = folder/('mock' if mock else 'live')
    if not mock and (additional_budget is None or not authorization or money(additional_budget) <= 0):
        raise ValueError('A concrete user-authorized additional USD limit and authorization note are required')
    if not mock and not os.environ.get('OPENAI_API_KEY'):
        from dotenv import dotenv_values
        key = dotenv_values(ARCHIVE/'.env').get('OPENAI_API_KEY')
        if not key:
            raise ValueError('OPENAI_API_KEY is unavailable')
        os.environ['OPENAI_API_KEY'] = key
    target.mkdir(exist_ok=True)
    _, old_runner, _ = legacy()
    with old_runner.run_lock(target):
        opening = money(plan['budget']['opening_accounted_usd'])
        cap = opening + (Decimal('100') if mock else money(additional_budget))
        protocol = dict(plan, execution_enabled=not mock, generation=dict(GENERATION, monetary_budget=str(cap)))
        if (target/'protocol.json').exists():
            if read(target/'protocol.json') != protocol:
                raise ValueError('Run protocol or authorized budget changed')
        else:
            write_new(target/'protocol.json', protocol)
            write_new(target/'authorization.json', dict(mode='mock' if mock else 'live', note=authorization,
                additional_budget_usd=additional_budget, prepared_plan_sha256=digest(folder/'plan.json')))
        state_path = target/'state.json'
        state = verified_state(target, plan, cases, mock=mock)
        for i, case in enumerate(cases):
            if i < len(state['completed']):
                continue
            verify(folder)
            run_dir = target/f'case-{i:04d}'
            runner = RequestRunner(run_dir, max_requests=11, max_cost_usd=str(cap),
                opening_accounted_usd=state['accounted_usd'], protocol_path=target/'protocol.json',
                mock_handler=mock_http if mock else None)
            try:
                results = []
                for variant in VARIANTS:
                    results.append(run_case(case, variant, runner))
                    if runner.halted:
                        raise RuntimeError('Unresolved transport cost; stopped without retry')
                write_new(run_dir/'results.json', results)
            except Exception as exc:
                write_new(target/'halt.json', dict(case_id=case['id'], index=i, error_type=type(exc).__name__,
                    ledger=runner.snapshot(), instruction='No automatic replay; preserve and reconcile requests.jsonl.'))
                raise
            finally:
                runner.close()
            state['accounted_usd'] = runner.snapshot()['accounted_usd']
            state['completed'].append(dict(id=case['id'], ledger=runner.snapshot(), hashes={
                str(p.relative_to(target)):digest(p) for p in (run_dir/'results.json', run_dir/'requests.jsonl', run_dir/'protocol.json')}))
            old_runner.save_json(state_path, state)
            print(json.dumps(dict(completed=i+1, total=len(cases), accounted_usd=state['accounted_usd'], mock=mock)), flush=True)
        return state


def raw_prediction(result):
    """Pre-review direction diagnostic; preserve abstentions and failed generation."""
    response = result['calls'][-1]['response']
    if response.get('finish_reason') != 'stop' or response.get('refusal'):
        return dict(prediction='INVALID', reason='generation_failed')
    try:
        direction = c.decode_json(response['content'])['direction']
        if direction not in ('UP','NON_UP','ABSTAIN'):
            raise ValueError('Unknown raw direction')
        return dict(prediction='INVALID' if direction == 'ABSTAIN' else direction,
                    reason='abstained' if direction == 'ABSTAIN' else 'valid')
    except (ValueError, TypeError, KeyError):
        return dict(prediction='INVALID', reason='malformed_report')


def score(folder):
    plan, cases = verify(folder)
    target = folder/'live'
    state = verified_state(target, plan, cases, mock=False)
    if len(state['completed']) != 300 or (target/'halt.json').exists():
        raise ValueError('Only a complete, unhalted frozen cohort may be scored')
    # Gold is first opened here, after all predictions and their hashes exist.
    labels_path = ARCHIVE/'benchmarks/prepared/labels/finben_acl18/test.jsonl'
    if digest(labels_path) != plan['gold_sha256_expected']:
        raise ValueError('Archived gold changed')
    labels = {r['id']:r for r in map(json.loads, labels_path.read_text(encoding='utf-8').splitlines())}
    if any(labels[x['id']]['answer'].lower() not in ('rise','fall') or
           labels[x['id']]['choices'] != ['Rise','Fall'] for x in cases):
        raise ValueError('Unexpected original gold vocabulary')
    gold = ['UP' if labels[x['id']]['answer'].lower() == 'rise' else 'NON_UP' for x in cases]
    _, _, old_score = legacy()
    rows = {v+'_new':[] for v in VARIANTS}
    raw_rows = {v+'_new':[] for v in VARIANTS}
    costs = {v:dict(prompt_tokens=0, cached_tokens=0, completion_tokens=0, calls=0,
                   usage_cost_usd=Decimal(0), no_cache_cost_usd=Decimal(0)) for v in VARIANTS}
    for i, case in enumerate(cases):
        results = read(target/f'case-{i:04d}/results.json')
        if [r['variant'] for r in results] != list(VARIANTS) or any(r['id'] != case['id'] or r['input_sha256'] != c.sha(case) for r in results):
            raise ValueError('Prediction alignment changed')
        for result in results:
            rows[result['variant']+'_new'].append(result['normalized'])
            raw_rows[result['variant']+'_new'].append(raw_prediction(result))
            cost = costs[result['variant']]
            for call in result['calls']:
                response, usage = call['response'], call['response']['usage']
                cost['calls'] += 1
                cost['prompt_tokens'] += usage['prompt_tokens']
                cost['completion_tokens'] += usage['completion_tokens']
                cost['cached_tokens'] += (usage.get('prompt_tokens_details') or {}).get('cached_tokens', 0)
                cost['usage_cost_usd'] += Decimal(response['transport']['cost_usd'])
                cost['no_cache_cost_usd'] += (Decimal(usage['prompt_tokens'])*Decimal('.15')+Decimal(usage['completion_tokens'])*Decimal('.6'))/1000000
    for variant, filename in VARIANTS.items():
        originals = old_score.read_rows(ARCHIVE/'benchmarks/runs'/OLD_RUN/(filename+'.jsonl'))
        indexed = {r['id']:r['prediction'] for r in originals}
        if set(indexed) != set(plan['cases']['ids']) or any(x.strip().lower() not in ('rise','fall') for x in indexed.values()):
            raise ValueError('Old outputs no longer meet original 300/300 strict validity')
        rows[variant+'_old'] = [dict(prediction='UP' if indexed[x['id']].strip().lower() == 'rise' else 'NON_UP', reason='valid') for x in cases]
    previous_comparison = None
    if plan.get('previous_run'):
        previous = ROOT/plan['previous_run']['folder']
        previous_state = verified_state(previous/'live', read(previous/'plan.json'), cases, mock=False)
        if len(previous_state['completed']) != 300:
            raise ValueError('Previous MAPS baseline is incomplete')
        previous_comparison = read(previous/'comparison.json')
        for variant in VARIANTS:
            rows[variant+'_previous'], raw_rows[variant+'_previous'] = [], []
        for i,case in enumerate(cases):
            for result in read(previous/'live'/f'case-{i:04d}'/'results.json'):
                if result['id'] != case['id'] or result['input_sha256'] != c.sha(case):
                    raise ValueError('Previous MAPS prediction alignment changed')
                rows[result['variant']+'_previous'].append(result['normalized'])
                raw_rows[result['variant']+'_previous'].append(raw_prediction(result))
    compatibility = {v:[r['prediction'] if r['prediction'] != 'INVALID' else 'NON_UP' for r in values] for v, values in rows.items()}
    result = dict(scope=plan['scope'], n=300, strict={v:metrics(gold, r) for v,r in rows.items()},
        raw_direction={v:metrics(gold,r) for v,r in raw_rows.items()},
        previous_maps_comparison=previous_comparison,
        legacy_fall_fallback={v:old_score.classification(gold,p) for v,p in compatibility.items()},
        costs={v:{k:str(x) if isinstance(x,Decimal) else x for k,x in cost.items()} for v,cost in costs.items()},
        budget_accounted_usd=state['accounted_usd'], generation_state_sha256=digest(target/'state.json'),
        archived_evaluation=read(ARCHIVE/'benchmarks/evaluation_results'/ (OLD_RUN+'.json')),
        paired=paired_statistics(cases, gold, rows, compatibility, plan['statistics']))
    if previous_comparison:
        raw_rules = dict(plan['statistics'], primary='C_new-C_previous',
                         secondary=['A_new-A_previous','B_new-B_previous'])
        raw_compatibility = {v:[r['prediction'] if r['prediction'] != 'INVALID' else 'NON_UP' for r in rr]
                             for v,rr in raw_rows.items()}
        result['raw_direction_paired'] = paired_statistics(cases, gold, raw_rows, raw_compatibility, raw_rules)
    write_new(folder/'comparison.json', result)
    return result


def paired_statistics(cases, gold, rows, compatibility, rules):
    _, _, old_score = legacy()
    groups = [[i for i,c in enumerate(cases) if c['target_date'] == day] for day in sorted({c['target_date'] for c in cases})]
    pairs = [rules['primary'], *rules['secondary']]
    observed = {v:metrics(gold,r) for v,r in rows.items()}
    observed_official = {v:old_score.classification(gold,p)['mcc'] for v,p in compatibility.items()}
    result = {'observed':{}}
    for pair in pairs:
        a,b = pair.split('-')
        result['observed'][pair] = {}
        for key in ('mcc_all','accuracy_all','coverage','official_mcc'):
            x,y = (observed_official[a],observed_official[b]) if key == 'official_mcc' else (observed[a][key],observed[b][key])
            result['observed'][pair][key] = None if x is None or y is None else x-y
    for block in rules['blocks']:
        rng = random.Random(rules['seed'])
        draws = {pair:{k:[] for k in ('mcc_all','accuracy_all','coverage','official_mcc')} for pair in pairs}
        for _ in range(rules['replicates']):
            dates = []
            # Same non-circular overlapping date sampling as archived ACL18 analysis.
            while len(dates) < len(groups):
                start = rng.randrange(len(groups)-block+1)
                dates.extend(range(start,start+block))
            indices = [i for day in dates[:len(groups)] for i in groups[day]]
            g = [gold[i] for i in indices]
            strict = {v:metrics(g,[r[i] for i in indices]) for v,r in rows.items()}
            official = {v:old_score.classification(g,[p[i] for i in indices])['mcc'] for v,p in compatibility.items()}
            for pair in pairs:
                a,b = pair.split('-')
                for key, values in draws[pair].items():
                    x,y = (official[a],official[b]) if key == 'official_mcc' else (strict[a][key],strict[b][key])
                    values.append(None if x is None or y is None else x-y)
        def interval(values):
            invalid = sum(x is None for x in values)
            if invalid:
                return dict(ci95=None, undefined_draws=invalid)
            ordered = sorted(values)
            def percentile(p):
                pos=(len(ordered)-1)*p
                low=int(pos)
                return ordered[low]+(ordered[min(low+1,len(ordered)-1)]-ordered[low])*(pos-low)
            return dict(ci95=[percentile(.025),percentile(.975)], undefined_draws=0)
        result[str(block)] = {pair:{key:interval(value) for key,value in d.items()} for pair,d in draws.items()}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare','mock','run','score'])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--additional-budget-usd')
    parser.add_argument('--authorization-note')
    args = parser.parse_args()
    if args.command == 'prepare':
        value = prepare(args.output)
        print(json.dumps(dict(planned_calls=value['planned_calls'], cost_estimate=value['cost_estimate'], budget=value['budget']['remaining_usd'])))
    elif args.command in ('run','mock'):
        run(args.output, mock=args.command == 'mock', additional_budget=args.additional_budget_usd, authorization=args.authorization_note)
    else:
        result = score(args.output)
        print(json.dumps(result['strict']))


if __name__ == '__main__':
    main()
