import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'semiconductor_agent_design'))
from rag_quality import usable_body, unique_bodies
from app.rag.lexical import _score, _query_terms


class RetrievalHygiene(unittest.TestCase):
    def test_body_topic_and_duplicates(self):
        self.assertFalse(usable_body({'text': '<p>Same title.</p>', 'title': 'Same title'}))
        self.assertFalse(usable_body({'text': 'If disposing of this product, please recycle the paper.'}))
        real = {'id': 'one', 'text': 'HBM4 uses hybrid bonding. If disposing of this product, please recycle the paper.'}
        self.assertTrue(usable_body(real))
        self.assertEqual(len(list(unique_bodies([real, dict(real, id='other')]))), 1)
        query = _query_terms('SK hynix hybrid bonding HBM4 packaging')
        self.assertEqual(_score(query, {'title': 'SK hynix financial results', 'text': 'Revenue rose.'}), 0)
        self.assertGreater(_score(query, real), 0)


if __name__ == '__main__':
    unittest.main()
