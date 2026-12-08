"""Outcome-free and synthetic checks; never evidence of predictive performance."""
import asyncio
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from benchmarks import final80 as f, contribution as c, score_forecasts as sf
from benchmarks.request_runner import RequestRunner
from scripts.prepare_historical_development import read, save
from scripts import run_final80 as run
from tests.test_domain_reasoning import fake_value


def synthetic_cohort():
    cases=[];results=[];regimes={}
    for i in range(40):
        day=(date(2026,6,22)+timedelta(days=i)).isoformat()
        for code in ('005930','000660'):
            cid=f'SYNTHETIC-{day}-{code}'
            gold='UP' if code=='005930' else 'NON_UP'
            cases.append(dict(id=cid,company_code=code,as_of=day+'T09:00:00+09:00',input_sha256='a'*64,
                targets={h:dict(gold=gold) for h in sf.HORIZONS}))
            regimes[cid]=dict(volatility=dict(group='high' if i<6 else 'low'),event=dict(group='no'))
            for condition in f.CONDITIONS:
                label=gold if condition=='specialist_panel' else ('NON_UP' if gold=='UP' else 'UP')
                results.append(dict(case_id=cid,condition=condition,original_input_sha256='a'*64,failure=None,
                    predictions={h:dict(prediction=label,reason='valid') for h in sf.HORIZONS}))
    return cases,results,regimes


