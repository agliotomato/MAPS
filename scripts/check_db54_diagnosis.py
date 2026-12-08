"""Reproduce observed DB54 gates and cross-check the offline diagnostic counts."""
import argparse
from collections import Counter
import gzip
import json
import re
from pathlib import Path

from benchmarks.final80_wire import TABLE, expand
from domain_reasoning import normalize_forecasts, cited_market_claim_issues
from scripts.diagnose_db54_results import RUN, ROOT, ABC, read


def main(output):
    summary = read(output / 'summary.json')
    comparison = read(ROOT / 'outputs/db54_results_20261024_v1/comparison.json')
    records = read(RUN / 'predictions.json')
    rows = read(output / 'cases.json')
    for con, counts in summary['conditions'].items():
        group = [r for r in records if r['condition'] == con]
        targets = comparison['final'][con]['7']['direction']
        assert counts['final_correct'] == targets['correct_n']
        assert counts['final_correct'] / 54 == targets['accuracy_all']
        assert counts['initial_correct'] - counts['correct_rejected'] == counts['final_correct']
        assert counts['correct_rejected'] + counts['wrong_rejected'] == counts['rejected']
        assert len(group) == counts['n'] == 54
    selected = {c['response']['transport']['request_number']: (r, c) for r in records for c in r['calls']
        if r['condition'] in ABC[1:] and (c['phase'] == 'analysis_news' or c['phase'] == 'final')}
    payloads = {}
    with gzip.open(RUN / 'transport/requests.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            entry = json.loads(line)
            if entry['event'] == 'reserved' and entry['request_number'] in selected:
                r, c = selected[entry['request_number']]
                packed = json.loads(entry['request']['messages'][1]['content'])
                payloads[r['case_id'], r['condition'], c['phase']] = expand(packed, packed.pop(TABLE, {}))
    news = []
    for r in records:
        if r['condition'] != 'specialist_panel':
            continue
        p = payloads[r['case_id'], r['condition'], 'analysis_news']
        news.append(dict(case_id=r['case_id'], actual_news_observations=len(p['evidence']),
            blocked=p['exclusions']['blocked_evidence']))
    assert all(n['actual_news_observations'] == 0 for n in news)
    withheld = [dict(case_id=r['case_id'], **finding) for r in records if r['condition'] == 'specialist_panel'
                for a in r['analyses'] if a['role'] == 'market' for finding in a['withheld_findings']]
    conditional = [w for w in withheld if re.search(r'(?:다면|라면|으면|경우)', w['finding']['impact_channel'])]
    c = [r for r in rows if r['condition'] == 'specialist_panel']
    c_index = {r['case_id']: r for r in c}
    raw_role_comparisons = {}
    for role in ('news', 'economy', 'market', 'semiconductor'):
        hybrid = [r for r in rows if r['condition'] == 'specialist_generalize_' + role]
        raw_role_comparisons[role] = dict(
            same_initial_direction=sum(r['initial'] == c_index[r['case_id']]['initial'] for r in hybrid),
            C_wrong_hybrid_right=sum(r['initial_correct'] and not c_index[r['case_id']]['initial_correct'] for r in hybrid),
            C_right_hybrid_wrong=sum(not r['initial_correct'] and c_index[r['case_id']]['initial_correct'] for r in hybrid))
    replay = []
    rsi = []
    for r in records:
        if r['condition'] != 'specialist_panel':
            continue
        p = payloads[r['case_id'], r['condition'], 'final']
        raw = json.loads(next(c['response']['content'] for c in r['calls'] if c['phase'] == 'final'))
        _, initial_errors = normalize_forecasts(raw, p)
        stored = (r['report'].get('semantic_repair') or {}).get('initial_errors', r['report']['forecast_errors'])
        assert initial_errors == stored, (r['case_id'], initial_errors, stored)
        replay.append(r['case_id'])
        if r['case_id'] in ('2026-09-14_000660', '2026-09-29_005930'):
            structural, _ = normalize_forecasts(raw, dict(p, semantic_policy=None))
            patch = r['report']['semantic_repair']['patches']['d7']
            fields = {field: dict(text=text, issues=cited_market_claim_issues(text, structural.d7, p))
                for field, text in patch.items() if isinstance(text, str)}
            rsi.append(dict(case_id=r['case_id'], fields={k: v for k, v in fields.items() if v['issues']},
                neutral_state_negation_probe=cited_market_claim_issues('RSI가 중립 구간에 있어 과매수 상태는 아니다.', structural.d7, p),
                lower_extreme_risk_probe=cited_market_claim_issues('RSI가 중립 구간에 있어 과매수 위험이 낮다.', structural.d7, p)))
    mechanism = dict(validation=dict(original_final_correct_counts_match_all_7_conditions=True,
        original_C_initial_semantic_errors_reproduced=len(replay), new_model_calls=0, new_cost_usd=0),
        news=dict(cases=54, zero_observations_delivered=54,
            blocked_observations=sum(len(n['blocked']) for n in news),
            rules=dict(Counter(code for n in news for issues in n['blocked'].values() for code in issues)), cases_detail=news),
        market_specialist=dict(withheld_findings=len(withheld), withheld_cases=len({w['case_id'] for w in withheld}),
            conditional_without_required_prefix=len(conditional), examples=conditional[:3],
            observation_retention='joint_payload retains original source observations as observation_only'),
        C_MACD_direction_agreement=sum(r['initial'] == ('UP' if r['market_state']['macd_vs_signal'] == 'above' else 'NON_UP') for r in c),
        raw_role_comparisons=raw_role_comparisons, RSI_gate_reproduction=rsi,
        review_scope='Rule reproduction only. RSI lower-risk inference remains unverified; no original verdict or score changed.')
    path = output / 'mechanism_checks.json'
    with path.open('x', encoding='utf-8') as stream:
        json.dump(mechanism, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({k: v for k, v in mechanism.items() if k != 'news'}, ensure_ascii=False, indent=2))
    print('news', {k: v for k, v in mechanism['news'].items() if k != 'cases_detail'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-dir', type=Path, default=ROOT / 'outputs/db54_diagnosis_20261024_v1')
    main(parser.parse_args().audit_dir)
