"""Audit and summarize a completed real run, without inference or result replacement."""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path

from benchmarks import price_labels, score_forecasts as sf
from scripts.prepare_historical_development import read, save, sha_file
from scripts.run_retrospective_evaluation import check_ref, CONDITIONS
from scripts.release_retrospective_gold import ref


def summarize(folder):
    complete = read(folder/'generation_complete.json')
    if complete['mock']:
        raise ValueError('Real run required; mock performance is not reportable')
    plan = read(folder/'plan.json')
    assert complete['plan_sha256'] == sha_file(folder/'plan.json')
    check_ref(complete['predictions'])
    results = read(folder/'predictions.json')
    labels = read(check_ref(plan['gold']))
    price_labels.validate_artifact(labels)
    scores, summary = read(folder/'scores.json'), read(folder/'summary.json')
    assert len(results) == 120 and len(labels['cases']) == 40
    assert Counter(r['condition'] for r in results) == dict.fromkeys(CONDITIONS,40)
    aligned = sf.align(labels['cases'],results,CONDITIONS)
    assert sf.score_domain_run(labels['cases'],results,CONDITIONS) == scores['domain_direction_and_magnitude']
    journal = [json.loads(line) for line in (folder/'transport/requests.jsonl').read_text(encoding='utf8').splitlines()]
    reservations = {r['request_number']:r for r in journal if r['event']=='reserved'}
    settlements = {r['request_number']:r for r in journal if r['event'] in ('settled','unknown')}
    assert len(reservations) == summary['attempted_requests'] == summary['actual_api_calls']
    assert reservations.keys() == settlements.keys(), 'Unreconciled in-flight request'
    assert len(reservations) <= 440
    costs, problems, audits = {}, [], []
    observed_numbers = []
    for condition in CONDITIONS:
        selected = [r for r in results if r['condition']==condition]
        calls = [call for r in selected for call in r['calls']]
        sent = [call for call in calls if call['response']['transport']['attempted']]
        known, held = Decimal(0),Decimal(0)
        tokens = Counter()
        times = []
        status = Counter()
        for call in sent:
            receipt = call['response']
            n = receipt['transport']['request_number']
            observed_numbers.append(n)
            request, settlement = reservations[n], settlements[n]
            assert request['request_sha256'] == call['request_sha256']
            assert request['request']['model'] == plan['generation']['model_snapshot']
            assert settlement['response'] == receipt
            times.append((datetime.fromisoformat(settlement['recorded_at'])-datetime.fromisoformat(request['recorded_at'])).total_seconds())
            status[str(receipt.get('http_status'))] += 1
            amount = receipt['transport'].get('cost_usd')
            if amount is None:
                held += Decimal(receipt['transport']['reserved_usd'])
            else:
                known += Decimal(amount)
            usage = receipt.get('usage') or {}
            tokens.update({k:usage.get(k,0) for k in ('prompt_tokens','completion_tokens','total_tokens')})
            tokens['cached_tokens'] += (usage.get('prompt_tokens_details') or {}).get('cached_tokens',0)
        costs[condition] = dict(workflows=40,attempted_requests=len(sent),blocked_callbacks=len(calls)-len(sent),
            http_status_counts=dict(status),known_usage_cost_usd=str(known),unknown_reserved_usd=str(held),
            tokens=dict(tokens),sum_request_latency_seconds=sum(times),
            workflow_failures=sum(r['failure'] is not None for r in selected),
            failure_summary=sf.failure_summary(selected))
        problems.extend(dict(case_id=r['case_id'],condition=condition,failure=r['failure'],detail=r.get('failure_detail'))
                        for r in selected if r['failure'] is not None)
    assert sorted(observed_numbers)==sorted(reservations), 'Duplicate/missing request assignment'
    assert sum(Decimal(r['known_usage_cost_usd']) for r in costs.values()) == Decimal(summary['known_usage_cost_usd'])
    by_case = {(r['case_id'],r['condition']):r for r in results}
    for case in labels['cases']:
        b,c = (by_case[case['id'],cond] for cond in ('generic_panel','specialist_panel'))
        assert b['original_input_sha256']==c['original_input_sha256']==case['input_sha256']
        bp,cp = ({v['phase']:v['request']['messages'][1]['content'] for v in r['calls']} for r in (b,c))
        common = sorted((bp.keys() & cp.keys())-{'final'})
        assert all(bp[k]==cp[k] for k in common), 'B/C role input differs'
        audits.append(dict(case_id=case['id'],matching_domain_phases=common))
    magnitude_by_company = {}
    always_up = {}
    common_valid = {}
    for h in ('1','7','30'):
        golds = [case['targets'][h]['gold'] for case in labels['cases']]
        always_up[h] = sf.metrics(golds,[dict(prediction='UP',reason='valid') for _ in golds])
        magnitude_by_company[h] = {}
        for code in ('005930','000660'):
            cases = [case for case in labels['cases'] if case['company_code']==code]
            returns=[100*float(Fraction(int(case['targets'][h]['price_return']['numerator']),int(case['targets'][h]['price_return']['denominator']))) for case in cases]
            magnitude_by_company[h][code] = {cond:sf.return_metrics(returns,[aligned[case['id'],cond][h] for case in cases]) for cond in CONDITIONS}
        paired_cases = [case for case in labels['cases'] if all(aligned[case['id'],cond][h]['reason']=='valid' for cond in CONDITIONS)]
        returns = [100*float(Fraction(int(case['targets'][h]['price_return']['numerator']),int(case['targets'][h]['price_return']['denominator']))) for case in paired_cases]
        common_valid[h] = dict(scope='posthoc descriptive common-valid subset; not primary or denominator replacement',
            n=len(paired_cases),case_ids=[case['id'] for case in paired_cases],
            magnitude={cond:sf.return_metrics(returns,[aligned[case['id'],cond][h] for case in paired_cases]) for cond in CONDITIONS})
    failures = sf.failure_summary(results)
    if 'failure_summary' in summary:
        assert failures == summary['failure_summary']
        assert all(costs[cond]['failure_summary'] == summary['by_condition_failures'][cond] for cond in CONDITIONS)
    findings = dict(scope='completed_retrospective_real_comparison',cases=40,date_clusters=20,
        failure_summary=failures,
        input_identity_and_request_accounting_verified=True,by_condition_costs=costs,workflow_failures=problems,
        paired_domain_payload_checks=audits,always_up_diagnostic=always_up,
        magnitude_by_company=magnitude_by_company,common_valid_magnitude=common_valid,
        primary_statistics=scores['statistics'],conditions=CONDITIONS,
        performance=scores['domain_direction_and_magnitude'],
        summary=summary,artifacts=[ref(folder/name) for name in ('plan.json','predictions.json','scores.json','summary.json','generation_complete.json','transport/requests.jsonl')],
        limitations=['Previously exposed retrospective cohort; exact price vintages unverified',
            'Human review zero; AI-reviewed gold is not a regulatory certificate',
            '20 paired dates with overlapping horizons; horizons are not independent samples',
            'Shared earnings sources for news/semiconductor and four absent flow metrics',
            'A/B/C does not identify the contribution of each individual domain expert',
            'Charges are provider usage multiplied by frozen rates, not a billing invoice'])
    save(folder/'analysis.json',findings)
    print(json.dumps(dict(costs=costs,performance=findings['performance'],
        primary_decisions=scores['statistics']['decisions'],primary_deltas=scores['statistics']['observed_deltas'],
        problems=problems),ensure_ascii=False,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True,type=Path)
    summarize(parser.parse_args().run.resolve())
