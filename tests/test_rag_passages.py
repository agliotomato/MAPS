import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'semiconductor_agent_design')]
from app.rag import lexical
import retrieval_time


class PassageSelectionTests(unittest.TestCase):
    def test_caption_loses_to_body_and_document_rank_and_provenance_stay_intact(self):
        caption = dict(doc_uid='doc-a', id='a:0', title='Orion laser production schedule',
                       text='Photo of the Orion exhibition booth.', score=20, chunk_index=0,
                       url='https://example.test/a', published_at='2026-09-01T00:00:01+00:00')
        answer = dict(caption, id='a:2', chunk_index=2, score=9,
                      text='Orion laser production is scheduled for November, with a planned investment of $8 million.')
        other = dict(caption, doc_uid='doc-b', id='b:1', text='Laser production at another company.', score=12)
        rows = [caption, other, answer]
        before = copy.deepcopy(rows)
        with patch.object(lexical, '_search_qdrant_payload', return_value=rows), \
             patch.object(lexical, '_search_postgres_chunks', return_value=[]):
            result = lexical.search_lexical_payload('Orion laser production schedule', top_k=2)
        self.assertEqual([r['doc_uid'] for r in result], ['doc-a', 'doc-b'])
        self.assertEqual([r['score'] for r in result], [20, 12])
        self.assertEqual(result[0]['id'], 'a:2')
        self.assertEqual(result[0]['ranking_chunk_id'], 'a:0')
        self.assertEqual(result[0]['url'], answer['url'])
        self.assertEqual(result[0]['chunk_index'], 2)
        self.assertEqual(rows, before)

    def test_ties_empty_overbudget_and_wrong_document_keep_original(self):
        original = dict(doc_id='a', text='Laser details.', score=3, chunk_index=4)
        terms = lexical._query_terms('laser schedule')
        candidates = [dict(original, text='Laser details elsewhere.', chunk_index=0),
                      dict(original, text='laser schedule ' * 100),
                      dict(original, text='', title='laser schedule'),
                      dict(original, doc_id='b', text='Laser schedule.')]
        self.assertEqual(lexical.select_passage(terms, candidates, original)['chunk_index'], 4)
        self.assertEqual(lexical.select_passage({}, candidates, original)['text'], original['text'])

    def test_company_unknown_and_future_chunks_cannot_replace_eligible_body(self):
        valid = dict(doc_uid='a', id='old', title='Samsung HBM', text='Samsung HBM samples.',
                     company='005930', published_at='2026-09-01T12:00:00+00:00', score=2)
        poison = dict(valid, text='Samsung HBM packaging production schedule investment.', score=999)
        rows = [valid, dict(poison, id='future', published_at='2026-09-04T12:00:00+00:00'),
                dict(poison, id='other-company', company='000660'),
                dict(poison, id='unknown', published_at=None)]
        with retrieval_time.scope('2026-09-03'), \
             patch.object(lexical, '_search_qdrant_payload', return_value=rows), \
             patch.object(lexical, '_search_postgres_chunks', return_value=[]):
            result = lexical.search_lexical_payload('Samsung HBM packaging production schedule investment',
                                                    top_k=1, company='005930')
        self.assertEqual([r['id'] for r in result], ['old'])


if __name__ == '__main__':
    unittest.main()
