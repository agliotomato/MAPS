"""Frozen, outcome-free 360-period recheck. No model client or scoring imports."""
import argparse
import asyncio
from collections import Counter, defaultdict
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import domain_reasoning as current

INPUT = ROOT / 'outputs/explanation_review_20261021_v1'
BEFORE = ROOT / 'outputs/explanation_fix_20261021_v1/before/domain_reasoning.py'
STAGES = ('original','repair_attempt','final')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def decode(stage, texts):
    return dict(scale_multiple=stage['scale_multiple'],
        **{key:texts[tid] for key,tid in stage['fields'].items()},
        evidence_roles=[dict(reason=texts[r['reason_id']],
            **{key:value for key,value in r.items() if key!='reason_id'}) for r in stage['roles']])


def forecast(wire, context, horizon):
    roles = [current.EvidenceRole(**r) for r in wire['evidence_roles']]
    sides = {side+'_basis_ids':list(dict.fromkeys(r.basis_id for r in roles if r.role==side))
             for side in ('supporting','opposing')}
    number = round(context['magnitude_reference'][horizon]['std_return_pct']*wire['scale_multiple'],4)
    return current.HorizonForecast(**dict(wire,evidence_roles=roles),**sides,
        direction='UP' if number>0 else 'NON_UP', expected_return_pct=number,
        basis_ids=list(dict.fromkeys(sides['supporting_basis_ids']+sides['opposing_basis_ids'])),
        no_opposing_reason=None if sides['opposing_basis_ids'] else wire['opposition_review'])


def field_name(name):
    return 'evidence_roles['+name.split('.')[1]+']' if name.startswith('evidence_roles.') else name


