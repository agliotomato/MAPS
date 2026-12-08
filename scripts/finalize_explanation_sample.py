"""Validate and assemble saved outcome-free AI reviews; no new judgments or API calls."""
import argparse
from collections import Counter

from scripts.compare_fresh_evaluation import ROOT, read, save, ref, check_ref, sha_file, final_call


def main(folder):
    packet = read(folder/'review_packet.json')
    selected = {(r['version'],r['case_id'],r['condition']):r for r in packet['rows'] if r['sample']}
    rows, sources = [], []
    parts = [folder/'sample_before_review.json'] + sorted(folder.glob('sample_after_review*.json'))
    for path in parts:
        part = read(path)
        assert part['future_outcomes_used'] is False
        refs = part.get('sources',[]) + ([part['source']] if 'source' in part else [])
        records = {}
        for source in refs:
            value = read(check_ref(source))
            for r in value if isinstance(value,list) else [value]:
                records[r['case_id'],r['condition']] = r
        if 'sample_plan' in part:check_ref(part['sample_plan'])
        for row in part['rows']:
            key = row['version'],row['case_id'],row['condition']
            target = selected[key]
            record = records[row['case_id'],row['condition']]
            raw,_,_ = final_call(record)
            assert raw.get('d7') == target['original']
            assert (record.get('report') or {}).get('forecasts',{}).get('d7') == target['final']
            for stage in ('original','final'):
                label = row[stage]['label']
                assert label in ('correct','incorrect','unverifiable','not_applicable')
                assert (label=='not_applicable') == (target[stage] is None)
                assert label in ('correct','not_applicable') or row[stage]['issues']
            rows.append(row)
        sources.append(ref(path))
    assert len(rows)==len(selected)==36
    assert len({(r['version'],r['case_id'],r['condition']) for r in rows})==36
    assert {(r['version'],r['case_id'],r['condition']) for r in rows}==selected.keys()
    summary = {v:{s:dict(Counter(r[s]['label'] for r in rows if r['version']==v))
                  for s in ('original','final')} for v in ('before','after')}
    transitions = {}
    for stage in ('original','final'):
        left={(r['case_id'],r['condition']):r for r in rows if r['version']=='before'}
        transitions[stage]=dict(Counter(left[r['case_id'],r['condition']][stage]['label']+' -> '+r[stage]['label']
                                       for r in rows if r['version']=='after'))
    save(folder/'ai_sample_review.json',dict(rows=rows,summary=summary,paired_transitions=transitions,
        sources=sources,sample_plan=ref(folder/'analysis_plan.json'),packet_sha256=sha_file(folder/'review_packet.json'),
        future_outcomes_used=False,paid_judge_calls=0,human_reviews=0,reviewer='current assistant AI read-through',
        limitation='18 fixed matched day7 periods per version; descriptive, not random, not blinded to version, not human ground truth. Multiplier optimality is not established by wording correctness.'))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    main((ROOT/args.output).resolve())
