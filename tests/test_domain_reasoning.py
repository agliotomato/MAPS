import asyncio
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from datetime import date, timedelta

from domain_reasoning import (DomainAnalysis, Forecasts, prepare, run_pipeline, report_issues, bound_forecasts,
                              validate_analysis, validate_forecasts, joint_payload, VERSION, BALANCE_POLICIES,
                              basis_observations, ROLE_POLICIES)
from evidence_contract import text_source, check_report, checked_report_markdown

TASK = '삼성전자 기준일: 2026-10-19, 1/7/30달력일'


def sources():
    rows = [dict(Date=(date(2026, 7, 19)+timedelta(days=i)).isoformat(),
                 Close=100.0+i*.1+(i%3), AssetCode='005930') for i in range(90)]
    return [text_source('search:1', '삼성전자는 신규 제품 출하를 시작했다.', metadata={'published_at': '2026-10-15'}),
            text_source('economy:1', '한국은행은 기준금리를 유지했다.', metadata={'published_at': '2026-10-15'}),
            text_source('market:1', json.dumps(rows), kind='price'),
            text_source('technology:1', '삼성전자는 HBM 메모리 양산 기술을 발표했다.', metadata={'published_at': '2026-10-15'})]


def fake_value(phase, payload):
    if phase != 'final':
        ids = list(payload['evidence'])
        finding = dict(evidence_ids=ids[:1], impact_channel='만약 이 관측이 실제 고객 수요로 이어진다면 사업 환경에 영향을 줄 수 있다.',
            counter_condition='고객 수요로 연결되지 않으면 이 전달 가정이 약화될 수 있다.',
            uncertainty='실제 기업 전달과 가격 반영 여부는 확인되지 않았다.')
        return dict(findings=[finding] if ids else [], missing_data=['제품별 주문과 실제 가격 반영 여부를 확인하지 못했다.'])
    row = dict(basis_ids=list(payload['basis'])[:4],
        rationale='분야 관측이 고객 수요로 전달된다는 조건에서 제한적인 상승을 가정한 합성 검증값이다.',
        counter_condition='고객 수요가 약해지면 제시한 상승 가정이 약화될 수 있다.',
        limitations='합성 검증값이며 실제 모델 예측이나 성능 검증 결과가 아니다.')
    if payload.get('forecast_policy') in ('evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        row['counter_condition'] = '고객 수요가 감소하면 제시한 상승 가정이 약화될 수 있다.'
    if payload.get('forecast_policy') in BALANCE_POLICIES:
        row.update(supporting_basis_ids=row.pop('basis_ids'), opposing_basis_ids=[],
            priority_reason='합성 입력의 조건부 사업 효과를 우선하는 검증 전 가정이다.',
            no_opposing_reason='이 합성 입력에는 직접 반대하는 관측을 구성하지 않았다.')
    if payload.get('forecast_policy') in ROLE_POLICIES:
        row.pop('supporting_basis_ids');row.pop('opposing_basis_ids')
        row['evidence_roles']=[dict(basis_id=k,observation_ids=list(basis_observations(payload,k))[:1],
            role='supporting',interpretation='business_scenario',reason='만약 사업 효과가 실제 수요로 이어진다면 상승을 지지할 수 있다는 합성 가정이다.')
            for k in payload['basis'] if not k.startswith('market')][:2]
    if payload.get('forecast_policy') in ('evidence_roles_v12','evidence_roles_v13','evidence_roles_v14', 'evidence_roles_v15', 'evidence_roles_v16', 'evidence_roles_v17', 'evidence_roles_v18', 'evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        row['opposition_review']=row.pop('no_opposing_reason')
    if payload.get('forecast_policy') in ('evidence_roles_v19', 'evidence_roles_v20', 'evidence_roles_v21', 'evidence_roles_v22', 'evidence_roles_v23', 'evidence_roles_v24', 'evidence_roles_v25', 'evidence_roles_v26', 'evidence_roles_v27', 'evidence_roles_v28', 'evidence_roles_v29', 'evidence_roles_v30', 'evidence_roles_v31', 'evidence_roles_v32'):
        for effect in row['evidence_roles']:
            effect.pop('role')
            effect['effect_direction'] = 'up'
    values = {}
    for h in (1, 7, 30):
        scale = payload['context']['magnitude_reference'][str(h)]['std_return_pct']
        values[f'd{h}'] = dict(row, scale_multiple=.5/scale if scale else None,
            magnitude_assumption='합성 검증용으로 과거 변동폭 대비 배수를 가정했으며 실제 예측이 아니다.')
    return values


class DomainTests(unittest.TestCase):
    def run_fake(self, source_rows=None, condition='specialist_panel'):
        calls = []
        async def ask(phase, system, payload, response_type):
            calls.append((phase, system, payload))
            return fake_value(phase, payload)
        report = asyncio.run(run_pipeline(source_rows or sources(), TASK, ask, condition=condition,
                                         forecast_policy='evidence_balance_v5'))
        return report, calls

    def test_experts_have_no_forecast_but_joint_forecast_has_magnitude(self):
        report, calls = self.run_fake()
        self.assertEqual(len(calls), 5)
        self.assertEqual(set(DomainAnalysis.model_fields), {'findings', 'missing_data'})
        self.assertEqual(report.forecasts.d7.expected_return_pct, .5)
        self.assertEqual(len(calls[-1][2]['basis']), 5)
        self.assertEqual(calls[-1][2]['basis']['market:observations']['analysis_status'], 'observation_only')
        self.assertNotIn('sources', calls[-1][2])
        self.assertEqual(report_issues(report, sources(), TASK, report.analyses), [])
        self.assertEqual(report.context['base_date'], '2026-10-16')

    def test_weak_news_and_future_sources_cannot_enter_final_basis(self):
        rows = sources()
        rows[0]['text'] = '삼성전자 개인 투자자 투자 손실 경험담이다.'
        rows.append(text_source('technology:future', '삼성전자 신규 발표', metadata={'published_at': '2026-10-20'}))
        report, calls = self.run_fake(rows)
        self.assertEqual(report.analyses[0]['analysis']['findings'], [])
        self.assertNotIn('news:0', calls[-1][2]['basis'])
        self.assertTrue(calls[0][2]['exclusions']['blocked_evidence'])
        context, items, _ = prepare(rows, TASK)
        self.assertFalse(any('future' in key for key in items))
        injected = fake_value('analysis_news', {'evidence': {'technology:1@0': {}}})
        with self.assertRaises(ValueError):
            validate_analysis(injected, items, 'news', rows, TASK)

    def test_return_sign_abstention_and_reference_validation(self):
        report, calls = self.run_fake()
        payload = calls[-1][2]
        for updates in [dict(expected_return_pct=-.2), dict(direction='ABSTAIN'),
                        dict(expected_return_pct=float('nan')), dict(basis_ids=['invented:0'])]:
            value = report.forecasts.model_dump()
            value['d7'].update(updates)
            with self.assertRaises(ValueError):
                validate_forecasts(value, payload)
        stale = report.model_copy(deep=True)
        stale.context['as_of'] = '2026-10-18'
        self.assertTrue(report_issues(stale, sources(), TASK, stale.analyses))
        from jsonschema import Draft202012Validator
        validator = Draft202012Validator(bound_forecasts(payload).model_json_schema())
        bad = report.forecasts.model_dump()
        for row in bad.values():
            row.pop('expected_return_pct')
            row.pop('direction')
            row.pop('basis_ids')
        bad['d7']['supporting_basis_ids'] = []
        # The wire is a flat shape; cross-field consistency remains a hard local check.
        self.assertEqual(list(validator.iter_errors(bad)), [])
        from domain_reasoning import calculate_forecasts
        with self.assertRaises(ValueError):
            calculate_forecasts(bad, payload)
        bad['d7'].update(scale_multiple=None)
        self.assertEqual(list(validator.iter_errors(bad)), [])
        self.assertEqual(calculate_forecasts(bad, payload).d7.direction, 'ABSTAIN')

    def test_conditional_variants_and_quarantined_findings(self):
        context, items, excluded = prepare(sources(), TASK)
        key = next(k for k in items if k.startswith('market:'))
        value = fake_value('analysis_market', {'evidence': {key: items[key]}})
        for phrase in ['만약 관측된 추세가 지속된다면, 가격 변동이 이어질 수 있다.',
                       '만약 관측된 추세가 상승이라면, 모멘텀이 지속될 수 있다.',
                       '만약 관측된 추세가 약해지면, 모멘텀이 바뀔 수 있다.',
                       '만약 관측된 추세가 지속되는 경우 모멘텀이 이어질 수 있다.']:
            value['findings'][0]['impact_channel'] = phrase
            self.assertEqual(len(validate_analysis(value, items, 'market', sources(), TASK).findings), 1)
        good = copy.deepcopy(value['findings'][0])
        bad = dict(good, impact_channel='만약 가격이 999999원에 도달한다면, 모멘텀이 지속될 수 있다.')
        value['findings'] = [good, bad]
        withheld = []
        result = validate_analysis(value, items, 'market', sources(), TASK, withheld=withheld)
        self.assertEqual(len(result.findings), 1)
        self.assertEqual(withheld[0]['original_index'], 1)
        payload = joint_payload(context, items, [dict(role='market', analysis=result.model_dump(), withheld_findings=withheld)])
        self.assertNotIn('999999', json.dumps(payload, ensure_ascii=False))
        self.assertIn('market:rejected:1', payload['withheld_findings'])
        self.assertEqual(payload['basis']['market:rejected:1']['analysis_status'], 'observation_only')
        self.assertEqual(payload['basis']['market:rejected:1']['observations'][0]['evidence_id'], key)
        value['findings'][1]['evidence_ids'] = ['invented:0']
        with self.assertRaises(ValueError):
            validate_analysis(value, items, 'market', sources(), TASK, withheld=[])

    def test_withholding_bad_causal_claim_keeps_the_original_observation(self):
        context, items, _ = prepare(sources(), TASK)
        key = next(k for k in items if k.startswith('market:'))
        value = fake_value('analysis_market', {'evidence': {key: items[key]}})
        value['findings'][0]['impact_channel'] = '만약 가격 상승이 지속된다면, 투자자 심리가 좋아질 수 있다.'
        payload = joint_payload(context, items, [dict(role='market', analysis=value)])
        self.assertEqual(payload['basis']['market:0']['analysis_status'], 'observation_only')
        self.assertNotIn('impact_channel', payload['basis']['market:0'])
        self.assertEqual(payload['basis']['market:0']['observations'][0]['quote'], items[key]['quote'])
        self.assertIn('market:0', payload['withheld_findings'])

    def test_compression_keeps_valid_compact_measurements_without_duplicates(self):
        from domain_reasoning import compact_market_observations
        rows = sources() + [text_source('market:indicator:005930:Volume', '{"indicator":"Volume","value":100}',
            kind='metric', metadata={'as_of': '2026-10-16', 'asset_code': '005930'}),
            text_source('market:indicator:005930:Foreign_5D', '{"indicator":"Foreign_5D","value":null}',
            kind='metric', metadata={'as_of': '2026-10-16', 'asset_code': '005930'})]
        context, items, _ = prepare(rows, TASK)
        available = compact_market_observations(items)
        self.assertTrue(any('observed_returns' in k for k in available))
        self.assertTrue(any('Volume' in k for k in available))
        self.assertFalse(any('Foreign_5D' in k for k in available))
        finding = fake_value('analysis_market', {'evidence': available})
        payload = joint_payload(context, items, [dict(role='market', analysis=finding)])
        ids = [o['evidence_id'] for b in payload['basis'].values() for o in b['observations']]
        for key in available:
            self.assertEqual(ids.count(key), 1)
        self.assertFalse(any(items[k]['kind'] == 'price' for k in ids))

    def test_missing_base_scale_or_all_evidence_still_requires_abstention(self):
        from domain_reasoning import calculate_forecasts
        _, calls = self.run_fake()
        for missing in ('basis', 'base', 'scale'):
            payload = copy.deepcopy(calls[-1][2])
            value = fake_value('final', payload)
            if missing == 'basis':
                payload['basis'] = {}
            elif missing == 'base':
                payload['context']['base_close'] = None
            else:
                payload['context']['magnitude_reference']['7']['std_return_pct'] = None
            with self.assertRaises(ValueError):
                calculate_forecasts(value, payload)
            for row in value.values():
                row.update(scale_multiple=None, supporting_basis_ids=[], opposing_basis_ids=[])
            self.assertEqual(calculate_forecasts(value, payload).d7.direction, 'ABSTAIN')

    def test_flat_schema_signs_and_missing_basis_are_checked_locally(self):
        from domain_reasoning import calculate_forecasts
        _, calls = self.run_fake()
        payload = calls[-1][2]
        schema = bound_forecasts(payload).model_json_schema()
        self.assertNotIn('anyOf', schema['properties']['d7'])
        self.assertNotIn('direction', schema['$defs']['SignedForecast']['properties'])
        for direction, multiple in [('UP', .5), ('NON_UP', -.5), ('NON_UP', 0), ('ABSTAIN', None)]:
            value = fake_value('final', payload)
            value['d7'].update(scale_multiple=multiple)
            self.assertEqual(calculate_forecasts(value, payload).d7.direction, direction)
        for update in [dict(direction='UP', scale_multiple=-.5), dict(direction='NON_UP', scale_multiple=.5),
                       dict(direction='ABSTAIN', scale_multiple=.5), dict(basis_ids=[]),
                       dict(scale_multiple=float('nan'))]:
            value = fake_value('final', payload)
            value['d7'].update(update)
            with self.assertRaises(ValueError):
                calculate_forecasts(value, payload)

    def test_final_wire_has_no_model_multiplication(self):
        from domain_reasoning import calculate_forecasts
        _, calls = self.run_fake()
        payload = calls[-1][2]
        value = fake_value('final',payload)
        for row in value.values():
            self.assertNotIn('expected_return_pct',row)
            row.update(scale_multiple=-0.3)
        result = calculate_forecasts(value,payload)
        for days in (1,7,30):
            self.assertEqual(getattr(result,f'd{days}').expected_return_pct,
                             round(-.3*payload['context']['magnitude_reference'][str(days)]['std_return_pct'],4))
        value['d7']['expected_return_pct'] = 999
        with self.assertRaises(ValueError):
            calculate_forecasts(value,payload)

    def test_invalid_horizon_preserves_other_rows_and_is_not_abstention(self):
        from domain_reasoning import normalize_forecasts, DomainReport
        report, calls = self.run_fake()
        payload = calls[-1][2]
        wire = fake_value('final', payload)
        good, errors = normalize_forecasts(wire, payload)
        self.assertEqual(errors, {})
        for key in ('d1','d7','d30'):
            for bad in [dict(wire[key],basis_ids=['invented']),dict(wire[key],scale_multiple=float('nan')),
                        dict(wire[key],scale_multiple=-1e9),dict(wire[key],direction='NON_UP'),
                        dict(wire[key],rationale='short'),None]:
                value=copy.deepcopy(wire);value[key]=bad
                rows,errors=normalize_forecasts(value,payload)
                self.assertEqual(set(errors),{key[1:]})
                self.assertIsNone(getattr(rows,key))
                for other in set(wire)-{key}:
                    self.assertEqual(getattr(rows,other),getattr(good,other))
        missing=copy.deepcopy(wire);del missing['d7']
        self.assertEqual(set(normalize_forecasts(missing,payload)[1]),{'7'})
        with self.assertRaises(ValueError):
            normalize_forecasts(dict(wire,d14=wire['d7']),payload)
        forged=report.model_dump();forged['forecasts']['d7']=None
        with self.assertRaises(ValueError):
            DomainReport.model_validate(forged)
        tiny=copy.deepcopy(wire);tiny['d7']['scale_multiple']=1e-15
        self.assertEqual(normalize_forecasts(tiny,payload)[0].d7.direction,'NON_UP')

    def test_adapter_isolates_schema_and_semantic_errors_before_scoring(self):
        from benchmarks.contribution import run_domain_condition
        packet=json.loads(Path('benchmarks/contribution_fixture.json').read_text(encoding='utf8'))
        for bad_horizons in [('d7',),('d1','d7','d30')]:
            def generate(request):
                phase=request['response_format']['json_schema']['name']
                value=fake_value(phase,json.loads(request['messages'][1]['content']))
                if phase=='final':
                    for key in bad_horizons:value[key]['basis_ids']=['unknown']
                return dict(content=json.dumps(value),finish_reason='stop')
            result=asyncio.run(run_domain_condition(packet,'generic_panel',generate,mock=True))
            self.assertEqual(result['final_validation']['failed_horizons'],[h[1:] for h in bad_horizons])
            self.assertEqual(result['failure'] is None,len(bad_horizons)<3)
            for h,row in result['predictions'].items():
                self.assertEqual(row['reason'],'validation_failed' if 'd'+h in bad_horizons else 'valid')

    def test_generic_and_specialist_have_identical_inputs_and_call_budgets(self):
        _, specialist = self.run_fake()
        _, generic = self.run_fake(condition='generic_panel')
        _, single = self.run_fake(condition='single_llm')
        self.assertEqual([x[2] for x in specialist], [x[2] for x in generic])
        self.assertEqual(len(single), 1)
        self.assertEqual({i['source_id'] for i in single[0][2]['basis'].values()},
                         {s['id'] for s in sources()})

    def test_historical_adapter_uses_production_contract(self):
        from benchmarks.contribution import run_domain_condition
        packet = json.loads(Path('benchmarks/contribution_fixture.json').read_text(encoding='utf8'))
        def generate(request):
            phase = request['response_format']['json_schema']['name']
            payload = json.loads(request['messages'][1]['content'])
            return dict(content=json.dumps(fake_value(phase, payload), ensure_ascii=False), finish_reason='stop')
        result = asyncio.run(run_domain_condition(packet, 'specialist_panel', generate, mock=True))
        self.assertIsNone(result['failure'], result.get('failure_detail'))
        self.assertEqual(result['contract_version'], VERSION)
        self.assertEqual(len(result['calls']), 5)
        self.assertTrue(result['excluded_derived_ids'])
        self.assertEqual(result['report']['forecasts']['d7']['expected_return_pct'], .5)
        packet['evidence'][0]['payload']['rows'][-1]['available_at'] = '2026-04-02T07:00:00+00:00'
        with self.assertRaises(ValueError):
            asyncio.run(run_domain_condition(packet, 'specialist_panel', generate, mock=True))

    def test_numeric_scoring_preserves_abstention_denominator_and_percent_units(self):
        from benchmarks.score_forecasts import return_metrics
        rows = [dict(prediction='UP', reason='valid', expected_return_pct=2.0),
                dict(prediction='NON_UP', reason='valid', expected_return_pct=-3.0),
                dict(prediction='INVALID', reason='abstained', expected_return_pct=None)]
        value = return_metrics([1.0, -1.0, 4.0], rows)
        self.assertEqual((value['n'], value['numeric_n']), (3, 2))
        self.assertEqual(value['numeric_coverage'], 2/3)
        self.assertEqual(value['mae_percentage_points'], 1.5)
        self.assertAlmostEqual(value['rmse_percentage_points'], (2.5)**.5)
        self.assertIsNone(return_metrics([1.0], [rows[-1]])['mae_percentage_points'])
        rows[-1]['expected_return_pct'] = 0
        with self.assertRaises(ValueError):
            return_metrics([1.0, -1.0, 4.0], rows)

    def test_domain_score_joins_validated_synthetic_labels(self):
        from test_price_labels import fixture
        from benchmarks.price_labels import generate_labels
        from benchmarks.score_forecasts import score_domain_run
        manifest, reference = fixture()
        cases = generate_labels(manifest, reference)['cases']
        results = [dict(contract_version=VERSION, case_id=c['id'], condition='specialist_panel',
                        original_input_sha256=c['input_sha256'], failure=None,
                        predictions={h:dict(prediction='UP', reason='valid', expected_return_pct=1.0)
                                     for h in ('1', '7', '30')}) for c in cases]
        scores = score_domain_run(cases, results, ['specialist_panel'])
        self.assertEqual(scores['specialist_panel']['7']['magnitude']['n'], 2)
        self.assertEqual(scores['specialist_panel']['7']['magnitude']['numeric_coverage'], 1)
        self.assertAlmostEqual(scores['specialist_panel']['7']['magnitude']['mae_percentage_points'], 3.5)
        from benchmarks.contribution import final_validation
        results[0]['predictions']['7'] = dict(prediction='INVALID', reason='validation_failed')
        results[0]['final_validation'] = final_validation(results[0]['predictions'], {'7':['synthetic bad citation']})
        partial = score_domain_run(cases, results, ['specialist_panel'])
        self.assertEqual(partial['specialist_panel']['1'], scores['specialist_panel']['1'])
        self.assertEqual(partial['specialist_panel']['30'], scores['specialist_panel']['30'])
        self.assertEqual(partial['specialist_panel']['7']['magnitude']['n'], 2)
        self.assertEqual(partial['specialist_panel']['7']['magnitude']['numeric_n'], 1)

    def test_actual_main_four_tools_domain_integration_and_report(self):
        from autogen_core import FunctionCall
        from autogen_core.models import CreateResult, RequestUsage
        from autogen_ext.models.replay import ReplayChatCompletionClient
        from test_independent_reasoning import fixture
        from test_production_report import run_production
        from agent_team import TOOL_NAMES
        fixtures, _, _ = fixture()
        live_sources, live_task = sources(), TASK
        for name, source in zip(TOOL_NAMES, live_sources):
            fixture_value = json.loads(fixtures[name])
            fixture_value['evidence_handoff']['sources'] = [source]
            fixtures[name] = json.dumps(fixture_value, ensure_ascii=False)
        replies = []
        async def ask(phase, system, payload, response_type):
            value = fake_value(phase, payload)
            replies.append(json.dumps(value, ensure_ascii=False))
            return value
        expected = asyncio.run(run_pipeline(live_sources, live_task, ask))
        routing = [CreateResult(finish_reason='function_calls', content=[FunctionCall(id=str(i), name=name,
                    arguments=json.dumps({'query': '삼성전자'} if i in (0, 3) else
                        {'question': '삼성전자'} if i == 1 else {'collect_data': False}))],
                    usage=RequestUsage(prompt_tokens=0, completion_tokens=0), cached=False)
                   for i, name in enumerate(TOOL_NAMES)]
        client = ReplayChatCompletionClient(routing + replies, model_info=dict(vision=False, function_calling=True,
                    json_output=True, structured_output=True, family='unknown'))
        with TemporaryDirectory() as folder:
            result, calls = asyncio.run(run_production(Path(folder), fixtures, client, task=live_task, domain=True))
            check, report = check_report(result.messages)
            self.assertEqual(check['issues'], [])
            self.assertEqual(report.model_dump(), expected.model_dump())
            self.assertEqual(calls, list(TOOL_NAMES))
            self.assertIn('예상 수익률', checked_report_markdown(result.messages))
            self.assertEqual(len(list((Path(folder)/'reports').glob('report_*.md'))), 1)
            traces = list((Path(folder)/'reports').glob('report_*_evidence_trace.json'))
            self.assertEqual(len(traces), 1)
            saved = json.loads(traces[0].read_text(encoding='utf-8'))
            self.assertEqual(saved['evidence_trace'], report.evidence_trace)
            self.assertEqual(saved['validation_status'], 'contract_passed')

        # Exercise the real production parser and renderer with one bad final row.
        bad=json.loads(replies[-1]);bad['d7']['basis_ids']=['unknown'];replies[-1]=json.dumps(bad)
        client=ReplayChatCompletionClient(routing+replies,model_info=dict(vision=False,function_calling=True,
            json_output=True,structured_output=True,family='unknown'))
        with TemporaryDirectory() as folder:
            result,_=asyncio.run(run_production(Path(folder),fixtures,client,task=live_task,domain=True))
            check,report=check_report(result.messages)
            self.assertEqual(check['status'],'partial_failure')
            self.assertEqual(check['issues'],[])
            self.assertIsNone(report.forecasts.d7)
            self.assertEqual(report.forecasts.d1.expected_return_pct,.5)
            self.assertEqual(report.forecasts.d30.expected_return_pct,.5)
            rendered=checked_report_markdown(result.messages)
            self.assertIn('| 7일 | 검증 실패 |',rendered)
            self.assertIn('| 1일 | UP | 0.5 |',rendered)
            self.assertIn('| 30일 | UP | 0.5 |',rendered)

    def test_magnitude_arithmetic_and_no_future_prices(self):
        report, calls = self.run_fake()
        self.assertEqual(report.context['magnitude_reference']['7']['n'], 83)
        changed = report.forecasts.model_dump()
        changed['d7']['expected_return_pct'] = .6
        with self.assertRaises(ValueError):
            validate_forecasts(changed, calls[-1][2])
        rows = sources()
        prices = json.loads(rows[2]['text'])
        prices.append(dict(Date='2026-10-20', Close=999.0, AssetCode='005930'))
        rows[2]['text'] = json.dumps(prices)
        context, _, _ = prepare(rows, TASK)
        self.assertIsNone(context['base_close'])
        self.assertIsNone(context['magnitude_reference']['7']['std_return_pct'])
        prices[-1]['Date'] = '2026-10-19'
        rows[2]['text'] = json.dumps(prices)
        context, items, _ = prepare(rows, TASK)
        self.assertIsNone(context['base_close'])
        self.assertFalse(any(item['kind'] == 'price' for item in items.values()))

    def test_later_product_announcement_survives_compression(self):
        rows = sources()
        rows[3] = text_source('technology:old', '삼성전자는 HBM4E 샘플을 준비할 계획이다.',
            metadata=dict(published_at='2026-02-12', title='HBM4E 계획'))
        rows.append(text_source('technology:new', '삼성전자는 HBM4E 샘플 출하를 발표했다.',
            metadata=dict(published_at='2026-05-29', title='HBM4E 샘플 출하')))
        _, calls = self.run_fake(rows)
        timeline = calls[-1][2]['technology_timeline']['HBM4E']
        self.assertEqual(timeline[0]['source_id'], 'technology:new')
        self.assertEqual(len(timeline), 2)
        self.assertIn('샘플 출하', timeline[0]['quotes'][0]['quote'])

    def test_known_bad_channels_withheld_and_final_only_reuse(self):
        report, _ = self.run_fake()
        records = copy.deepcopy(report.analyses)
        records[1]['analysis']['findings'][0]['impact_channel'] = '만약 원/달러 환율 하락이 수출 가격 경쟁력을 높인다면 매출이 증가할 수 있다.'
        records[2]['analysis']['findings'][0]['impact_channel'] = '만약 가격 변화가 투자자 심리를 악화시킨다면 추가 매도가 발생할 수 있다.'
        calls = []
        async def ask(phase, system, payload, schema):
            calls.append((phase, payload))
            self.assertEqual(set(payload['withheld_findings']), {'economy:0', 'market:0'})
            for key in payload['withheld_findings']:
                self.assertEqual(payload['basis'][key]['analysis_status'], 'observation_only')
                self.assertNotIn('impact_channel', payload['basis'][key])
            return fake_value(phase, payload)
        final = asyncio.run(run_pipeline(sources(), TASK, ask, prior_records=records,
                                         forecast_policy='evidence_balance_v5'))
        self.assertEqual(len(calls), 1)
        # Raw reused analyses stay unchanged; current semantic review is recomputed.
        self.assertEqual([r['analysis'] for r in final.analyses], [r['analysis'] for r in records])
        self.assertTrue(final.analyses[1]['finding_review']['0'])
        self.assertTrue({'economy:0', 'market:0'} <= set(final.forecasts.d7.basis_ids))
        forged = copy.deepcopy(records)
        forged[2]['withheld_findings'] = [dict(original_index=99, issues=['format'],
            finding=dict(forged[2]['analysis']['findings'][0], evidence_ids=['search:1@0']))]
        with self.assertRaises(ValueError):
            asyncio.run(run_pipeline(sources(), TASK, ask, prior_records=forged))
        records[0]['context']['base_close'] = 1
        with self.assertRaises(ValueError):
            asyncio.run(run_pipeline(sources(), TASK, ask, prior_records=records))


if __name__ == '__main__':
    unittest.main()
