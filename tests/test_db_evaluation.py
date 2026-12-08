import asyncio
from copy import deepcopy
import gzip
import json
from pathlib import Path
import tempfile
import unittest

import httpx
from benchmarks import db_abc as abc
from benchmarks.db_transport import DBRunner

ROOT=Path(__file__).resolve().parents[1]


class DBEvaluationChecks(unittest.TestCase):
    def test_direction_only_baselines_do_not_require_numerical_returns(self):
        from scripts.score_db_evaluation import magnitude_metrics
        direction_only=[dict(prediction='UP',reason='valid',expected_return_pct=None)]
        for condition in ('always_up','momentum_20'):
            result=magnitude_metrics(condition,[2.0],direction_only)
            self.assertEqual((result['n'],result['numeric_n']),(1,0))
            self.assertIsNone(result['mae_percentage_points'])
        hold=[dict(prediction='NON_UP',reason='valid',expected_return_pct=0)]
        self.assertEqual(magnitude_metrics('hold_price',[2.0],hold)['mae_percentage_points'],2.0)
        with self.assertRaises(ValueError):
            magnitude_metrics('specialist_panel',[2.0],direction_only)
        with self.assertRaises(ValueError):
            magnitude_metrics('always_up',[2.0],hold)

    def test_partial_final_and_shared_sources(self):
        folder=ROOT/'outputs/db_krx_agents_20261023_v1/2026-09-03_005930'
        tools={r:json.loads((folder/(r+'_tool_output.json')).read_text(encoding='utf8')) for r in ('news','economy','market','technology')}
        sources=abc.source_union(tools)
        self.assertTrue(any(s.get('metadata',{}).get('duplicate_source_aliases') for s in sources))
        def malformed(wire):
            result=abc.mock_response(wire)
            result['d7']['scale_multiple']='broken'
            return result
        result=asyncio.run(abc.run(sources,'005930 기준일: 2026-09-03, 1/7/30달력일','single_llm',malformed,semantic_repair=False))
        self.assertEqual(result['predictions']['1']['reason'],'abstained')
        self.assertEqual(result['predictions']['7']['reason'],'validation_failed')
        self.assertEqual(result['predictions']['30']['reason'],'abstained')

    def test_native_bounded_transport_and_compressed_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);protocol=json.loads((ROOT/'outputs/db_abc_preparation_20261023_v4/protocol.json').read_text(encoding='utf8'))
            protocol['native_agent_formats_enabled']=True
            path=base/'protocol.json';path.write_text(json.dumps(protocol),encoding='utf8')
            sends=[]
            def mock(request):
                sends.append(json.loads(request.content))
                return httpx.Response(200,json=dict(model='gpt-4o-2024-08-06',service_tier='default',
                    choices=[dict(index=0,finish_reason='stop',message=dict(content='{"ok":true}'))],
                    usage=dict(prompt_tokens=100,completion_tokens=10,total_tokens=110,prompt_tokens_details=dict(cached_tokens=0))))
            runner=DBRunner(base/'run',max_requests=2,max_cost_usd='1',opening_accounted_usd='0',mock_handler=mock,protocol_path=path)
            request=dict(model='gpt-4o-2024-08-06',temperature=0,seed=20260929,max_tokens=2048,
                messages=[dict(role='system',content='Return JSON'),dict(role='user',content='Check')],response_format=dict(type='json_object'))
            self.assertEqual(runner(request)['finish_reason'],'stop')
            bad=deepcopy(request);bad['seed']=99
            self.assertFalse(runner(bad)['transport']['attempted'])
            self.assertEqual(len(sends),1)
            self.assertEqual(str(runner.held),'0.00000')
            runner.close()
            with gzip.open(base/'run/requests.jsonl.gz','rt',encoding='utf8') as f:events=[json.loads(line) for line in f]
            self.assertTrue(any(r['event']=='reserved' for r in events))
            self.assertTrue(any(r['event']=='settled' for r in events))


if __name__=='__main__':unittest.main()
