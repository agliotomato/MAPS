"""Actual DB graphs and native prompt builders through mock bounded SDK transport."""
import json
import logging
import os
from pathlib import Path
import shutil
from dotenv import dotenv_values
import httpx
from scripts.verify_db_asof_handoff import ROOT,save,sha
os.environ.update({k:v for k,v in dotenv_values(ROOT.parent/'All_Agent/.env').items() if v is not None})
from scripts.db_native_agents import run_case
from benchmarks.db_abc import source_union
from benchmarks.db_transport import DBRunner
from retrieval_time import digest
import price_reference


def run(output):
    output.mkdir(parents=True,exist_ok=False)
    values=dotenv_values(ROOT.parent/'All_Agent/.env');os.environ.update({k:v for k,v in values.items() if v is not None})
    os.environ.update(OPENAI_API_KEY='mock-no-network',ANONYMIZED_TELEMETRY='False',PGOPTIONS='-c default_transaction_read_only=on',
        NEWS_DB_PATH=str(ROOT.parent/'All_Agent/news_data.db'))
    chroma=Path(values['CHROMA_PERSIST_DIR']);chroma=chroma if chroma.is_absolute() else ROOT.parent/'All_Agent'/chroma
    shutil.copytree(chroma,output/'chroma_snapshot');os.environ['CHROMA_PERSIST_DIR']=str(output/'chroma_snapshot')
    logging.disable(logging.CRITICAL)
    protocol=json.loads((ROOT/'outputs/db_abc_preparation_20261023_v4/protocol.json').read_text(encoding='utf8'))
    protocol['native_agent_formats_enabled']=True;save(output/'protocol.json',protocol)
    active={}
    def handler(request):
        phase=active['stage']
        value={'economy_macro_input':dict(is_my_domain=True,macro_analysis=dict(phase='UNKNOWN',key_data_points={}),overall_risk_level=None,confidence_score=0,summary='MOCK',data_sources=[],key_signals=[]),
            'economy_geo_input':dict(overall_geo_risk='UNKNOWN',risk_events=[],watchlist=[]),
            'technology_input_1':dict(innovation_score=1,trl=1,reproducibility='low',prior_art_exists=False,key_claims=[],summary='MOCK'),
            'technology_input_2':dict(beneficiaries=[dict(company=active['company'],code=active['code'],reason='MOCK')],threats=[],ripple_effects=[],competitive_summary='MOCK'),
            'technology_input_3':dict(p_realization=0,p_benefit=0,impact_magnitude='small',time_horizon='short',ev_score='low',rationale='MOCK'),
            'technology_reporter_input':'MOCK'}[phase]
        return httpx.Response(200,json=dict(model='gpt-4o-2024-08-06',service_tier='default',
            choices=[dict(index=0,finish_reason='stop',message=dict(content=value if isinstance(value,str) else json.dumps(value)))],
            usage=dict(prompt_tokens=100,completion_tokens=10,total_tokens=110,prompt_tokens_details=dict(cached_tokens=0))))
    runner=DBRunner(output/'transport',max_requests=12,max_cost_usd='200',opening_accounted_usd='92.09395806',
        mock_handler=handler,protocol_path=output/'protocol.json')
    original_append=runner._append
    def append(event):
        if event['event']=='native_stage':active['stage']=event['stage']
        original_append(event)
    runner._append=append
    (output/'native').mkdir();results=[]
    reference=ROOT/'outputs/krx_price_alignment_20261023_v1/official_reference.csv'
    try:
        with price_reference.use(reference,sha(reference)):
            for code,company in (('005930','삼성전자'),('000660','SK하이닉스')):
                cid='2026-08-28_'+code;source=ROOT/'outputs/db_cohort_tools_20261023_v1'/cid
                tools={r:json.loads((source/(r+'_tool_output.json')).read_text(encoding='utf8')) for r in ('news','economy','market','technology')}
                sources=source_union(tools);save(output/cid/'sources.json',dict(tools_dir=str(source),sources=sources,source_sha256=digest(sources)))
                active.update(code=code,company=company)
                result=run_case(dict(id=cid,as_of='2026-08-28T09:00:00+09:00',company_code=code),output,output/'native',runner)
                assert result['identical_frozen_raw_sources'] and not result['errors'] and result['calls']==6,result
                results.append(result);print('PASS native adapter',cid,flush=True)
    finally:runner.close()
    save(output/'validation.json',dict(status='passed',cases=results,actual_model_calls=0,mock_requests=runner.sent,new_cost_usd='0',
        controller_sha256=sha(Path(__file__)),adapter_sha256=sha(ROOT/'scripts/db_native_agents.py')))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);run(p.parse_args().output.resolve())