class Final80Tests(unittest.TestCase):
    def setUp(self):
        self.protocol=read(f.PROTOCOL)

    def test_selection_is_deterministic_paired_and_outcome_free(self):
        sessions=[(date(2026,6,22)+timedelta(days=i)).isoformat() for i in range(80)]
        result=f.select_dates(sessions,[sessions[2]],self.protocol)
        self.assertEqual(len(set(result)),40)
        self.assertEqual(result[0],sessions[0]);self.assertEqual(result[-1],sessions[-1])
        self.assertNotIn(sessions[2],result)
        self.assertEqual(result,f.select_dates(sessions[::-1], [sessions[2]],self.protocol))
        with self.assertRaises(ValueError):f.select_dates(sessions[:39],[],self.protocol)
        self.assertEqual((self.protocol['budget']['base_calls'],self.protocol['budget']['total_calls_max']),(80*15,80*22))

    def test_all_four_replacements_preserve_three_analyses_and_every_input_hash(self):
        packet=read(c.ROOT/'benchmarks/contribution_fixture.json')
        calls=[]
        marker='generic'
        def generate(request):
            calls.append(request)
            phase=request['response_format']['json_schema']['name']
            payload=json.loads(request['messages'][1]['content'])
            value=fake_value(phase,payload)
            if phase.startswith('analysis_'):
                value['missing_data'].append(marker+' 합성 검증 태그이며 성능 결과가 아니다.')
            return dict(content=json.dumps(value,ensure_ascii=False),finish_reason='stop')
        settings=dict(self.protocol['generation'],semantic_repair_attempts=0)
        parents={}
        parents['generic_panel']=asyncio.run(f.run_llm(packet,'generic_panel',generate,settings,mock=True))
        marker='specialist'
        parents['specialist_panel']=asyncio.run(f.run_llm(packet,'specialist_panel',generate,settings,mock=True))
        for parent in parents.values():
            self.assertEqual(len(parent['analyses']),4,parent.get('failure_detail'))
        self.assertEqual(parents['generic_panel']['input_audit'],parents['specialist_panel']['input_audit'])
        before=deepcopy(parents)
        for condition,role in f.HYBRIDS.items():
            result=asyncio.run(f.run_llm(packet,condition,generate,settings,parents=parents,mock=True))
            self.assertEqual([call['phase'] for call in result['calls']],['final'])
            for i,current in enumerate(c.ROLES):
                expected=parents['generic_panel' if current==role else 'specialist_panel']['analyses'][i]
                self.assertEqual(result['analyses'][i],expected)
            self.assertEqual(result['input_audit'],parents['generic_panel']['input_audit'])
        self.assertEqual(parents,before)
        self.assertEqual(len(calls),14)  # B5 + C5 + 4 integrations. A adds one.
        missing=deepcopy(parents);missing['generic_panel']['analyses']=[]
        result=asyncio.run(f.run_llm(packet,next(iter(f.HYBRIDS)),generate,settings,parents=missing,mock=True))
        self.assertEqual(result['calls'],[])
        self.assertTrue(all(r['prediction']=='INVALID' for r in result['predictions'].values()))
        changed=deepcopy(parents);changed['generic_panel']['input_audit']['role_input_sha256']['market']='bad'
        with self.assertRaisesRegex(ValueError,'hash mismatch'):
            f.mixed_records(packet,changed['generic_panel'],changed['specialist_panel'],'news')

    def test_missing_workflow_stays_in_80_case_denominator_and_small_groups_are_suppressed(self):
        cases,results,regimes=synthetic_cohort()
        results=[r for r in results if (r['case_id'],r['condition'])!=(cases[0]['id'],'specialist_panel')]
        basic=sf.score_run(cases,results,f.CONDITIONS)
        score=basic['horizons']['7']['conditions']['specialist_panel']
        self.assertEqual((score['n'],score['valid_n'],score['invalid_counts']['missing_response']),(80,79,1))
        detail=f.exploratory(cases,results,regimes,self.protocol)
        self.assertEqual(detail['regimes']['volatility']['high'],dict(n=12,dates=6,scores_suppressed=True))
        self.assertEqual(len(detail['roles']),4)
        self.assertEqual(detail['roles']['news']['transitions']['wrong_to_right'],79)

    def test_full_40_date_bootstrap_uses_all_planned_pairs(self):
        cases,results,_=synthetic_cohort()
        protocol=deepcopy(self.protocol);protocol['statistics']['replicates']=17
        out=f.primary_statistics(cases,results,protocol)
        self.assertEqual(set(out['blocks']),{'4','2','6'})
        self.assertTrue(all(len(ids)==2 for ids in out['case_ids_by_date']))
        self.assertTrue(all(b['replicates']==17 for b in out['blocks'].values()))
        self.assertTrue(all(d['statistical_superiority'] for d in out['decisions'].values()))
        with self.assertRaises(ValueError):f.primary_statistics(cases[:-1],[],protocol)
        self.assertIsNone(sf.metrics(['UP','NON_UP'],[dict(prediction='UP',reason='valid')]*2)['mcc_all'])

    def test_regimes_use_past_only_and_missing_events_are_unknown(self):
        packet=read(c.ROOT/'benchmarks/contribution_fixture.json')
        price=next(s for s in packet['evidence'] if s['kind']=='price')
        price['payload']['rows']=[dict(trade_date=str(i),close=100*(1.001**i)) for i in range(272)]
        self.assertEqual(f.volatility_regime(packet)['group'],'unknown')
        price['payload']['rows'].append(dict(trade_date='272',close=200))
        volatility=f.volatility_regime(packet)
        self.assertEqual((volatility['group'],volatility['historical_windows']),('high',252))
        cutoff='2026-09-01T09:00:00+09:00'
        self.assertEqual(f.event_regime(cutoff,[],False,self.protocol)['group'],'unknown')
        self.assertEqual(f.event_regime(cutoff,[],True,self.protocol)['group'],'no')
        event=dict(source_id='source',category='product_mass_production',publication_start='2026-08-31T00:00:00+09:00',publication_end='2026-09-01T00:00:00+09:00')
        self.assertEqual(f.event_regime(cutoff,[event],True,self.protocol)['group'],'yes')
        event.update(publication_start='2026-09-01T09:00:00+09:00',publication_end=None)
        self.assertEqual(f.event_regime(cutoff,[event],True,self.protocol)['group'],'no')
        event.update(publication_start='2026-08-25T00:00:00+09:00',publication_end='2026-08-26T00:00:00+09:00')
        self.assertEqual(f.event_regime(cutoff,[event],True,self.protocol)['group'],'unknown')
        event.update(publication_start='2026-08-25T08:00:00+09:00',publication_end='2026-08-25T09:00:00+09:00')
        self.assertEqual(f.event_regime(cutoff,[event],True,self.protocol)['group'],'no')
        with self.assertRaises(ValueError):f.event_regime(cutoff,[],'false',self.protocol)

    def test_score_never_opens_gold_without_prediction_freeze(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            with patch.object(run,'read',wraps=read) as reader:
                with self.assertRaises(FileNotFoundError):run.score(folder)
                self.assertEqual([call.args[0].name for call in reader.call_args_list],['generation_complete.json'])
            save(folder/'generation_complete.json',dict(plan_sha256='bad'))
            save(folder/'plan.json',dict(gold={'path':'must_not_open'}))
            with patch.object(run,'read',wraps=read) as reader:
                with self.assertRaisesRegex(ValueError,'Plan changed'):run.score(folder)
                self.assertFalse(any('must_not_open' in str(call) for call in reader.call_args_list))

    def test_incomplete_inputs_cannot_reach_gold_or_paid_plan(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp);save(folder/'manifest.json',dict(version='maps_final80_inputs_v1',cases=[]))
            with patch.object(run,'ref',side_effect=AssertionError('Gold/rates must not be accessed')):
                with self.assertRaisesRegex(ValueError,'80-case'):
                    run.freeze(folder/'manifest.json',folder/'gold.json',folder/'rates.json',folder/'plan')
            self.assertFalse((folder/'plan').exists())

    def test_source_byte_inventory_catches_changes_behind_review(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp);save(folder/'evidence.json',{'synthetic':True})
            source=run.ref(folder/'evidence.json')
            save(folder/'review.json',dict(sources=[source]))
            reference=run.ref(folder/'review.json')
            manifest=dict(selection=dict(calendar_review=reference,exposure_review=reference),cases=[])
            refs=run.input_references(manifest)
            self.assertEqual(len(refs),2)
            (folder/'evidence.json').write_text('{}',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'Frozen reference changed'):
                run.input_references(manifest)

    def test_unknown_cost_is_reserved_and_blocks_more_requests(self):
        packet=read(c.ROOT/'benchmarks/contribution_fixture.json')
        requests=[]
        def capture(request):
            requests.append(request);return dict(finish_reason=None)
        asyncio.run(f.run_llm(packet,'single_llm',capture,self.protocol['generation'],mock=True))
        with TemporaryDirectory() as tmp:
            root=Path(tmp);save(root/'plan.json',dict(generation=self.protocol['generation']))
            handler=lambda request:httpx.Response(200,json=dict(id='mock',object='chat.completion',created=0,
                model='gpt-4o-2024-08-06',choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content='{}'))]))
            runner=RequestRunner(root/'transport',max_requests=1760,max_cost_usd='100.00',opening_accounted_usd='0',
                protocol_path=root/'plan.json',mock_handler=handler)
            try:
                runner(requests[0]);runner(requests[0])
                state=runner.snapshot()
                self.assertEqual((state['attempted_requests'],state['blocked_requests'],state['unknown_cost_requests']),(1,1,1))
                self.assertEqual(Decimal(state['unknown_reserved_usd']),Decimal('.38'))
                self.assertLessEqual(Decimal(state['accounted_usd']),100)
                self.assertEqual(state['actual_api_calls'],0)
            finally:runner.close()

    def test_readiness_uses_the_requested_calendar_year(self):
        ready=read(c.ROOT/'outputs/final80_preparation_20261022_v2/readiness.json')
        self.assertTrue(Path(ready['official_holiday_source']['path']).stem.endswith('_2026'))
        self.assertNotIn('2026-07-17',ready['calendar_session_candidates'])
        self.assertNotIn('2026-08-17',ready['calendar_session_candidates'])
        self.assertEqual((len(ready['calendar_session_candidates']),ready['released_cases']),(63,0))


if __name__=='__main__':unittest.main()
