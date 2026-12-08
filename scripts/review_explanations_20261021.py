"""Offline, outcome-hidden extraction for the 360-period AI explanation review.

Only the two explicit archived inputs below are read. This is an inspection aid,
not a semantic judge and not a model/API runner.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'benchmarks/runs/counter_condition_full40_live_20261020_v1/predictions.json'
QUEUE = ROOT / 'benchmarks/runs/frozen_baselines_20261021_v1/explanation_review_queue.json'
OUT = ROOT / 'outputs/explanation_review_20261021_v1'
FIELDS = ('rationale', 'counter_condition', 'limitations', 'magnitude_assumption',
          'priority_reason', 'opposition_review')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract():
    OUT.mkdir(parents=True, exist_ok=False)
    queue = read(QUEUE)['rows']
    source_hash = digest(SOURCE)
    assert len(queue) == 360 and all(q['source']['sha256'] == source_hash for q in queue)
    records = {(r['case_id'], r['condition']): r for r in read(SOURCE)}
    texts, index, rows, contexts = [], {}, [], {}

    def tid(text, occurrence):
        if text not in index:
            index[text] = len(texts) + 1
            texts.append(dict(id=index[text], text=text, occurrences=[]))
        texts[index[text] - 1]['occurrences'].append(occurrence)
        return index[text]

    def encode(f, row, stage):
        if f is None:
            return None
        result = {'scale_multiple': f.get('scale_multiple'), 'fields': {}, 'roles': []}
        for k in FIELDS:
            if k in f:
                result['fields'][k] = tid(f[k], [row['review_id'], stage, k])
        for n, role in enumerate(f.get('evidence_roles', [])):
            result['roles'].append({**{k: v for k, v in role.items() if k != 'reason'},
                                    'reason_id': tid(role['reason'], [row['review_id'], stage, f'role:{n}'])})
        return result

    for q in queue:
        r = records[(q['case_id'], q['condition'])]
        key = q['case_id'] + '__' + q['condition']
        call = next(c for c in r['calls'] if c['phase'] == 'final')
        if key not in contexts:
            payload = json.loads(next(m['content'] for m in call['request']['messages'] if m['role'] == 'user'))
            contexts[key] = {k: payload[k] for k in ('basis', 'context', 'market_state', 'technology_timeline') if k in payload}
        raw = json.loads(call['response']['content'])
        repair = r['report'].get('semantic_repair') or {}
        h = 'd' + q['horizon']
        initial = raw.get(h)
        patch = repair.get('patches', {}).get(h)
        attempted = {**initial, **patch} if isinstance(initial, dict) and isinstance(patch, dict) else None
        row = {k: q[k] for k in ('review_id', 'case_id', 'condition', 'horizon')}
        row['context_key'] = key
        row['original'] = encode(initial, row, 'original')
        row['repair_attempt'] = encode(attempted, row, 'repair_attempt')
        row['final'] = encode(r['report']['forecasts'].get(h), row, 'final')
        row['intervention'] = dict(initial_errors=repair.get('initial_errors', {}).get(q['horizon'], []),
            remaining_errors=repair.get('remaining_errors', {}).get(q['horizon'], []),
            repair_requested=h in repair.get('requested_horizons', []),
            repair_adopted=h in repair.get('accepted_horizons', []),
            final_present=row['final'] is not None,
            offered_counter_options=repair.get('constrained_counter_options', {}).get(h, []))
        rows.append(row)
    save(OUT / 'packet.json', dict(source=dict(path=str(SOURCE.relative_to(ROOT)), sha256=source_hash),
        queue=dict(path=str(QUEUE.relative_to(ROOT)), sha256=digest(QUEUE)), contexts=contexts, texts=texts, rows=rows))
    print(json.dumps(dict(periods=len(rows), contexts=len(contexts), unique_texts=len(texts),
        stages={s:sum(r[s] is not None for r in rows) for s in ('original','repair_attempt','final')},
        chars=sum(len(t['text']) for t in texts)), ensure_ascii=False))


def compact(text):
    # Reversible display abbreviations only; verbatim source remains in packet.
    pairs = [('MACD가 시그널 라인보다', 'M대S'), ('MACD가 시그널보다', 'M대S'),
             ('MACD 히스토그램', 'Mhist'), ('MACD', 'M'), ('시그널 라인', 'S'),
             ('시그널', 'S'), ('현재 변동성이 과거 중앙값보다', 'V대과거중앙'),
             ('변동성이 과거 중앙값보다', 'V대과거중앙'),
             ('주요 이동평균선', 'MA들'), ('이동평균선', 'MA'),
             ('삼성전자', '삼성'), ('SK하이닉스', 'SK'),
             ('미검증 가정', 'UV가정'), ('단기적으로', '단기'), ('중기적으로', '중기'), ('장기적으로', '장기'),
             ('이는 ', ''), ('가능성이 있다', '가능'), ('가능성이 있어', '가능하여'),
             ('할 수 있다', '할수있음'), ('될 수 있다', '될수있음'), ('할 수 있으나', '가능하나')]
    for a,b in pairs:
        text = text.replace(a,b)
    return text


def show_texts(start, stop):
    p = read(OUT / 'packet.json')
    rows = {r['review_id']:r for r in p['rows']}
    for t in p['texts'][start-1:stop]:
        states = set()
        for rid, stage, field in t['occurrences']:
            r=rows[rid]; c=p['contexts'][r['context_key']]; s=c['market_state']
            sign='+' if r[stage]['scale_multiple']>0 else '-' if r[stage]['scale_multiple']<0 else '0'
            states.add(sign+'/'+s['macd_vs_signal'][0]+'/'+('H' if s['rsi_zone']=='above_70' else 'N' if s['rsi_zone']=='between_30_and_70' else 'L'))
        print(f"{t['id']} [{','.join(sorted(states))}] {compact(t['text'])}")


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action', choices=['extract','texts'])
    parser.add_argument('start', type=int, nargs='?', default=1)
    parser.add_argument('stop', type=int, nargs='?', default=100)
    args=parser.parse_args()
    extract() if args.action=='extract' else show_texts(args.start,args.stop)
