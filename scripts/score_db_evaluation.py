"""Price-only baselines, then post-freeze scoring for the explicit 54-case cohort."""
import argparse
from collections import Counter
from copy import deepcopy
import csv
from datetime import date
from decimal import Decimal
import json
import math
from pathlib import Path
import time

from scripts.run_db_evaluation import ROOT,read,save,ref,checked
from benchmarks import final80 as f,score_forecasts as sf,arima
from domain_reasoning import prepare


def baselines(plan,output):
    output.mkdir(parents=True,exist_ok=False);cases=read(plan/'candidate_manifest.json')['cases']
    sessions=read(plan/'calendar.json')['sessions'];results=[]
    for case in cases:
        with checked(case['canonical_price_input']).open(encoding='utf-8-sig',newline='') as handle:
            rows=[r for r in csv.DictReader(handle) if r['AssetCode']==case['company_code']]
        rows=sorted(rows,key=lambda r:r['Date'])[-252:]
        assert len(rows)==252 and all(r['Date']<case['as_of'][:10] for r in rows)
        assert [r['Date'] for r in rows]==[s for s in sessions if s<case['as_of'][:10]][-252:]
        closes=[float(r['Close']) for r in rows]
        context=dict(closes=closes,base_close=closes[-1],base_session=rows[-1]['Date'],analysis_date=date.fromisoformat(case['as_of'][:10]),
            future_sessions=[s for s in sessions if s>rows[-1]['Date']],coverage_end=date.fromisoformat(sessions[-1]))
        for condition in f.BASELINES:
            result=dict(case_id=case['id'],condition=condition,original_input_sha256=case['input_sha256'],failure=None,predictions={},calls=[],forecasts={})
            started=time.perf_counter();audit={};fitted=None
            if condition=='arima':
                audit=dict(training=dict(n=252,first=rows[0]['Date'],last=rows[-1]['Date']),candidates=[],policy=arima.POLICY)
                try:fitted=arima.fit(context,audit)
                except Exception as exc:result['failure']=type(exc).__name__
                result['arima_audit']=audit
            for h in sf.HORIZONS:
                if condition=='arima':
                    try:
                        if fitted is None:raise ValueError('No valid ARIMA fit')
                        prediction,forecast=arima.forecast_row(fitted,arima.target(context,int(h)))
                        prediction['expected_return_pct']=100*prediction['expected_return'];result['forecasts'][h]=forecast
                    except Exception:prediction=dict(prediction='INVALID',reason='generation_failed')
                else:
                    direction='UP' if condition=='always_up' or (condition=='momentum_20' and closes[-1]>closes[-21]) else 'NON_UP'
                    prediction=dict(prediction=direction,reason='valid',expected_return_pct=0 if condition=='hold_price' else None)
                result['predictions'][h]=prediction
            result['elapsed_seconds']=time.perf_counter()-started;results.append(result)
        print('BASELINES',case['id'],flush=True)
    save(output/'predictions.json',results)
    save(output/'validation.json',dict(cases=54,workflows=len(results),model_calls=0,new_cost_usd='0',gold_labels_loaded=False,
        manifest=ref(plan/'candidate_manifest.json'),predictions=ref(output/'predictions.json')))


def initial(record,source):
    result=dict(case_id=record['case_id'],condition=record['condition'],predictions={})
    finals=[c for c in record.get('calls',[]) if c['phase']=='final']
    context=record.get('report',{}).get('context') if record.get('report') else prepare(source['sources'],source['task'])[0]
    raw={}
    if len(finals)==1:
        reply=finals[0].get('response') or {}
        if reply.get('finish_reason')=='stop' and not reply.get('refusal'):
            try:raw=json.loads(reply['content'])
            except (ValueError,KeyError,TypeError):pass
    for h in sf.HORIZONS:
        try:
            multiple=raw['d'+h]['scale_multiple']
            if multiple is None:row=dict(prediction='INVALID',reason='abstained',expected_return_pct=None)
            else:
                scale=context['magnitude_reference'][h]['std_return_pct']
                assert type(multiple) in (int,float) and math.isfinite(multiple) and scale>0
                number=round(multiple*scale,4);assert math.isfinite(number) and number>=-100
                row=dict(prediction='UP' if number>0 else 'NON_UP',reason='valid',expected_return_pct=number)
        except (KeyError,TypeError,ValueError,AssertionError):row=dict(prediction='INVALID',reason='generation_or_validation_failed')
        result['predictions'][h]=row
    return result


