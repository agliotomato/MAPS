"""ACL18 adapters: no gold reads, real HTTP calls or model-generated predictions."""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import acl18_compare as a
from benchmarks.request_runner import RequestRunner
import independent_reasoning as ir


def fixture():
    cols = 'open high low close adj-close inc-5 inc-10 inc-15 inc-20 inc-25 inc-30'
    rows = ['2015-01-%02d,'%day + ','.join(['0.1']*11) for day in range(1,11)]
    return dict(id='synthetic', ticker='aapl', target_date='2015-01-12', choices=['Rise','Fall'],
        prompt='Will $aapl rise or fall on 2015-01-12?\nContext: date,'+','.join(cols.split())+'\n'+
               '\n'.join(rows)+'\n2015-01-10: $aapl demand may recover; $msft earnings rose.\nAnswer:')


class ACL18CompareTests(unittest.TestCase):
    def test_full_pipeline_uses_sdk_mock_and_never_reads_labels(self):
        case=fixture()
        original=Path.read_bytes
        def no_labels(path):
            self.assertNotIn('labels', path.parts)
            return original(path)
        with TemporaryDirectory() as temp, patch.object(Path,'read_bytes',no_labels):
            protocol=Path(temp)/'protocol.json'
            a.write_new(protocol, dict(generation=a.GENERATION))
            runner=RequestRunner(Path(temp)/'run', max_requests=11, max_cost_usd='1', opening_accounted_usd='0',
                                 mock_handler=a.mock_http,protocol_path=protocol)
            try:
                results=[a.run_case(case,v,runner) for v in a.VARIANTS]
                self.assertEqual(runner.sent,11)
                self.assertEqual(runner.snapshot()['actual_api_calls'],0)
                self.assertEqual([r['normalized']['reason'] for r in results],['abstained']*3)
                self.assertEqual([len(r['notes']) for r in results],[0,4,4])
                self.assertFalse(any(r['analysis_failures'] for r in results))
            finally:
                runner.close()

    def test_date_feature_semantics_and_company_identity(self):
        case=fixture()
        refs=a.evidence(case)
        self.assertIn('same-day close',refs['P:2015-01-01:open']['payload']['text'])
        self.assertIn('below',refs['P:2015-01-01:inc-5']['payload']['text'])
        broken=deepcopy(case)
        broken['target_date']='2015-01-10'
        with self.assertRaises(ValueError): a.evidence(broken)
        broken=deepcopy(case)
        broken['answer']='Rise'
        with self.assertRaises(ValueError): a.evidence(broken)
        scope=ir.company_scope(dict(payload={'text':'A is an article; IT is a field.'}),company_aliases=[('$a',),('$it',)])
        self.assertEqual(scope['companies'],[])
        case['prompt']=case['prompt'].replace('$aapl demand may recover; $msft earnings rose.', '$msft earnings rose.')
        review=a.checks(case,['T:2015-01-10'],'Bullish','$aapl earnings increased.','If demand falls, the growth assumption fails.',
                        'The tweet is unverified and forecast timing is uncertain.',role='news')
        self.assertNotIn('company_target_unresolved',review['issues'])
        self.assertIn('source_company_not_named',review['issues'])

    def test_uncertain_forecasts_are_scored_but_invalid_sources_stay_invalid(self):
        case=fixture()
        row=dict(primary_evidence_id='P:2015-01-10:close',supporting_evidence_ids=[],direction='Bullish',
                 mechanism='가격 상승이 이어진다면 상승할 수 있다.',counter_condition='수요가 둔화되면 상승 가설이 약해진다.',
                 missing='과거 가격과 미래 목표일 방향의 관계는 검증되지 않았다.')
        note=a.validate_note(case,json.dumps(row),'market')
        self.assertEqual(note['review']['issues'],[])
        self.assertIn('price_only_forward_horizon_not_established',note['review']['warnings'])
        self.assertIn('price_only_forward_horizon_not_established', ir.price_only_forecast_issues([{'kind':'price'}]))
        self.assertEqual(note['bound_observations'][0]['value_pct'],'0.1')
        final=dict(direction='UP',source_ids=[],selected_hypotheses=['market:dtarget'],
                   hypothesis=row['mechanism'],
                   counter_condition=row['counter_condition'],limitations=row['missing'])
        result=a.validate_output(case,json.dumps(final),[note])
        self.assertEqual(result['normalized'],dict(prediction='UP',reason='valid'))
        self.assertEqual(result['observation_origin'],'source_bound')
        self.assertIn('0.1%',result['final']['observation'])
        self.assertEqual(result['bound_observations'][0],a.evidence(case)[row['primary_evidence_id']]['original'])
        self.assertEqual(result['final']['source_ids'],[row['primary_evidence_id']])
        self.assertTrue(result['binding_adjustments'])
        final['selected_hypotheses']=['market:d7']
        with self.assertRaises(ValueError): a.validate_output(case,json.dumps(final),[note])
        row['primary_evidence_id']='P:2099-01-01:close'
        with self.assertRaises(ValueError): a.validate_note(case,json.dumps(row),'market')
        with self.assertRaises(ValueError): a.validate_output(case,'{"direction":"UP","direction":"ABSTAIN"}',[])

    def test_factual_boundaries_and_counter_conditions_are_not_relaxed(self):
        case=fixture()
        row=dict(direction='UP',source_ids=['P:2015-01-10:close'],selected_hypotheses=[],
                 hypothesis='수요가 회복된다면 상승할 수 있다.',counter_condition='수요가 둔화되면 상승 가설이 약해진다.',
                 limitations='가격 기반 예측력은 검증되지 않았다.')
        result=a.validate_output(case,json.dumps(row),[])
        self.assertEqual(result['normalized']['reason'],'valid')
        for change in ({'source_ids':[]},{'source_ids':['P:2099-01-01:close']},
                       {'observation':'종가가 실제로 20% 상승했다.'},{'hypothesis':'x'*(a.TEXT_LIMIT+1)}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                a.validate_output(case,json.dumps(row|change),[])
        row.update(direction='UP',hypothesis='매수세가 회복되면 상승할 수 있다.',
                   counter_condition='매수세가 회복되면 상승세가 지속된다.')
        self.assertEqual(a.validate_output(case,json.dumps(row),[])['normalized']['reason'],'validation_failed')
        # A tweet does not turn a fallible forecast into validated skill.
        row.update(direction='UP',source_ids=['P:2015-01-10:close','T:2015-01-10'],
                   hypothesis='수요가 회복된다면 상승할 수 있다.',counter_condition='수요가 둔화되면 상승 가설이 약해진다.')
        self.assertIn('predictive_validity_not_established',a.validate_output(case,json.dumps(row),[])['review']['warnings'])

    def test_rejected_analyst_text_is_not_forwarded_and_direction_map_is_explicit(self):
        case=fixture()
        row=dict(primary_evidence_id='P:2015-01-10:close',supporting_evidence_ids=[],direction='Bullish',
                 mechanism='수요가 회복된다면 상승할 수 있다.',counter_condition='수요 둔화는 상승 가설을 약화한다.',
                 missing='가격 기반 전망은 검증되지 않았다.')
        good=a.validate_note(case,json.dumps(row),'market')
        bad=deepcopy(good);bad['role']='economy';bad['analysis']['dtarget']['mechanism']='REJECTED_ANALYST_SENTINEL'
        bad['review']['issues']=['macro_company_transmission_not_supported']
        req=a.request(case,notes=[good,bad],failures=[{'role':'news','error':'Generation failed or truncated'}])
        payload=json.loads(req['messages'][1]['content'])
        self.assertNotIn('REJECTED_ANALYST_SENTINEL',req['messages'][1]['content'])
        self.assertEqual([n['role'] for n in payload['independent_notes']],['market'])
        self.assertEqual(payload['eligible_hypotheses_by_direction'],{'UP':['market:dtarget'],'NON_UP':[]})
        self.assertEqual(payload['analysis_failures'][0]['role'],'news')
        props=req['response_format']['json_schema']['schema']['properties']
        self.assertNotIn('observation',props)
        self.assertEqual(props['selected_hypotheses']['items']['enum'],['market:dtarget'])

    def test_abstention_still_checks_text_and_price_thresholds(self):
        row=dict(primary_evidence_id=None,supporting_evidence_ids=[],direction='판단 유보',
                 mechanism='방향을 결정할 경제 근거가 없다.',counter_condition='추가 근거를 확인해야 한다.',
                 missing='기업 전달 경로와 기간의 근거가 부족하다.')
        self.assertFalse(a.validate_note(fixture(),json.dumps(row),'economy')['review']['issues'])
        row['mechanism']='x'*(a.TEXT_LIMIT+1)
        with self.assertRaises(ValueError):a.validate_note(fixture(),json.dumps(row),'economy')
        row['mechanism']='방향 판단을 유보한다.'
        row['counter_condition']='주가가 100달러를 넘으면 상승 가설이 유효하다.'
        self.assertIn('numeric_price_threshold_not_established',
                      a.validate_note(fixture(),json.dumps(row),'market')['review']['issues'])

    def test_normalized_prices_use_actual_dates_without_fake_closes(self):
        refs=a.evidence(fixture())
        window=a.period_window(refs)
        self.assertEqual(window['observed_intervals'],9)
        self.assertIn('claimed_price_history_exceeds_supplied_window',
                      ir.price_history_issues('지난 30일간 추세가 상승했다.',{},window=window))
        self.assertTrue(all('close' not in r['payload'] for r in refs.values()))

    def test_budget_gate_blocks_before_send(self):
        with TemporaryDirectory() as temp:
            protocol=Path(temp)/'p.json'
            a.write_new(protocol,dict(generation=a.GENERATION))
            runner=RequestRunner(Path(temp)/'r',max_requests=11,max_cost_usd='.5',opening_accounted_usd='.48615315',
                                 mock_handler=a.mock_http,protocol_path=protocol)
            try:
                with self.assertRaises(RuntimeError): a.run_case(fixture(),'A',runner)
                self.assertEqual(runner.sent,0)
            finally: runner.close()

    def test_completed_cost_is_carried_forward_and_tampering_is_rejected(self):
        audit_path=a.ROOT/'docs/results/acl18_compare_audit_20261018.json'
        audit=a.read(audit_path)
        receipt=a.budget_receipt()
        self.assertEqual(receipt['opening_accounted_usd'],audit['closing_accounted_usd'])
        self.assertEqual(receipt['available_for_new_run_usd'],'0')
        original=a.read
        def tampered(path):
            value=original(path)
            return value|{'cost_usd':'0'} if Path(path)==audit_path else value
        with patch.object(a,'read',tampered),self.assertRaises(ValueError):a.budget_receipt()

    def test_resume_rejects_incomplete_case_and_wrong_ledger_mode(self):
        case=fixture()
        with TemporaryDirectory() as temp:
            root=Path(temp)
            plan=dict(budget=dict(opening_accounted_usd='0'))
            folder=root/'case-0000'
            folder.mkdir()
            with self.assertRaises(ValueError): a.verified_state(root,plan,[case],mock=True)
            # A mock run cannot be relabeled as a live result for scoring.
            ledger=dict(opening_accounted_usd='0',accounted_usd='.1',mode='mock_http',attempted_requests=11,
                        actual_api_calls=0,halted_reason=None,unknown_cost_requests=0,blocked_requests=0)
            journal=folder/'requests.jsonl'
            journal.write_text(json.dumps(dict(event='run_closed',ledger=ledger))+'\n',encoding='utf-8')
            a.write_new(root/'state.json',dict(accounted_usd='.1',completed=[dict(id=case['id'],ledger=ledger,
                        hashes={'case-0000/requests.jsonl':a.digest(journal)})]))
            self.assertEqual(len(a.verified_state(root,plan,[case],mock=True)['completed']),1)
            with self.assertRaises(ValueError): a.verified_state(root,plan,[case],mock=False)

    def test_paired_dates_and_undefined_mcc_are_retained(self):
        cases=[dict(target_date='2015-01-%02d'%d) for d in range(1,5) for _ in range(d)]
        gold=['UP' if i%2 else 'NON_UP' for i in range(len(cases))]
        rows={'C_old':[dict(prediction=g,reason='valid') for g in gold],
              'C_new':[dict(prediction='INVALID',reason='abstained') for _ in gold]}
        compat={v:[r['prediction'] if r['prediction']!='INVALID' else 'NON_UP' for r in rr] for v,rr in rows.items()}
        result=a.paired_statistics(cases,gold,rows,compat,dict(primary='C_new-C_old',secondary=[],blocks=[2],replicates=20,seed=20260929))
        self.assertIsNone(result['observed']['C_new-C_old']['mcc_all'])
        self.assertEqual(result['observed']['C_new-C_old']['accuracy_all'],-1)
        self.assertEqual(result['2']['C_new-C_old']['mcc_all']['undefined_draws'],20)
        self.assertEqual(result['2']['C_new-C_old']['accuracy_all']['ci95'],[-1,-1])

    def test_complete_scorer_on_synthetic_receipts_only(self):
        modules=a.legacy()
        with TemporaryDirectory() as temp:
            root=Path(temp)
            live=root/'live'
            live.mkdir()
            cases=[dict(id=f'test-{i}',target_date=(date(2015,1,1)+timedelta(days=i%63)).isoformat()) for i in range(300)]
            labels=[dict(id=x['id'],answer='rise' if i%2 else 'fall',choices=['Rise','Fall']) for i,x in enumerate(cases)]
            labelpath=root/'benchmarks/prepared/labels/finben_acl18/test.jsonl'
            labelpath.parent.mkdir(parents=True)
            labelpath.write_text('\n'.join(json.dumps(x) for x in labels),encoding='utf-8')
            oldfolder=root/'benchmarks/runs'/a.OLD_RUN
            oldfolder.mkdir(parents=True)
            for filename in a.VARIANTS.values():
                (oldfolder/(filename+'.jsonl')).write_text('\n'.join(json.dumps(dict(id=x['id'],prediction=x['answer'])) for x in labels),encoding='utf-8')
            summary=root/'benchmarks/evaluation_results'/ (a.OLD_RUN+'.json')
            summary.parent.mkdir(parents=True)
            a.write_new(summary,dict(synthetic=True))
            state=dict(completed=[],accounted_usd='0')
            for i,case in enumerate(cases):
                folder=live/f'case-{i:04d}'
                folder.mkdir()
                rows=[]
                for variant in a.VARIANTS:
                    response=dict(usage=dict(prompt_tokens=10,completion_tokens=1),transport=dict(cost_usd='.0000021'),
                                  finish_reason='stop',content=json.dumps(dict(direction='ABSTAIN' if variant=='C' else
                                                                           'UP' if i%2 else 'NON_UP')))
                    rows.append(dict(id=case['id'],variant=variant,input_sha256=a.c.sha(case),
                        normalized=dict(prediction='INVALID',reason='abstained') if variant=='C' else
                            dict(prediction='UP' if i%2 else 'NON_UP',reason='valid'),
                        calls=[dict(response=response)]*(1 if variant=='A' else 5)))
                a.write_new(folder/'results.json',rows)
                closing=str(Decimal(state['accounted_usd'])+Decimal('.0000231'))
                ledger=dict(opening_accounted_usd=state['accounted_usd'],accounted_usd=closing,mode='live',
                            attempted_requests=11,actual_api_calls=11,halted_reason=None,unknown_cost_requests=0,blocked_requests=0)
                (folder/'requests.jsonl').write_text(json.dumps(dict(event='run_closed',ledger=ledger))+'\n',encoding='utf-8')
                state['completed'].append(dict(id=case['id'],ledger=ledger,
                    hashes={str(p.relative_to(live)):a.digest(p) for p in folder.iterdir()}))
                state['accounted_usd']=closing
            a.write_new(live/'state.json',state)
            plan=dict(budget=dict(opening_accounted_usd='0'),cases=dict(ids=[x['id'] for x in cases]),scope=dict(synthetic=True),
                      gold_sha256_expected=a.digest(labelpath),statistics=dict(primary='C_new-C_old',secondary=['C_new-C_previous'],
                        blocks=[20,10,40],replicates=4,seed=20260929),previous_run=dict(folder='previous'))
            previous=root/'previous'
            shutil.copytree(live,previous/'live')
            a.write_new(previous/'plan.json',plan)
            a.write_new(previous/'comparison.json',dict(synthetic=True))
            with patch.object(a,'verify',return_value=(plan,cases)), patch.object(a,'ARCHIVE',root), \
                    patch.object(a,'ROOT',root), patch.object(a,'legacy',return_value=modules):
                result=a.score(root)
            self.assertEqual(result['strict']['C_new']['n'],300)
            self.assertEqual(result['strict']['C_new']['coverage'],0)
            self.assertEqual(result['strict']['C_new']['accuracy_all'],0)
            self.assertEqual(result['legacy_fall_fallback']['C_new']['accuracy'],.5)
            self.assertEqual(sum(x['calls'] for x in result['costs'].values()),3300)
            self.assertEqual(result['paired']['observed']['C_new-C_old']['accuracy_all'],-1)
            self.assertEqual(result['paired']['observed']['C_new-C_previous']['accuracy_all'],0)
            self.assertEqual(result['raw_direction']['A_new']['accuracy_all'],1)
            self.assertEqual(result['raw_direction']['C_new']['coverage'],0)
            self.assertEqual(result['raw_direction_paired']['observed']['C_new-C_previous']['accuracy_all'],0)


if __name__=='__main__':
    unittest.main()
