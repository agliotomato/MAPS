"""Compare two complete, preserved 40-case runs with identical inputs and scoring rules."""
import argparse
from collections import Counter
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path

from benchmarks import score_forecasts as sf, contribution as c
from scripts.prepare_historical_development import read, save, sha_file
from scripts.release_retrospective_gold import ref, CONDITIONS
from scripts.run_retrospective_evaluation import check_ref
from domain_reasoning import (compact_market_observations, normalize_forecasts, BALANCE_POLICIES,
                              bounded_explanation_corrections, forecast_field_issues, isolated_role_reason_issues)


def delivery_audit(results):
    """Check recorded revised inputs, not just the code intended to build them."""
    checks, withheld, phase_counts, raw_directions, bad_signs = [], Counter(), Counter(), Counter(), []
    derived_directions, policies, unreadable, period_errors = Counter(), Counter(), [], []
    for result in results:
        calls = {call['phase']:call for call in result['calls']}
        phase_counts.update(call['phase'] for call in result['calls'])
        final = calls.get('final')
        if final is None:
            continue
        payload = json.loads(final['request']['messages'][1]['content'])
        definitions = final['request']['response_format']['json_schema']['schema']['$defs'].values()
        wire_rows = [node['properties'] for node in definitions if 'scale_multiple' in node.get('properties', {})]
        if not wire_rows:
            raise ValueError('Unrecognized final wire schema')
        policy = ('legacy_dual_direction_v1' if any('direction' in node for node in wire_rows) else
                  payload.get('forecast_policy', 'evidence_roles_v6') if all('evidence_roles' in node for node in wire_rows) else
                  payload.get('forecast_policy', 'evidence_balance_v3') if all('supporting_basis_ids' in node for node in wire_rows) else 'signed_scalar_partial_v2')
        policies[policy] += 1
        if result.get('report', {}).get('forecast_policy', policy) != policy:
            raise ValueError('Report policy disagrees with recorded wire schema')
        try:
            response = final['response']
            if response.get('finish_reason') != 'stop' or response.get('refusal'):
                raise ValueError('Final response incomplete or refused')
            raw = c.decode_json(response['content'])
            if policy != 'legacy_dual_direction_v1':
                repair = result.get('report', {}).get('semantic_repair')
                if repair:
                    if policy in ('evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                        structural, _ = normalize_forecasts(raw, dict(payload, semantic_policy=None))
                        computed = {key: bounded_explanation_corrections(getattr(structural, key), payload)
                                    for key in repair['requested_horizons']}
                        if computed != repair['code_explanation_corrections']:
                            raise ValueError('Code explanation disclosure differs from recomputation')
                    allowed = {'rationale','counter_condition','limitations','magnitude_assumption'}
                    if policy in BALANCE_POLICIES:
                        allowed |= {'priority_reason','no_opposing_reason'}
                    if policy in ('evidence_roles_v12','evidence_roles_v13','evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                        allowed.remove('no_opposing_reason')
                        allowed.add('opposition_review')
                    if policy in ('evidence_roles_v7','evidence_roles_v8','evidence_roles_v9','evidence_roles_v10','evidence_roles_v11','evidence_roles_v12','evidence_roles_v13','evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                        allowed.add('evidence_roles')
                    for key in repair['accepted_horizons']:
                        patch = repair['patches'][key]
                        if set(patch) != allowed:
                            raise ValueError('Explanation repair changed a frozen field')
                        if policy == 'evidence_roles_v7' and [(r['basis_id'],r['observation_ids']) for r in patch['evidence_roles']] != [
                                (r['basis_id'],r['observation_ids']) for r in raw[key]['evidence_roles']]:
                            raise ValueError('Role repair changed frozen references')
                        if policy in ('evidence_roles_v8','evidence_roles_v9','evidence_roles_v10','evidence_roles_v11','evidence_roles_v12','evidence_roles_v13','evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and {(r['basis_id'],tuple(r['observation_ids'])) for r in patch['evidence_roles']} != {
                                (r['basis_id'],tuple(r['observation_ids'])) for r in raw[key]['evidence_roles']}:
                            raise ValueError('Role repair changed frozen observation groups')
                        if policy in ('evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                            identity = lambda r: (r['basis_id'], tuple(r['observation_ids']), r['interpretation'], r['effect_direction'])
                            if sorted(map(identity, raw[key]['evidence_roles'])) != sorted(map(identity, patch['evidence_roles'])):
                                raise ValueError('Explanation repair changed frozen effects')
                        if policy in ('evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32') and key in repair['preserved_counter_conditions']:
                            if patch['counter_condition'] != raw[key]['counter_condition']:
                                raise ValueError('Explanation repair changed a validated counter condition')
                        if policy in ('evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                            errors_by_field = forecast_field_issues(getattr(structural, key), payload)
                            for field in allowed - {'evidence_roles'}:
                                if not errors_by_field.get(field) and patch[field] != raw[key][field]:
                                    raise ValueError('Explanation repair changed a validated field')
                            if any(patch[field] != change['revised'] for field, change in computed[key].items()):
                                raise ValueError('Code explanation was not preserved')
                            if policy in ('evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                                before = getattr(structural,key)
                                reasons = {(r['basis_id'],tuple(r['observation_ids']),r['interpretation'],
                                            r['effect_direction']):r['reason'] for r in patch['evidence_roles']}
                                for role in before.evidence_roles:
                                    if not isolated_role_reason_issues(role,before,payload):
                                        identity = (role.basis_id,tuple(role.observation_ids),
                                                    role.interpretation,role.effect_direction)
                                        if reasons[identity] != role.reason:
                                            raise ValueError('Explanation repair changed a validated role reason')
                        raw[key].update(patch)
                forecasts, errors = normalize_forecasts(raw, payload)
                if repair and policy in ('evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
                    for key in repair['accepted_horizons']:
                        if changes := computed[key]:
                            getattr(forecasts, key).explanation_normalization = (
                                getattr(forecasts, key).explanation_normalization or []) + [
                                    dict(field=field, **change) for field, change in changes.items()]
        except (ValueError, TypeError) as exc:
            if not result['failure']:
                raise ValueError('Unreadable final response was not recorded as a full failure') from exc
            unreadable.append(dict(case_id=result['case_id'], condition=result['condition'], error=str(exc)))
        else:
            if policy != 'legacy_dual_direction_v1':
                if (forecasts.model_dump() != result.get('report', {}).get('forecasts')
                        or errors != result['report']['forecast_errors']):
                    raise ValueError('New raw output normalization differs from recorded report')
                for h in ('1','7','30'):
                    row = getattr(forecasts, 'd'+h)
                    expected = (dict(prediction='INVALID', reason='validation_failed') if row is None else
                        dict(prediction='INVALID' if row.direction=='ABSTAIN' else row.direction,
                            reason='abstained' if row.direction=='ABSTAIN' else 'valid', expected_return_pct=row.expected_return_pct))
                    if result['predictions'][h] != expected:
                        raise ValueError('Scored period differs from recomputed normalization')
                    if row is not None:
                        derived_directions[row.direction] += 1
                    else:
                        period_errors.append(dict(case_id=result['case_id'], condition=result['condition'], horizon=h, errors=errors[h]))
            else:
                # Preserve legacy model labels; never relabel its contradictory numbers.
                for h in ('1','7','30'):
                    row = raw['d'+h]
                    raw_directions[row['direction']] += 1
                    multiple = row['scale_multiple']
                    if (row['direction']=='UP' and (multiple is None or multiple<=0) or
                            row['direction']=='NON_UP' and (multiple is None or multiple>0) or
                            row['direction']=='ABSTAIN' and multiple is not None):
                        bad_signs.append(dict(case_id=result['case_id'],condition=result['condition'],
                            horizon=h,direction=row['direction'],scale_multiple=multiple))
        if result['condition']=='single_llm':
            continue
        items = {}
        for phase,call in calls.items():
            if phase.startswith('analysis_'):
                items.update(json.loads(call['request']['messages'][1]['content'])['evidence'])
        expected = compact_market_observations(items)
        delivered = {}
        for basis in payload['basis'].values():
            for observation in basis['observations']:
                item = dict(observation)
                key = item.pop('evidence_id')
                if key in delivered and delivered[key]!=item:
                    raise ValueError('Inconsistent duplicate source-linked observation')
                delivered[key] = item
        if any(delivered.get(key)!=item for key,item in expected.items()):
            raise ValueError('Compact market observation lost or changed in revised final input')
        for key,issues in payload['withheld_findings'].items():
            if set(payload['basis'][key])!={'analysis_status','observations'} or payload['basis'][key]['analysis_status']!='observation_only':
                raise ValueError('Rejected interpretation leaked into final input')
            withheld.update(issues)
        checks.append(dict(case_id=result['case_id'],condition=result['condition'],
            required_compact_market_facts=len(expected),preserved_compact_market_facts=len(expected),
            withheld_findings=len(payload['withheld_findings'])))
    return dict(scope='recorded payload and raw output audit; not factual or predictive certification',
        final_input_checks=checks,phase_counts=dict(phase_counts),withheld_issue_counts=dict(withheld),
        raw_directions=dict(raw_directions),raw_direction_sign_inconsistencies=bad_signs,
        derived_directions=dict(derived_directions), wire_policy_counts=dict(policies),
        unreadable_final_outputs=unreadable, per_horizon_validation_errors=period_errors,
        failed_workflows=[dict(case_id=r['case_id'],condition=r['condition'],detail=r.get('failure_detail'),
            last_phase=r['calls'][-1]['phase'] if r['calls'] else None,
            scored_invalid_horizons=[h for h,row in r['predictions'].items() if row['reason'] not in ('valid','abstained')])
            for r in results if any(row['reason'] not in ('valid','abstained') for row in r['predictions'].values())])


def load_run(folder):
    complete, plan = read(folder/'generation_complete.json'), read(folder/'plan.json')
    if complete['mock']:
        raise ValueError('Mock runs are not predictive comparisons')
    if complete['plan_sha256'] != sha_file(folder/'plan.json'):
        raise ValueError('Plan changed after generation')
    check_ref(complete['predictions'])
    analysis, results = read(folder/'analysis.json'), read(folder/'predictions.json')
    labels = read(check_ref(plan['gold']))
    if len(results) != 120 or len(labels['cases']) != 40:
        raise ValueError('Full 40-case A/B/C cohort required')
    aligned = sf.align(labels['cases'], results, CONDITIONS)
    performance = sf.score_domain_run(labels['cases'], results, CONDITIONS)
    if performance != analysis['performance'] or not analysis['input_identity_and_request_accounting_verified']:
        raise ValueError('Run has not passed the completed-run audit')
    return dict(plan=plan, analysis=analysis, results=results, labels=labels, aligned=aligned,
                performance=performance)


def change(old, new):
    return None if old is None or new is None else new-old


def returns(cases, horizon):
    return [100*float(Fraction(int(c['targets'][horizon]['price_return']['numerator']),
                              int(c['targets'][horizon]['price_return']['denominator']))) for c in cases]


def compare(old_folder, new_folder):
    old, new = load_run(old_folder), load_run(new_folder)
    for key in ('input_manifest', 'gold', 'gold_review', 'statistics_protocol', 'source_protocol',
                'execution_order', 'primary_conditions', 'primary_horizon'):
        if old['plan'][key] != new['plan'][key]:
            raise ValueError('Comparison changed frozen '+key)
    for key in ('model_snapshot','temperature','seed','retries','initial_token_limit','final_token_limit'):
        if old['plan']['generation'][key] != new['plan']['generation'][key]:
            raise ValueError('Comparison changed generation '+key)
    old_by = {(r['case_id'],r['condition']):r for r in old['results']}
    for result in new['results']:
        previous = old_by[result['case_id'], result['condition']]
        for key in ('original_input_sha256','effective_source_sha256'):
            if previous[key] != result[key]:
                raise ValueError('Original/derived sources changed')
    cases = new['labels']['cases']
    comparisons, six_way, direction_counts = {}, {}, {}
    for h in ('1','7','30'):
        comparisons[h], direction_counts[h] = {}, {}
        common_all = [c for c in cases if all(run['aligned'][c['id'],cond][h]['reason']=='valid'
                       for run in (old,new) for cond in CONDITIONS)]
        six_way[h] = dict(n=len(common_all),case_ids=[c['id'] for c in common_all],
            scope='posthoc common-valid descriptive comparison; not a replacement for N=40',
            magnitude={name:{cond:sf.return_metrics(returns(common_all,h),
                [run['aligned'][c['id'],cond][h] for c in common_all]) for cond in CONDITIONS}
                       for name,run in [('old',old),('new',new)]})
        for cond in CONDITIONS:
            before,after = (r['performance'][cond][h] for r in (old,new))
            common = [c for c in cases if all(r['aligned'][c['id'],cond][h]['reason']=='valid' for r in (old,new))]
            magnitudes = {name:sf.return_metrics(returns(common,h),[r['aligned'][c['id'],cond][h] for c in common])
                          for name,r in [('old',old),('new',new)]}
            directions = {name:sf.metrics([c['targets'][h]['gold'] for c in common],
                [r['aligned'][c['id'],cond][h] for c in common]) for name,r in [('old',old),('new',new)]}
            transitions = Counter()
            for case in cases:
                a,b = (r['aligned'][case['id'],cond][h] for r in (old,new))
                gold = case['targets'][h]['gold']
                state = lambda row: ('correct' if row['prediction']==gold else 'incorrect') if row['reason']=='valid' else row['reason']
                transitions[state(a)+' -> '+state(b)] += 1
            comparisons[h][cond] = dict(old=before,new=after,
                direction_delta={k:change(before['direction'][k],after['direction'][k]) for k in
                    ('accuracy_all','accuracy_valid','coverage','abstention_rate','failure_rate','mcc_all')},
                magnitude_delta={k:change(before['magnitude'][k],after['magnitude'][k]) for k in
                    ('numeric_n','mae_percentage_points','rmse_percentage_points')},
                same_condition_common_valid=dict(n=len(common),case_ids=[c['id'] for c in common],
                    **magnitudes,direction=directions,
                    accuracy_delta=change(directions['old']['accuracy_all'],directions['new']['accuracy_all']),
                    mae_delta=change(magnitudes['old']['mae_percentage_points'],magnitudes['new']['mae_percentage_points']),
                    rmse_delta=change(magnitudes['old']['rmse_percentage_points'],magnitudes['new']['rmse_percentage_points'])),
                correctness_transitions=dict(transitions))
            direction_counts[h][cond] = {name:dict(Counter(r['aligned'][c['id'],cond][h]['prediction'] for c in cases))
                                        for name,r in [('old',old),('new',new)]}
    costs = {}
    for cond in CONDITIONS:
        before,after = (r['analysis']['by_condition_costs'][cond] for r in (old,new))
        old_cost,new_cost = (Decimal(r['known_usage_cost_usd']) for r in (before,after))
        costs[cond] = dict(old=before,new=after,usage_cost_delta_usd=str(new_cost-old_cost),
            call_delta=after['attempted_requests']-before['attempted_requests'],
            cost_ratio=float(new_cost/old_cost) if old_cost else None)
    old_cost,new_cost = (Decimal(r['analysis']['summary']['known_usage_cost_usd']) for r in (old,new))
    return dict(scope='descriptive revision comparison on the same exposed retrospective cohort',
        cases=40,date_clusters=20,primary_horizon=7,untouched_holdout=False,human_reviews=0,
        unchanged_inputs_gold_settings_order_verified=True,comparisons=comparisons,
        six_way_common_valid=six_way,direction_counts=direction_counts,costs=costs,
        cost_totals=dict(old_usd=str(old_cost),new_usd=str(new_cost),delta_usd=str(new_cost-old_cost)),
        failure_comparison={name:dict(overall=sf.failure_summary(run['results']),
            by_condition={cond:sf.failure_summary([r for r in run['results'] if r['condition']==cond]) for cond in CONDITIONS})
            for name,run in [('old',old),('new',new)]},
        old_primary_statistics=old['analysis']['primary_statistics'],new_primary_statistics=new['analysis']['primary_statistics'],
        new_common_valid_magnitude=new['analysis']['common_valid_magnitude'],
        always_up=new['analysis']['always_up_diagnostic'],
        per_company={name:read(folder/'scores.json')['horizons'] for name,folder in [('old',old_folder),('new',new_folder)]},
        old_artifacts=[ref(old_folder/n) for n in ('plan.json','predictions.json','scores.json','analysis.json')],
        new_artifacts=[ref(new_folder/n) for n in ('plan.json','predictions.json','scores.json','analysis.json')],
        interpretation_rules=['Revision gain does not establish specialization gain; compare new C to new A/B',
            'Primary 7-day C-A/C-B decisions use unchanged date-block bootstrap rules; 1/30-day results descriptive',
            'MAE/RMSE exclude abstentions/failures, so report coverage and common-valid subsets',
            'Abstention reduction is a changed forecasting policy; not by itself evidence of better prediction',
            'Same exposed outcomes were used for debugging; no independent holdout or broad generalization claim',
            'No automatic retries/reuse; conditional early-stop failures change realized cost/call counts'])


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--old',type=Path,required=True)
    parser.add_argument('--new',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    value=compare(args.old.resolve(),args.new.resolve())
    value['revised_delivery_audit']=delivery_audit(read(args.new.resolve()/'predictions.json'))
    save(args.output,value)
    print('Compared 40 cases x A/B/C; saved '+str(args.output))
