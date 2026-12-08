"""Offline receipt, source-delivery and citation audit for the small live probe."""
import argparse
from collections import Counter
from decimal import Decimal
import gzip
import json
from pathlib import Path

from benchmarks.request_runner import usage_cost
from benchmarks.contribution import sha as transport_digest
from independent_reasoning import digest as lineage_digest
from retrieval_time import digest
from scripts.probe_evidence_lineage import ROOT, checked, read, ref, save
from scripts.rehearse_evidence_lineage import unpack


def audit(output):
    protocol = read(output/'protocol.json')
    live = output/'live'
    summary = read(live/'summary.json')
    assert summary['complete'] and not summary['unknown_cost_requests']
    for item in protocol['code']+protocol['references']:
        checked(item)
    complete = read(live/'generation_complete.json')
    for item in complete['files']+[complete['transport']]:
        checked(item)
    with gzip.open(checked(complete['transport']), 'rt', encoding='utf-8') as stream:
        events = [json.loads(line) for line in stream]
    reserved = {e['request_number']: e for e in events if e['event']=='reserved'}
    settled = {e['request_number']: e for e in events if e['event']=='settled'}
    assert set(reserved) == set(settled) == set(range(1, summary['actual_api_calls']+1))
    assert not [e for e in events if e['event'] in ('unknown', 'blocked')]
    cost = Decimal(0)
    tokens = Counter()
    for number, receipt in settled.items():
        request = reserved[number]['request']
        response = receipt['response']
        amount = usage_cost(response['usage'], request['max_tokens'], protocol['pricing'])
        assert amount == Decimal(response['transport']['cost_usd'])
        cost += amount
        tokens.update({k: response['usage'][k] for k in ('prompt_tokens','completion_tokens','total_tokens')})
        tokens['cached_tokens'] += response['usage'].get('prompt_tokens_details',{}).get('cached_tokens',0)
    assert cost == Decimal(summary['known_usage_cost_usd'])
    coverage, reviews, costs, checked_calls = [], [], [], 0
    for case in protocol['selected_cases']:
        source = read(checked(case['source']))
        result = read(live/(case['id']+'.json'))
        assert digest(source['sources']) == case['input_sha256'] == result['source_sha256']
        payloads = {}
        for call in result['calls']:
            number = call['response']['transport']['request_number']
            request = reserved[number]['request']
            assert call['request_sha256'] == digest(request)
            assert reserved[number]['request_sha256'] == transport_digest(request)
            payload = unpack(request)
            assert digest(payload) == call['payload_sha256']
            assert call['response']['content'] == settled[number]['response']['content']
            payloads[call['phase']] = payload
            costs.append(dict(case_id=case['id'], phase=call['phase'], request_number=number,
                cost_usd=settled[number]['response']['transport']['cost_usd'],
                usage=settled[number]['response']['usage'], finish_reason=call['response']['finish_reason'],
                response_status=call['status']))
            checked_calls += 1
        report = result['report']
        if not report:
            reviews.append(dict(case_id=case['id'], failure=result['failure']))
            continue
        trace = report['evidence_trace']
        final = payloads['final']
        assert lineage_digest(final) == trace['final_payload_sha256']
        save(live/(case['id']+'_final_payload.json'), final)
        case_review = dict(case_id=case['id'], failure=result['failure'],
            forecast_errors=report['forecast_errors'], forecasts=report['forecasts'], roles={})
        for role, item in trace['roles'].items():
            assert item['admitted_observation_ids'] == list(payloads['analysis_'+role]['evidence'])
            assert set(item['final_basis']) == set(final['basis_by_role'][role])
            basis = {k:final['basis'][k] for k in item['final_basis']}
            findings = [{key:b.get(key) for key in ('impact_channel','counter_condition','uncertainty')}
                        for b in basis.values() if b.get('impact_channel')]
            for finding in findings:
                assert any(all(f.get(k)==v for k,v in finding.items()) for f in item['retained_analyst_findings'])
            row = dict(case_id=case['id'], role=role, source_n=len(item['sources']),
                admitted_n=len(item['admitted_observation_ids']), blocked_n=len(item['blocked_observations']),
                analyst_retained_n=len(item['retained_analyst_findings']),
                analyst_withheld_n=len(item['withheld_analyst_findings']),
                final_basis_n=len(basis), final_analyst_interpretations_n=len(findings), horizons={},
                warnings=item['warnings'])
            for h in ('1','7','30'):
                data = item['horizons'][h]
                row['horizons'][h] = dict(status=data['status'],
                    initial_citations_n=len(data['initial_citations']), accepted_citations_n=len(data['accepted_citations']),
                    accepted_with_analyst_interpretation_n=sum(c['analyst_interpretation_available'] for c in data['accepted_citations']),
                    source_ids=sorted({c['source_id'] for c in data['accepted_citations']}),
                    effects=sorted({c['effect_direction'] for c in data['accepted_citations']}))
                assert all(c['reference_valid'] for c in data['accepted_citations'])
                if role=='news':
                    assert all(c['effect_direction']=='non_directional' and c['relative_role']=='context_only'
                               for c in data['accepted_citations'] if c.get('news_admission',{}).get('usage')=='context_only')
            coverage.append(row)
            case_review['roles'][role] = dict(**row, final_interpretations=findings,
                analyst_review=item['analyst_review'], retained_analyst_findings=item['retained_analyst_findings'],
                withheld_analyst_findings=item['withheld_analyst_findings'], sources=item['sources'],
                initial_d7_citations=item['horizons']['7']['initial_citations'],
                accepted_d7_citations=item['horizons']['7']['accepted_citations'])
        reviews.append(case_review)
    assert checked_calls == summary['actual_api_calls']
    old = read(ROOT/'benchmarks/runs/db54_live_20261023_v1/generation_complete.json')
    for item in old['files']+[old['transport']]:
        checked(item)
    aggregate = {}
    for role in ('news','economy','market','semiconductor'):
        rows = [r for r in coverage if r['role']==role]
        aggregate[role] = dict(cases_with_input=sum(r['admitted_n']>0 for r in rows),
            cases_with_final_interpretation=sum(r['final_analyst_interpretations_n']>0 for r in rows),
            cases_with_initial_d7_citation=sum(r['horizons']['7']['initial_citations_n']>0 for r in rows),
            cases_with_accepted_d7_citation=sum(r['horizons']['7']['accepted_citations_n']>0 for r in rows),
            cases_with_accepted_d7_analyst_citation=sum(r['horizons']['7']['accepted_with_analyst_interpretation_n']>0 for r in rows))
    save(output/'coverage.json', coverage)
    save(output/'evidence_review.json', reviews)
    save(output/'call_costs.json', costs)
    save(output/'validation.json', dict(actual_api_calls=checked_calls, wire_payload_hashes_verified=checked_calls,
        source_cases_verified=len(protocol['selected_cases']), old_frozen_files_unchanged=len(old['files'])+1,
        code_unchanged=True, cost_receipts_reconciled=True, cost_usd=str(cost), tokens=tokens,
        labels_loaded=False, human_review=False, performance_scored=False, aggregate=aggregate,
        audit_code=ref(Path(__file__)), raw_generation_complete=ref(live/'generation_complete.json')))
    print(json.dumps(dict(cost_usd=str(cost), calls=checked_calls, roles=aggregate), ensure_ascii=False, indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    audit(parser.parse_args().output.resolve())
