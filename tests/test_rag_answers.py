import unittest
from scripts.compare_rag_answers import Answer, Claim, citation_checks, delivered_sources, pack_for


class RagAnswerChecks(unittest.TestCase):
    def test_formatter_omissions_cannot_be_cited_as_delivered(self):
        case=dict(query='test',role='news')
        hits=[dict(doc_id=str(i),title='Test source',text=('Actual passage '+str(i)+' ')*60,
                   url='https://example.test/'+str(i),companies=['005930'],score=1) for i in range(5)]
        pack=pack_for(case,hits); text=pack.context_text(1500)
        sources=delivered_sources(text,hits)
        self.assertEqual(set(sources),{'E1'})
        self.assertEqual(pack.items[0].published_at,'')

    def test_quote_membership_is_not_confused_with_other_source_or_entailment(self):
        source=dict(title='Results',text='Current revenue was 15 billion.')
        answer=Answer(status='answered',answer='15 billion [E1].',analysis='',limitations=[],
                      claims=[Claim(statement='15 billion',evidence_id='E1',quote='Current revenue was 15 billion.')])
        self.assertTrue(citation_checks(answer,{'E1':source})['all_claim_quotes_match'])
        self.assertFalse(citation_checks(answer,{'E2':source})['all_claim_quotes_match'])
        answer.claims[0].quote='Current revenue was 99 billion.'
        self.assertFalse(citation_checks(answer,{'E1':source})['all_claim_quotes_match'])


if __name__=='__main__':unittest.main()