def field_issues(module, row, payload):
    issues = module.forecast_field_issues(row,payload)
    for i,role in enumerate(row.evidence_roles):
        found = module.isolated_role_reason_issues(role,row,payload)
        if found:
            issues[f'evidence_roles[{i}]'] = found
    return issues


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--before',type=Path,default=BEFORE)
    args=parser.parse_args()
    baseline=args.before.resolve()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    packet=json.loads((INPUT/'packet.json').read_text(encoding='utf-8'))
    ai=json.loads((INPUT/'ai_review.json').read_text(encoding='utf-8'))
    # Inspect keys, never follow source/queue paths back to unfiltered experiments.
    def keys(value):
        if isinstance(value,dict):
            for k,v in value.items(): yield k;yield from keys(v)
        elif isinstance(value,list):
            for v in value:yield from keys(v)
    assert not set(keys(packet)) & {'realized_return_pct','actual_return_pct','gold_direction',
        'gold_label','hit','correct_prediction','target_close','scores'}
    assert len(packet['rows'])==len(ai['rows'])==360
    paths=[INPUT/'packet.json',INPUT/'ai_review.json',baseline,ROOT/'domain_reasoning.py',
           ROOT/'outputs/explanation_human_review_20261021_v1/human_decisions_20261021_v4.json',Path(__file__)]
    hashes={str(p.relative_to(ROOT)):digest(p) for p in paths}
    spec=importlib.util.spec_from_file_location('before_explanation_fix',baseline)
    before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
    texts={t['id']:t['text'] for t in packet['texts']}
    judgments={r['review_id']:r for r in ai['rows']}
    records=[]; groups=defaultdict(dict); reviews=[]
    connect=socket.socket.connect
    def offline(sock,address):
        if isinstance(address,tuple) and address[0] in ('127.0.0.1','::1'):return connect(sock,address)
        raise AssertionError('External network forbidden')
    with patch.object(socket.socket,'connect',offline):
        for index,case in enumerate(packet['rows']):
            payload=dict(packet['contexts'][case['context_key']],forecast_policy=current.FORECAST_POLICY,
                         semantic_policy=current.SEMANTIC_POLICY)
            for stage in STAGES:
                value=case[stage]
                if value is None:continue
                raw=decode(value,texts)
                row=forecast(raw,payload['context'],case['horizon'])
                revised=current.grounded_explanation(row,payload)
                prior=judgments[case['review_id']]['stages'][stage]
                old=field_issues(before,row,payload);new=field_issues(current,row,payload)
                changes=revised.explanation_normalization or []
                for change in changes:
                    change['prior_ai']=prior['fields'][field_name(change['field'])]
                alerts={field:sorted(set(tags)-set(old.get(field,[]))) for field,tags in new.items()
                        if set(tags)-set(old.get(field,[]))}
                record=dict(review_id=case['review_id'],stage=stage,case_id=case['case_id'],
                    condition=case['condition'],horizon=case['horizon'],
                    prior_ai_fields=prior['fields'],prior_ai_issues=prior['issues'],
                    archived_initial_errors=case['intervention']['initial_errors'],
                    before_field_issues=old,after_field_issues=new,new_field_alerts=alerts,
                    before_period_issues=before.forecast_semantic_issues(row,payload),
                    after_period_issues=current.forecast_semantic_issues(row,payload),
                    after_local_period_issues=current.forecast_semantic_issues(revised,payload),
                    before_changes=before.grounded_explanation(row,payload).explanation_normalization or [],
                    changes=changes,
                    local_preservation=dict(number=row.expected_return_pct==revised.expected_return_pct,
                        multiplier=row.scale_multiple==revised.scale_multiple,
                        counter=row.counter_condition==revised.counter_condition,
                        roles_and_citations=[r.model_dump(exclude={'reason'}) for r in row.evidence_roles]
                            ==[r.model_dump(exclude={'reason'}) for r in revised.evidence_roles]))
                assert all(record['local_preservation'].values())
                records.append(record)
                groups[case['context_key']].setdefault(stage,{})['d'+case['horizon']]=raw
                if changes or alerts:
                    reviews.append(dict(review_id=case['review_id'],stage=stage,
                        scale_multiple=row.scale_multiple,changes=changes,
                        new_alerts=[dict(field=f,tags=tags,prior_ai=prior['fields'][f],
                            text=(row.evidence_roles[int(f.split('[')[1][:-1])].reason if f.startswith('evidence_roles[') else getattr(row,f)))
                            for f,tags in alerts.items()]))
            if (index+1)%60==0:print(f'Checked {index+1}/360 periods',flush=True)
        # Saved envelopes keep their v15 wire contract. Do not invent v32 effects.
        validation=[];patch_replays=[]
        for i,(key,stages) in enumerate(groups.items()):
            payload=dict(packet['contexts'][key],forecast_policy='evidence_roles_v15',semantic_policy=current.SEMANTIC_POLICY)
            for stage,raw in stages.items():
                old,old_errors=before.normalize_forecasts(copy.deepcopy(raw),payload)
                new,new_errors=current.normalize_forecasts(copy.deepcopy(raw),payload)
                for horizon in raw:
                    validation.append(dict(context_key=key,stage=stage,horizon=horizon,
                        before_accepted=getattr(old,horizon) is not None,after_accepted=getattr(new,horizon) is not None,
                        counter_preserved=(getattr(new,horizon) is None or
                            getattr(new,horizon).counter_condition==raw[horizon]['counter_condition']),
                        before_errors=old_errors.get(horizon[1:],[]),after_errors=new_errors.get(horizon[1:],[])))
            if 'repair_attempt' in stages:
                calls=[]
                async def replay(phase,rules,request,schema):
                    calls.append(phase)
                    return {h:{k:v for k,v in stages['repair_attempt'][h].items() if k!='scale_multiple'}
                            for h in request['invalid_forecasts'] if h in stages['repair_attempt']}
                old,oe,oa=asyncio.run(before.repair_forecast_explanations(copy.deepcopy(stages['original']),payload,replay))
                new,ne,na=asyncio.run(current.repair_forecast_explanations(copy.deepcopy(stages['original']),payload,replay))
                patch_replays.append(dict(context_key=key,before_accepted_horizons=oa['accepted_horizons'] if oa else [],
                    after_accepted_horizons=na['accepted_horizons'] if na else [],
                    before_errors=oe,after_errors=ne,
                    after_rejections=(na or {}).get('rejected_patch_errors',{}),
                    before_preserved_counters=(oa or {}).get('preserved_counter_conditions',{}),
                    preserved_counters=(na or {}).get('preserved_counter_conditions',{}),
                    counter_field_issues={h:e.get('counter_condition',[]) for h,e in (na or {}).get('field_errors',{}).items()},
                    constrained_counter_options=(na or {}).get('constrained_counter_options',{}),
                    returned_counters={h:getattr(new,h).counter_condition for h in stages['original'] if getattr(new,h) is not None},
                    local_mock_invocations=len(calls)))
            if (i+1)%30==0:print(f'Replayed {i+1}/120 saved workflows',flush=True)
    summary={}
    for stage in STAGES:
        rows=[r for r in records if r['stage']==stage]
        changes=[c for r in rows for c in r['changes']]
        correct=[(r,f) for r in rows for f,v in r['prior_ai_fields'].items() if v['label']=='correct']
        summary[stage]=dict(present=len(rows),before_flagged=sum(bool(r['before_period_issues']) for r in rows),
            after_flagged=sum(bool(r['after_period_issues']) for r in rows),
            after_local_flagged=sum(bool(r['after_local_period_issues']) for r in rows),
            changed_periods=sum(bool(r['changes']) for r in rows),changed_fields=len(changes),
            changes_by_rule=dict(Counter(c['rule'] for c in changes)),
            changed_prior_labels=dict(Counter(c['prior_ai']['label'] for c in changes)),
            previously_correct_fields=len(correct),
            previously_correct_fields_newly_alerted=sum(f in r['new_field_alerts'] for r,f in correct),
            previously_correct_fields_changed=sum(c['prior_ai']['label']=='correct' for c in changes))
    assert [summary[s]['present'] for s in STAGES]==[360,235,316]
    assert all(digest(ROOT/p)==sha for p,sha in hashes.items())
    save(out/'results.json',dict(method='Frozen pre/post code; v32 text checks and separate v15 saved-wire replay',
        future_outcomes_used=False,new_experiment_api_calls=0,new_model_responses=0,new_model_cost_usd=0,
        inputs_and_code_hashes=hashes,summary=summary,rows=records,legacy_validation=validation,patch_replays=patch_replays))
    save(out/'review_queue.json',reviews)
    (out/'source_code').mkdir()
    for path in (ROOT/'domain_reasoning.py',Path(__file__)):
        (out/'source_code'/path.name).write_bytes(path.read_bytes())
    print(json.dumps(summary,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
