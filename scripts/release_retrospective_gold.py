"""Release a scoped AI-reviewed retrospective reference; never certify historical vintages.

Reuses preserved official KRX prices, calendars, complete company title searches,
reviewed action bodies and carry-in audit. All original evidence remains untouched.
"""
import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
import re

from bs4 import BeautifulSoup
from benchmarks import price_labels
from scripts.prepare_historical_development import ROOT, read, save, sha_file

INPUT = ROOT/'outputs/retrospective_evaluation_inputs_20261019_v3/manifest.json'
ACTION_DIR = ROOT/'outputs/corporate_action_effective_audit_20261017_v1'
CONDITIONS = ['single_llm', 'generic_panel', 'specialist_panel']
PATTERN = '상장|증자|감자|분할|합병|소각|정지|재개|주식배당|투자경고|투자위험|기준가격|권리락'
# Individual body decisions from the 2026-10-19 AI review, not a keyword classifier.
DECISIONS = {
    '20260409000375': ('treasury_cancellation', ['73,359,314', 'A005930', '2026년04월14일']),
    '20260331000004': ('treasury_cancellation_decision', ['기취득 자기주식', '자본금의 감소는 없음']),
    '20260213000951': ('treasury_cancellation', ['15,300,000', 'A000660', '2026년02월23일']),
    '20260128000616': ('treasury_cancellation_decision', ['기취득 자기주식', '자본금은 감소하지']),
    '20260303001410': ('subsidiary_only', ['SK hynix NAND Product Solutions Corp.', '2030-03-01']),
    '20260303001345': ('subsidiary_only', ['Solidigm Inc.', '2026-03-01']),
    '20260213000012': ('subsidiary_only', ['SK hynix NAND Product Solutions Corp.', '2030-03-01']),
    '20260128000941': ('subsidiary_only', ['SK hynix NAND Product Solutions Corp.', '2030-01-28']),
    '20251226000942': ('warning_release_not_halt', ['지정해제일', '2025년 12월 29일']),
    '20251210000626': ('warning_conditional_halt_not_executed_halt', ['2025년 12월 11일', '정지될 수']),
    '20251208000434': ('warning_notice_not_halt', ['지정예고', '2025년 12월 09일']),
    '20251103000566': ('warning_notice_not_halt', ['지정예고', '11월 04일']),
    '20251126000457': ('cash_dividend_no_factor', ['기준가격 변동없음', '2025-11-27']),
    '20260527000541': ('cash_dividend_no_factor', ['기준가격 변동없음', '2026-05-28']),
}


def ref(path):
    path = Path(path).resolve()
    return dict(path=str(path.relative_to(ROOT)).replace('\\', '/'), sha256=sha_file(path))


