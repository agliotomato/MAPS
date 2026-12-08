"""Run actual production DB tools with bounded native generation on frozen retrieval."""
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

from scripts.verify_db_asof_handoff import ROOT,save,sha
import retrieval_time as rt


def run_case(case, frozen, output, runner):
    from chromadb.api.models.Collection import Collection
    from macro_agent.nodes import macro_analyst,geo_analyst
    from macro_agent.prompts import macro_prompt,geo_prompt
    from langchain_core.runnables import RunnableLambda
    from app.agent import steps,reporter
    import integration_tools as tools
    import httpx
    folder=output/case['id'];folder.mkdir()
    source=Path(json.loads((frozen/case['id']/'sources.json').read_text(encoding='utf8'))['tools_dir'])
    vectors=json.loads((ROOT/'outputs/db_rag_quality_20261023_v1/query_embeddings.json').read_text(encoding='utf8'))['vectors']
    original_query=Collection.query
    original_send=httpx.Client.send
    receipts=[];technical_calls=0;input_mismatches=[]

    def query(self,*args,**kwargs):
        texts=kwargs.pop('query_texts',None)
        if texts:kwargs['query_embeddings']=[vectors[text] for text in texts]
        return original_query(self,*args,**kwargs)

    def guarded_send(client,request,*args,**kwargs):
        if client is not runner.client._client or request.url.host!='api.openai.com' or request.url.path!='/v1/chat/completions':
            raise AssertionError('Only bounded prediction transport may send HTTP')
        return original_send(client,request,*args,**kwargs)

    def capture(name,payload,check=False):
        if check:
            expected=json.loads((source/(name+'.json')).read_text(encoding='utf8'))
            if rt.digest(payload)!=expected['payload_sha256']:
                input_mismatches.append(name)
                raise AssertionError('Frozen native retrieval input changed')
        save(folder/(name+'.json'),dict(kind='actual_production_model_input_mock_response' if runner.mock else 'actual_production_model_input_live_response',payload=payload,
             payload_sha256=rt.digest(payload),frozen_input_checked=check))

    def generate(name,messages,limit,fmt):
        request=dict(model=runner.settings['model_snapshot'],temperature=0,seed=runner.settings['seed'],
            max_tokens=limit,messages=messages,response_format=dict(type=fmt))
        with runner.lock:
            runner._append(dict(event='native_stage',case_id=case['id'],stage=name,request_sha256=rt.digest(request)))
            response=runner(request)
        receipts.append(dict(stage=name,request_sha256=rt.digest(request),response=response))
        save(folder/(name+'_response.json'),receipts[-1])
        if response.get('finish_reason')!='stop' or response.get('refusal') or not isinstance(response.get('content'),str):
            raise ValueError('Native generation incomplete')
        return response['content']

    def chain_response(name,payload,build,limit):
        capture(name,payload,True)
        def llm(prompt):
            messages=[dict(role='system' if m.type=='system' else 'user',content=m.content) for m in prompt.to_messages()]
            return generate(name,messages,limit,'json_object')
        return build(RunnableLambda(llm)).invoke(payload)

    def tech(system,user):
        nonlocal technical_calls
        technical_calls+=1;name='technology_input_'+str(technical_calls)
        capture(name,dict(system=system,user=user),technical_calls==1)
        return json.loads(generate(name,[dict(role='system',content=system),dict(role='user',content=user)],2048,'json_object'))

    def headline(system,user):
        name='technology_reporter_input';capture(name,dict(system=system,user=user))
        return generate(name,[dict(role='system',content=system),dict(role='user',content=user)],2048,'text')

    day=case['as_of'][:10];company={'005930':'삼성전자','000660':'SK하이닉스'}[case['company_code']]
    with ExitStack() as stack:
        stack.enter_context(patch.object(Collection,'query',query))
        stack.enter_context(patch.object(httpx.Client,'send',guarded_send))
        stack.enter_context(patch.object(macro_analyst,'_invoke_llm',lambda payload:chain_response('economy_macro_input',payload,macro_prompt.build_macro_only_chain,4096)))
        stack.enter_context(patch.object(geo_analyst,'_invoke_geo_llm',lambda payload:chain_response('economy_geo_input',payload,geo_prompt.build_geo_chain,3000)))
        stack.enter_context(patch.object(steps,'call_llm_json',tech))
        stack.enter_context(patch.object(reporter,'call_llm',headline))
        with rt.scope(day) as scope:
            values=dict(news=json.loads(tools.search_news_and_disclosures(company,news_count=3,as_of=day)),
                economy=json.loads(tools.analyze_macro_economy(company+' 반도체 금리 환율 전망',as_of=day)),
                market=json.loads(tools.analyze_market_technicals(False,case['company_code'],as_of=day)),
                technology=json.loads(tools.analyze_semiconductor_tech(company+' HBM',as_of=day)))
            save(folder/'retrieval_trace.json',scope['events'])
    for role,value in values.items():save(folder/(role+'_tool_output.json'),value)
    from benchmarks.db_abc import source_union
    expected=json.loads((frozen/case['id']/'sources.json').read_text(encoding='utf8'))
    identical=rt.digest(source_union(values))==expected['source_sha256']
    errors={k:v.get('analysis_status') for k,v in values.items() if v.get('analysis_status')=='error'}
    result=dict(case_id=case['id'],calls=len(receipts),statuses={k:v.get('analysis_status') for k,v in values.items()},
        identical_frozen_raw_sources=identical,errors=errors,generation_mocked=runner.mock,input_mismatches=input_mismatches,
        scope='Native production graphs/steps with recorded DB retrieval and frozen model/transport; generated summaries excluded from shared raw facts')
    save(folder/'validation.json',result)
    if input_mismatches or (not identical and not errors):raise AssertionError('Actual tools changed frozen inputs')
    return result
