"""Freeze the user-authorized retrospective cohort without inventing historical times.

Writes inputs, calendars and endpoint dates only. No outcomes or model calls.
"""
import argparse
from copy import deepcopy
from datetime import date, datetime, timedelta
import hashlib
import json
from pathlib import Path

from benchmarks import contribution as c
from domain_reasoning import prepare, field_payload
from scripts.collect_remaining_vintages import write
from scripts.review_historical_inputs import ROOT, read, ref


def freeze(output):
    review_root=ROOT/'outputs/historical_input_review_20261019_v2'
    preparation_path=ROOT/'outputs/historical_development_20261019_v1/manifest.json'
    review=read(review_root/'review.json')
    pending=read(review_root/'builder_manifest.pending.json')
    proposed={row['id']:row for row in pending['cases']}
    preparation=read(preparation_path)
    assert len(proposed)==40 and review['counts']['documents']==13
    output.mkdir(parents=True,exist_ok=False)
    (output/'packets').mkdir(); (output/'calendars').mkdir()
    cases=[]
    for original in preparation['cases']:
        packet=read(original['packet_path']); calendar=read(original['calendar_path'])
        assert c.sha(packet)==original['input_sha256']
        assert hashlib.sha256(Path(original['calendar_path']).read_bytes()).hexdigest()==original['calendar_sha256']
        replacement={s['id']:s for s in proposed[packet['id']]['evidence']}
        for source in packet['evidence']:
            if source['kind']=='price':
                assert source['payload']['adjustment']=='unadjusted'
                assert all(row['available_at'] is None and row['trade_date']<packet['as_of'][:10]
                           for row in source['payload']['rows'])
                continue
            candidate=deepcopy(replacement[source['id']]); payload_ref=candidate.pop('payload_ref')
            assert ref(ROOT/payload_ref['path'])==payload_ref
            candidate['payload']=read(ROOT/payload_ref['path'])
            assert datetime.fromisoformat(candidate['available_at'])<datetime.fromisoformat(packet['as_of'])
            source.clear(); source.update(candidate)
        # Keep the established neutral limitation codes. Retrospective scope and
        # exposure belong in the manifest, not new factual input fields.
        c.validate_packet(packet,development=True)
        price=next(s['payload'] for s in packet['evidence'] if s['kind']=='price')
        assert len(price['rows'])==252
        assert [s for s in calendar['sessions'] if s<packet['as_of'][:10]]==[r['trade_date'] for r in price['rows']]
        sources, excluded_sources = c.domain_sources(packet)
        task = f"{packet['company_code']} 기준일: {packet['as_of'][:10]}, 1/7/30달력일"
        context, items, excluded = prepare(sources, task)
        role_payloads = {role:field_payload(context,items,excluded,role) for role in c.ROLES}
        targets={}
        for horizon in c.HORIZONS:
            nominal=(date.fromisoformat(packet['as_of'][:10])+timedelta(days=horizon)).isoformat()
            targets[str(horizon)]=dict(nominal_date=nominal,scheduled_session=next(s for s in calendar['sessions'] if s>=nominal))
        packet_path=output/'packets'/(packet['id']+'.json')
        calendar_path=output/'calendars'/(packet['id']+'.json')
        write(packet_path,packet);write(calendar_path,calendar)
        cases.append(dict(id=packet['id'],company_code=packet['company_code'],as_of=packet['as_of'],
            packet=ref(packet_path),input_sha256=c.sha(packet),calendar=ref(calendar_path),
            effective_source_sha256=c.sha(sources), excluded_derived_sources=excluded_sources,
            role_input_sha256={r:c.sha(v) for r,v in role_payloads.items()},
            target_schedule=targets,retrospective_input_ready=True,strict_point_in_time_eligible=False))
    protocol=dict(version='maps_contribution_v4_retrospective_inputs',status='inputs_frozen_inference_not_run',
        authorization=dict(date_kst='2026-10-19',user_decision='기존 DB로 사후 재현 평가 진행 — 당시 판본 미확인 한계를 명시 (권장)',
                           scope='Retrospective reconstruction using existing saved data; no claim of point-in-time price vintages.'),
        primary_conditions=['single_llm','generic_panel','specialist_panel'],horizons_calendar_days=[1,7,30],
        primary_horizon=7,cohort_size=40,date_clusters=20,companies=['005930','000660'],
        cutoff='09:00 Asia/Seoul; price observations strictly before analysis date',
        input_policy=dict(documents='Original official publication interval/precision retained. Independently verified archive capture also precedes cutoff; its time is a known-by bound, not first release. Selected summaries reviewed by AI.',
            prices='Preserved KRX unadjusted close/volume; 252 prior sessions. Original availability and revision history unknown; never fabricated.',
            calendar='Retrospective weekday-minus-preserved-KRX-holidays reconstruction; input dates match observed price dates. Historical version/issuer status not certified.',
            human_review='Not performed; AI review and user scope decision are separately recorded.',
            exposure='Previously inspected cohort, including first Samsung outcomes. This is a retrospective comparison, not untouched predictive validation.'),
        price_target_policy=dict(unchanged_intended_estimand='Split/share-count-adjusted price return excluding cash dividends.',
            known_cancellations='Three reviewed treasury cancellations do not create split factors.',
            full_action_coverage='Uncertified. Do not label raw returns as verified adjusted returns.',
            gold_status='Not released by this input freeze. Separate outcome references and action handling must be fixed before main scoring.'),
        generation=dict(request_model='gpt-4o-2024-08-06',temperature=0,seed=20260929,automatic_retries=0,
            setting_source='benchmarks/contribution_protocol_v3.json; no new model call or price lookup'),
        input_references=[ref(preparation_path),ref(review_root/'review.json'),ref(ROOT/'benchmarks/contribution_protocol_v3.json')],
        execution_enabled=False,execution_pending=['Full-cohort runner and frozen outcome/action reference', 'Shared spend cap and exact request limits'],
        counts=dict(frozen_inputs=40,frozen_calendars=40,document_origins=13,document_case_links=85,
                    target_dates_only=120,strict_eligible_inputs=0,new_predictions=0,new_outcomes=0,model_calls=0),
        budget=dict(opening_accounted_usd=10.25403023,global_cap_usd=15.48615315,
            available_within_existing_cap_usd=5.23212292,
            preliminary_440_call_cost_usd=7.9739,
            estimate_basis='First historical development run $0.19934750 x 40; not a quote or guaranteed cost; prior reserves remain accounted.',
            new_spend_authorized_by_this_file=False))
    write(output/'protocol.json',protocol)
    write(output/'manifest.json',dict(scope='user_authorized_retrospective_reconstruction',protocol=ref(output/'protocol.json'),
        status='inputs_frozen',cases=cases,code=[ref(Path(__file__)),ref(ROOT/'benchmarks/contribution.py'),ref(ROOT/'domain_reasoning.py')]))
    print(json.dumps(protocol['counts']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    freeze(parser.parse_args().output.resolve())
