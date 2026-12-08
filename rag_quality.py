"""Conservative retrieval hygiene; no learned relevance or answerability claim."""
import html
import re


def body_key(value):
    text = re.sub(r'<[^>]+>', ' ', html.unescape(str(value or '')))
    return re.sub(r'\s+', ' ', text).strip().casefold()


def usable_body(item):
    meta = item.get('metadata') or {}
    text = body_key(item.get('text') or item.get('content'))
    title = body_key(item.get('title') or meta.get('title'))
    if not text or text.rstrip('.。') == title.rstrip('.。'):
        return False
    # A publisher footer is not technical evidence; keep real text containing it.
    remainder = re.sub(r'if disposing of this product,? please recycle the paper\.?', '', text)
    return bool(remainder.strip())


def unique_bodies(items):
    seen = set()
    for item in items:
        key = body_key(item.get('text') or item.get('content'))
        if usable_body(item) and key not in seen:
            seen.add(key)
            yield item
