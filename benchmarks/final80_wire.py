"""Lossless repeated-object references for the final80 transport only.

Original packets, IDs, analytical instructions and response values are unchanged.
The model sees an explicit lookup table; expansion must recover every input value.
"""
from collections import Counter
from copy import deepcopy
import json

from benchmarks.request_runner import RequestRunner

TABLE = '__maps_shared_objects__'
REF = '$maps_ref'
NOTE = ('\n입력 전송 표기: __maps_shared_objects__는 반복 객체의 공통 표이다. '
        '{"$maps_ref":"S번호"}는 해당 표의 객체 전체를 그 위치에 넣은 것과 같다. '
        '참조를 펼쳐 원래 필드와 모든 원문·출처 정보를 해석한다. 원래 근거 ID를 그대로 응답한다.\n')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def factor(value, *, schema=False):
    counts = Counter()
    def count(x):
        if isinstance(x, dict):
            if not schema or any(k in x for k in ('type', 'anyOf', 'items')):
                counts[canonical(x)] += 1
            for v in x.values(): count(v)
        elif isinstance(x, list):
            for v in x: count(v)
    count(value)
    shared, names = {}, {}
    def pack(x):
        if isinstance(x, dict):
            key = canonical(x)
            if counts[key] > 1 and len(key) > (40 if schema else 120):
                if key not in names:
                    name = ('MapsS' if schema else 'S') + str(len(names))
                    names[key] = name
                    shared[name] = deepcopy(x)
                return {'$ref': '#/$defs/' + names[key]} if schema else {REF: names[key]}
            return {k: pack(v) for k, v in x.items()}
        if isinstance(x, list): return [pack(v) for v in x]
        return x
    packed = pack(value)
    return packed, shared


def expand(value, shared, *, schema=False):
    if isinstance(value, dict):
        key = '$ref' if schema else REF
        if set(value) == {key}:
            name = value[key].removeprefix('#/$defs/') if schema else value[key]
            if name in shared: return deepcopy(shared[name])
        return {k: expand(v, shared, schema=schema) for k, v in value.items()}
    if isinstance(value, list): return [expand(v, shared, schema=schema) for v in value]
    return value


def encode(request):
    wire = deepcopy(request)
    payload = json.loads(request['messages'][1]['content'])
    if TABLE in canonical(payload) or REF in canonical(payload):
        raise ValueError('Reserved wire reference names occur in original input')
    packed, shared = factor(payload)
    assert expand(packed, shared) == payload
    packed[TABLE] = shared
    wire['messages'][0]['content'] += NOTE
    wire['messages'][1]['content'] = canonical(packed)
    original = request['response_format']['json_schema']['schema']
    compact, definitions = factor(original, schema=True)
    assert expand(compact, definitions, schema=True) == original
    if set(definitions) & set(compact.get('$defs', {})):
        raise ValueError('Schema definition name collision')
    compact.setdefault('$defs', {}).update(definitions)
    wire['response_format']['json_schema']['schema'] = compact
    return wire


class CompactRequestRunner(RequestRunner):
    def __call__(self, request):
        from benchmarks.contribution import sha
        compact = encode(request)
        self._append(dict(event='lossless_wire_encoding', original_request_sha256=sha(request),
                          encoded_request_sha256=sha(compact), payload_and_schema_roundtrip=True))
        # Large A requests and any longer repair use the official count before generation.
        import tiktoken
        enc = tiktoken.encoding_for_model(compact['model'])
        estimate = sum(len(enc.encode(m['content'])) for m in compact['messages'])
        estimate += len(enc.encode(canonical(compact['response_format']))) + 512
        if not self.mock and not self.halted and estimate + compact['max_tokens'] > 122000:
            try:
                raw = self.client.responses.input_tokens.with_raw_response.count(
                    model=compact['model'], input=compact['messages'], truncation='disabled',
                    text={'format': dict(type='json_schema', **compact['response_format']['json_schema'])})
                count = json.loads(raw.text)['input_tokens']
                self._append(dict(event='context_token_count', encoded_request_sha256=sha(compact),
                    provider_request_id=raw.headers.get('x-request-id'), response_text=raw.text,
                    endpoint='/v1/responses/input_tokens', model_generations=0))
                if count + compact['max_tokens'] + 1024 > 128000:
                    raise ValueError('Context limit with safety allowance')
            except Exception as exc:
                self.blocked += 1
                response = self._response(attempted=False, reason='wire_context_check:'+type(exc).__name__)
                self._append(dict(event='blocked', request_sha256=sha(request), response=response))
                return response
        return super().__call__(compact)
