"""Reconcile the frozen recheck; AI-reference counts are not semantic ground truth."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def role_field(name):
    return ('evidence_roles['+name.split('.')[1]+']' if name.startswith('evidence_roles.')
            else name.removesuffix('.reason'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--counter-reference',type=Path)
    parser.add_argument('--counter-review',type=Path)
    args=parser.parse_args();folder=args.input.resolve()
    data=json.loads((folder/'results.json').read_text(encoding='utf-8'))
    rows=data['rows'];checks=[]
    def check(name,condition):
        assert condition,name
        checks.append(dict(name=name,passed=True))
    check('360 unique periods and 911 present stages',len(rows)==911 and len({r['review_id'] for r in rows})==360)
    check('360 original 235 attempts 316 finals',Counter(r['stage'] for r in rows)==dict(original=360,repair_attempt=235,final=316))
    check('no duplicate period-stage rows',len({(r['review_id'],r['stage']) for r in rows})==len(rows))
    check('all numerical and role references preserved',all(all(r['local_preservation'].values()) for r in rows))
    check('frozen source hashes unchanged',all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==sha
                                            for p,sha in data['inputs_and_code_hashes'].items()))
    check('legacy validation covers all present stages',len(data['legacy_validation'])==911)
    check('no extra warnings created by local rewrites',all(not set(r['after_local_period_issues'])-set(r['after_period_issues']) for r in rows))
    pairs={};coverage={}
    rules={'observed_interval_calendar_mismatch':'observed_return_calendar_period_mismatch',
           'indicator_persistence_not_observed':'macd_persistence_requires_history',
           'role_reversed_against_forecast':'role_reason_effect_contradicts_forecast_role'}
    for stage in ('original','repair_attempt','final'):
        stage_rows=[r for r in rows if r['stage']==stage]
        coverage[stage]={}
        for code,rule in rules.items():
            targets=[(r,i) for r in stage_rows for i in r['prior_ai_issues'] if i['code']==code]
            caught=[(r,i) for r,i in targets if rule in r['after_field_issues'].get(role_field(i['field']),[]) or
                    any(c['rule']==rule and role_field(c['field'])==role_field(i['field']) for c in r['changes'])]
            coverage[stage][code]=dict(prior_ai_issue_occurrences=len(targets),matched_by_this_rule=len(caught),
                outside_this_rule=len(targets)-len(caught))
        for r in stage_rows:
            for c in r['changes']:
                pairs.setdefault((c['rule'],c['original'],c['revised']),[]).append(
                    dict(review_id=r['review_id'],stage=stage,field=c['field'],prior_ai=c['prior_ai']['label']))
    normal=[(r,f) for r in rows for f,v in r['prior_ai_fields'].items() if v['label']=='correct']
    changed_normal=[(r,c) for r in rows for c in r['changes'] if c['prior_ai']['label']=='correct']
    check('only user-requested normal wording changed',len(changed_normal)==3 and all(
        r['review_id']=='review_0052' and c['rule']=='macd_pressure_is_interpretation' for r,c in changed_normal))
    check('no newly alerted prior-normal fields',all(f not in r['new_field_alerts'] for r,f in normal))
    no_warning=[r for r in rows if r['stage']=='original' and not r['archived_initial_errors']
                and any(i['label']=='incorrect' for i in r['prior_ai_issues'])]
    additional=[r for r in no_warning if not r['before_period_issues'] and r['after_period_issues']]
    only_unknown=[r['review_id'] for r in additional if all(tag=='macd_persistence_requires_history'
        for tags in r['new_field_alerts'].values() for tag in tags)]
    lookup={(r['case_id']+'__'+r['condition'],'d'+r['horizon'],r['stage']):r for r in rows}
    lost=[]
    for flow in data['patch_replays']:
        for h in sorted(set(flow['before_accepted_horizons'])-set(flow['after_accepted_horizons'])):
            original=lookup[flow['context_key'],h,'original']
            error=' '.join(flow['after_rejections'].get(h,[]))
            reason=('preserved_counter_literal' if h in flow['preserved_counters'] and 'literal_error' in error
                    else 'counter_option_literal' if 'literal_error' in error and 'counter_condition' in error
                    else 'role_effect' if 'role_reason_effect_contradicts' in error else 'other')
            lost.append(dict(review_id=original['review_id'],reason=reason,
                original_counter_prior_ai=original['prior_ai_fields']['counter_condition']['label'],
                frozen=h in flow['preserved_counters'],
                current_v32_counter_issues=original['after_field_issues'].get('counter_condition',[])))
    review_notes=[]
    for (rule,original,revised),uses in pairs.items():
        caveats=[]
        if '현재는 현재' in revised:
            caveats.append('새 문구 중복: 현재는 현재. 사실/부호 변경은 아니나 문장 다듬기가 필요하다.')
        if rule=='macd_persistence_requires_history' and original.startswith('RSI 과매수 상태와 MACD'):
            caveats.append('기존 RSI·MACD 공동 방향 귀속 결함은 남아 있다. 지속 단정만 완화됐으므로 필드 전체 해결로 세지 않는다.')
        if rule=='macd_persistence_requires_history' and '이 상태' in revised and ('그러나 RSI' in original or '그러나 과매수' in original):
            caveats.append('마지막에 추가한 ‘이 상태’가 중간 RSI 문장을 가리킬 여지가 있어 ‘MACD의 이 관계’처럼 명시할 필요가 있다.')
        review_notes.append(dict(rule=rule,original=original,revised=revised,occurrences=uses,
            assessment='확인한 근거 범위 내 한정 수정; 다른 원문 결함 해소를 보장하지 않음',caveats=caveats))
    summary=dict(scope='360 selected development periods; prior AI labels are a comparison reference',
        stages=data['summary'],targeted_rule_coverage=coverage,
        normal_preservation=dict(prior_normal_field_occurrences=len(normal),new_alerts=0,
            changed_occurrences=len(changed_normal),changed_unique_human_approved_cases=1,unrequested_changes_observed=0),
        archived_no_warning_incorrect=dict(prior_ai_periods=len(no_warning),
            before_flagged=sum(bool(r['before_period_issues']) for r in no_warning),
            after_flagged=sum(bool(r['after_period_issues']) for r in no_warning),
            additional_periods=[r['review_id'] for r in additional],only_unknown_claim_newly_flagged=only_unknown,
            still_no_warning=[r['review_id'] for r in no_warning if not r['after_period_issues']],
            caution='A new unknown-claim warning does not mean the different actual error was detected or fixed.'),
        legacy_patch_replay=dict(flows=len(data['patch_replays']),
            before_accepted=sum(len(f['before_accepted_horizons']) for f in data['patch_replays']),
            after_accepted=sum(len(f['after_accepted_horizons']) for f in data['patch_replays']),
            lost_by_reason=dict(Counter(r['reason'] for r in lost)),lost=lost,
            caution='Same stored v15 candidates against stricter schemas; not new v32 generation success.'),
        text_review_queue=dict(changed_pairs=len(pairs),notes=review_notes,
            status='Generated comparison list; separate human or AI reading is not inferred from its size'),checks=checks,
        future_outcomes_used=False,new_experiment_api_calls=0,new_model_cost_usd=0)
    if args.counter_reference:
        reference=json.loads(args.counter_reference.read_text(encoding='utf-8'))
        targets={r['review_id'] for r in reference['legacy_patch_replay']['lost']
                 if r['reason']=='preserved_counter_literal' and r['original_counter_prior_ai']!='correct'}
        counters=[]
        for flow in data['patch_replays']:
            for h,issues in flow['counter_field_issues'].items():
                original=lookup[flow['context_key'],h,'original']
                old=flow['before_preserved_counters'].get(h)
                locked=flow['preserved_counters'].get(h)
                returned=flow['returned_counters'].get(h)
                counters.append(dict(review_id=original['review_id'],
                    prior_ai=original['prior_ai_fields']['counter_condition']['label'],
                    target=original['review_id'] in targets,before_locked=old is not None,
                    after_locked=locked is not None,issues=issues,
                    saved_patch_accepted=h in flow['after_accepted_horizons'],
                    returned_counter=returned,
                    returned_changed_from_previously_locked=(old is not None and returned is not None and old!=returned),
                    rejected=flow['after_rejections'].get(h,[])))
                if locked is not None:
                    check('locked counter preserved or patch rejected: '+original['review_id'],
                          returned is None or returned==locked)
        focused=[r for r in counters if r['target']]
        released=[r for r in counters if r['before_locked'] and not r['after_locked']]
        check('all 13 known incorrect/unknown counters remain unlocked',len(focused)==len(targets)==13
              and all(not r['after_locked'] and r['issues'] for r in focused))
        check('no duplicate present marker in revised text',all('현재는 현재' not in c['revised'] for r in rows for c in r['changes']))
        check('persistence uncertainty names MACD explicitly',all('이 상태' not in c['revised']
            and 'MACD가 시그널보다' in c['revised'].split('관계가 이전부터')[0]
            for r in rows for c in r['changes'] if c['rule']=='macd_persistence_requires_history'))
        check('normalization preserves accepted counter text',all(r['counter_preserved'] for r in data['legacy_validation']))
        before_pairs=[c for r in rows for c in r['before_changes']]
        now_pairs=[c for r in rows for c in r['changes']]
        summary['counter_preservation']=dict(reference=str(args.counter_reference),
            reference_sha256=hashlib.sha256(args.counter_reference.read_bytes()).hexdigest(),
            requested_periods=len(counters),before_locked=sum(r['before_locked'] for r in counters),
            after_locked=sum(r['after_locked'] for r in counters),
            released_by_prior_ai=dict(Counter(r['prior_ai'] for r in released)),
            released= released,focus_thirteen=focused,
            prior_normal_requested=sum(r['prior_ai']=='correct' for r in counters),
            prior_normal_locked=sum(r['prior_ai']=='correct' and r['after_locked'] for r in counters),
            prior_normal_released_and_changed=[r['review_id'] for r in released
                if r['prior_ai']=='correct' and r['returned_changed_from_previously_locked']],
            locked_returned=sum(r['after_locked'] and r['returned_counter'] is not None for r in counters),
            locked_without_accepted_output=sum(r['after_locked'] and r['returned_counter'] is None for r in counters),
            wording=dict(before_duplicate_occurrences=sum('현재는 현재' in c['revised'] for c in before_pairs),
                after_duplicate_occurrences=sum('현재는 현재' in c['revised'] for c in now_pairs),
                before_ambiguous_subject_occurrences=sum('이 상태가 이전부터' in c['revised'] for c in before_pairs),
                after_ambiguous_subject_occurrences=sum('이 상태가 이전부터' in c['revised'] for c in now_pairs)),
            rows=counters)
        if args.counter_review:
            reviewed=json.loads(args.counter_review.read_text(encoding='utf-8'))
            decisions={r['review_id']:r['ai_review']['decision'] for r in reviewed['rows']}
            preserve={key for key,value in decisions.items() if value=='preserve_conditional_counter'}
            deferred=set(decisions)-preserve
            by_id={r['review_id']:r for r in counters}
            check('review covers fifteen preservation and six deferred decisions',len(preserve)==15 and len(deferred)==6)
            check('fifteen conditional counters restored without rewriting',all(
                key in by_id and not by_id[key]['before_locked'] and by_id[key]['after_locked']
                and not by_id[key]['issues'] for key in preserve))
            check('six unresolved counters are not frozen as normal',all(
                key in by_id and not by_id[key]['after_locked']
                and 'counter_condition_event_effect_unverified' in by_id[key]['issues'] for key in deferred))
            check('previously protected counters remain protected',all(
                not r['before_locked'] or r['after_locked'] for r in counters))
            restored=[r['review_id'] for r in counters if not r['before_locked'] and r['after_locked']]
            check('only reviewed fifteen gain original-counter protection',set(restored)==preserve)
            check('no prior incorrect or unknown counter frozen',all(
                r['prior_ai']=='correct' for r in counters if r['after_locked']))
            check('no new local wording changes',all(
                [(c['rule'],c['field'],c['original'],c['revised']) for c in r['changes']]
                ==[(c['rule'],c['field'],c['original'],c['revised']) for c in r['before_changes']] for r in rows))
            deltas=[]
            for r in rows:
                for field,old in r['before_field_issues'].items():
                    new=r['after_field_issues'].get(field,[])
                    removed=sorted(set(old)-set(new))
                    if removed:
                        deltas.append(dict(review_id=r['review_id'],stage=r['stage'],field=field,
                            prior_ai=r['prior_ai_fields'][field]['label'],removed=removed,remaining=new))
            summary['counter_recognition']=dict(review=str(args.counter_review),
                review_sha256=hashlib.sha256(args.counter_review.read_bytes()).hexdigest(),
                conditional_direction_only=True,restored=sorted(restored),deferred=sorted(deferred),
                prior_protected_retained=sum(r['before_locked'] and r['after_locked'] for r in counters),
                new_local_text_changes=0,removed_field_alerts=deltas,
                caution='Conditional direction recognition and literal protection do not certify selected citations, full explanations, future events, or forecasting accuracy.')
    with (folder/'assessment.json').open('x',encoding='utf-8') as stream:
        json.dump(summary,stream,ensure_ascii=False,indent=2)
    print(json.dumps(dict(checks=len(checks),normal=summary['normal_preservation'],
        patch_losses=summary['legacy_patch_replay']['lost_by_reason']),ensure_ascii=False))


if __name__=='__main__':main()
