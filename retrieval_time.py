"""Request-scoped historical cutoff and source receipts for production tools.

No active scope preserves live behaviour. Historical scope is explicit, carries
through nested retrievals, and never certifies historical document vintages.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, time, timezone
from functools import wraps
import hashlib
import inspect
import json
from zoneinfo import ZoneInfo

from evidence_time import publication_bounds, publication_before_cutoff

KST = ZoneInfo('Asia/Seoul')
_scope = ContextVar('maps_retrieval_scope', default=None)


def parse_cutoff(value):
    if isinstance(value, datetime):
        result = value
    elif len(str(value)) == 10:
        result = datetime.combine(datetime.fromisoformat(value).date(), time(9), KST)
    else:
        result = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Cutoff must have timezone; date-only means 09:00 KST')
    return result


def cutoff():
    state = _scope.get()
    return state['cutoff'] if state else None


def now():
    return cutoff() or datetime.now(timezone.utc)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        default=str, allow_nan=False).encode()).hexdigest()


@contextmanager
def scope(as_of, events=None):
    active = _scope.get()
    if not as_of:
        yield active
        return
    selected = parse_cutoff(as_of)
    if active and selected != active['cutoff']:
        raise ValueError('Nested tool cannot change the request cutoff')
    state = active or dict(cutoff=selected, events=events if events is not None else [])
    token = _scope.set(state)
    try:
        yield state
    finally:
        _scope.reset(token)


def publication_zone(metadata):
    if metadata.get('publication_timezone'):
        return metadata['publication_timezone']
    from urllib.parse import urlparse
    host = urlparse(str(metadata.get('url') or '')).hostname or ''
    return ('America/New_York' if host.endswith('federalreserve.gov') else
            'America/Chicago' if host.endswith('minneapolisfed.org') else
            'Asia/Seoul' if host.endswith('bok.or.kr') else None)


def visible(value, *, zone=None):
    if cutoff() is None:
        return True
    try:
        value = value.isoformat() if hasattr(value, 'isoformat') else str(value or '')
        precision = 'date' if len(value) in (8, 10) else 'timestamp'
        if precision == 'timestamp':
            parsed = datetime.fromisoformat(value.replace('Z','+00:00'))
            # Legacy DB publishers often encoded date-only records as UTC midnight.
            if parsed.tzinfo is not None and parsed.utcoffset().total_seconds()==0 and parsed.time()==time.min:
                precision, zone = 'date', 'UTC'
        start, end = publication_bounds(value, precision, zone if precision == 'date' else None)
        return publication_before_cutoff(start, end, cutoff())
    except (ValueError, TypeError):
        return False


def postgres_publication_clause(column):
    """Two cutoff parameters; reject unknown dates and retain whole midnight days."""
    return (f" AND CASE WHEN ({column} AT TIME ZONE 'UTC')::time = TIME '00:00:00' "
            f"THEN {column} + INTERVAL '1 day' <= %s ELSE {column} < %s END")


def record(stage, rows=(), **details):
    state = _scope.get()
    if state is None:
        return
    receipts = []
    for row in rows:
        text = str(row.get('text') or row.get('content') or '')
        receipts.append({k:row[k] for k in ('id','doc_uid','source_id','title','url','published_at',
            'published_date','data_as_of','as_of','source','source_type','metadata') if k in row} |
            dict(text_sha256=hashlib.sha256(text.encode()).hexdigest(), characters=len(text)))
    state['events'].append(dict(stage=stage, as_of=state['cutoff'].isoformat(),
        receipts=receipts, payload_sha256=digest(list(rows)), **details))


def eligible(rows, field='published_at', *, stage):
    if cutoff() is None:
        return rows
    selected = [r for r in rows if visible(r.get(field))]
    record(stage, selected, candidate_count=len(rows), excluded_count=len(rows)-len(selected))
    return selected


def tool(function):
    """Bind the explicit as_of argument before any nested collector executes."""
    signature = inspect.signature(function)
    def attach(result, state):
        if state is not None and isinstance(result, (str, dict)):
            payload = json.loads(result) if isinstance(result, str) else result
            payload['retrieval_audit'] = dict(as_of=state['cutoff'].isoformat(),
                events=list(state['events']), historical_vintages_verified=False)
            return json.dumps(payload, ensure_ascii=False, allow_nan=False) if isinstance(result, str) else payload
        return result
    @wraps(function)
    def wrapped(*args, **kwargs):
        value = signature.bind_partial(*args, **kwargs).arguments.get('as_of')
        with scope(value) as state:
            return attach(function(*args, **kwargs), state)
    @wraps(function)
    async def asynchronous(*args, **kwargs):
        value = signature.bind_partial(*args, **kwargs).arguments.get('as_of')
        with scope(value) as state:
            return attach(await function(*args, **kwargs), state)
    if inspect.iscoroutinefunction(function):
        return asynchronous
    return wrapped
