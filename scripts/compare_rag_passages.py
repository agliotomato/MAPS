"""Compare passage selection on the frozen RAG pilot, without DB or model calls."""
import argparse
import ast
from collections import defaultdict
import json
from pathlib import Path
import socket
import statistics
from time import perf_counter
from unittest.mock import patch

from scripts import run_rag_pilot as pilot
from app.rag.lexical import select_passage

ROOT = pilot.ROOT
SOURCE = ROOT / 'outputs/rag_reference_pilot_20261026_v4'


def candidates_for(corpus, case, hit):
    terms = pilot._query_terms(pilot.expand_query(case['query']))
    for doc in corpus:
        if doc['doc_id'] != hit['doc_id'] or not pilot.eligible(doc, case):
            continue
        for index, text in enumerate(doc['chunks']):
            payload = dict(title=doc['title'], text=text, tags=doc.get('tags', []))
            if pilot.usable_body(payload) and pilot._score(terms, payload) > 0:
                yield dict(hit, title=doc['title'], url=doc['url'], text=text, chunk_index=index,
                           available_until=doc['available_until'], companies=doc['companies'])


def record(case, results, elapsed):
    position = next((i for i, x in enumerate(results, 1) if x['doc_id'] == case['expected_doc_id']), None)
    quote = bool(case['reference_quote']) and any(
        x['doc_id'] == case['expected_doc_id']
        and pilot.body_key(case['reference_quote']) in pilot.body_key(x['text']) for x in results)
    return dict(case_id=case['id'], language=case['language'], original_split=case['split'],
                negative=case['negative'], rank=position, quote_delivered=quote,
                results=results, elapsed_seconds=elapsed)


def length_summary(rows):
    lengths = [sum(len(x['text']) for x in r['results']) for r in rows]
    return dict(queries=len(rows), total_characters=sum(lengths), mean_per_query=statistics.mean(lengths),
                median_per_query=statistics.median(lengths), max_per_query=max(lengths),
                max_per_passage=max(len(x['text']) for r in rows for x in r['results']),
                duplicate_passages=sum(len(r['results']) - len({pilot.body_key(x['text']) for x in r['results']}) for r in rows))


def run(output):
    if (output / 'protocol.json').exists():
        raise SystemExit('Version already frozen; use a new output directory.')
    output.mkdir(parents=True, exist_ok=True)
    protected = {str(p): pilot.sha(p) for p in SOURCE.rglob('*') if p.is_file()}
    parent = pilot.read(SOURCE / 'protocol.json')
    for name, digest in parent['frozen_files'].items():
        assert pilot.sha(SOURCE / name) == digest
    old_path = SOURCE / 'source_code/semiconductor_agent_design/app/rag/lexical.py'
    current_path = ROOT / 'semiconductor_agent_design/app/rag/lexical.py'
    functions = lambda p: {n.name: ast.dump(n) for n in ast.parse(p.read_text(encoding='utf-8')).body if isinstance(n, ast.FunctionDef)}
    old_functions, current_functions = functions(old_path), functions(current_path)
    # Retrieval scores, tokenization, company matching, and backend logic are unchanged.
    assert all(current_functions[name] == body for name, body in old_functions.items() if name != 'search_lexical_payload')
    code = [Path(__file__), current_path, ROOT / 'tests/test_rag_passages.py']
    code += [Path(p) for p in parent['code_sha256'] if Path(p) != current_path]
    code_hashes = {str(p): pilot.sha(p) for p in code}
    for path in code:
        dest = output / 'source_code' / path.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as stream:
            stream.write(path.read_bytes())
    pilot.save(output / 'protocol.json', dict(
        status='frozen_before_this_comparison', source=str(SOURCE), development_only=True,
        previous_exposure='All 32 questions and both former splits have been inspected. Not independent validation.',
        algorithm='Fixed document ranks; maximum weighted query-term coverage in eligible body; no title or length bonus; ties retain previous passage.',
        constants=dict(top_k_documents=5, max_passage_characters=1200, passages_per_document=1),
        primary='Exact designated excerpt delivery in 24 positive questions; not answer accuracy.',
        secondary=['paired gains/losses', 'fixed document ranks and scores', '8 forbidden-reference controls', 'actual text length', 'body duplication'],
        untouched_inputs_sha256=protected, code_sha256=code_hashes,
        unchanged_original_functions_except=['search_lexical_payload'],
        production_scope='Selector connected to lexical merge; live backend candidate pools may differ from frozen complete corpus.',
        model_calls=0, embedding_calls=0, database_queries=0, additional_cost_usd='0'))
    cases = pilot.read(SOURCE / 'cases.json')
    corpus = pilot.read(SOURCE / 'enriched_corpus.json')
    by_doc = defaultdict(list)
    for doc in corpus:
        by_doc[doc['doc_id']].append(doc)
    saved = {r['case_id']: r for part in ('development', 'validation')
             for r in pilot.read(SOURCE / (part + '_results.json'))['records']
             if r['condition'] == 'enriched_bilingual_lexical'}
    before, after = [], []

    def offline(*args, **kwargs):
        raise AssertionError('Network disabled during passage comparison')

    with patch.object(socket.socket, 'connect', offline), patch.object(socket, 'create_connection', offline):
        for case in cases:
            start = perf_counter()
            original = pilot.rank(corpus, case, expanded=True)
            elapsed = perf_counter() - start
            assert original == saved[case['id']]['results'], case['id']
            before.append(record(case, original, elapsed))
            terms = pilot._query_terms(pilot.expand_query(case['query']))
            start = perf_counter()
            changed = [select_passage(terms, candidates_for(by_doc[hit['doc_id']], case, hit), hit)
                       for hit in original]
            elapsed = perf_counter() - start
            assert [(x['doc_id'], x['score']) for x in original] == [(x['doc_id'], x['score']) for x in changed]
            assert all(len(x['text']) <= 1200 for x in changed), case['id']
            after.append(record(case, changed, elapsed))
    improved = [a['case_id'] for b, a in zip(before, after) if not b['quote_delivered'] and a['quote_delivered']]
    regressed = [a['case_id'] for b, a in zip(before, after) if b['quote_delivered'] and not a['quote_delivered']]
    summary = dict(before=pilot.metrics(before), after=pilot.metrics(after),
                   quote_gains=improved, quote_losses=regressed,
                   changed_passages=sum(bx['text'] != ax['text'] for b, a in zip(before, after) for bx, ax in zip(b['results'], a['results'])),
                   returned_passages=sum(len(r['results']) for r in before),
                   before_length=length_summary(before), after_length=length_summary(after),
                   fixed_document_order_and_scores_queries=len(cases), baseline_reproduced_queries=len(cases),
                   by_original_split={part: {label: pilot.metrics([r for r in rows if r['original_split'] == part])
                       for label, rows in [('before', before), ('after', after)]} for part in ('development', 'validation')},
                   by_language={lang: {label: pilot.metrics([r for r in rows if r['language'] == lang])
                       for label, rows in [('before', before), ('after', after)]} for lang in ('ko', 'en')})
    assert all(pilot.sha(p) == digest for p, digest in protected.items())
    assert all(pilot.sha(p) == digest for p, digest in code_hashes.items())
    pilot.save(output / 'results.json', dict(summary=summary, before=before, after=after,
                                           protocol_sha256=pilot.sha(output / 'protocol.json'),
                                           original_files_unchanged=len(protected), frozen_code_unchanged=True,
                                           network_blocked=True, human_review=False))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output.resolve())
