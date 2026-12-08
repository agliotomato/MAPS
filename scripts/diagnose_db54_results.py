"""Offline audit of frozen DB54 requests; never generates or changes predictions."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path

from benchmarks.final80_wire import TABLE, expand
from retrieval_time import digest

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'benchmarks/runs/db54_live_20261023_v1'
PLAN = ROOT / 'outputs/db_evaluation_plan_20261023_v1'
ABC = ('single_llm', 'generic_panel', 'specialist_panel')
ROLES = ('news', 'economy', 'market', 'semiconductor')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def role_of(identifier):
    return {'search': 'news', 'technology': 'semiconductor'}.get(
        identifier.split(':')[0], identifier.split(':')[0])


def error_codes(messages):
    return sorted({s.strip() for message in messages for s in message.split(';') if s.strip()})


def count(values):
    return dict(Counter(values).most_common())


def main(output):
    records = read(RUN / 'predictions.json')
    labels = {x['case_id']: x['horizons']['7'] for x in read(
        ROOT / 'outputs/db_evaluation_gold_20261023_v1/labels_unreleased.json')['cases']}
    index = {(r['case_id'], r['condition']): r for r in records}
    call_index = {c['response']['transport']['request_number']: (r, c)
                  for r in records for c in r['calls']}
    assert len(index) == len(records) == 378
    assert len(call_index) == sum(len(r['calls']) for r in records) == 1062
    requests = {}
    with gzip.open(RUN / 'transport/requests.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            entry = json.loads(line)
            n = entry.get('request_number')
            if entry['event'] != 'reserved' or n not in call_index:
                continue
            record, call = call_index[n]
            request = entry['request']
            assert digest(request) == call['request_sha256']
            payload = json.loads(request['messages'][1]['content'])
            payload = expand(payload, payload.pop(TABLE, {}))
            assert digest(payload) == call['payload_sha256']
            key = (record['case_id'], record['condition'], call['phase'])
            assert key not in requests
            requests[key] = (request, payload)
    assert len(requests) == len(call_index)
    identity_checks = Counter()
    for case_id in labels:
        for role in ROLES:
            b = requests[case_id, ABC[1], 'analysis_' + role]
            c = requests[case_id, ABC[2], 'analysis_' + role]
            assert b[1] == c[1]
            assert all(b[0][k] == c[0][k] for k in ('model', 'seed', 'temperature', 'max_tokens'))
            identity_checks['B_C_identical_field_payloads'] += 1
        b, c = [requests[case_id, v, 'final'][0] for v in ABC[1:]]
        assert b['messages'][0] == c['messages'][0]
        identity_checks['B_C_identical_final_system_prompt'] += 1

    rows, failures, analysts, sources = [], [], [], []
    for record in records:
        case_id, condition = record['case_id'], record['condition']
        raw = json.loads(next(c['response']['content'] for c in record['calls'] if c['phase'] == 'final'))['d7']
        payload = requests[case_id, condition, 'final'][1]
        first = 'UP' if raw['scale_multiple'] > 0 else 'NON_UP'
        final = record['predictions']['7']['prediction']
        gold = labels[case_id]['direction']
        if final != 'INVALID':
            assert final == first
            expected = round(raw['scale_multiple'] * record['report']['context']['magnitude_reference']['7']['std_return_pct'], 4)
            assert expected == record['predictions']['7']['expected_return_pct']
        repair = record['report'].get('semantic_repair') or {}
        citations = sorted({o for r in raw.get('evidence_roles', []) for o in r['observation_ids']})
        citation_roles = sorted({role_of(o) for o in citations})
        basis_roles = count(role_of(k) for k in payload['basis'])
        row = dict(case_id=case_id, condition=condition, gold=gold, initial=first, final=final,
                   initial_correct=first == gold, final_correct=final == gold,
                   scale_multiple=raw['scale_multiple'], cited_roles=citation_roles,
                   only_market_cited=citation_roles == ['market'], basis_roles=basis_roles,
                   initial_errors=error_codes(repair.get('initial_errors', {}).get('7', [])),
                   final_errors=error_codes(record['report']['forecast_errors'].get('7', [])),
                   patch_rejected_errors=error_codes(repair.get('rejected_patch_errors', {}).get('d7', [])),
                   repair_requested='d7' in repair.get('requested_horizons', []),
                   repair_accepted='d7' in repair.get('accepted_horizons', []),
                   market_state=payload.get('market_state'),
                   artifact=str((RUN / f'{case_id}_{condition}.json').relative_to(ROOT)).replace('\\', '/'))
        rows.append(row)
        if condition in ABC and final == 'INVALID':
            observations = {o['evidence_id']: o for v in payload['basis'].values()
                            for o in v.get('observations', [v]) if 'evidence_id' in o}
            failures.append(dict(**row, raw_forecast=raw, proposed_patch=repair.get('patches', {}).get('d7'),
                                 preserved_fields=repair.get('preserved_fields', {}).get('d7'),
                                 field_errors=repair.get('field_errors', {}).get('d7'),
                                 cited_observations={o: observations.get(o) for o in citations}))
        if condition in ABC[1:]:
            for analysis in record['analyses']:
                analysts.append(dict(case_id=case_id, condition=condition, role=analysis['role'],
                    findings=len(analysis['analysis']['findings']),
                    withheld=len(analysis['withheld_findings']),
                    reviewed_findings=sum(bool(x) for x in analysis['finding_review'].values()),
                    issues=error_codes([code for issues in analysis['finding_review'].values() for code in issues]),
                    missing_data=analysis['analysis']['missing_data']))
    for case_id in labels:
        source = read(PLAN / case_id / 'sources.json')
        as_of = date.fromisoformat(case_id[:10])
        for item in source['sources']:
            if item['kind'] != 'document':
                continue
            metadata = item.get('metadata', {})
            published = metadata.get('published_at') or metadata.get('published_date')
            age = (as_of - date.fromisoformat(published[:10])).days if published else None
            sources.append(dict(case_id=case_id, role=role_of(item['id']), source_id=item['id'],
                title=metadata.get('title'), url=metadata.get('url'), published=published, age_days=age,
                characters=len(item['text']), text_source=metadata.get('source_scope') or metadata.get('text_source'),
                sha256=hashlib.sha256(item['text'].encode()).hexdigest()))

    summaries = {}
    for condition in sorted({r['condition'] for r in rows}):
        group = [r for r in rows if r['condition'] == condition]
        assert len(group) == 54
        summaries[condition] = dict(n=len(group), initial_correct=sum(r['initial_correct'] for r in group),
            final_correct=sum(r['final_correct'] for r in group), rejected=sum(r['final'] == 'INVALID' for r in group),
            correct_rejected=sum(r['initial_correct'] and r['final'] == 'INVALID' for r in group),
            wrong_rejected=sum(not r['initial_correct'] and r['final'] == 'INVALID' for r in group),
            initially_flagged=sum(bool(r['initial_errors']) for r in group),
            repair_requested=sum(r['repair_requested'] for r in group), repair_accepted=sum(r['repair_accepted'] for r in group),
            initial_confusion=count(r['gold'] + ' -> ' + r['initial'] for r in group),
            final_confusion=count(r['gold'] + ' -> ' + r['final'] for r in group),
            only_market_cited=sum(r['only_market_cited'] for r in group),
            cited_roles=count(role for r in group for role in r['cited_roles']),
            final_errors=count(code for r in group for code in r['final_errors']),
            patch_rejected_errors=count(code for r in group for code in r['patch_rejected_errors']),
            by_company={company: dict(n=27, initial_correct=sum(r['initial_correct'] for r in group if r['case_id'].endswith(company)),
                final_correct=sum(r['final_correct'] for r in group if r['case_id'].endswith(company))) for company in ('005930', '000660')})
    row_index = {(r['case_id'], r['condition']): r for r in rows}
    pair = Counter()
    for case_id in labels:
        b, c = [row_index[case_id, v] for v in ABC[1:]]
        pair['same_initial_direction' if b['initial'] == c['initial'] else 'different_initial_direction'] += 1
        pair['initial_B_correct_' + str(b['initial_correct']) + '_C_correct_' + str(c['initial_correct'])] += 1
        if b['final'] != 'INVALID' and c['final'] != 'INVALID':
            pair['both_accepted'] += 1
            pair['B_correct_on_both_accepted'] += b['final_correct']
            pair['C_correct_on_both_accepted'] += c['final_correct']
    role_summaries = {}
    for condition in ABC[1:]:
        role_summaries[condition] = {}
        for role in ROLES:
            group = [a for a in analysts if a['condition'] == condition and a['role'] == role]
            role_summaries[condition][role] = dict(n=len(group), empty=sum(a['findings'] == 0 for a in group),
                findings=sum(a['findings'] for a in group), withheld=sum(a['withheld'] for a in group),
                reviewed_findings=sum(a['reviewed_findings'] for a in group), issues=count(x for a in group for x in a['issues']))
    rag = {}
    for role in ('news', 'economy', 'semiconductor'):
        group = [s for s in sources if s['role'] == role]
        ages = [s['age_days'] for s in group if s['age_days'] is not None]
        rag[role] = dict(delivered_document_slots=len(group), unique_urls=len({s['url'] for s in group if s['url']}),
            unique_texts=len({s['sha256'] for s in group}), age_min=min(ages), age_max=max(ages),
            cases_with_document_in_previous_7_days=len({s['case_id'] for s in group if s['age_days'] is not None and 0 <= s['age_days'] <= 7}),
            text_source=count(s['text_source'] for s in group))
    result = dict(scope='Post-hoc offline diagnostic, not a new predictive evaluation or causal attribution',
        model_calls=0, new_cost_usd=0, validation=dict(reconstructed_requests=len(requests), **identity_checks,
            accepted_primary_directions_and_returns_unchanged=True, unique_records=378),
        conditions=summaries, paired_B_C=dict(pair), analysts=role_summaries, rag=rag)
    output.mkdir(parents=True, exist_ok=False)
    for filename, value in [('summary.json', result), ('cases.json', rows), ('abc_failures.json', failures),
                            ('analysts.json', analysts), ('sources.json', sources)]:
        (output / filename).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    main(parser.parse_args().output)
