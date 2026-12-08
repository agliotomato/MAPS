"""Artifact consistency/boundary checks; does not certify AI semantic labels."""
from collections import Counter
from pathlib import Path
import hashlib
import json

from review_explanations_20261021 import OUT, ROOT, SOURCE, QUEUE, read, save, digest
from adjudicate_explanations_20261021 import DIMS, LABELS, STAGES


def main():
    p=read(OUT/'packet.json');a=read(OUT/'ai_review.json');checks=[]
    def check(name,condition):
        assert condition,name
        checks.append(dict(name=name,passed=True,reviewer_type='automatic_check'))
    check('archived_source_and_queue_hashes_unchanged',digest(SOURCE)==p['source']['sha256'] and digest(QUEUE)==p['queue']['sha256'])
    check('same_360_unique_company_condition_horizon_keys',
          len(p['rows'])==len(a['rows'])==360 and len({(r['case_id'],r['condition'],r['horizon']) for r in a['rows']})==360 and
          {(r['case_id'],r['condition'],r['horizon']) for r in a['rows']}=={(r['case_id'],r['condition'],r['horizon']) for r in read(QUEUE)['rows']})
    check('forty_cases_three_conditions_three_horizons',len({r['case_id'] for r in a['rows']})==40 and Counter(r['condition'] for r in a['rows'])==dict.fromkeys(('single_llm','generic_panel','specialist_panel'),120) and Counter(r['horizon'] for r in a['rows'])==dict.fromkeys(('1','7','30'),120))
    check('360_original_235_attempts_316_final',
          [sum(r['stages'][s]['present'] for r in a['rows']) for s in STAGES]==[360,235,316])
    check('all_six_dimensions_complete_absent_stages_na',all(set(r['stages'][s]['dimensions'])==set(DIMS) and set(r['stages'][s]['dimensions'].values())<=set(LABELS)-{'unreviewed'} and (r['stages'][s]['present'] or set(r['stages'][s]['dimensions'].values())=={'not_applicable'}) for r in a['rows'] for s in STAGES))
    check('per_dimension_counts_reconcile',all(sum(a['summary'][s]['dimensions'][d][k] for k in LABELS)==360 for s in STAGES for d in DIMS))
    check('all_1728_texts_accounted_in_read_batches',set(x for lo,hi in a['methodology']['text_read_batches'] for x in range(lo,hi+1))=={t['id'] for t in p['texts']} and all(t['occurrences'] for t in p['texts']))
    check('scales_unchanged_between_available_stages',all(r[s] is None or r[s]['scale_multiple']==r['original']['scale_multiple'] for r in p['rows'] for s in STAGES))
    rows={r['review_id']:r for r in a['rows']};raw={r['review_id']:r for r in p['rows']}
    check('reordered_roles_not_position_matched',all(not c['field'].startswith('evidence_roles') or
          (raw[c['review_id']]['original']['roles'][int(c['field'].split('[')[1][:-1])]['basis_id'], sorted(raw[c['review_id']]['original']['roles'][int(c['field'].split('[')[1][:-1])]['observation_ids']))==
          (raw[c['review_id']]['repair_attempt']['roles'][int(c['repair_field'].split('[')[1][:-1])]['basis_id'],sorted(raw[c['review_id']]['repair_attempt']['roles'][int(c['repair_field'].split('[')[1][:-1])]['observation_ids'])) for c in a['field_comparisons']))
    check('harmful_counter_attempt_not_adopted_or_actual_offered_option',rows['review_0214']['stages']['original']['dimensions']['counter_condition']=='correct' and rows['review_0214']['stages']['repair_attempt']['dimensions']['counter_condition']=='incorrect' and not rows['review_0214']['stages']['final']['present'] and not rows['review_0214']['intervention']['offered_counter_options'])
    check('added_contradictory_role_preserved_as_new_error',len(raw['review_0052']['original']['roles'])==3 and len(raw['review_0052']['repair_attempt']['roles'])==4 and rows['review_0052']['intervention']['repair_adopted'] and rows['review_0052']['stages']['final']['dimensions']['priority_and_magnitude_rationale']=='incorrect')
    check('calendar_dates_not_blanket_observation_conversion',rows['review_0034']['stages']['original']['dimensions']['temporal_scope']=='incorrect' and rows['review_0035']['stages']['original']['dimensions']['temporal_scope']!='incorrect' and rows['review_0036']['stages']['original']['dimensions']['temporal_scope']=='incorrect')
    # Check extracted packet keys only, never open any outcome dataset.
    forbidden={'realized_return_pct','actual_return_pct','gold_direction','gold_label','hit','correct_prediction','target_close','scores'}
    def keys(x):
        if isinstance(x,dict):
            for k,v in x.items():
                yield k
                yield from keys(v)
        elif isinstance(x,list):
            for v in x:yield from keys(v)
    check('no_outcome_fields_in_extracted_review_packet',not (set(keys(p)) & forbidden))
    check('ai_human_and_new_api_evidence_separated',a['methodology']['human_reviewed_periods']==0 and a['methodology']['calls']==0 and a['methodology']['new_model_cost_usd']==0 and all(r['reviewer_type']=='ai_review' for r in a['rows']))
    snapshot=OUT/'source_code';snapshot.mkdir(exist_ok=True)
    code=[]
    for name in ('review_explanations_20261021.py','adjudicate_explanations_20261021.py','validate_explanation_review_20261021.py'):
        source=ROOT/'scripts'/name;(snapshot/name).write_bytes(source.read_bytes());code.append(dict(path=str(source.relative_to(ROOT)),sha256=digest(source)))
    result=dict(status='passed',automatic_checks=len(checks),checks=checks,source_code=code,
                artifacts={name:digest(OUT/name) for name in ('packet.json','ai_review.json')},
                semantic_truth_verified=False,note='구조·해시·단계·분모·경계 연결 검사. AI 의미 판정의 독립 정답 검증 또는 사람 검수가 아님.')
    save(ROOT/'docs/results/explanation_review_validation_20261021_v1.json',result)
    print(json.dumps(dict(status='passed',automatic_checks=len(checks),semantic_truth_verified=False),ensure_ascii=False))


if __name__=='__main__':main()
