"""Offline comparison and non-use diagnosis for the saved four-case repair."""
from collections import Counter
from datetime import date
import gzip
import json
from pathlib import Path

from scripts.replay_lineage_probe import ROOT, LIVE, read, ref, save
from scripts.rehearse_evidence_lineage import unpack
from domain_reasoning import bound_forecasts

OUT=ROOT/'outputs/rag_lineage_repair_20261024_v1'


def audit():
    original=read(LIVE/'protocol.json')
    before=read(OUT/'baseline/summary.json')
    after=read(OUT/'after_v3/summary.json')
    for manifest in (before,after):
        assert manifest['actual_api_calls']==0 and manifest['labels_loaded'] is False
        for item in manifest['inputs']:
            assert ref(Path(item['path']))==item
    for item in after['code']:
        assert ref(Path(item['path']))==item
    for left,right in zip(before['cases'],after['cases']):
        assert left['case_id']==right['case_id'] and left['predictions']==right['predictions']
        stored=read(LIVE/'live'/(left['case_id']+'.json'))
        assert left['predictions']==stored['predictions']
    before_cov=read(OUT/'baseline/coverage.json');after_cov=read(OUT/'after_v3/coverage.json')
    roles={}
    for role in ('news','economy','market','semiconductor'):
        a=[r for r in before_cov if r['role']==role];b=[r for r in after_cov if r['role']==role]
        roles[role]=dict(before_final_interpretations=sum(r['final_interpretations'] for r in a),
            after_final_interpretations=sum(r['final_interpretations'] for r in b),
            before_cases_with_interpretation=sum(r['final_interpretations']>0 for r in a),
            after_cases_with_interpretation=sum(r['final_interpretations']>0 for r in b))
    diagnostic=[]
    with gzip.open(OUT/'after_v3/replayed_requests.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            event=json.loads(line)
            if event['phase']!='final':continue
            request=event['request'];payload=unpack(request)
            schema=bound_forecasts(payload).model_json_schema()
            options=Counter()
            limits=set()
            for item in schema.get('$defs',{}).values():
                props=item.get('properties',{})
                key=props.get('basis_id',{}).get('const')
                if key:options[key.split(':')[0]]+=1
                if 'evidence_roles' in props:limits.add(props['evidence_roles']['maxItems'])
            stored=read(LIVE/'live'/(event['case_id']+'.json'))
            raw=json.loads(next(c for c in stored['calls'] if c['phase']=='final')['response']['content'])
            source=read(Path(next(c for c in original['selected_cases'] if c['id']==event['case_id'])['source']['path']))
            analysts={r['role']:r for r in stored['analyses']}
            item=dict(case_id=event['case_id'],max_final_roles=sorted(limits),schema_options_by_role=dict(options),
                original_d7_role_entries=len(raw['d7']['evidence_roles']),
                original_d7_cited_roles=sorted({r['basis_id'].split(':')[0] for r in raw['d7']['evidence_roles']}),
                original_d7_priority=raw['d7']['priority_reason'],original_d7_limitations=raw['d7']['limitations'],roles={})
            day=date.fromisoformat(event['case_id'][:10])
            for role,prefix in [('economy','economy:'),('semiconductor','technology:')]:
                sources=[s for s in source['sources'] if s['id'].startswith(prefix)]
                ages=[];urls=set();dates=[]
                for s in sources:
                    meta=s.get('metadata',{});published=meta.get('published_at') or meta.get('published_date')
                    if published:
                        dates.append(published[:10]);ages.append((day-date.fromisoformat(published[:10])).days)
                    if meta.get('url'):urls.add(meta['url'])
                item['roles'][role]=dict(input_source_slots=len(sources),distinct_urls=len(urls),
                    publication_dates=sorted(set(dates)),age_days_min=min(ages) if ages else None,
                    age_days_max=max(ages) if ages else None,
                    original_missing_data=analysts[role]['analysis']['missing_data'],
                    current_final_basis_ids=payload['basis_by_role'][role])
                assert options[role]>0, (event['case_id'],role)
            diagnostic.append(item)
    old_tests=read(OUT/'legacy_baseline_tests.json');new_tests=read(OUT/'final_tests.json')
    for kind in ('failures','errors'):
        assert set(old_tests[kind])==set(new_tests[kind]),kind
    tests=dict(total=new_tests['ran'],passed=new_tests['ran']-len(new_tests['failures'])-len(new_tests['errors']),
        focused_passed=new_tests['ran']-old_tests['ran'],
        legacy_baseline_tests=old_tests['ran'],preexisting_failures=len(old_tests['failures']),
        preexisting_errors=len(old_tests['errors']),new_failing_test_ids=[],
        same_failure_tail=all(old_tests[kind][key].splitlines()[-1:]==value.splitlines()[-1:]
            for kind in ('failures','errors') for key,value in new_tests[kind].items()))
    preserved=0
    for manifest_path in (LIVE/'live/generation_complete.json',ROOT/'benchmarks/runs/db54_live_20261023_v1/generation_complete.json'):
        manifest=read(manifest_path)
        for item in manifest['files']+[manifest['transport']]:
            assert ref(Path(item['path']))==item
            preserved+=1
    save(OUT/'usage_diagnosis_final.json',diagnostic)
    save(OUT/'validation_final.json',dict(actual_api_calls=0,new_cost_usd='0',labels_loaded=False,
        response_replay_only=True,old_predictions_preserved=True,old_frozen_files_unchanged=preserved,
        baseline_cases=before['cases'],replayed_cases=after['cases'],roles=roles,tests=tests,
        code=[ref(ROOT/name) for name in ('domain_reasoning.py','scripts/replay_lineage_probe.py',
              'scripts/audit_lineage_repair.py','tests/test_lineage_repair.py')]))
    print(json.dumps(dict(roles=roles,tests=tests,preserved_files=preserved),ensure_ascii=False,indent=2))


if __name__=='__main__':
    audit()
