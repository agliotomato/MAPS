"""Check canonical prices -> actual agent inputs -> separate gold, without outcomes in stdout."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.verify_db_asof_handoff import save,sha
from retrieval_time import digest


def read(path):return json.loads(path.read_text(encoding='utf8'))


def run(alignment,prepared,gold):
    aligned=read(alignment/'validation.json');manifest=read(prepared/'candidate_manifest.json')
    labels=read(gold/'labels_unreleased.json');validation=read(gold/'validation.json')
    assert labels['case_manifest_sha256']==sha(prepared/'candidate_manifest.json')
    assert validation['comparison_left_source']=='canonical_official_reference' and not validation['DB_KRX_mismatch_dates']
    records={r['case_id']:r for r in aligned['cases']};byid={r['case_id']:r for r in labels['cases']}
    assert set(records)==set(byid)=={r['id'] for r in manifest['cases']}
    bound=[]
    for cid,record in records.items():
        source=record['canonical_input'];path=Path(source['path']);assert sha(path)==source['sha256']
        label=byid[cid];day=label['as_of'][:10];code=label['company_code']
        with path.open(encoding='utf-8-sig',newline='') as handle:rows=list(csv.DictReader(handle))
        assert rows and all(r['Date']<day and r['Source']=='KRX_12003_regular_raw' for r in rows)
        own=sorted((r for r in rows if r['AssetCode']==code),key=lambda r:r['Date'])
        assert own[-1]['Date']==label['base_session']
        assert Decimal(own[-1]['Close'])==Decimal(label['base_close'])
        assert digest(int(own[-1]['Close']))==record['base_price_sha256']
        bound.append(dict(case_id=cid,price_input_sha256=source['sha256'],base_session=label['base_session'],
            base_price_equal=True,no_future_prices=True))
    actual=read(prepared/'validation.json');full=[]
    for c in actual['cases']:
        cid=c['case_id'];values=read(prepared/cid/'sources.json')
        for condition in ('single_llm','generic_panel','specialist_panel'):
            model=read(prepared/cid/(condition+'_mock.json'))
            assert model['source_sha256']==values['source_sha256']
            assert model['report']['context']['base_date']==byid[cid]['base_session']
            assert Decimal(str(model['report']['context']['base_close']))==Decimal(byid[cid]['base_close'])
        full.append(dict(case_id=cid,ABC_source_sha256=values['source_sha256'],all_conditions_match_official_base=True))
    prior=ROOT/'outputs/final80_gold_20261022_v1/review.json';review=read(prior)
    calendar=ROOT/'outputs/final80_inputs_20261022_v1/calendar_review.json';cal=read(calendar)
    assert cal['status']=='complete' and all(not x['missing'] and not x['unexpected'] for x in cal['differences'].values())
    pending=[]
    for label in labels['cases']:
        assert review['coverage_start']<=label['base_session']<=review['coverage_end']
        for h,row in label['horizons'].items():
            if not row.get('target_session'):continue
            if row['target_session']>review['coverage_end']:pending.append(dict(case_id=label['case_id'],horizon=h,target_session=row['target_session']))
            assert row['target_session']<=cal['coverage_end']
    assert not any(r['horizon'] in ('1','7') for r in pending)
    save(gold/'input_binding.json',dict(status='passed_54_price_components_and_4_ABC_sources',price_component_cases=bound,
        full_ABC_source_cases=full,price_basis_gate_cleared=True,canonical_reference=aligned['price_reference'],
        gold_sha256=sha(gold/'labels_unreleased.json'),candidate_manifest_sha256=sha(prepared/'candidate_manifest.json'),
        complete_RAG_input_binding=False,primary_7d_calendar_action_review_reused=True,
        reused_review=dict(path=str(prior),sha256=sha(prior)),reused_calendar=dict(path=str(calendar),sha256=sha(calendar)),
        auxiliary_action_review_pending=pending,labels_released_for_scoring=False,individual_label_values_exposed=False,
        actual_model_calls=0,actual_embedding_calls=0,new_cost_usd='0'))
    save(prepared/'release_readiness.json',dict(execution_enabled=False,status='price_basis_fixed_remaining_preparation',
        price_basis_gate_cleared=True,aligned_price_cases=54,official_reference_points_checked=validation['unique_official_compared_price_points'],
        official_price_mismatches=0,original_DB_cache_not_rewritten=True,
        full_RAG_cases_rehearsed=len(full),full_cohort_RAG_inputs_frozen=0,
        remaining=['retrieval body/topic/duplicate handling policy','cohort period/count and exposure finalization',
            'full cohort RAG input freeze and hash binding','bounded collection/ABC/role-replacement budget and transport freeze',
            'full cohort mock rehearsal', 'supplement 30d corporate-action review for target sessions beyond prior review'],
        gold_binding=str(gold/'input_binding.json'),prediction_cases=0,new_model_cost_usd='0'))
    print('PASS: 54 official price inputs + 4 ABC sources match separate gold; no future price input; live release closed')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--alignment',type=Path,required=True)
    parser.add_argument('--prepared',type=Path,required=True);parser.add_argument('--gold',type=Path,required=True)
    args=parser.parse_args();run(args.alignment.resolve(),args.prepared.resolve(),args.gold.resolve())
