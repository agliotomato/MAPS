from copy import deepcopy
import unittest

from scripts.compare_latest_full40 import table, paired_rows, calibrated_rows
from benchmarks.magnitude_calibration import read, PROTOCOL


class LatestComparisonTests(unittest.TestCase):
    def test_invalid_rows_stay_in_accuracy_denominator_and_leave_mae(self):
        valid=dict(prediction='UP',reason='valid',expected_return_pct=2)
        invalid=dict(prediction='INVALID',reason='validation_failed')
        rows=[dict(case_id=str(i),condition='specialist_panel',horizon='7',actual=3,
                   raw=value,calibrated=value) for i,value in enumerate([valid,invalid])]
        result=table(rows,['raw','calibrated'])['specialist_panel']['7']['raw']
        self.assertEqual(result['direction']['accuracy_all'],.5)
        self.assertEqual(result['direction']['failure_rate'],.5)
        self.assertEqual(result['magnitude']['numeric_n'],1)
        self.assertEqual(result['magnitude']['mae_percentage_points'],1)
        empty=table(rows,['raw'])['specialist_panel']['1']['raw']
        self.assertIsNone(empty['magnitude']['mae_percentage_points'])

    def test_pairing_rejects_changed_gold_and_joins_by_identity(self):
        rows=[dict(case_id=str(i),condition='single_llm',horizon='1',actual=i,
                   raw=dict(prediction='UP',reason='valid',expected_return_pct=1)) for i in range(2)]
        self.assertEqual(len(paired_rows(rows,list(reversed(rows)))),2)
        wrong=deepcopy(rows);wrong[0]['actual']=100
        with self.assertRaises(ValueError):paired_rows(rows,wrong)

    def test_regression_uses_its_own_earlier_cutoff_and_keeps_failures(self):
        protocol=read(PROTOCOL)
        cases=[dict(id=protocol['regression_ids'][0],as_of='2026-01-05T09:00:00+09:00',
                    targets={h:dict(price_return=dict(numerator='1',denominator='10')) for h in protocol['horizons']})]
        invalid=dict(prediction='INVALID',reason='validation_failed')
        results=[dict(case_id=cases[0]['id'],condition='specialist_panel',predictions={
            '1':dict(prediction='UP',reason='valid',expected_return_pct=2),'7':invalid,'30':invalid})]
        models={cutoff:{h:dict(factor=factor,status='fitted') for h in protocol['horizons']}
                for cutoff,factor in [(cases[0]['as_of'],.5),(protocol['evaluation_start'],2)]}
        rows=calibrated_rows(cases,results,models,protocol,'regression')
        self.assertEqual(rows[0]['calibrated']['expected_return_pct'],1)
        self.assertEqual(rows[1]['calibrated'],invalid)
        self.assertEqual(calibrated_rows(cases,results,models,protocol,'time_split'),[])


if __name__=='__main__':unittest.main()
