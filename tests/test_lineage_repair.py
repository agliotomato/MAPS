import json
from copy import deepcopy
from pathlib import Path
import unittest

from domain_reasoning import (prepare, validate_analysis, bound_forecasts, normalize_forecasts,
                              arithmetic_effect, derive_effect_roles, finding_review_issues)

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT/'outputs/rag_lineage_live_probe_20261024_v1/live'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def final_fixture(case='2026-10-08_000660'):
    payload=read(LIVE/(case+'_final_payload.json'))
    record=read(LIVE/(case+'.json'))
    raw=json.loads(next(c for c in record['calls'] if c['phase']=='final')['response']['content'])
    return payload,raw


class LineageRepairTests(unittest.TestCase):
    def test_saved_english_conditions_survive_but_currency_and_assertions_do_not(self):
        for case, expected in [('2026-08-28_005930',3),('2026-10-08_005930',4)]:
            source=read(ROOT/'outputs/db_evaluation_plan_20261023_v1'/case/'sources.json')
            _,items,_=prepare(source['sources'],source['task'])
            record=read(LIVE/(case+'.json'))
            raw=json.loads(next(c for c in record['calls'] if c['phase']=='analysis_semiconductor')['response']['content'])
            withheld=[]
            kept=validate_analysis(raw,items,'semiconductor',source['sources'],source['task'],withheld=withheld)
            self.assertEqual(len(kept.findings),expected)
            self.assertFalse(any('condition' in reason for f in withheld for reason in f['issues']))
            if withheld:self.assertIn('Observed dates and amounts',withheld[0]['issues'][0])
            sample=deepcopy(raw);sample['findings']=sample['findings'][:1]
            for prose,accepted in [('If customer demand grows then revenue could improve.',True),
                                  ('IF customer demand grows, revenue could improve.',True),
                                  ('Customer demand will definitely grow.',False),
                                  ('If, revenue will rise.',False),
                                  ('If contract value reaches 200 billion dollars, revenue could improve.',False)]:
                sample['findings'][0]['impact_channel']=prose
                self.assertEqual(bool(validate_analysis(sample,items,'semiconductor',source['sources'],source['task'],withheld=[]).findings),accepted)

    def test_wrong_effect_reports_conflict_without_changing_return_or_citation(self):
        p,raw=final_fixture();before=deepcopy(raw)
        forecasts,errors=normalize_forecasts(raw,p)
        self.assertIsNone(forecasts.d7)
        for h in ('1','7','30'):
            self.assertIn('Numerical forecast requires supporting evidence',errors[h][0])
            self.assertIn('role_reason_effect_contradicts_forecast_role',errors[h][0])
            self.assertIn('context_news_directional_claim_in_final_prose',errors[h][0])
        self.assertEqual(raw,before)

    def test_schema_describes_both_trend_and_reversal_and_arithmetic_is_symmetric(self):
        p,raw=final_fixture()
        effect=raw['d7']['evidence_roles'][-1]
        for base_case,trend,reverse in [('2026-10-08_000660','down','up'),('2026-08-28_000660','up','down')]:
            q,_=final_fixture(base_case)
            key=next(k for k,b in q['basis'].items() if any(o['evidence_id'].endswith('MACD@0') for o in b['observations']))
            ids=[o['evidence_id'] for o in q['basis'][key]['observations'] if o['evidence_id'].endswith(('MACD@0','MACD_Signal@0'))]
            self.assertEqual(arithmetic_effect(q,key,ids,'trend_continuation'),trend)
            self.assertEqual(arithmetic_effect(q,key,ids,'reversal_risk'),reverse)
        schema=bound_forecasts(p).model_json_schema()
        found={}
        for definition in schema.get('$defs',{}).values():
            props=definition.get('properties',{})
            if props.get('basis_id',{}).get('const')==effect['basis_id']:
                found[props['interpretation']['const']]=props
        self.assertEqual(found['trend_continuation']['effect_direction']['const'],'down')
        self.assertIn('지속',found['trend_continuation']['reason']['description'])
        self.assertEqual(found['reversal_risk']['effect_direction']['const'],'up')
        self.assertIn('반전은 아직 관측되지 않았다',found['reversal_risk']['reason']['description'])
        for amount in (-1,1):
            row=derive_effect_roles(dict(evidence_roles=[deepcopy(effect)]),p,amount)
            self.assertEqual(row['evidence_roles'][0]['effect_direction'],'up')

    def test_explicitly_corrected_fixture_passes_but_context_news_cannot_supply_support(self):
        p,raw=final_fixture()
        # Synthetic regression, not a replacement for the stored model response.
        for row in raw.values():
            row['evidence_roles'][-1].update(interpretation='trend_continuation',effect_direction='down')
            row.update(rationale='MACD가 시그널보다 낮아 하락 모멘텀의 지속을 가정한다. 뉴스는 회사 관련 참고 관측으로만 남긴다.',
                priority_reason='MACD의 하락 모멘텀 지속 가정을 우선하며 반전 여부는 아직 관측되지 않았다.',
                opposition_review='뉴스의 사업 효과는 확인하지 못했으며 방향 근거가 아니다. MACD 상승 반전은 아직 관측되지 않았다.',
                counter_condition='MACD가 시그널을 상향 돌파하면 하락 가설이 약화될 수 있다.',
                magnitude_assumption='선택한 배수 -0.5는 보정되지 않은 미검증 판단이며 과거 표준편차를 단위로 사용한다.')
        forecasts,errors=normalize_forecasts(raw,p)
        self.assertFalse(errors)
        self.assertLess(forecasts.d7.expected_return_pct,0)
        bad=deepcopy(raw)
        bad['d7']['rationale']='HBM4E 생산 확대는 상승 요인으로 작용할 수 있다. MACD의 하락 지속을 우선한다.'
        self.assertIn('context_news_directional_claim_in_final_prose',normalize_forecasts(bad,p)[1]['7'][0])
        bad=deepcopy(raw)
        bad['d7']['evidence_roles'][0]['effect_direction']='up'
        self.assertIn('7',normalize_forecasts(bad,p)[1])

    def test_previously_accepted_model_rows_are_not_changed(self):
        for case in ('2026-08-28_000660','2026-10-08_005930'):
            old=read(LIVE/(case+'.json'))['report']['forecasts']
            p,_=final_fixture(case)
            from domain_reasoning import validate_forecasts
            self.assertEqual(validate_forecasts(old,p).model_dump(),old)

    def test_saved_economy_fx_paraphrases_do_not_bypass_existing_channel_rule(self):
        for case in ('2026-08-28_005930','2026-08-28_000660','2026-10-08_005930','2026-10-08_000660'):
            payload,_=final_fixture(case)
            finding=payload['basis']['economy:1']
            self.assertIn('fx_decrease_export_competitiveness_channel_unjustified',
                          finding_review_issues('economy',finding,finding['observations']))
        good=deepcopy(finding)
        good['impact_channel']='환율이 하락하면 달러 매출의 원화 환산액이 줄어들 수 있으나 순노출과 헤지에 따라 순효과는 달라질 수 있다.'
        self.assertNotIn('fx_decrease_export_competitiveness_channel_unjustified',
                         finding_review_issues('economy',good,good['observations']))
        good['impact_channel']='환율이 하락하면 비용과 환산액이 달라질 수 있으나, 수출 경쟁력에 긍정적인 영향을 준다고 단정할 수 없다.'
        self.assertNotIn('fx_decrease_export_competitiveness_channel_unjustified',
                         finding_review_issues('economy',good,good['observations']))


if __name__=='__main__':
    unittest.main()
