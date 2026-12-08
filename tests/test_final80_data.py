"""Focused collection-boundary regressions; no model calls or outcome scoring."""
import json
from pathlib import Path
import unittest

from benchmarks import contribution as c
from evidence_time import publication_bounds,publication_before_cutoff
from scripts.audit_final80_exposure import histories
from scripts.prepare_final80_documents import extract
from scripts.collect_final80_kind import items
from scripts.prepare_historical_development import ROOT,read


class Final80DataTests(unittest.TestCase):
    def test_exposure_requires_actual_price_rows_and_emits_no_values(self):
        payload={'price_history':[{'source_id':'market:price:005930','rows':[
            {'Date':'2026-06-22','AssetCode':'005930','Close':987654},
            {'Date':'2026-06-23','AssetCode':'005930','forecast':'not a price row'}]}]}
        result=list(histories({'messages':[{'content':json.dumps(payload)}]}))
        self.assertEqual(result[0]['dates'],['2026-06-22'])
        self.assertNotIn('987654',json.dumps(result));self.assertNotIn('Close',json.dumps(result))

    def test_article_excludes_later_related_content_and_ai_summary(self):
        raw=('<main><div class="single_top_box">AI Summary: later facts</div>'
             '<div class="single_contents">'+'Original technical evidence. '*20+
             '</div><aside>Future stock outcome</aside></main>').encode()
        text,_=extract(raw,'samsung_test')
        self.assertIn('Original technical evidence',text)
        self.assertNotIn('later facts',text);self.assertNotIn('Future stock outcome',text)
        with self.assertRaises(ValueError):extract(b'<main>Missing body</main>','samsung_test')

    def test_kind_inventory_count_and_timestamp_not_price_grid(self):
        raw='''<p>전체 1건</p><table><tbody><tr><td>2026-07-15 08:20</td><td>
        <a onclick="openDisclsViewer('20260715000045','')" title="발행결과">발행결과</a>
        </td></tr></tbody></table>'''.encode()
        count,rows=items(raw)
        self.assertEqual(count,len(rows));self.assertEqual(rows[0]['published_at'],'2026-07-15 08:20')
        with self.assertRaises(ValueError):items(b'')

    def test_current_document_plan_cutoffs_and_identity(self):
        root=ROOT/'outputs/final80_documents_20261022_v3'
        registry={r['id']:r for r in read(root/'source_registry.json')['documents']}
        plans=read(root/'document_plan_80.json')['cases']
        self.assertEqual(len(plans),80);self.assertEqual(len({p['id'] for p in plans}),80)
        self.assertNotIn('samsung_hbm4e',registry)  # duplicate UK republication omitted
        for plan in plans:
            self.assertEqual(len(plan['source_ids']),len(set(plan['source_ids'])))
            for ident in plan['source_ids']:
                row=registry[ident];source=row['source']
                self.assertIn(row['company_code'],(None,plan['company_code']))
                lo,hi=publication_bounds(source['available_at'],source['precision'],source['publication_timezone'])
                self.assertTrue(publication_before_cutoff(lo,hi,c.timestamp(plan['as_of'])),(plan['id'],ident))
            self.assertNotEqual(plan['event']['group'],'no')  # incomplete search cannot assert absence
            self.assertTrue({e['source_id'] for e in plan['events']}<=set(plan['source_ids']))


if __name__=='__main__':unittest.main()
