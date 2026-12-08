from copy import deepcopy
from decimal import Decimal
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json

from scripts.run_latest_full40 import (aggregate, latest_manifest, max_calls, SHARDS,
    INPUT, read, CONDITIONS, shard_budgets, execute)


class LatestFull40Tests(unittest.TestCase):
    def test_tight_run_budget_is_not_expanded_to_technical_shard_limits(self):
        order=[(str(i),condition) for i in range(40) for condition in CONDITIONS]
        plan=dict(execution_order=order,shard_n=3,opening_accounted_usd='113.07473523',
                  generation=dict(monetary_budget='138.07473523'))
        amounts=shard_budgets(plan)
        self.assertEqual(sum(amounts),Decimal('25.00'))
        self.assertTrue(all(0 < amount < Decimal('100') for amount in amounts))
        plan['generation']['monetary_budget']='113.07473523'
        with self.assertRaises(ValueError):shard_budgets(plan)

    def test_disabled_preview_stops_before_credentials_or_output(self):
        with TemporaryDirectory() as folder:
            plan=Path(folder)/'plan.json';out=Path(folder)/'run'
            plan.write_text(json.dumps(dict(execution_enabled=False)),encoding='utf8')
            with patch('scripts.run_latest_full40.load_key') as key:
                with self.assertRaisesRegex(ValueError,'not authorized'):execute(plan,out)
                key.assert_not_called()
            self.assertFalse(out.exists())

    def test_budget_partitions_cover_all_initial_and_repair_calls(self):
        order=[(str(i),condition) for i in range(40) for condition in CONDITIONS]
        self.assertEqual(max_calls(order),560)
        chunks=[order[i::SHARDS] for i in range(SHARDS)]
        self.assertEqual(sum(max_calls(x) for x in chunks),560)
        self.assertEqual({tuple(x) for xs in chunks for x in xs},set(order))
        self.assertEqual(sum(len(x) for x in chunks),120)

    def test_aggregate_does_not_duplicate_prior_balance_or_drop_unknown_cost(self):
        plan=dict(opening_accounted_usd='40.93547523',max_requests=560)
        rows=[dict(actual_api_calls=3,attempted_requests=3,blocked_requests=0,
                   unknown_cost_requests=0,known_usage_cost_usd='1.25',unknown_reserved_usd='0',halted_reason=None)
              for _ in range(3)]
        rows[1].update(unknown_cost_requests=1,unknown_reserved_usd='.38')
        result=aggregate(rows,plan,False)
        self.assertEqual(result['actual_api_calls'],9)
        self.assertEqual(Decimal(result['accounted_usd']),Decimal('45.06547523'))
        self.assertIsNone(result['actual_api_cost_usd'])
        rows[1].update(unknown_cost_requests=0,unknown_reserved_usd='0')
        self.assertEqual(aggregate(rows,plan,False)['actual_api_cost_usd'],'3.75')

    def test_latest_preprocessing_preserves_frozen_raw_identity_and_does_not_mutate_manifest(self):
        original=read(INPUT);before=deepcopy(original)
        latest=latest_manifest(original)
        self.assertEqual(original,before)
        changed=0
        for old,new in zip(original['cases'],latest['cases']):
            self.assertEqual({k:v for k,v in old.items() if k!='role_input_sha256'},
                             {k:v for k,v in new.items() if k!='role_input_sha256'})
            changed+=old['role_input_sha256']!=new['role_input_sha256']
        self.assertGreater(changed,0)
        self.assertEqual(len(latest['cases']),40)


if __name__=='__main__':
    unittest.main()