def release(output):
    frozen = read(INPUT)
    manifest = dict(conditions=CONDITIONS, cases=[{k: row[k] for k in price_labels.IDENTITY}
                                                for row in frozen['cases']])
    price_labels.validate_manifest(manifest)
    assert len(manifest['cases']) == 40
    calendars = []
    bases = []
    for case in frozen['cases']:
        assert sha_file(ROOT/case['calendar']['path']) == case['calendar']['sha256']
        cal = read(ROOT/case['calendar']['path'])
        calendars.append(cal)
        bases.append(max(s for s in cal['sessions'] if s < case['as_of'][:10]))
    start, end = min(bases), max(t['scheduled_session'] for c in frozen['cases'] for t in c['target_schedule'].values())
    assert (start, end) == ('2025-10-31', '2026-06-19'), 'New range needs a new source review'
    numeric = read(ROOT/'docs/results/evaluation_input_audit_20261017.json')
    holidays = set()
    for source in numeric['sources']['calendars']:
        assert sha_file(source['path']) == source['sha256']
        holidays.update(r['calnd_dd'] for r in read(source['path'])['block1'])
    sessions, day = [], date.fromisoformat(start)
    while day.isoformat() <= end:
        if day.weekday() < 5 and day.isoformat() not in holidays:
            sessions.append(day.isoformat())
        day += timedelta(days=1)
    for cal in calendars:
        assert [s for s in cal['sessions'] if start <= s <= end] == [s for s in sessions if s <= cal['coverage_end']]

    evidence = read(ACTION_DIR/'evidence_manifest.json')
    source_index = {str(Path(s['path']).resolve()): s for s in evidence['sources']}
    def checked(path):
        record = ref(path)
        prior = source_index[str(Path(path).resolve())]
        assert record['sha256'] == prior['sha256'], 'Preserved source changed'
        return record
    searches = read(ACTION_DIR/'all_company_searches.json')
    notices = {n['acptno']: n for n in evidence['notice_index']}
    selected, rows_in_window, search_refs = [], 0, []
    for group in searches:
        ids = [n['acptno'] for n in group['items']]
        assert len(ids) == len(set(ids))
        for receipt in group['receipts']:
            search_refs.append(checked(receipt['path']))
        for item in group['items']:
            if not start.replace('-', '') <= item['acptno'][:8] <= end.replace('-', ''):
                continue
            rows_in_window += 1
            if not re.search(PATTERN, item['title']):
                continue
            kind, tokens = DECISIONS[item['acptno']]  # Unknown relevant notice blocks release.
            n = notices[item['acptno']]
            body = BeautifulSoup(Path(n['body_path']).read_bytes(), 'html.parser').get_text(' ', strip=True)
            normalized = ' '.join(body.split())
            assert all(token in normalized for token in tokens), item['acptno']
            selected.append(dict(acptno=item['acptno'], code=n['code'], title=item['title'],
                decision=kind, evidence=checked(n['body_path']), url=n['body_url'], factor_applied=False,
                full_session_skipped=False))
    assert {n['acptno'] for n in selected} == set(DECISIONS)
    market = read(ROOT/'docs/results/market_notice_audit_20261017.json')
    effective = read(ROOT/'docs/results/corporate_action_effective_audit_20261017.json')
    company_reviews, raw_rows = {}, {}
    for source in numeric['sources']['prices']:
        code = source['code']
        assert source['adjusted'] is False and sha_file(source['path']) == source['sha256']
        with Path(source['path']).open(encoding='cp949', newline='') as handle:
            rows = sorted((r for r in csv.DictReader(handle) if start <= r['일자'].replace('/', '-') <= end), key=lambda r:r['일자'])
        assert [r['일자'].replace('/', '-') for r in rows] == sessions
        assert all(int(r['종가']) > 0 and int(r['거래량']) > 0 for r in rows)
        changes = [dict(session=b['일자'].replace('/', '-'), before=int(a['상장주식수']), after=int(b['상장주식수']))
                   for a,b in zip(rows, rows[1:]) if a['상장주식수'] != b['상장주식수']]
        expected = [dict(session=e['listing_date'], before=e['shares_before'], after=e['shares_after'])
                    for e in market['listing_changes'] if e['code'] == code and start <= e['listing_date'] <= end]
        assert changes == expected, 'Unexplained listed-share change'
        company_reviews[code] = dict(sessions=len(rows), positive_close_and_volume=len(rows),
            missing_sessions=[], unexplained_share_changes=[], explained_treasury_cancellations=changes,
            uniform_share_factor='1', full_session_suspensions=[], price_source=source)
        raw_rows[code] = rows

    output.mkdir(parents=True, exist_ok=False)
    review = dict(status='released_for_user_authorized_retrospective_scoring', reviewer='AI primary agent',
        human_reviews=0, independent_ai_reviews=0, historical_vintages_verified=False,
        coverage_start=start, coverage_end=end, search_title_rows_in_window=rows_in_window,
        broader_title_rows=sum(len(g['items']) for g in searches), search_pages=len(search_refs),
        search_sources=search_refs, screening_pattern=PATTERN, individually_reviewed_relevant_notices=selected,
        companies=company_reviews, carry_in_groups=effective['carry_in'],
        market_intraday_events=market['market_interruptions'],
        official_halt_queries=market['company_specific_halt_result'],
        policy=dict(estimand='share-unit-adjusted price return; cash dividends excluded',
            actions_empty_means='No in-scope uniform-share-unit or unsupported parent action found in reviewed records; not no corporate events',
            status_verified_means='AI evidence review for this retrospective daily-close estimand only',
            intraday='Positive daily traded volume plus notice review; intraday halts do not remove daily closes',
            cash_dividends='No adjustment by contract; unresolved Samsung ex-dates remain unresolved outside factor events'),
        limitations=['Not a regulator certificate or semantic review of all 4885 disclosure bodies',
            'Negative findings bounded by preserved official title corpus, linked carry-in and daily share/trading records',
            'No first-publication price vintage authentication; exposed retrospective cohort',
            'No claim that every intraday interruption was enumerated; only full-session validity is required',
            'A newly identified relevant action requires new reference/version and rescore; never overwrite this release'],
        inputs=[ref(INPUT),ref(ROOT/'docs/results/evaluation_input_audit_20261017.json'),
            ref(ROOT/'docs/results/market_notice_audit_20261017.json'),
            ref(ROOT/'docs/results/corporate_action_effective_audit_20261017.json'),ref(ACTION_DIR/'evidence_manifest.json')])
    save(output/'review.json', review)
    reviewed = dict(status='verified', source_ref=ref(output/'review.json')['path'],
                    version_ref='sha256:'+sha_file(output/'review.json'))
    companies = {}
    for code, rows in raw_rows.items():
        source = company_reviews[code]['price_source']
        provenance = dict(status='verified', source_ref=source['path'], version_ref='sha256:'+source['sha256'])
        companies[code] = dict(currency='KRW', price_basis='raw_close',
            calendar=dict(reviewed, coverage_start=start, coverage_end=end, sessions=sessions),
            closes=[dict(provenance, session=r['일자'].replace('/', '-'), close=int(r['종가'])) for r in rows],
            actions=dict(reviewed, coverage_start=start, coverage_end=end, events=[]),
            trading_status=dict(reviewed, coverage_start=start, coverage_end=end, events=[]))
    reference = dict(version='maps_price_reference_v1', data_kind='official_krx', companies=companies)
    labels = price_labels.generate_labels(manifest, reference)
    price_labels.validate_artifact(labels)
    for case, frozen_case in zip(labels['cases'], frozen['cases']):
        packet = read(ROOT/frozen_case['packet']['path'])
        price = next(s['payload']['rows'][-1] for s in packet['evidence'] if s['kind'] == 'price')
        assert price['trade_date'] == case['base_session'] and price['close'] == case['base_close_raw']['close']
        assert all(case['targets'][h]['session'] == t['scheduled_session'] for h,t in frozen_case['target_schedule'].items())
    for name, value in [('manifest', manifest), ('reference', reference), ('labels', labels)]:
        save(output/(name+'.json'), value)
    summary = dict(status='ready_retrospective_only', cases=len(labels['cases']), targets=120,
        full_session_delays=0, nonidentity_factors=0, review=ref(output/'review.json'),
        labels=ref(output/'labels.json'), input_manifest=ref(INPUT), human_reviews=0,
        new_model_calls=0, new_network_calls=0, predictive_performance_measured=False)
    save(output/'release.json', summary)
    print(summary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    release(parser.parse_args().output.resolve())
