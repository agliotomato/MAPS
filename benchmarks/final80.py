"""Final evaluation helpers. No retrieval, label loading, API or product changes."""
from copy import deepcopy
from datetime import date, timedelta
import json
from statistics import median, stdev
import time

from benchmarks import contribution as c, score_forecasts as sf
from domain_reasoning import prepare, field_payload

PROTOCOL = c.ROOT / 'benchmarks/final80_protocol_v2.json'
PRIMARY = ('single_llm', 'generic_panel', 'specialist_panel')
HYBRIDS = {f'specialist_generalize_{role}': role for role in c.ROLES}
BASELINES = ('always_up', 'hold_price', 'momentum_20', 'arima')
CONDITIONS = (*PRIMARY, *HYBRIDS, *BASELINES)


def select_dates(common_sessions, exposed_dates, protocol):
    policy = protocol['cohort']
    eligible = sorted(set(common_sessions) - set(exposed_dates))
    eligible = [d for d in eligible if policy['candidate_start'] <= d <= policy['candidate_end']]
    for day in eligible:
        date.fromisoformat(day)
    n = policy['dates']
    if len(eligible) < n:
        raise ValueError(f'Need {n} eligible common dates; have {len(eligible)}')
    # Exact half-up integer rounding, with both endpoints retained.
    return [eligible[(2*i*(len(eligible)-1)+(n-1)) // (2*(n-1))] for i in range(n)]


def payload_hashes(packet):
    sources, excluded = c.domain_sources(packet)
    task = f"{packet['company_code']} 기준일: {packet['as_of'][:10]}, 1/7/30달력일"
    context, items, blocked = prepare(sources, task)
    return dict(input_sha256=c.sha(packet), effective_source_sha256=c.sha(sources),
                role_input_sha256={role:c.sha(field_payload(context, items, blocked, role)) for role in c.ROLES},
                excluded_derived_sources=excluded)


def source_audit(packet):
    """Inventory only: uniqueness does not establish useful technological content."""
    cutoff = c.timestamp(packet['as_of'])
    sources = packet['evidence']
    news = [s for s in sources if s['role'] == 'news']
    roles = {}
    for role in c.ROLES:
        selected = [s for s in sources if s['role'] == role]
        roles[role] = dict(count=len(selected), missing=not selected, sources=[])
        for s in selected:
            duplicates = [other['id'] for other in sources if other['id'] != s['id'] and
                          (other['origin'] == s['origin'] or c.sha(other['payload']) == c.sha(s['payload']))]
            roles[role]['sources'].append(dict(id=s['id'], kind=s['kind'], origin=s['origin'],
                published_at=s['available_at'], precision=s['precision'], version_ref=s['version_ref'],
                age_days=(cutoff-c.timestamp(s['available_at'])).total_seconds()/86400 if s['available_at'] else None,
                duplicate_source_ids=duplicates))
    tech = [s['id'] for s in sources if s['role'] == 'semiconductor' and s['kind'] == 'technology'
            and not any(s['origin'] == n['origin'] or c.sha(s['payload']) == c.sha(n['payload']) for n in news)]
    return dict(roles=roles, distinct_technology_source_ids=tech,
                technology_content_review_required=True, freshness_exclusion_threshold=None)


def volatility_regime(packet):
    rows = next(s['payload']['rows'] for s in packet['evidence'] if s['kind'] == 'price')
    if len(rows) < 273:
        return dict(group='unknown', reason='need_273_prior_closes', available_closes=len(rows))
    closes = [r['close'] for r in rows[-273:]]
    if any(not c.finite(x) or x <= 0 for x in closes):
        raise ValueError('Nonpositive/nonfinite volatility input')
    returns = [b/a-1 for a, b in zip(closes, closes[1:])]
    historical = [stdev(returns[i-20:i]) for i in range(20, 272)]
    current, threshold = stdev(returns[-20:]), median(historical)
    return dict(group='high' if current > threshold else 'low', current_std=current,
                historical_median=threshold, historical_windows=len(historical),
                input_sha256=c.sha(rows[-273:]), last_session=rows[-1]['trade_date'])


def event_regime(as_of, events, search_complete, protocol):
    if type(search_complete) is not bool:
        raise ValueError('Event search completeness must be an explicit boolean')
    cutoff = c.timestamp(as_of)
    start = cutoff - timedelta(days=7)
    matched, uncertain = [], []
    for event in events:
        if event['category'] not in protocol['regimes']['event_categories'] or not event['source_id']:
            raise ValueError('Unrecognized event category or absent evidence')
        lo = c.timestamp(event['publication_start'])
        hi = c.timestamp(event['publication_end']) if event.get('publication_end') else lo
        if hi < lo:
            raise ValueError('Reversed event publication interval')
        # For date/minute precision, upper endpoint is exclusive.
        if lo >= start and lo < cutoff and (hi <= cutoff if hi != lo else hi < cutoff):
            matched.append(event['source_id'])
        elif lo < cutoff and (hi > start if hi != lo else hi >= start):
            uncertain.append(event['source_id'])
    group = 'yes' if matched else 'no' if search_complete and not uncertain else 'unknown'
    return dict(group=group, source_ids=matched, uncertain_source_ids=uncertain,
                search_complete=search_complete, window_start=start.isoformat(), cutoff=cutoff.isoformat())


def mixed_records(packet, generic, specialist, role):
    hashes = payload_hashes(packet)
    for result, condition in ((generic, 'generic_panel'), (specialist, 'specialist_panel')):
        if result['case_id'] != packet['id'] or result['condition'] != condition:
            raise ValueError('Reuse case/condition mismatch')
        if result.get('input_audit') != hashes:
            raise ValueError('Reuse input/role hash mismatch')
        if [r['role'] for r in result.get('analyses', [])] != list(c.ROLES):
            raise ValueError('Missing dependency analyses; no automatic regeneration')
    return [deepcopy((generic if r == role else specialist)['analyses'][i]) for i, r in enumerate(c.ROLES)]


async def run_llm(packet, condition, generate, generation, *, parents=None, mock=False):
    started = time.perf_counter()
    audit = payload_hashes(packet)
    reuse = None
    try:
        if condition in HYBRIDS:
            if parents is None:
                raise ValueError('Missing dependency analyses; no automatic regeneration')
            reuse = mixed_records(packet, parents['generic_panel'], parents['specialist_panel'], HYBRIDS[condition])
        elif condition not in PRIMARY:
            raise ValueError('Unknown LLM condition')
    except ValueError as exc:
        return dict(case_id=packet['id'], condition=condition, original_input_sha256=c.sha(packet),
                    input_audit=audit, predictions=c.invalid('generation_or_validation_failed'),
                    failure='MissingOrMismatchedDependency', failure_detail=str(exc), calls=[], analyses=[],
                    elapsed_seconds=time.perf_counter()-started)
    result = await c.run_domain_condition(packet, 'specialist_panel' if reuse is not None else condition,
        generate, development=True, mock=mock, generation=generation, prior_records=reuse)
    for call in result['calls']:
        if call['phase'].startswith('analysis_') and c.sha(json.loads(call['request']['messages'][1]['content'])) != audit['role_input_sha256'][call['phase'][9:]]:
            raise ValueError('Actual analyst payload differs from frozen role input')
    result.update(condition=condition, input_audit=audit, elapsed_seconds=time.perf_counter()-started)
    if reuse is not None:
        result['reuse'] = dict(generalized_role=HYBRIDS[condition],
            parents={name:c.sha(parents[name]) for name in ('generic_panel','specialist_panel')},
            analysis_sha256={r['role']:c.sha(r) for r in reuse},
            avoided_analyst_calls=4, paid_analyst_calls=0)
    return result


def primary_statistics(cases, results, protocol):
    """Same tested low-level bootstrap, new explicit cohort; no global v2 override."""
    aligned = sf.align(cases, results, CONDITIONS)
    days = sorted({case['as_of'][:10] for case in cases})
    if len(cases) != 80 or len(days) != 40 or any(
            sorted(case['company_code'] for case in cases if case['as_of'][:10] == day)
            != sorted(protocol['companies']) for day in days):
        raise ValueError('Statistics require 40 dates x both companies')
    rules = protocol['statistics']
    groups = [[(case['targets']['7']['gold'], {v:aligned[case['id'], v]['7'] for v in CONDITIONS})
               for case in sorted(cases, key=lambda x:x['company_code']) if case['as_of'][:10] == day] for day in days]
    blocks = {str(block):sf.paired_bootstrap(groups, block, rules['replicates'], rules['seed'], rules['primary_contrasts'])
              for block in [rules['main_block_dates'], *rules['sensitivity_block_dates']]}
    observed = {pair:{metric:blocks['4']['contrasts'][pair][metric]['observed'] for metric in sf.PAIRED_METRICS}
                for pair in rules['primary_contrasts']}
    return dict(dates=days, case_ids_by_date=[[c['id'] for c in cases if c['as_of'][:10] == d] for d in days],
        method=rules['method'], blocks=blocks, observed_deltas=observed,
        decisions={pair:sf.superiority_decision(observed[pair], {
            b:r['contrasts'][pair]['mcc_all']['ci_975'] for b,r in blocks.items()}) for pair in observed})


def exploratory(cases, results, regimes, protocol):
    aligned = sf.align(cases, results, CONDITIONS)
    def scores(selected):
        return {v:sf.metrics([case['targets']['7']['gold'] for case in selected],
                             [aligned[case['id'],v]['7'] for case in selected]) for v in CONDITIONS}
    def delta(left, right):
        return {m:left[m]-right[m] if left[m] is not None and right[m] is not None else None for m in sf.PAIRED_METRICS}
    whole = scores(cases)
    roles = {}
    for hybrid, role in HYBRIDS.items():
        transitions = dict(wrong_to_right=0, right_to_wrong=0, direction_changed=0,
                           abstention_changed=0, failure_changed=0, invalid_to_correct=0, correct_to_invalid=0)
        for case in cases:
            old, new = aligned[case['id'],hybrid]['7'], aligned[case['id'],'specialist_panel']['7']
            gold = case['targets']['7']['gold']
            oc, nc = old['prediction'] == gold, new['prediction'] == gold
            ov, nv = old['reason'] == 'valid', new['reason'] == 'valid'
            transitions['wrong_to_right'] += ov and not oc and nc
            transitions['right_to_wrong'] += oc and nv and not nc
            transitions['direction_changed'] += ov and nv and old['prediction'] != new['prediction']
            transitions['abstention_changed'] += (old['reason'] == 'abstained') != (new['reason'] == 'abstained')
            transitions['failure_changed'] += (old['reason'] not in ('valid','abstained')) != (new['reason'] not in ('valid','abstained'))
            transitions['invalid_to_correct'] += not ov and nc
            transitions['correct_to_invalid'] += oc and not nv
        roles[role] = dict(n=len(cases), delta=delta(whole['specialist_panel'],whole[hybrid]),
                           transition_direction='generalized role -> fully specialized C', transitions=transitions)
    breakdown = {}
    for field, values in (('volatility', ('high','low','unknown')), ('event', ('yes','no','unknown'))):
        breakdown[field] = {}
        for value in values:
            selected = [case for case in cases if regimes[case['id']][field]['group'] == value]
            nd = len({x['as_of'][:10] for x in selected})
            record = dict(n=len(selected), dates=nd, scores_suppressed=value == 'unknown' or
                          len(selected) < protocol['regimes']['min_cases'] or nd < protocol['regimes']['min_dates'])
            if not record['scores_suppressed']:
                measures = scores(selected)
                record['contrasts'] = {f'specialist_panel-{v}':delta(measures['specialist_panel'],measures[v])
                                       for v in ('single_llm','generic_panel')}
            breakdown[field][value] = record
    return dict(scope='exploratory_not_confirmatory', roles=roles, regimes=breakdown)
