"""Prepare a new poster from completed final80 scores, preserving accepted v4f artwork.

Run the PDF skill operation marker immediately before invoking this authoring command.
"""
from pathlib import Path
import argparse
import hashlib
import json
import runpy

# Poster authoring needs only saved JSON and hashes, not the model/database runtime.
ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def ref(path):
    path = Path(path).resolve()
    return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def checked(source):
    path = Path(source['path'])
    if ref(path)['sha256'] != source['sha256']:
        raise ValueError('Source hash mismatch: '+str(path))
    return path


def save(path, value):
    with path.open('x', encoding='utf8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write('\n')


BOTTOM = r'''
heading('04','새80건 평가: 전체 성능 · 역할 · 시장 상황',50,1180,1300)
txt('삼성전자·SK하이닉스 × 40날짜 = 80건 | 최종7달력일 · 09:00 KST 이전 입력 | 2026.06.22 - 09.18',50,1212,15.5,INK,maxw=1300)
txt('동일한 고정 원자료 비교. 실패·유보 포함 n=80. 역할 및 상황별 결과는 탐색 분석.',50,1236,15,MUTED)
def num(v):return 'NA' if v is None else f'{v:.3f}'
section='전체 성능 표'
txt('전체 성능',50,1268,19,INK,True)
for label,x,align in [('조건',50,'left'),('MCC',318,'right'),('정확도',410,'right'),('수용',504,'right')]:
    txt(label,x,1295,14,MUTED,True,align)
line(50,1304,504,1304,LINE)
conditions=[('A 단일','single_llm'),('B 일반 멀티','generic_panel'),('C MAPS','specialist_panel'),
            ('항상 상승','always_up'),('항상 비상승','hold_price'),('20일 모멘텀','momentum_20'),('ARIMA','arima')]
for i,(label,key) in enumerate(conditions):
    d=data['primary_7d'][key]['direction'];y=1325+i*20
    if key=='specialist_panel':box(45,y-16,465,21,LIGHT)
    txt(label,50,y,14.5,TEAL if key=='specialist_panel' else INK,key=='specialist_panel')
    txt(num(d['mcc_all']),318,y,14,INK,align='right')
    txt(f"{100*d['accuracy_all']:.1f}%",410,y,14,INK,align='right')
    txt(f"{d['valid_n']}/80",504,y,14,INK,align='right')
line(529,1255,529,1453,LINE)
section='역할별 전문화 기여'
txt('역할별 전문화 기여',554,1268,19,INK,True)
txt('MCC(C) - MCC(해당 역할 일반화)',554,1294,12.5,MUTED)
role_rows=[(label,data['exploratory']['roles'][key]['delta']['mcc_all']) for key,label in
           [('news','뉴스·공시'),('economy','경제'),('market','시장'),('semiconductor','기술')]]
regime_rows=[]
for field,key,label in [('volatility','high','고변동'),('volatility','low','저변동'),
                         ('event','yes','이벤트 있음'),('event','no','없음 확인'),('event','unknown','불명')]:
    row=data['exploratory']['regimes'][field][key]
    value=None if row['scores_suppressed'] else row['contrasts']['specialist_panel-generic_panel']['mcc_all']
    regime_rows.append((label,row,value))
all_values=[v for _,v in role_rows if v is not None]+[v for _,_,v in regime_rows if v is not None]
span=max(.1,max((abs(v) for v in all_values),default=0)*1.15)
def small_bar(value,x,y,width):
    zero=x+width/2;line(zero,y-11,zero,y+4,LINE)
    if value is not None:
        amount=value/span*(width/2)
        box(min(zero,zero+amount),y-8,abs(amount),9,TEAL if value>=0 else '#BA6A59')
for i,(label,value) in enumerate(role_rows):
    y=1328+i*30;txt(label,554,y,14,INK);small_bar(value,650,y,146)
    txt(num(value),887,y,14,INK,align='right')
txt('1개 역할만 일반화 · 나머지3분석 유지',554,1450,12.5,MUTED)
line(910,1255,910,1453,LINE)
section='시장 상황별 차이'
txt('시장 상황별 C-B',935,1268,19,INK,True)
txt('MCC 차이 · 사례/날짜 수 병기',935,1294,12.5,MUTED)
for i,(label,row,value) in enumerate(regime_rows):
    y=1324+i*26;txt(f"{label} {row['n']}/{row['dates']}",935,y,12.5,INK)
    small_bar(value,1110,y,132)
    txt('수만 표시' if row['scores_suppressed'] else num(value),1350,y,13,INK,align='right')
txt('15사례·8날짜 미만 / 불명: 점수 억제',935,1450,12.5,MUTED)
section='핵심 결론과 한계'
box(50,1467,1300,51,INK)
parts=[]
for key,label in [('specialist_panel-single_llm','C-A'),('specialist_panel-generic_panel','C-B')]:
    delta=data['primary_contrasts'][key]['mcc_all'];decision=data['decisions'][key]
    verdict='통계·실용 기준 충족' if decision['better_overall_in_cohort'] else '통계 기준만 충족' if decision['statistical_superiority'] else '우위 미확인'
    parts.append(label+' '+num(delta)+' · '+verdict)
txt(' / '.join(parts),70,1488,16,WHITE,True,maxw=1260)
txt('과거 가격 노출 · 당시 문서 판본 미인증(후속 수정 문서37/80) · 저변동3건 · 이벤트 없음0건 · 사람 설명 검수 미완료',70,1508,13.4,WHITE,maxw=1260)
txt('날짜 블록 부트스트랩 10,000회 · 2/4/6날짜 · 두 비교 각각97.5% CI | MCC 계산 불가=NA | 고정 입력 평가, 수집 전체 성능 아님',50,1532,11.6,MUTED,maxw=1300)
pdf.showPage();pdf.save();sv.append('</svg>')
SVG.write_text('\n'.join(sv),encoding='utf8')
(OUT/'text_layout.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf8')
'''


def build(results, output, pdf):
    data=read(results/'comparison.json')
    if not data['full_evaluation_completed']:
        raise ValueError('Complete actual evaluation required before final-results poster')
    checked(data['prediction_freeze']); checked(data['score_source'])
    if output.exists() or pdf.exists():raise ValueError('Never overwrite prior poster artifacts')
    base=ROOT/'outputs/poster_draft_20261022_v4f/build_poster.py'
    source=base.read_text(encoding='utf8').split("heading('04','평가 결과와 한계'")[0]
    source=source.replace("PDF = ROOT / 'output/pdf/MAPS_POSTER_DRAFT_20261022_v4f.pdf'",f'PDF = Path({str(pdf)!r})')
    source=source.replace("'1000 x 1100 mm | 2026-10-22 개발 사례 비교'","'1000 x 1100 mm | 2026-10-23 새80건 최종 평가'")
    source=source.replace('v4f · 결과 기준 2026.10.22','최종80건 · 결과 기준 2026.10.23')
    source=source.replace('반도체 주가 방향 예측 - 포스터 초안','반도체 주가 방향 예측 - 새80건 평가')
    source=source.replace("ROOT/'outputs/fresh_evaluation_20261022_v1/comparison.json'",f'Path({str(results/"comparison.json")!r})')
    output.mkdir(parents=True,exist_ok=False)
    builder=output/'build_poster.py';builder.write_text(source+BOTTOM,encoding='utf8')
    runpy.run_path(str(builder))
    prior=read(base.parent/'text_layout.json');current=read(output/'text_layout.json')
    assert [x for x in prior if x['baseline_y']<1180 and '결과 기준' not in x['text']]==[
        x for x in current if x['baseline_y']<1180 and '결과 기준' not in x['text']]
    assert sum(x['text']=='최종80건 · 결과 기준 2026.10.23' for x in current)==1
    collisions=[]
    for i,a in enumerate(current):
        for b in current[i+1:]:
            if abs(a['baseline_y']-b['baseline_y'])<min(a['font_size'],b['font_size'])*.8 and min(a['x']+a['width'],b['x']+b['width'])>max(a['x'],b['x'])+.5:
                collisions.append((a['text'],b['text']))
    assert not collisions,collisions
    save(output/'source_manifest.json',dict(version='final80_v1',base_poster=ref(base),
        result=ref(results/'comparison.json'),pdf=ref(pdf),svg=ref(output/'MAPS_POSTER_EDITABLE.svg'),
        prior_accepted_architecture_and_intro_preserved=True,header_result_date_updated=True,text_overlap_candidates=collisions,
        new_generation_calls_for_poster=0,human_reviewed=False,visual_review_pending=True))
    print('Created new final80 poster:',pdf)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('results','output','pdf'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();build(*(getattr(args,k).resolve() for k in ('results','output','pdf')))
