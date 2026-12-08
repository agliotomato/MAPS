import asyncio
import copy
import unittest

from benchmarks.db_abc import mock_response
from domain_reasoning import run_pipeline, prepare, raw_forecast_basis
from scripts.compare_common_facts import eligible, facts_for, read, REGISTRY, source
from test_domain_reasoning import sources, TASK


class CommonFactsTests(unittest.TestCase):
    def test_unselected_facts_survive_and_final_schema_matches(self):
        captured={}
        rows=sources();original=copy.deepcopy(rows)
        for condition in ('single_llm','specialist_panel'):
            async def ask(phase, system, payload, response_type):
                if phase=='final':
                    captured[condition]=(system,payload,response_type.model_json_schema())
                return mock_response({'response_format':{'json_schema':{'name':phase}}})
            asyncio.run(run_pipeline(rows,TASK,ask,condition=condition,shared_facts=True,semantic_repair=False))
        one,multi=captured['single_llm'],captured['specialist_panel']
        self.assertEqual(one[0],multi[0]);self.assertEqual(one[2],multi[2])
        self.assertEqual(one[1]['basis'],multi[1]['basis'])
        self.assertEqual(one[1]['basis'],raw_forecast_basis(prepare(rows,TASK)[1]))
        self.assertEqual(one[1]['analyst_notes'],[])
        self.assertEqual(len(multi[1]['analyst_notes']),4)
        self.assertTrue(all(not r['analysis']['findings'] for r in multi[1]['analyst_notes']))
        self.assertEqual(rows,original)

    def test_cutoff_and_unit_conversion(self):
        docs={d['id']:d for d in read(REGISTRY)['documents']}
        doc=docs['hynix_q2'];case=dict(company_code='000660',as_of='2026-08-05T09:00:00+09:00')
        self.assertTrue(eligible(doc,case))
        self.assertFalse(eligible(doc,dict(case,as_of='2026-07-29T09:00:00+09:00')))
        self.assertFalse(eligible(doc,dict(case,as_of='2026-08-04T09:00:00+09:00')))
        self.assertFalse(eligible(doc,dict(case,company_code='005930')))
        revenue=facts_for(doc)[0]
        self.assertEqual(revenue['value_100m_krw'],'793187.0000')
        self.assertEqual(revenue['value_krw'],'79318700000000.0000')
        self.assertIn('79.3187',revenue['source_quote'])

    def test_all_normalized_earnings_reach_forecaster(self):
        docs={d['id']:d for d in read(REGISTRY)['documents']}
        for key in ('samsung_q2','hynix_q2'):
            d=docs[key]
            rows=[source(d,f['text'],f':metric:{i}') for i,f in enumerate(facts_for(d))]
            _,items,_=prepare(rows,d['company_code']+' 기준일: 2026-09-18, 1/7/30달력일')
            self.assertEqual({r['id'] for r in rows},{i['source_id'] for i in items.values()})


if __name__=='__main__':unittest.main()
