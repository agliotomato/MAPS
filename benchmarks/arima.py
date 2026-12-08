"""Price-only ARIMA baseline; no retrieval, gold labels, imputation or retries."""
from datetime import date, timedelta
import math
import platform
import warnings

POLICY = dict(version='maps_arima_v1', training_sessions=252, d=1,
              p_values=[0, 1, 2], q_values=[0, 1, 2], trend='n',
              maxiter=200, selection='minimum_finite_converged_aicc',
              tie_break='exact_aicc_then_p_plus_q_then_p_then_q',
              price_transform='divide_by_last_training_close',
              statsmodels_version='0.15.0')


def prepare(packet, calendar, policy, audit):
    # Imported here to keep the common adapter's script entry point working.
    from benchmarks.contribution import KST, sha, timestamp

    if policy != POLICY:
        raise ValueError('Unsupported ARIMA policy; freeze a new version before changing settings')
    audit.update(policy=policy, calendar_sha256=sha(calendar), candidates=[],
                 final_evaluation_eligible=False)
    fields = {'version', 'company_code', 'source_ref', 'version_ref', 'available_at',
              'coverage_start', 'coverage_end', 'sessions'}
    if not isinstance(calendar, dict) or set(calendar) != fields:
        raise ValueError('An explicit maps_calendar_v1 calendar is required; prices/gold are forbidden')
    cutoff = timestamp(packet['as_of']).astimezone(KST)
    if (calendar['version'] != 'maps_calendar_v1' or calendar['company_code'] != packet['company_code']
            or any(not isinstance(calendar[k], str) or not calendar[k].strip()
                   for k in ('source_ref', 'version_ref'))
            or timestamp(calendar['available_at']) >= cutoff):
        raise ValueError('Calendar target/version or availability is invalid')
    sessions = calendar['sessions']
    start, end = date.fromisoformat(calendar['coverage_start']), date.fromisoformat(calendar['coverage_end'])
    if (not isinstance(sessions, list) or not sessions or sessions != sorted(set(sessions))
            or start > end or any(not start <= date.fromisoformat(s) <= end for s in sessions)):
        raise ValueError('Calendar needs sorted unique sessions inside explicit complete coverage')
    day = cutoff.date().isoformat()
    if day not in sessions:
        raise ValueError('Analysis date must be a declared trading session')
    price = next(s for s in packet['evidence'] if s['kind'] == 'price')
    rows = price['payload']['rows']
    n = policy['training_sessions']
    prior = [s for s in sessions if s < day]
    if len(rows) < n or len(prior) < n:
        raise ValueError(f'Need {n} observed closes and matching calendar sessions; no shorter fallback')
    selected = rows[-n:]
    if [r['trade_date'] for r in selected] != prior[-n:]:
        raise ValueError('Training prices skip a calendar session or omit the latest prior close')
    for row in selected:
        if row['available_at'] is None or timestamp(row['available_at']) >= cutoff:
            raise ValueError('ARIMA requires explicit pre-cutoff price availability')
    closes = [float(r['close']) for r in selected]
    if not all(math.isfinite(x) and x > 0 for x in closes):
        raise ValueError('Training closes must be positive and finite')
    audit.update(training=dict(n=n, start=selected[0]['trade_date'], end=selected[-1]['trade_date'],
                              rows_sha256=sha(selected), source_id=price['id'],
                              adjustment=price['payload']['adjustment'], base_close=closes[-1]),
                 calendar=dict(source_ref=calendar['source_ref'], version_ref=calendar['version_ref'],
                               available_at=calendar['available_at']),
                 effective_input_sha256=sha(dict(rows=selected, calendar=calendar, policy=policy)))
    return dict(closes=closes, base_close=closes[-1], base_session=selected[-1]['trade_date'],
                analysis_date=cutoff.date(), future_sessions=[s for s in sessions if s > selected[-1]['trade_date']],
                coverage_end=end)


def target(context, horizon):
    nominal = context['analysis_date'] + timedelta(days=horizon)
    session = next((s for s in context['future_sessions'] if s >= nominal.isoformat()), None)
    if nominal > context['coverage_end'] or session is None:
        raise ValueError(f'Calendar does not establish the {horizon}-day endpoint; do not invent weekdays')
    return dict(horizon_calendar_days=horizon, nominal_date=nominal.isoformat(), target_session=session,
                steps=context['future_sessions'].index(session) + 1,
                base_session=context['base_session'], base_close=context['base_close'])


def fit(context, audit):
    import numpy as np
    import scipy
    import statsmodels
    from statsmodels.tools.sm_exceptions import ConvergenceWarning
    from statsmodels.tsa.arima.model import ARIMA

    if statsmodels.__version__ != POLICY['statsmodels_version']:
        raise ValueError('Install the pinned statsmodels version from requirements.txt')
    audit['runtime'] = dict(python=platform.python_version(), statsmodels=statsmodels.__version__,
                            numpy=np.__version__, scipy=scipy.__version__)
    # Scaling uses training data only, is common to all candidates and is reversed below.
    values = np.asarray(context['closes'], dtype=float) / context['base_close']
    best, best_key = None, None
    for p in POLICY['p_values']:
        for q in POLICY['q_values']:
            order = (p, POLICY['d'], q)
            record = dict(order=list(order), attempt=1, status='failed', warnings=[])
            audit['candidates'].append(record)
            caught = []
            try:
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always')
                    fitted = ARIMA(values, order=order, trend=POLICY['trend'],
                        enforce_stationarity=True, enforce_invertibility=True, missing='raise').fit(
                            method='statespace', method_kwargs={'maxiter': POLICY['maxiter'], 'disp': 0})
                converged = bool(fitted.mle_retvals.get('converged', False))
                aicc = float(fitted.aicc)
                record.update(converged=converged, aicc=aicc if math.isfinite(aicc) else None)
                if (not converged or any(issubclass(w.category, ConvergenceWarning) for w in caught)
                        or not math.isfinite(aicc) or not np.isfinite(fitted.params).all()
                        or not math.isfinite(float(fitted.llf))):
                    raise ValueError('Nonconverged or nonfinite candidate')
                record['status'] = 'valid'
                key = (aicc, p + q, p, q)
                if best_key is None or key < best_key:
                    best, best_key = fitted, key
                    audit['selected'] = dict(order=list(order), aicc=aicc,
                        parameters=dict(zip(fitted.param_names, map(float, fitted.params))))
            except Exception as exc:
                record['error'] = f'{type(exc).__name__}: {str(exc)[:1000]}'
            finally:
                record['warnings'] = [f'{w.category.__name__}: {str(w.message)[:1000]}' for w in caught]
    if best is None:
        raise ValueError('All nine ARIMA candidates failed; no naive fallback or refit')
    return best


def forecast_row(fitted, endpoint):
    values = fitted.forecast(steps=endpoint['steps'])
    scaled = float(values[-1])
    predicted_close = scaled * endpoint['base_close']
    if not math.isfinite(predicted_close) or predicted_close <= 0:
        raise ValueError('Nonpositive or nonfinite predicted close')
    expected = predicted_close / endpoint['base_close'] - 1.0
    row = dict(prediction='UP' if expected > 0 else 'NON_UP', reason='valid', expected_return=expected)
    return row, dict(endpoint, predicted_close=predicted_close, expected_return=expected)
