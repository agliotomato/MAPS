from copy import deepcopy
import json
import unittest

from scripts.compare_fresh_evaluation import ROOT, read, final_call, initial_numbers, check_text
from scripts.complete_unattempted_evaluation import pending_workflows


class FreshEvaluationTests(unittest.TestCase):
    def test_continuation_never_retries_an_attempted_workflow(self):
        def record(cid, attempts):
            return dict(case_id=cid,condition='single_llm',calls=[
                dict(response=dict(transport=dict(attempted=a))) for a in attempts])
        rows=[record('blocked',[False]),record('unknown',[True]),
              record('partial',[True,False]),record('empty',[])]
        self.assertEqual(pending_workflows(rows),[('blocked','single_llm')])

    @classmethod
    def setUpClass(cls):
        cls.record = read(ROOT/'benchmarks/runs/counter_condition_full40_live_20261020_v1/predictions.json')[0]

    def test_missing_response_keeps_all_horizons_as_failures(self):
        row=deepcopy(self.record); row['calls']=[]
        result=initial_numbers(row)
        self.assertEqual(set(result['predictions']),{'1','7','30'})
        self.assertTrue(all(x['prediction']=='INVALID' for x in result['predictions'].values()))

    def test_zero_is_numeric_non_up_and_diagnostics_do_not_edit_text(self):
        row=deepcopy(self.record)
        call=next(c for c in row['calls'] if c['phase']=='final')
        raw=json.loads(call['response']['content']);raw['d7']['scale_multiple']=0.0
        call['response']['content']=json.dumps(raw)
        self.assertEqual(initial_numbers(row)['predictions']['7'],
            dict(prediction='NON_UP',reason='valid',expected_return_pct=0.0))
        raw,payload,error=final_call(self.record);before=deepcopy(raw)
        checked=check_text(raw['d7'],payload,'7')
        self.assertTrue(checked['present'])
        self.assertIsNone(checked['schema_error'])
        self.assertEqual(raw,before)
        self.assertEqual(checked['text']['counter_condition'],raw['d7']['counter_condition'])


if __name__=='__main__':unittest.main()
