"""Read existing calendar/exposure metadata and write an outcome-blind readiness audit.

Does not open price CSV values, result files or golds. Provisional dates are NOT a
released cohort: issuer sessions, new source packets and exposure review must follow.
"""
import argparse
from datetime import date, timedelta
from pathlib import Path
import re

from benchmarks import final80 as f
from scripts.prepare_historical_development import ROOT, read, save, sha_file


def file_ref(path):
    path = Path(path).resolve()
    return dict(path=str(path), sha256=sha_file(path))


def metadata_exposures(roots, start, end):
    """Conservative candidate flags, not a certification that no other exposure exists."""
    hits, scanned, unreadable = [], [], []
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob('*.json')):
            if ('source_code' in path.parts or not any(word in path.name.lower()
                    for word in ('manifest', 'protocol', 'plan', 'exposure'))):
                continue
            if path.stat().st_size > 10_000_000:
                unreadable.append(dict(path=str(path), reason='metadata_over_10mb'))
                continue
            try:
                value = read(path)
            except (ValueError, OSError, UnicodeError) as exc:
                unreadable.append(dict(path=str(path), reason=type(exc).__name__))
                continue
            scanned.append(file_ref(path))
            if not isinstance(value, dict):
                continue
            # Examine identity fields only; never traverse target/gold/score values.
            cases = value.get('cases', [])
            identities = []
            if isinstance(cases, list):
                identities.extend(str(row.get('as_of', row.get('cutoff', row.get('id', ''))))
                                  for row in cases if isinstance(row, dict))
            elif isinstance(cases, dict):
                identities.extend(str(d) for d in cases.get('analysis_dates', []))
            identities.extend(str(x) for x in value.get('execution_order', []))
            identities.extend(str(x) for x in value.get('diagnostic_case_ids') or [])
            dates = set()
            for identity in identities:
                for yy, mm, dd in re.findall(r'(20\d{2})-?(\d{2})-?(\d{2})', identity):
                    day = f'{yy}-{mm}-{dd}'
                    if start <= day <= end:
                        dates.add(day)
            if dates:
                hits.append(dict(source=file_ref(path), candidate_dates=sorted(dates),
                                 meaning='identity appears in prior metadata; needs exposure review'))
    return dict(files_scanned=scanned, candidate_hits=hits, unreadable=unreadable,
                exhaustive=False, scope='MAPS and referenced All_Agent run metadata; no prices/results/golds opened')


def prepare(output):
    protocol = read(f.PROTOCOL)
    audit_path = ROOT/'docs/results/evaluation_input_audit_20261017.json'
    old = read(audit_path)
    holiday_ref = next(s for s in old['sources']['calendars'] if Path(s['path']).stem.endswith('_2026'))
    path = ROOT/holiday_ref['path']
    if sha_file(path) != holiday_ref['sha256']:
        raise ValueError('Preserved official holiday source changed')
    holidays = {r['calnd_dd'] for r in read(path)['block1']}
    if not holidays or any(not d.startswith('2026-') for d in holidays):
        raise ValueError('Expected the 2026 official holiday list')
    start, end = (protocol['cohort'][k] for k in ('candidate_start','candidate_end'))
    sessions, day = [], date.fromisoformat(start)
    while day.isoformat() <= end:
        if day.weekday() < 5 and day.isoformat() not in holidays:
            sessions.append(day.isoformat())
        day += timedelta(days=1)
    exposures = metadata_exposures([ROOT/'benchmarks/runs', ROOT/'outputs',
                                   ROOT.parent/'All_Agent/benchmarks/runs'], start, end)
    excluded = sorted({d for h in exposures['candidate_hits'] for d in h['candidate_dates']})
    provisional = f.select_dates(sessions, excluded, protocol)
    old_manifest = read(ROOT/'outputs/retrospective_evaluation_inputs_20261019_v3/manifest.json')
    old_end = max(t['scheduled_session'] for case in old_manifest['cases'] for t in case['target_schedule'].values())
    result = dict(status='preparation_pending_data_not_released', protocol=file_ref(f.PROTOCOL),
        execution_authorized_within_frozen_scope=True, execution_enabled=False,
        official_holiday_source=file_ref(path), calendar_session_candidates=sessions,
        excluded_pending_exposure_review=excluded, provisional_dates=provisional,
        provisional_case_count=len(provisional)*2, released_cases=0,
        previous_development_latest_target_session=old_end,
        candidate_start_after_development_targets=start > old_end,
        known_price_source_coverage=[{k:s[k] for k in ('code','path','query_start','query_end','rows','sha256')}
                                     for s in old['sources']['prices']],
        future_target_requirement=dict(last_nominal_30d=(date.fromisoformat(end)+timedelta(days=30)).isoformat(),
             policy='Official first session on/after nominal date; obtain through 2026-10-22, do not infer from weekdays'),
        blockers=[
            'Confirm common issuer sessions, suspensions/resumptions and calendar coverage through last target.',
            'Review metadata exposure flags plus document/price/model use outside these ledgers before final date selection.',
            'Obtain new pre-cutoff sources and >=273 consecutive prior closes per case; audited official saved prices end 2026-06-19.',
            'Build 80 identical-source packets with field presence, timing, age, duplicates and distinct technology content audit.',
            'Freeze source-backed volatility/event groups, explicit unknowns and separately reviewed labels.',
            'Verify current model/rates and freeze source/prompt/checker hashes before any paid request.'],
        new_model_api_calls=0, new_model_cost_usd='0', new_labels_opened=0,
        source_limit='Existing holiday list is evidence, not issuer-session or historical-vintage certification.',
        next_action='Review exposure_inventory.json hits, then acquire official issuer price/calendar coverage and source documents. No paid generation until freeze gates pass.')
    output.mkdir(parents=True, exist_ok=False)
    save(output/'exposure_inventory.json',exposures)
    save(output/'readiness.json',result)
    save(output/'case_checklist.json',dict(status='provisional_not_model_inputs', cases=[dict(
        id=f'MAPS-F80-{d.replace("-", "")}-{code}', company_code=code, as_of=d+'T09:00:00+09:00',
        packet=None, calendar=None, source_review=None, event_review=None, volatility=None)
        for d in provisional for code in protocol['companies']]))
    print(f'provisional_dates={len(provisional)}; released_cases=0; calendar_candidates={len(sessions)}; '
          f'exposure_flag_dates={len(excluded)}; scanned_metadata={len(exposures["files_scanned"])}; model_calls=0')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    prepare(parser.parse_args().output)
