import unittest

from scripts.run_rag_pilot import (available_end, chunk_text, document_id,
                                   eligible, expand_query, metrics, rank)


class RagPilotTests(unittest.TestCase):
    def setUp(self):
        self.doc = dict(doc_id='source', title='Samsung PM1763 mass production',
                        url='https://example.test/release', companies=['005930'],
                        role='semiconductor', available_until='2026-07-09T00:00:00+09:00',
                        chunks=['Samsung PM1763 mass production begins.'])
        self.case = dict(query='Samsung PM1763 mass production', company='005930',
                         role='semiconductor', as_of='2026-07-09T09:00:00+09:00')

    def test_company_date_unknown_and_modified_are_filtered_before_ranking(self):
        self.assertTrue(eligible(self.doc, self.case))
        for change in ({'available_until': '2026-07-10T00:00:00+09:00'},
                       {'available_until': None}, {'companies': ['000660']},
                       {'observed_modified_at': '2026-07-10T00:00:00+09:00'}):
            self.assertEqual(rank([dict(self.doc, **change)], self.case), [])

    def test_document_deduplication_and_known_reference_scoring(self):
        self.assertEqual(len(rank([self.doc, dict(self.doc)], self.case)), 1)
        result = metrics([
            dict(negative=None, rank=1, quote_delivered=True, results=[{}], elapsed_seconds=0),
            dict(negative=None, rank=None, quote_delivered=False, results=[], elapsed_seconds=0),
            dict(negative='wrong_company', rank=None, quote_delivered=False, results=[], elapsed_seconds=0)])
        self.assertEqual(result['known_reference_hit_at5'], 0.5)
        self.assertEqual(result['known_reference_ndcg_at5'], 0.5)
        self.assertEqual(result['forbidden_reference_returns'], 0)

    def test_translation_has_no_answer_or_source_id_and_english_is_unchanged(self):
        value = expand_query('삼성전자 2026년 2분기 매출 영업이익')
        self.assertIn('revenue', value)
        self.assertIn('second quarter', value)
        self.assertIn('2Q26', value)
        self.assertEqual(expand_query('Samsung earnings'), 'Samsung earnings')

    def test_chunk_budget_and_url_identity(self):
        chunks = chunk_text('a' * 2500 + '\nShort ending.')
        self.assertTrue(all(0 < len(c) <= 1200 for c in chunks))
        self.assertIn('Short ending.', chunks[-1])
        self.assertEqual(document_id('https://www.example.test/a/'), document_id('http://example.test/a'))
        self.assertNotEqual(document_id('https://example.test/?id=1'), document_id('https://example.test/?id=2'))

    def test_date_only_is_conservative_and_naive_timestamp_not_guessed(self):
        self.assertEqual(available_end('2026-07-08', 'Asia/Seoul'), '2026-07-09T00:00:00+09:00')
        self.assertIsNone(available_end('2026-07-08T10:00:00'))
        at_cutoff = dict(self.doc, available_until=available_end(self.case['as_of']))
        self.assertFalse(eligible(at_cutoff, self.case))
        self.assertTrue(eligible(at_cutoff, dict(self.case, as_of='2026-07-09T09:00:00.000001+09:00')))


if __name__ == '__main__':
    unittest.main()
