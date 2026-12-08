"""New snapshot rates and frozen-cohort failure checks; no external HTTP."""
import asyncio
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import httpx
from benchmarks import contribution as c
from benchmarks.request_runner import RequestRunner, PRICING_4O, reservation, usage_cost
from scripts.run_retrospective_evaluation import check_inputs, mock_http, ledger_opening
from scripts.prepare_historical_development import read, save
from scripts.release_retrospective_gold import INPUT


class RetrospectiveExecutionTests(unittest.TestCase):
    def test_failure_tally_separates_partial_full_and_abstention(self):
        from benchmarks.score_forecasts import failure_summary
        valid = dict(prediction='UP', reason='valid', expected_return_pct=1.0)
        failed = dict(prediction='INVALID', reason='validation_failed')
        abstained = dict(prediction='INVALID', reason='abstained', expected_return_pct=None)
        rows = [dict(case_id=str(i), condition='single_llm', failure=None,
            predictions={h:deepcopy(valid) for h in ('1','7','30')}) for i in range(4)]
        rows[1]['predictions']['7'] = failed
        rows[2]['predictions'] = {h:failed for h in ('1','7','30')}
        rows[2]['failure'] = 'ValidationError'
        rows[3]['predictions'] = {h:abstained for h in ('1','7','30')}
        counts = failure_summary(rows)
        self.assertEqual([counts[k] for k in ('complete_workflows','fully_failed_workflows','partially_failed_workflows')], [2,1,1])
        self.assertEqual([counts['horizons'][h]['failed_n'] for h in ('1','7','30')], [1,2,1])
        self.assertEqual([counts['horizons'][h]['abstained_n'] for h in ('1','7','30')], [1,1,1])
        self.assertEqual(counts['failure_details'][0]['scope'], 'partial')
        self.assertEqual(counts['failure_details'][0]['failed_horizons'], ['7'])

    def test_wire_audit_preserves_legacy_and_checks_new_partial_records(self):
        from scripts.compare_retrospective_evaluations import delivery_audit
        from domain_reasoning import normalize_forecasts
        old = read(c.ROOT/'benchmarks/runs/retrospective_full40_live_20261019_v2/predictions.json')
        legacy = delivery_audit(old)
        self.assertEqual(len(legacy['raw_direction_sign_inconsistencies']), 17)
        self.assertEqual(len(legacy['failed_workflows']), 11)
        current = read(c.ROOT/'benchmarks/runs/samsung_sign_isolation_20261019_v1/predictions.json')
        self.assertEqual(sum(delivery_audit(current)['derived_directions'].values()), 9)
        result = deepcopy(current[2]); call = result['calls'][-1]
        raw = json.loads(call['response']['content']); raw['d7']['basis_ids'] = ['unknown']
        call['response']['content'] = json.dumps(raw)
        payload = json.loads(call['request']['messages'][1]['content'])
        forecasts, errors = normalize_forecasts(raw,payload)
        result['report'].update(forecasts=forecasts.model_dump(),forecast_errors=errors)
        result['predictions']['7'] = dict(prediction='INVALID',reason='validation_failed')
        result['final_validation'] = c.final_validation(result['predictions'],errors)
        audit = delivery_audit([result])
        self.assertEqual(audit['failed_workflows'][0]['scored_invalid_horizons'], ['7'])
        self.assertEqual(audit['per_horizon_validation_errors'][0]['horizon'], '7')
        self.assertEqual(sum(audit['derived_directions'].values()), 2)
        forged=deepcopy(result);forged['predictions']['1']['expected_return_pct']=123
        with self.assertRaisesRegex(ValueError,'Scored period differs'):
            delivery_audit([forged])
        result['failure']='ValueError';result['predictions']=c.invalid('generation_or_validation_failed')
        call['response']['content']='{'
        self.assertEqual(len(delivery_audit([result])['unreadable_final_outputs']),1)

    def test_previous_live_ledger_preserves_unknown_charges_and_rejects_bad_balance(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = dict(mode='live', opening_accounted_usd='10.00', known_usage_cost_usd='2.00',
                          unknown_reserved_usd='0.35', accounted_usd='12.35')
            save(root/'ok.json', ledger)
            self.assertEqual(ledger_opening(root/'ok.json'), Decimal('12.35'))
            for name, update in [('wrong',dict(accounted_usd='12.00')), ('mock',dict(mode='mock_http')),
                                 ('nonfinite',dict(accounted_usd='NaN'))]:
                save(root/(name+'.json'),dict(ledger,**update))
                with self.assertRaises(ValueError):
                    ledger_opening(root/(name+'.json'))

    def test_pinned_snapshot_costs_cap_and_response_model_drift(self):
        packet = read(c.ROOT/'benchmarks/contribution_fixture.json')
        generation = dict(model_snapshot=PRICING_4O['model'],temperature=0,seed=20260929,
                          retries=0,initial_token_limit=3000,final_token_limit=3000)
        requests = []
        def generate(request):
            requests.append(request)
            return dict(finish_reason=None)
        asyncio.run(c.run_domain_condition(packet,'single_llm',generate,mock=True,generation=generation))
        request = requests[0]
        self.assertEqual(request['model'],'gpt-4o-2024-08-06')
        self.assertEqual(reservation(3000,PRICING_4O),Decimal('.35'))
        usage = dict(prompt_tokens=1000,completion_tokens=100,total_tokens=1100,prompt_tokens_details=dict(cached_tokens=200))
        self.assertEqual(usage_cost(usage,3000,PRICING_4O),Decimal('.00325'))
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            save(root/'plan.json',dict(generation=generation))
            for mismatch in (False,True):
                sent=[]
                def handler(req):
                    sent.append(req)
                    response=mock_http(req)
                    if mismatch:
                        body=response.json();body['model']='unexpected-model'
                        return httpx.Response(200,json=body)
                    return response
                runner=RequestRunner(root/str(mismatch),max_requests=1,max_cost_usd='1',opening_accounted_usd='0',
                    protocol_path=root/'plan.json',mock_handler=handler)
                try:
                    result=runner(request)
                    self.assertEqual(len(sent),1)
                    self.assertEqual(result['finish_reason'],None if mismatch else 'stop')
                    self.assertFalse(runner(request)['transport']['attempted'])
                    self.assertEqual(len(sent),1)
                    self.assertEqual(runner.snapshot()['unknown_reserved_usd'],'0.35' if mismatch else '0.00')
                    self.assertEqual(runner.snapshot()['actual_api_calls'],0)
                finally:
                    runner.close()

    def test_reduced_cohort_and_changed_packet_are_rejected_before_transport(self):
        manifest=read(INPUT)
        reduced=deepcopy(manifest);reduced['cases'].pop()
        with self.assertRaisesRegex(ValueError,'entire original 40'):
            check_inputs(reduced)
        changed=deepcopy(manifest);changed['cases'][0]['packet']['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'Frozen file changed'):
            check_inputs(changed)


if __name__=='__main__':
    unittest.main()
