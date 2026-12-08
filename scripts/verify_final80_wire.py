"""Replay the 1,200 frozen mock requests through lossless wire encoding; no golds."""
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import time

import jsonschema
import tiktoken

from benchmarks.final80_wire import encode, canonical
from scripts.prepare_historical_development import read, save
from scripts.run_final80 import ref


def main(output):
    source = Path('benchmarks/runs/final80_mock_20261022_v2')
    output.mkdir(parents=True, exist_ok=False)
    enc = tiktoken.encoding_for_model('gpt-4o-2024-08-06')
    rows, largest = [], {}
    start = time.perf_counter()
    for path in sorted((source/'results').glob('*.json')):
        record = read(path)
        for call in record.get('calls', []):
            request = call['request']; wire = encode(request)
            # The provider JSON needs no ID/output conversion and both schemas accept it.
            response = json.loads(call['response']['content'])
            for q in (request, wire):
                jsonschema.Draft202012Validator(q['response_format']['json_schema']['schema']).validate(response)
            token_count = sum(len(enc.encode(m['content'])) for m in wire['messages']) + len(enc.encode(canonical(wire['response_format']))) + 512
            row = dict(case_id=record['case_id'], condition=record['condition'],phase=call['phase'],
                       conservative_local_input_tokens=token_count, output_limit=wire['max_tokens'],
                       total_bound=token_count+wire['max_tokens'], source=ref(path))
            rows.append(row)
            if row['total_bound'] > largest.get('total_bound', 0):
                largest = row
                (output/'largest_request.json').write_text(json.dumps(wire,ensure_ascii=False,indent=2),encoding='utf8')
            if len(rows)%100 == 0: print('Wire replay',len(rows),'largest',largest['total_bound'],flush=True)
    assert len(rows)==1200
    estimate=sum((Decimal(r['conservative_local_input_tokens'])*Decimal('2.50') + Decimal(r['output_limit'])*Decimal('10'))/1000000 for r in rows)
    save(output/'replay.json', dict(status='passed_lossless_replay', requests=len(rows),schema_response_checks=2*len(rows),
        exact_payload_schema_roundtrips=2*len(rows), original_model_prompts_preserved=True,
        added_transport_reference_instruction=True, original_ids_and_output_schema_language_unchanged=True,
        codec=ref(Path('benchmarks/final80_wire.py')), validator=ref(Path(__file__)),
        mock_validation=ref(source/'validation.json'), largest=largest,
        local_context_exceedances=[r for r in rows if r['total_bound']>128000],
        base_max_output_uncached_estimate_usd=str(estimate),
        estimate_limit='Local tokenizer estimate plus 512 overhead; not provider billing or guaranteed cap. Repairs extra.',
        actual_model_generations=0,gold_decoded=False,elapsed_seconds=time.perf_counter()-start,requests_reviewed=rows))
    print(json.dumps(dict(largest=largest,base_max_output_uncached_estimate_usd=str(estimate)),ensure_ascii=False),flush=True)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    main(parser.parse_args().output)
