"""Explicit, hash-checked evaluation price source; default production I/O unchanged."""
from contextlib import contextmanager
from contextvars import ContextVar
import csv
from datetime import date,timedelta
from decimal import Decimal
import hashlib
from pathlib import Path

import retrieval_time as rt

_reference=ContextVar('maps_price_reference',default=None)


@contextmanager
def use(path,expected_sha256):
    path=Path(path);data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected_sha256:raise ValueError('Price reference hash mismatch')
    with path.open(encoding='utf-8-sig',newline='') as handle:rows=list(csv.DictReader(handle))
    keys=[(r['AssetCode'],r['Date']) for r in rows]
    if len(keys)!=len(set(keys)):raise ValueError('Duplicate official price keys')
    if not rows or any(r['Source']!='KRX_12003_regular_raw' or Decimal(r['Close'])<=0 for r in rows):
        raise ValueError('Unverified evaluation price source')
    state=dict(path=str(path.resolve()),sha256=expected_sha256,rows=rows)
    if _reference.get() is not None:raise ValueError('Nested price reference changes forbidden')
    token=_reference.set(state)
    try:yield state
    finally:_reference.reset(token)


def active():
    value=_reference.get()
    if value is not None and rt.cutoff() is None:
        raise ValueError('Evaluation price reference requires explicit historical cutoff')
    return value


def history():
    state=active()
    if state is None:return None
    end=rt.cutoff().astimezone(rt.KST).date().isoformat()
    selected=[dict(r) for r in state['rows'] if r['Date']<end]
    rt.record('price_reference.history',reference_sha256=state['sha256'],row_count=len(selected),
        latest_session=max((r['Date'] for r in selected),default=None),source='KRX_12003_regular_raw')
    return selected


def moves(codes):
    rows=history()
    if rows is None:return None
    lower=(rt.cutoff().astimezone(rt.KST).date()-timedelta(days=7)).isoformat()
    out=[]
    for code in sorted(set(codes)):
        chosen=sorted((r for r in rows if r['AssetCode']==code and r['Date']>=lower),key=lambda r:r['Date'])
        if len(chosen)<2:continue
        first,last=chosen[0],chosen[-1]
        change=float((Decimal(last['Close'])/Decimal(first['Close'])-1)*100)
        out.append(dict(code=code,company=last['AssetName'],change_pct=change,
            observed_from=first['Date'],data_as_of=last['Date'],source='KRX_12003_regular_raw',
            price_reference_sha256=active()['sha256'],direction='up' if change>0 else 'down' if change<0 else 'flat'))
    rt.record('technology.market_observations',out,requested_codes=codes,source='KRX_12003_regular_raw')
    return out