def magnitude_metrics(condition,golds_pct,rows):
    # Direction-only baselines have no numerical forecast; do not invent zero returns.
    if condition in ('always_up','momentum_20'):
        if any(r.get('expected_return_pct') is not None for r in rows):
            raise ValueError('Direction-only baseline unexpectedly carries a numerical return')
        sf.metrics(['UP' if x>0 else 'NON_UP' for x in golds_pct],rows)
        return dict(status='not_applicable',n=len(rows),numeric_n=0,numeric_coverage=0,
            mae_percentage_points=None,rmse_percentage_points=None,
            error_scope='Direction-only baseline; numerical return not predicted')
    return dict(status='measured',**sf.return_metrics(golds_pct,rows))


def score(plan,run,baseline,output):
    complete=read(run/'generation_complete.json')
    assert complete['generation_frozen'] and complete['all_primary_and_role_workflows_executed'] and not complete['mock']
    for item in complete['files']:checked(item)
    checked(complete['transport'])
    runplan=read(run/'plan.json');assert checked(runplan['manifest'])==plan/'candidate_manifest.json'
    cases=read(plan/'candidate_manifest.json')['cases'];protocol=read(plan/'protocol.json');regimes=read(plan/'regimes.json')
    golds=read(checked(runplan['gold']));binding=read(checked(runplan['binding']))
    assert binding['complete_RAG_input_binding'] and not binding['auxiliary_action_review_pending']
    labels={r['case_id']:r for r in golds['cases']};assert set(labels)=={c['id'] for c in cases}
    records=read(run/'predictions.json')+read(baseline/'predictions.json')
    assert read(baseline/'validation.json')['manifest']==ref(plan/'candidate_manifest.json')
    index={(r['case_id'],r['condition']):r for r in records}
    assert len(records)==len(index)==54*11
    assert set(index)=={(c['id'],v) for c in cases for v in f.CONDITIONS}
    for c in cases:
        for condition in f.CONDITIONS:assert index[c['id'],condition]['original_input_sha256']==c['input_sha256']
    initial_index={}
    for case in cases:
        source=read(checked(case['source']))
        for condition in f.CONDITIONS:
            record=index[case['id'],condition]
            initial_index[case['id'],condition]=initial(record,source) if condition not in f.BASELINES else record
    available={h:[c for c in cases if labels[c['id']]['horizons'][h]['status']=='prepared_not_released'] for h in sf.HORIZONS}
    assert len(available['7'])==54
    def layer(idx):
        output={}
        for condition in f.CONDITIONS:
            output[condition]={}
            for h,selected in available.items():
                rows=[idx[c['id'],condition]['predictions'][h] for c in selected]
                targets=[labels[c['id']]['horizons'][h] for c in selected]
                output[condition][h]=dict(direction=sf.metrics([t['direction'] for t in targets],rows),
                    magnitude=magnitude_metrics(condition,[float(t['price_return_pct']) for t in targets],rows),
                    cohort_n=54,labels_available=len(selected),labels_unavailable=54-len(selected))
        return output
    final=layer(index);first=layer(initial_index)
    dates=sorted({c['as_of'][:10] for c in cases});assert len(dates)==27
    groups=[]
    for day in dates:
        selected=sorted((c for c in cases if c['as_of'][:10]==day),key=lambda c:c['company_code'])
        assert [c['company_code'] for c in selected]==['000660','005930']
        groups.append([(labels[c['id']]['horizons']['7']['direction'],{v:index[c['id'],v]['predictions']['7'] for v in abc_conditions()}) for c in selected])
    contrasts=['specialist_panel-single_llm','specialist_panel-generic_panel']
    blocks={str(b):sf.paired_bootstrap(groups,b,10000,20261022,contrasts) for b in (4,2,6)}
    decisions={p:sf.superiority_decision({m:blocks['4']['contrasts'][p][m]['observed'] for m in sf.PAIRED_METRICS},
        {b:values['contrasts'][p]['mcc_all']['ci_975'] for b,values in blocks.items()}) for p in contrasts}
    def delta(left,right):return {m:left[m]-right[m] if left[m] is not None and right[m] is not None else None for m in sf.PAIRED_METRICS}
    roles={}
    for condition,role in f.HYBRIDS.items():
        transitions=Counter()
        for c in cases:
            old=index[c['id'],condition]['predictions']['7'];new=index[c['id'],'specialist_panel']['predictions']['7'];gold=labels[c['id']]['horizons']['7']['direction']
            ov=old['reason']=='valid';nv=new['reason']=='valid';oc=old['prediction']==gold;nc=new['prediction']==gold
            for key,value in dict(wrong_to_right=ov and not oc and nc,right_to_wrong=oc and nv and not nc,direction_changed=ov and nv and old['prediction']!=new['prediction'],
                abstention_changed=(old['reason']=='abstained')!=(new['reason']=='abstained'),invalid_to_correct=not ov and nc,correct_to_invalid=oc and not nv).items():transitions[key]+=int(value)
        roles[role]=dict(n=54,delta=delta(final['specialist_panel']['7']['direction'],final[condition]['7']['direction']),transitions=dict(transitions))
    breakdown={}
    for field,values in (('volatility',('high','low','unknown')),('event',('yes','no','unknown'))):
        breakdown[field]={}
        for value in values:
            selected=[c for c in cases if regimes[c['id']][field]['group']==value];nd=len({c['as_of'][:10] for c in selected})
            record=dict(n=len(selected),dates=nd,scores_suppressed=value=='unknown' or len(selected)<15 or nd<8)
            if not record['scores_suppressed']:
                scores={v:sf.metrics([labels[c['id']]['horizons']['7']['direction'] for c in selected],[index[c['id'],v]['predictions']['7'] for c in selected]) for v in abc_conditions()}
                record['contrasts']={f'specialist_panel-{v}':delta(scores['specialist_panel'],scores[v]) for v in ('single_llm','generic_panel')}
            breakdown[field][value]=record
    costs={v:dict(calls=sum(len(r.get('calls',[])) for r in records if r['condition']==v),
        experiment_incremental_usd=str(sum(Decimal(r.get('incremental_cost_usd','0')) for r in records if r['condition']==v)),
        elapsed_seconds=sum(r.get('elapsed_seconds',0) for r in records if r['condition']==v)) for v in f.CONDITIONS}
    summary=read(run/'summary.json')
    total_llm=sum(Decimal(r['experiment_incremental_usd']) for r in costs.values())
    common=Decimal(summary['known_usage_cost_usd'])-total_llm
    def uncached(reply):
        usage=reply.get('usage') or {}
        return (Decimal(usage.get('prompt_tokens',0))*Decimal('2.50')+Decimal(usage.get('completion_tokens',0))*Decimal('10'))/1000000
    native_replies=[read(p)['response'] for p in (run/'native').glob('*/*_response.json')]
    assert sum(Decimal(r['transport']['cost_usd']) for r in native_replies)==common
    native_uncached=sum(uncached(r) for r in native_replies)
    for condition in (*abc_conditions(),*f.HYBRIDS):
        selected=[r for r in records if r['condition']==condition]
        standalone=native_uncached+sum(uncached(call.get('response') or {}) for r in selected for call in r.get('calls',[]))
        if condition in f.HYBRIDS:
            role=f.HYBRIDS[condition]
            for case in cases:
                for parent in ('generic_panel','specialist_panel'):
                    for call in index[case['id'],parent].get('calls',[]):
                        if call['phase'].startswith('analysis_') and ((parent=='generic_panel')==(call['phase']=='analysis_'+role)):
                            standalone+=uncached(call.get('response') or {})
        costs[condition]['standalone_uncached_observed_token_estimate_usd']=str(standalone)
        costs[condition]['standalone_cost_basis']='Observed usage, full input rate, one common native collection per case; hypothetical separate execution, not extra charged calls'
    result=dict(cohort_cases=54,dates=27,primary_horizon=7,final=final,initial_numeric=first,blocks=blocks,decisions=decisions,
        exploratory=dict(roles=roles,regimes=breakdown),costs=costs,common_native_cost_usd=str(common),ledger=summary,
        scope=protocol['claim_scope'],limitations=['Prior outcome/source exposure; no untouched holdout','Historical document versions not certified',
            'News descriptions/structured disclosures are not full text','Technical retrieval is PostgreSQL lexical; economics uses cached actual query embeddings in Chroma',
            'Common native tool analysis is not a C-only advantage','Exploratory roles/regimes; no explanation-quality superiority claim'])
    output.mkdir(parents=True,exist_ok=False);save(output/'comparison.json',result)
    save(output/'validation.json',dict(status='complete_actual_DB_cohort_scored',all_predictions_before_gold=True,
        expected_workflows=594,observed_workflows=len(records),label_availability={h:len(v) for h,v in available.items()},
        generation=ref(run/'generation_complete.json'),gold=runplan['gold'],baselines=ref(baseline/'predictions.json'),comparison=ref(output/'comparison.json')))
    export(result,output)
    print('COMPLETE: actual DB cohort54, all A/B/C +4 role conditions, baselines, paired block intervals and reports',flush=True)


