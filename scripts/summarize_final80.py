"""Export the three planned figures from frozen scores; never alter or rerun forecasts."""
import argparse
from pathlib import Path
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from benchmarks import final80 as f
from scripts.prepare_historical_development import read, save
from scripts.run_final80 import ref, checked


NAMES={'single_llm':'A Single','generic_panel':'B Generic multi','specialist_panel':'C MAPS',
    'always_up':'Always up','hold_price':'Always non-up','momentum_20':'20-day momentum','arima':'ARIMA'}
ROLES={'news':'News','economy':'Economy','market':'Market','semiconductor':'Technology'}


def number(x,digits=3):
    return 'NA' if x is None else f'{x:.{digits}f}'


def export(run_dir,output):
    complete=read(run_dir/'generation_complete.json')
    if complete['mock'] or not complete['generation_frozen']:
        raise ValueError('Actual frozen predictions required')
    for source in complete['files']:checked(source)
    scores=read(run_dir/'scores.json');plan=read(run_dir/'plan.json');summary=read(run_dir/'summary.json')
    manifest=read(checked(plan['input_manifest']))
    assert len(manifest['cases'])==80 and all(scores['final'][v]['7']['direction']['n']==80 for v in f.CONDITIONS)
    output.mkdir(parents=True,exist_ok=False)
    main=(*f.PRIMARY,*f.BASELINES)
    table=[]
    for condition in main:
        final=scores['final'][condition]['7'];direction=final['direction'];magnitude=final['magnitude']
        table.append([NAMES[condition],number(direction['mcc_all']),
            number(100*direction['accuracy_all'],1),number(100*direction['coverage'],1),
            number(magnitude['mae_percentage_points'],2),str(magnitude['numeric_n']) if magnitude['numeric_n'] is not None else 'N/A'])
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False})
    figures=[]
    def finish(fig,name):
        for suffix in ('png','svg'):fig.savefig(output/(name+'.'+suffix),dpi=180,bbox_inches='tight',facecolor='white')
        plt.close(fig);figures.append(ref(output/(name+'.png')))
    fig,ax=plt.subplots(figsize=(11.8,4.8));ax.axis('off')
    ax.set_title('Final 7-day predictions | 80 cases, 40 paired dates',loc='left',pad=22,fontweight='bold')
    chart=ax.table(cellText=table,colLabels=['Condition','MCC','Accuracy %','Coverage %','MAE pp','MAE n'],
        cellLoc='center',colWidths=[.29,.12,.16,.17,.14,.12],loc='center')
    chart.auto_set_font_size(False);chart.set_fontsize(11);chart.scale(1,1.8)
    for (row,col),cell in chart.get_celld().items():
        cell.set_edgecolor('#d5dee5')
        if row==0:cell.set_facecolor('#17374c');cell.set_text_props(color='white',weight='bold')
        elif row==3:cell.set_facecolor('#dceef2')
    fig.text(.06,.01,'Failures/abstentions remain in N=80. NA is undefined, never zero. Prior price exposure; historical document vintages unverified.',fontsize=9)
    finish(fig,'01_overall_performance')
    fig,ax=plt.subplots(figsize=(9.5,4.8))
    rows=scores['exploratory']['roles'];keys=list(ROLES)
    values=[rows[k]['delta']['mcc_all'] for k in keys]
    ax.barh([ROLES[k] for k in keys],[float('nan') if v is None else v for v in values],
        color=['#218695' if v is not None and v>=0 else '#bf665d' for v in values])
    ax.axvline(0,color='#6b7782',linewidth=1);ax.invert_yaxis()
    ax.set_xlabel('MCC(C MAPS) minus MCC(one role generalized)')
    ax.set_title('Role specialization contribution | exploratory',loc='left',fontweight='bold',pad=15)
    for i,v in enumerate(values):
        ax.annotate(number(v),xy=(0 if v is None else v,i),xytext=(6 if v is None or v>=0 else -6,0),
            textcoords='offset points',ha='left' if v is None or v>=0 else 'right',va='center')
    ax.margins(x=.25);fig.subplots_adjust(bottom=.22)
    fig.text(.08,.03,'Same sources and four roles retained; one B analysis replaces its C counterpart. No confirmatory role ranking.',fontsize=9)
    finish(fig,'02_role_contribution')
    fig,ax=plt.subplots(figsize=(10.5,5.8))
    entries=[('volatility','high','High volatility'),('volatility','low','Low volatility'),
        ('event','yes','Event observed'),('event','no','No event confirmed'),('event','unknown','Event unknown')]
    labels=[];values=[];suppressed=[]
    for field,group,name in entries:
        row=scores['exploratory']['regimes'][field][group]
        labels.append(f"{name}\nN={row['n']}, dates={row['dates']}")
        v=None if row['scores_suppressed'] else row['contrasts']['specialist_panel-generic_panel']['mcc_all']
        values.append(float('nan') if v is None else v);suppressed.append(row['scores_suppressed'])
    ax.barh(labels,values,color='#218695');ax.axvline(0,color='#6b7782',linewidth=1)
    # NaN bars do not establish limits: retain every suppressed group's labelled row.
    ax.set_ylim(len(entries)-.5,-.5)
    for i,v in enumerate(values):
        if math.isnan(v):ax.text(.02,i,'Counts only' if suppressed[i] else 'MCC undefined',transform=ax.get_yaxis_transform(),va='center',color='#697580')
    ax.set_xlabel('MCC(C MAPS) minus MCC(B Generic multi)')
    ax.set_title('Market conditions | exploratory',loc='left',fontweight='bold',pad=15)
    fig.subplots_adjust(bottom=.22)
    fig.text(.08,.03,'Separate partitions; no cross-split. Below 15 cases / 8 dates or unknown: no score. Event unknown does not mean no event.',fontsize=9)
    finish(fig,'03_market_conditions')
    contrasts=scores['statistics']['observed_deltas'];decisions=scores['statistics']['decisions']
    comparison=dict(scope=manifest['scope'],input_manifest=plan['input_manifest'],prediction_freeze=ref(run_dir/'generation_complete.json'),
        score_source=ref(run_dir/'scores.json'),full_evaluation_completed=scores['full_evaluation_completed'],
        primary_7d={v:scores['final'][v]['7'] for v in main},initial_7d={v:scores['initial'][v]['7'] for v in main},
        primary_contrasts=contrasts,decisions=decisions,statistics=scores['statistics'],exploratory=scores['exploratory'],
        transport=summary,condition_costs=scores['costs'],figures=figures,
        limits=['Prior source price exposure accepted; not pristine holdout','Historical source vintages unverified; 37 cases include later-modified documents',
            'Low volatility 3 cases/2 dates: counts only','Observed event 43; unknown 37; confirmed absent 0',
            'No explanation-quality superiority or broad-market claim; human reviews 0',
            'One recovered generic workflow uses request-to-settlement elapsed-time lower bound; original elapsed was unwritten'])
    save(output/'comparison.json',comparison)
    lines=['# MAPS 최종80건 평가 결과','',
        '동결된 삼성전자·SK하이닉스×40날짜의 후향 비교다. 기존40건 점수와 합치지 않았다. 과거 가격 노출·당시 문서 판본 미인증 한계를 유지한다.','',
        '| 조건 | 최종7일 MCC | 전체 정확도 | 수용률 | 최초7일 정확도 |','|---|---:|---:|---:|---:|']
    for v in main:
        d=scores['final'][v]['7']['direction'];before=scores['initial'][v]['7']['direction']
        lines.append(f"| {NAMES[v]} | {number(d['mcc_all'])} | {number(100*d['accuracy_all'],1)}% ({d['correct_n']}/80) | {number(100*d['coverage'],1)}% ({d['valid_n']}/80) | {number(100*before['accuracy_all'],1)}% |")
    lines+=['','실패·유보도 전체80건 분모에 남긴다. MCC 계산 불가는NA이며0으로 대체하지 않는다. 최초 예측과 검사 후 최종 예측은 별도 지표다.','',
        '| 조건 | 실제 상승: 상승 / 비상승 / 무효 | 실제 비상승: 상승 / 비상승 / 무효 |',
        '|---|---:|---:|']
    for v in main:
        matrix=scores['final'][v]['7']['direction']['confusion']
        cells=[' / '.join(str(matrix[actual][prediction]) for prediction in ('UP','NON_UP','INVALID')) for actual in ('UP','NON_UP')]
        lines.append(f'| {NAMES[v]} | {cells[0]} | {cells[1]} |')
    lines+=['','혼동행렬 무효 열에는 실패와 유보를 포함하며, 세부 사유는 scores.json에 보존한다.','',
        '| 핵심 비교 | 관측 MCC 차이 | 4날짜 97.5% CI | 모든 블록 통계 우위 | 실용 기준까지 충족 |','|---|---:|---|---|---|']
    for pair,delta in contrasts.items():
        interval=scores['statistics']['blocks']['4']['contrasts'][pair]['mcc_all']['ci_975']
        ci='NA' if interval is None else f'[{number(interval[0])}, {number(interval[1])}]'
        lines.append(f"| {pair} | {number(delta['mcc_all'])} | {ci} | {decisions[pair]['statistical_superiority']} | {decisions[pair]['better_overall_in_cohort']} |")
    lines+=['','2·4·6날짜 블록 각각10,000회. 두 주 비교는 각각97.5% 구간이다. 유의하지 않다는 결과를 효과 부재의 증명으로 쓰지 않는다.','',
        f"실제 요청{summary['actual_api_calls']}회, 확인 사용액${summary['known_usage_cost_usd']}, 미확정 예약${summary['unknown_reserved_usd']}. 전체 완료={scores['full_evaluation_completed']}. 비용은 사용량×동결 요금 추정이며 청구서 확인과 다르다.",'',
        'summary/generation의 완료 플래그는 채점 전 스냅샷이다. 최종 완료 판정은 scores.json 및 comparison.json의 full_evaluation_completed=true를 따른다.','',
        '저변동성3건/2날짜는 점수를 표시하지 않는다. 이벤트 없음0건·불명37건이므로 있음/없음 차이를 주장하지 않는다. 역할·상황별 결과는 탐색 분석이며 설명 품질은 사람 검수 전이다.','']
    lines+=['| 전문 역할 | C−일반화 MCC | 오답→정답 | 정답→오답 | 방향 변경 | 유보 변경 | 실패→정답 | 정답→실패 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for role,name in ROLES.items():
        row=rows[role];t=row['transitions']
        lines.append(f"| {name} | {number(row['delta']['mcc_all'])} | {t['wrong_to_right']} | {t['right_to_wrong']} | {t['direction_changed']} | {t['abstention_changed']} | {t['invalid_to_correct']} | {t['correct_to_invalid']} |")
    lines+=['','변화 방향은 해당 역할 일반화 조건→완전 전문화 C다. 실패→정답 및 정답→실패에는 유효 방향 예측이 아닌 상태를 포함한다.','',
        '| 상황 | 사례 / 날짜 | C−A MCC | C−B MCC |','|---|---:|---:|---:|']
    for field,group,name in entries:
        row=scores['exploratory']['regimes'][field][group]
        ds=['사례 수만 표시']*2 if row['scores_suppressed'] else [number(row['contrasts']['specialist_panel-'+v]['mcc_all']) for v in ('single_llm','generic_panel')]
        lines.append(f"| {name} | {row['n']} / {row['dates']} | {ds[0]} | {ds[1]} |")
    lines+=['','| 조건 | 실험 추가 호출 / 사용액 | 재사용 분석 호출 | 독립 실행 추정 호출 / 사용액 | 측정 추가 처리 초 |',
        '|---|---:|---:|---:|---:|']
    for v,row in scores['costs'].items():
        inc=row['experiment_incremental'];reuse=row['reused_analysis_receipts'];standalone=row['standalone_receipt_based_estimate']
        lines.append(f"| {v} | {inc['attempted_calls']} / ${inc['known_usd']} | {reuse['attempted_calls']} | {standalone['attempted_calls']} / ${standalone['known_usd']} | {row['elapsed_seconds']:.1f} |")
    lines+=['','독립 실행 비용은 재사용 원본 영수증을 귀속한 추정이며 실험 비용에 중복 합산하지 않는다. 독립 실행의 캐시·지연은 별도로 측정하지 않았다. 미확정 예약은 비교 JSON의 조건별 장부에서 별도 확인한다.',
        '복원된 일반 멀티1조건은 원래 처리시간이 저장되지 않아 최초 요청 인코딩부터 마지막 응답 정산까지의 하한을 사용했다. 해당 조건을 포함한 시간 합계는 완전한 실측이 아니다.','']
    for figure in figures:lines.append(f"![{Path(figure['path']).stem}]({Path(figure['path']).name})")
    with (output/'REPORT.md').open('x',encoding='utf-8') as handle:handle.write('\n'.join(lines)+'\n')
    print({'comparison':str(output/'comparison.json'),'figures':len(figures),'full_evaluation_completed':scores['full_evaluation_completed']})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    export(args.run.resolve(),args.output.resolve())
