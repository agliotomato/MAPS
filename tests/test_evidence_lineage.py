import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from benchmarks import db_abc as abc
from domain_reasoning import prepare, validate_analysis
from evidence_contract import text_source
from independent_reasoning import news_support_issues
from scripts.rehearse_evidence_lineage import synthetic_response, unpack

ROOT = Path(__file__).resolve().parents[1]


class EvidenceLineageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = json.loads((ROOT/'outputs/db_evaluation_plan_20261023_v1/2026-08-28_005930/sources.json').read_text(encoding='utf-8'))

    def run_mock(self, change=None, *, rows=None):
        captured = {}
        def generate(wire):
            phase = wire['response_format']['json_schema']['name']
            payload = unpack(wire)
            captured[phase] = payload
            response = synthetic_response(wire)
            return change(phase, payload, response) if change else response
        with asyncio.Runner() as runner:
            with patch('socket.socket.connect', side_effect=AssertionError('Offline only')):
                result = runner.run(abc.run(rows if rows is not None else deepcopy(self.source['sources']),
                    self.source['task'], 'specialist_panel', generate, semantic_repair=False))
        return result, captured

    def test_company_context_reaches_all_stages_without_becoming_directional_evidence(self):
        result, calls = self.run_mock()
        self.assertIsNone(result['failure'])
        trace = result['report']['evidence_trace']
        for role, entry in trace['roles'].items():
            self.assertEqual(entry['admitted_observation_ids'], list(calls['analysis_'+role]['evidence']))
            citations = entry['horizons']['7']['accepted_citations']
            self.assertTrue(citations)
            self.assertTrue(all(c['reference_valid'] and c['analyst_interpretation_available'] for c in citations))
        self.assertEqual(trace['roles']['news']['horizons']['7']['accepted_citations'][0]['effect_direction'], 'non_directional')

    def test_context_news_cannot_be_promoted_to_a_directional_effect(self):
        def promote(phase, payload, value):
            if phase == 'final':
                next(r for r in value['d7']['evidence_roles'] if r['basis_id'].startswith('news:'))['effect_direction'] = 'up'
            return value
        result, _ = self.run_mock(promote)
        self.assertEqual(result['predictions']['7']['reason'], 'validation_failed')
        self.assertEqual(result['predictions']['1']['reason'], 'valid')
        trace = result['report']['evidence_trace']['roles']['news']['horizons']['7']
        self.assertTrue(trace['initial_citations'])
        self.assertEqual(trace['accepted_citations'], [])

    def test_missing_final_domain_is_visible_without_forcing_an_irrelevant_citation(self):
        def omit(phase, payload, value):
            if phase == 'final':
                for row in value.values():
                    row['evidence_roles'] = [r for r in row['evidence_roles'] if not r['basis_id'].startswith('semiconductor:')]
            return value
        result, _ = self.run_mock(omit)
        self.assertIsNone(result['failure'])
        entry = result['report']['evidence_trace']['roles']['semiconductor']
        self.assertTrue(entry['final_basis'])
        self.assertIn('not_explicitly_cited_in_accepted_d7', entry['warnings'])
        self.assertFalse(entry['horizons']['7']['accepted_citations'])

    def test_wrong_citation_is_preserved_in_initial_trace_and_not_accepted(self):
        def corrupt(phase, payload, value):
            if phase == 'final':
                value['d7']['evidence_roles'][0]['observation_ids'] = ['invented:future']
            return value
        result, _ = self.run_mock(corrupt)
        self.assertEqual(result['predictions']['7']['reason'], 'validation_failed')
        self.assertEqual(result['predictions']['1']['reason'], 'valid')
        initial = result['report']['evidence_trace']['horizons']['7']['initial_citations']
        self.assertTrue(any(not c['reference_valid'] for c in initial))

    def test_empty_analyst_and_malformed_horizon_do_not_become_complete_coverage(self):
        def empty(phase, payload, value):
            if phase == 'analysis_semiconductor':
                value['findings'] = []
            if phase == 'final':
                value['d7']['evidence_roles'] = None
            return value
        result, _ = self.run_mock(empty)
        self.assertEqual(result['predictions']['1']['reason'], 'valid')
        self.assertEqual(result['predictions']['7']['reason'], 'validation_failed')
        entry = result['report']['evidence_trace']['roles']['semiconductor']
        self.assertIn('admitted_but_not_forwarded_to_final', entry['warnings'])
        self.assertIn('no_retained_analyst_finding', entry['warnings'])

    def test_personal_unrelated_and_future_inputs_stay_blocked(self):
        extras = [text_source('search:personal', '삼성전자 개인 투자자의 투자 손실 경험담이다.', metadata={'published_at':'2026-08-27'}),
                  text_source('search:other', 'SK하이닉스 신규 제품 출하 발표.', metadata={'published_at':'2026-08-27'}),
                  text_source('search:future', '삼성전자 미래 신규 제품 출하 FUTURE_SENTINEL.', metadata={'published_at':'2026-08-29'}),
                  text_source('search:unknown', '삼성전자 신규 제품 출하 UNDATED_SENTINEL.')]
        result, calls = self.run_mock(rows=deepcopy(self.source['sources'])+extras)
        transmitted = json.dumps(calls, ensure_ascii=False)
        self.assertNotIn('FUTURE_SENTINEL', transmitted)
        self.assertNotIn('UNDATED_SENTINEL', transmitted)
        entry = result['report']['evidence_trace']['roles']['news']
        self.assertIn('search:future', entry['excluded_source_ids'])
        self.assertTrue(any(k.startswith('search:personal@') for k in entry['blocked_observations']))
        self.assertTrue(any(k.startswith('search:other@') for k in entry['blocked_observations']))
        self.assertTrue(news_support_issues(self.source['task'], [dict(kind='document', quote='삼성전자는 제품 사전판매를 진행한다.')]))

    def test_condition_without_manyak_keeps_interpretation_but_assertions_do_not(self):
        _, items, _ = prepare(self.source['sources'], self.source['task'])
        key = next(k for k in items if k.startswith('market:') and k.endswith('@observed_returns'))
        finding = dict(evidence_ids=[key], impact_channel='관측된 가격 흐름이 지속된다면, 해당 흐름을 다시 검토할 수 있다.',
            counter_condition='가격 흐름이 반전되면 이 지속 가정이 약화될 수 있다.', uncertainty='미래 흐름은 아직 관측되지 않았으며 가정의 실현은 미확인이다.')
        value = dict(findings=[finding], missing_data=['실제 시장 해석이 아닌 조건 형식 회귀 사례다.'])
        self.assertEqual(len(validate_analysis(value, items, 'market', self.source['sources'], self.source['task']).findings), 1)
        finding['impact_channel'] = '관측된 가격 흐름은 앞으로도 반드시 지속된다.'
        withheld = []
        self.assertEqual(len(validate_analysis(value, items, 'market', self.source['sources'], self.source['task'], withheld=withheld).findings), 0)
        self.assertEqual(len(withheld), 1)


if __name__ == '__main__':
    unittest.main()
