"""Official reference must not leak future rows or silently return to legacy prices."""
import csv
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'semiconductor_agent_design')]
import price_reference as pr
import retrieval_time as rt


class PriceReferenceTests(unittest.TestCase):
    def fixture(self,folder):
        path=Path(folder)/'official.csv'
        rows=[dict(Date=day,AssetCode='005930',AssetName='Samsung',Source='KRX_12003_regular_raw',Close=value)
              for day,value in [('2026-09-01',100),('2026-09-02',110),('2026-09-03',1e12),('2026-09-04',1e15)]]
        with path.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        return path,hashlib.sha256(path.read_bytes()).hexdigest()

    def test_bad_hash_and_unknown_cutoff_are_rejected(self):
        with TemporaryDirectory() as temp:
            path,digest=self.fixture(temp)
            with self.assertRaises(ValueError):
                with pr.use(path,'wrong'):pass
            with pr.use(path,digest),self.assertRaises(ValueError):pr.history()
        self.assertIsNone(pr.active())

    def test_future_extremes_do_not_enter_history_or_technical_moves(self):
        from app.agent import steps
        with TemporaryDirectory() as temp:
            path,digest=self.fixture(temp)
            with pr.use(path,digest),rt.scope('2026-09-03'),patch('app.db.postgres.get_pg_conn',side_effect=AssertionError('legacy DB must not be read')):
                self.assertEqual([r['Date'] for r in pr.history()],['2026-09-01','2026-09-02'])
                rows=steps._get_company_price_changes(['005930'])
                self.assertAlmostEqual(rows[0]['change_pct'],10)
                self.assertEqual(rows[0]['data_as_of'],'2026-09-02')
                self.assertEqual(rows[0]['source'],'KRX_12003_regular_raw')
                self.assertEqual(steps._get_company_price_changes(['000660']),[])

    def test_live_default_and_scope_restore(self):
        self.assertIsNone(pr.history())
        with TemporaryDirectory() as temp:
            path,digest=self.fixture(temp)
            with pr.use(path,digest),rt.scope('2026-09-03'):
                with self.assertRaises(ValueError):
                    with pr.use(path,digest):pass
        self.assertIsNone(pr.active())


if __name__=='__main__':unittest.main()