def abc_conditions():return ('single_llm','generic_panel','specialist_panel')


def export(result,output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    names=dict(single_llm='A Single',generic_panel='B Generic',specialist_panel='C MAPS',always_up='Always UP',hold_price='Always NON-UP',momentum_20='20-day momentum',arima='ARIMA')
    def num(v,d=3):return 'NA' if v is None else f'{v:.{d}f}'
    table=[]
    for v in (*abc_conditions(),*f.BASELINES):
        m=result['final'][v]['7']['direction'];table.append([names[v],num(m['mcc_all']),f"{m['correct_n']}/54",num(100*m['coverage'],1)])
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11})
    fig,ax=plt.subplots(figsize=(9,4));ax.axis('off');ax.set_title('Actual DB/RAG | 54 cases, 27 paired dates | 7 calendar days',pad=20)
    t=ax.table(cellText=table,colLabels=['Condition','MCC','Correct / all','Coverage %'],loc='center',cellLoc='center');t.auto_set_font_size(False);t.set_fontsize(11);t.scale(1,1.7)
    fig.tight_layout();fig.savefig(output/'01_performance.png',dpi=180);plt.close(fig)
    roles=result['exploratory']['roles'];fig,ax=plt.subplots(figsize=(8,4))
    keys=list(roles);values=[roles[k]['delta']['mcc_all'] for k in keys]
    ax.barh(keys,[float('nan') if v is None else v for v in values]);ax.axvline(0,color='gray');ax.invert_yaxis();ax.set_xlabel('MCC(C) minus MCC(one role generalized)');ax.set_title('Role specialization | exploratory')
    for i,v in enumerate(values):ax.annotate(num(v),(0 if v is None else v,i),xytext=(5,0),textcoords='offset points',va='center')
    ax.margins(x=.3);fig.tight_layout();fig.savefig(output/'02_roles.png',dpi=180);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,5));labels=[];values=[];notes=[]
    for field,groups in result['exploratory']['regimes'].items():
        for value,row in groups.items():
            labels.append(field+': '+value);values.append(None if row['scores_suppressed'] else row['contrasts']['specialist_panel-generic_panel']['mcc_all'])
            notes.append(f"n={row['n']}, dates={row['dates']}"+(' (not scored)' if row['scores_suppressed'] else ''))
    ax.barh(range(len(labels)),[float('nan') if v is None else v for v in values]);ax.set_yticks(range(len(labels)),labels);ax.set_ylim(len(labels)-.5,-.5);ax.axvline(0,color='gray')
    for i,(v,note) in enumerate(zip(values,notes)):ax.annotate(num(v)+' | '+note,(0 if v is None else v,i),xytext=(5,0),textcoords='offset points',va='center',fontsize=9)
    ax.set_xlabel('MCC(C) minus MCC(B)');ax.set_title('Market context | exploratory; missing event coverage is unknown');ax.margins(x=.5)
    fig.tight_layout();fig.savefig(output/'03_regimes.png',dpi=180);plt.close(fig)
    lines=['# 실제 DB/RAG 기반 54사례 평가 결과','',
        '삼성전자·SK하이닉스 × 27날짜(2026-08-28~10-08). 기준 09:00 KST 이전 정보와 직전 거래일 KRX 정규장 종가를 사용했다. 7달력일 뒤(휴장이면 다음 거래일)의 상승/비상승을 예측한다. 기존 80건과 별도 평가다.','',
        '| 조건 | 7일 MCC | 전체 정답 | 수용률 % |','|---|---:|---:|---:|',*['| '+' | '.join(row)+' |' for row in table],'',
        '실패·판단 유보도 주평가 분모 54에 포함했다. MCC 정의 불가는 NA이며 0으로 대체하지 않았다. 1일 정답 54개, 30일 정답은 확보된 사례 수와 누락 수를 comparison.json에 함께 기록했다.','',
        '## 주 비교와 통계','']
    for pair,decision in result['decisions'].items():
        row=result['blocks']['4']['contrasts'][pair]['mcc_all']
        lines.append(f"- {pair}: 관측 차이 {num(row['observed'])}, 주 블록4의 97.5% 신뢰구간 {row['ci_975']}. 모든 블록2/4/6에서 통계 우위: {decision['statistical_superiority']}; 프로젝트 실용 개선 요건 충족: {decision['better_overall_in_cohort']}.")
    lines+=['','## 실행·비용·한계','',f"실제 호출 {result['ledger']['actual_api_calls']}회, 이번 사용량 기반 비용 ${result['ledger']['known_usage_cost_usd']}, 기존 포함 누적 ${result['ledger']['accounted_usd']}. 미확정 예약 ${result['ledger']['unknown_reserved_usd']}. 공통 내부 에이전트 비용 ${result['common_native_cost_usd']}는 A/B/C별 비용과 분리했다. 실제 청구서 대조는 아니다.",'',
        '검색은 실제 DB에서 수행했고 문서/원문 해시와 실제 모델 요청을 보존했다. A는 전체 자료 단일 분석, B/C는 뉴스·공시/경제/시장/반도체 기술의 동일 분할을 사용하며 C만 분야 전문 지시를 적용한다. 네 역할 기여는 한 역할의 분석만 B 분석으로 교체한 탐색 비교다.','',
        '이 평가의 비교 범위는 공통 수집 이후 실제 운영 분석 코어의 전문화 효과다. 내부 경제·기술 모델의 공통 분석도 실행·기록했지만 이를 C만의 추가 원자료로 쓰지 않았다. 대화형 도구 선택 전체나 RAG 유무의 인과 효과를 검증한 것은 아니다.','',
        '이전 평가/과거 가격 노출과 후수집 자료 판본 한계가 있다. 뉴스 원문·공개시각 미상 경제지표·최근 수급·기술 자료의 누락은 유지했다. 이벤트 검색이 불완전한 경우 ‘없음’ 대신 미상으로 분류했다. 독립 사람 검수 및 설명 품질 우위는 주장하지 않는다.','',
        '![전체 비교](01_performance.png)','','![역할 기여](02_roles.png)','','![상황별 비교](03_regimes.png)','']
    (output/'REPORT.md').write_text('\n'.join(lines),encoding='utf8')


if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    b=sub.add_parser('baselines');b.add_argument('--plan',type=Path,required=True);b.add_argument('--output',type=Path,required=True)
    s=sub.add_parser('score')
    for arg in ('plan','run','baseline','output'):s.add_argument('--'+arg,type=Path,required=True)
    args=p.parse_args()
    if args.command=='baselines':baselines(args.plan.resolve(),args.output.resolve())
    else:score(args.plan.resolve(),args.run.resolve(),args.baseline.resolve(),args.output.resolve())
