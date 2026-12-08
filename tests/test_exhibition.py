import asyncio
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from benchmarks.db_abc import mock_response
from exhibition import server
from exhibition.cases import CASES, evidence_catalog, load_packet
from exhibition.live import analyze


class ExhibitionTests(unittest.TestCase):
    def test_replay_and_live_fallback_without_provider(self):
        http = ThreadingHTTPServer(('127.0.0.1', 0), server.BoothHandler)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(http.shutdown)
        url = f'http://127.0.0.1:{http.server_port}'
        with patch.object(server, 'configured_key', return_value=None):
            for code, name in CASES.items():
                with urlopen(url + '/api/replay/' + code) as response:
                    report = json.load(response)
                self.assertEqual((report['company'], report['mode']), (name, 'replay'))
                self.assertEqual([a['role'] for a in report['analyses']],
                                 ['news', 'economy', 'market', 'semiconductor'])
                self.assertTrue(all(h['citations'] for h in report['horizons']))
            body = json.dumps({'code': '000660', 'question': 'HBM 수요는?'}).encode()
            with self.assertRaises(HTTPError) as result:
                urlopen(Request(url + '/api/analyze', data=body, headers={'Content-Type': 'application/json'}))
            self.assertEqual(result.exception.code, 503)
            result.exception.close()

    def test_question_and_completed_agents_use_same_run(self):
        question = 'HBM 수요에 관한 질문입니다. $maps_ref'
        code = '000660'
        observation = next(iter(evidence_catalog(load_packet(code))))
        events, receipts, phases = [], [], []

        async def respond(**wire):
            phase = wire['response_format']['json_schema']['name']
            phases.append(phase)
            self.assertEqual(json.loads(wire['messages'][1]['content'])['visitor_question'], question)
            value = mock_response(wire)
            if phase == 'final':
                value.update(visitor_answer='자료가 부족해 단정할 수 없습니다.', visitor_evidence_ids=[observation])
            message = SimpleNamespace(content=json.dumps(value), refusal=None)
            choice = SimpleNamespace(message=message, finish_reason='stop')
            return SimpleNamespace(usage=None, choices=[choice])

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=respond)))
        result = asyncio.run(analyze(code, question, client, events.append, receipts))
        self.assertEqual(phases[:5], ['analysis_news', 'analysis_economy', 'analysis_market', 'analysis_semiconductor', 'final'])
        self.assertEqual([e['role'] for e in events if e['type'] == 'agent'],
                         ['news', 'economy', 'market', 'semiconductor'])
        self.assertLess(events.index(next(e for e in events if e['type'] == 'agent')),
                        events.index({'type': 'started', 'role': 'integrator', 'checking': False}))
        self.assertEqual(result['question'], question)
        self.assertEqual(result['answer_citations'][0]['id'], observation)
        self.assertEqual(result['company'], CASES[code])
