"""Build a local human-review sheet from the frozen, outcome-hidden packet only."""
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / 'outputs/explanation_review_20261021_v1'
OUT = ROOT / 'outputs/explanation_human_review_20261021_v1'
FIELDS = {'rationale': '예측 설명', 'counter_condition': '반박 조건', 'limitations': '한계',
          'magnitude_assumption': '배수 가정', 'priority_reason': '우선 판단', 'opposition_review': '반대 근거 검토'}
CONDITIONS = {'single_llm': 'A · 단일 LLM', 'generic_panel': 'B · 일반 패널', 'specialist_panel': 'C · 전문 패널'}
# These are review prompts, not new semantic judgments or human labels.
SPECS = [
    (52, '같은 하방 근거의 역할 배정', [], [2], [2, 3], ['MACD', 'MACD_Signal', 'MACD_Hist'],
     '선택한 상승 예측에 대해 각 역할의 지지·반대가 문장 내용과 일치하는지 판단하세요.',
     'AI 오교정 후보 1: 기존 역할 치환과 새 역할 추가를 구분. 교정은 채택됨.'),
    (214, '하락 예측의 반박 조건', ['counter_condition'], [], [], ['MACD', 'MACD_Signal', 'MACD_Hist', 'MA20', 'MA30'],
     '각 반박 조건이 선택한 하락 예측을 약화하는지, 오히려 강화하는지 판단하세요.',
     'AI 오교정 후보 2: 정상 반박 조건의 교체. 교정은 거절되어 최종문 없음. 원문 전체 정상 판정은 아님.'),
    (36, '30일이라는 기간 표현', ['rationale'], [2], [], [],
     '예측 기간과 과거 관측 구간을 분리하고, 문장에 적힌 일수와 실제 날짜 간격을 비교하세요.',
     '최초 무경고 미탐 후보. 20관측 구간의 양 끝은 2025-11-03~12-01, 달력 28일. 최종 수용.'),
    (64, '한 가격 관측으로 지속성을 설명할 수 있는가', [], [0], [], [],
     '선택한 observation_ids가 이 역할 설명을 뒷받침하는지 판단하세요. 다른 전달 자료의 존재와 인용 연결의 적절성을 나누어 보세요.',
     '최초 무경고 인용 미탐 후보. 선택 인용은 한 가격 관측. 다른 전달 근거의 하락 정보와 구별. 최종 수용.'),
    (34, '1일이라는 기간 표현', ['rationale'], [2], [2], [],
     '1관측 구간과 1달력일이 같은지 확인하고, 교정 후 해당 설명이 달라졌는지 판단하세요.',
     '교정 후 잔존 오류 후보. 반박 조건 경고는 있었으므로 전체 무경고 미탐으로 세지 않음. 11-28~12-01은 3달력일.'),
    (46, 'RSI 수치와 과매도 표현', ['rationale'], [2], [2], ['RSI14'],
     '전달된 RSI 수치·구간과 과매도 표현을 비교하세요. 형식 경고와 실제 의미 오류의 해소 여부를 따로 판단하세요.',
     '실제 RSI 오독의 교정 실패 후보. 경고가 있었고 최종 거절됨. 수용된 미탐으로 세지 않음.'),
    (289, 'RSI 경계와 본문·역할의 일치', ['rationale'], [2], [2], ['RSI14'],
     '당시 전달 구간과 RSI=70의 표현을 비교하고, 역할 설명의 변경이 본문에도 반영됐는지 판단하세요.',
     '교정 후 잔존 계약 불일치 후보. 당시 계약은 70 초과, 전달 구간은 between_30_and_70. 보편적 금융 정의의 정답 판정은 아님.'),
    (35, '7일이라는 기간 표현 — 대조 항목', ['rationale'], [2], [2], [],
     '5관측 구간의 날짜 간격과 7일이라는 표현이 맞는지 확인하세요. 이 검수의 초점은 기간 표현이며 다른 필드의 정상 여부와 별개입니다.',
     '정상 기간 표현 대조: 11-24~12-01은 7달력일. 원문 반박 조건 오류가 별도로 있었으므로 기간 전체 정상 사례는 아님.'),
    (8, '현재 지표 위치와 과거 지속 여부', ['rationale'], [1], [], ['MACD', 'MACD_Signal', 'MACD_Hist'],
     '현재 상대 위치와 과거부터 지속됐다는 주장을 각각 어느 범위까지 확인할 수 있는지 판단하세요.',
     '판정 불가 후보: 현재 MACD 위치는 확인, 지표 시계열 없이 과거 지속 여부는 확인 불가. 교정 시도 없음.'),
    (67, '경계 근접과 조정 위험의 구분', ['opposition_review'], [], [], ['RSI14', 'MACD', 'MACD_Signal'],
     '경계에 가깝다는 수치 설명과 조정 위험이라는 해석을 구분하세요. 가설로 허용할지, 추가 검증이 필요한지 이유를 적으세요.',
     '판정 불가 후보: RSI=69.9115044248의 경계 근접은 확인 가능, 그로부터 위험을 추정할 근거의 충분성은 별도 검수. 교정 거절.'),
]


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def esc(value):
    return html.escape(str(value))


def pre(obj):
    return '<pre>' + esc(json.dumps(obj, ensure_ascii=False, indent=2)) + '</pre>'


def detail(title, body):
    return '<details><summary>' + esc(title) + '</summary>' + body + '</details>'


def decode(stage, texts):
    if stage is None:
        return None
    return {'scale_multiple': stage['scale_multiple'],
            'fields': {k: {'text_id': v, 'text': texts[v]} for k, v in stage['fields'].items()},
            'roles': [{**r, 'reason': texts[r['reason_id']]} for r in stage['roles']]}


def stage_html(stage, fields, role_indices):
    if stage is None:
        return '<p class="empty">교정 시도 없음</p><p>최종문을 교정문으로 복제하지 않았습니다.</p>'
    parts = []
    for field in fields:
        f = stage['fields'][field]
        parts.append(f'<div class="quote"><small>{esc(FIELDS[field])} · text {f["text_id"]}</small><p>{esc(f["text"])}</p></div>')
    for i in role_indices:
        r = stage['roles'][i]
        parts.append(f'<div class="quote"><small>역할 [{i}] · text {r["reason_id"]}</small><p>{esc(r["reason"])}</p>'
                     f'<dl><dt>역할</dt><dd>{esc(r["role"])}</dd><dt>해석</dt><dd>{esc(r["interpretation"])}</dd>'
                     f'<dt>basis_id</dt><dd>{esc(r["basis_id"])}</dd><dt>실제 선택 인용</dt><dd>{esc(", ".join(r["observation_ids"]))}</dd></dl></div>')
    return ''.join(parts)


def select(name, title, options):
    return f'<label>{esc(title)}<select data-name="{name}"><option value="">선택 전</option>' + ''.join(
        f'<option value="{k}">{v}</option>' for k, v in options) + '</select></label>'


def build():
    assert not OUT.exists(), 'Existing review artifacts must not be overwritten; choose a new version.'
    paths = [INPUT / 'packet.json', INPUT / 'ai_review.json']
    before = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    packet, ai = map(read, paths)
    rows = {r['review_id']: r for r in packet['rows']}
    judgments = {r['review_id']: r for r in ai['rows']}
    texts = {t['id']: t['text'] for t in packet['texts']}
    cases, sections, empty = [], [], []
    for index, (n, title, fields, orig_roles, repair_roles, metrics, prompt, note) in enumerate(SPECS, 1):
        rid = f'review_{n:04d}'
        row = rows[rid]
        context = packet['contexts'][row['context_key']]
        observations = {}
        for basis_id, b in context['basis'].items():
            for o in b.get('observations', [b]):
                oid = o.get('evidence_id', basis_id)
                if 'quote' in o:
                    if oid in observations:
                        assert observations[oid]['quote'] == o['quote']
                    observations[oid] = o
        stages = {s: decode(row[s], texts) for s in ('original', 'repair_attempt', 'final')}
        selected = []
        for stage, indices in [('original', orig_roles), ('repair_attempt', repair_roles)]:
            if stages[stage]:
                for i in indices:
                    for oid in stages[stage]['roles'][i]['observation_ids']:
                        if oid not in selected:
                            selected.append(oid)
        references = list(selected)
        for m in metrics:
            oid = context['market_state']['metrics'][m]['evidence_id']
            if oid not in references:
                references.append(oid)
        evidence = []
        for oid in references:
            assert oid in observations, (rid, oid)
            evidence.append({'id': oid, 'is_selected_role_citation': oid in selected, 'observation': observations[oid]})
        case = {'review_id': rid, 'title': title, 'case_id': row['case_id'], 'condition': row['condition'],
                'horizon': row['horizon'], 'context_key': row['context_key'], 'prompt': prompt,
                'focus': {'fields': fields, 'original_role_indices': orig_roles, 'repair_role_indices': repair_roles},
                'stages': stages, 'evidence': evidence, 'delivered_context': context,
                'intervention': row['intervention'], 'prior_ai_note': note, 'prior_ai_review': judgments[rid]}
        cases.append(case)
        c = context['context']
        intervention = row['intervention']
        status = ('교정 채택 · 최종문 있음' if intervention['repair_adopted'] else
                  '교정 시도 없음 · 원문 최종 수용' if stages['repair_attempt'] is None and stages['final'] else
                  '교정 거절 · 최종문 없음')
        evidence_html = ''
        for e in evidence:
            o = e['observation']; meta = o.get('metadata', {})
            label = '선택 역할의 실제 인용' if e['is_selected_role_citation'] else '당시 참고 지표 · 문장 자체의 인용 아님'
            evidence_html += f'<div class="evidence"><small>{label}</small><code>{esc(e["id"])}</code><p>{esc(o["quote"])}</p>'
            evidence_html += f'<small>기록 시점: {esc(meta.get("as_of") or meta.get("published_at") or "인용문 날짜·메타데이터 확인")}</small>'
            evidence_html += detail('원래 출처·판본 메타데이터', pre(o)) + '</div>'
        if n in (46, 289, 67):
            evidence_html += f'<p class="context-note">전달 구간: <code>{esc(context["market_state"]["rsi_zone"])}</code>. 당시 검수 계약은 RSI 30 미만 / 70 초과를 구분했습니다. 경계 정의의 채택 여부는 사람 검수 대상입니다.</p>'
        if n in (34, 35, 36, 64):
            evidence_html += '<p class="context-note">위 날짜·등락은 예측 시점 이전의 과거 관측입니다. 미래 정답이나 예측 적중 정보가 아닙니다.</p>'
        full = ''.join(detail(label, pre(stages[s])) for s, label in [('original', '원문 전체 · 모든 필드와 역할'),
                             ('repair_attempt', '교정 시도 전체 · 원문에 저장 패치를 합친 상태'), ('final', '최종문 전체 · 부재는 null')])
        full += detail('당시 전달 자료 전체 · 선택 인용 밖의 자료도 포함', pre(context))
        ai_html = '<p>' + esc(note) + '</p>' + ''.join(
            f'<h4>{label}</h4>' + pre(judgments[rid]['stages'][s].get('issues', []))
            for s, label in [('original', '원문 AI 검토'), ('repair_attempt', '교정 시도 AI 검토')])
        opts = [('normal', '정상'), ('incorrect', '오류'), ('unverifiable', '판정 불가'), ('mixed', '혼합 · 이유에 범위 표시')]
        inputs = select('original_judgment', '원문 판단 · 위 초점 범위', opts)
        if stages['repair_attempt']:
            inputs += select('repair_judgment', '교정문 판단 · 위 초점 범위', opts)
            inputs += select('correction_effect', '교정 효과', [('improved', '오류 개선'), ('unchanged', '초점 내용 동일'),
                              ('harmless_rewrite', '정상 의미 유지'), ('new_error', '새 오류 / 정상 문장 훼손'), ('unverifiable', '판정 불가'), ('mixed', '혼합')])
        else:
            inputs += '<p class="empty">교정문 판단·교정 효과: 해당 없음 (시도 없음)</p>'
        inputs += select('classification', '최종 분류 · 위 초점 범위', [('overcorrection', '오교정'), ('missed_error', '실제 오류 미탐 / 잔존'),
                         ('unverifiable', '판정 불가'), ('normal', '정상 / 대조'), ('mixed_or_other', '혼합 / 기타')])
        inputs += '<label class="wide">판정 이유 · 필드·문장을 특정하세요<textarea data-name="reason" rows="3"></textarea></label>'
        inputs += '<label>판단에 사용한 근거 ID<textarea data-name="evidence_ids" rows="2"></textarea></label>'
        inputs += '<label>권장 수정문 / 더 필요한 자료 (선택)<textarea data-name="suggested_revision" rows="2"></textarea></label>'
        sections.append(f'''<section id="{rid}" data-case="{rid}" data-repair="{str(stages['repair_attempt'] is not None).lower()}">
<div class="case-heading"><span class="number">{index:02d}</span><div><h2>{esc(title)}</h2><p>{rid} · {esc(c['target'])} · {esc(c['as_of'])} · {esc(CONDITIONS[row['condition']])} · {row['horizon']}달력일</p></div></div>
<p class="meta">선택 예측 배수: <strong>{stages['original']['scale_multiple']:+g}</strong> · 기준 종가 {c['base_close']:g} ({c['base_date']}) · {status}</p>
<p class="prompt">{esc(prompt)}</p><div class="compare"><article><h3>원문</h3>{stage_html(stages['original'], fields, orig_roles)}</article><article><h3>교정 시도</h3>{stage_html(stages['repair_attempt'], fields, repair_roles)}</article><article><h3>당시 근거</h3>{evidence_html}</article></div>
{detail('전체 문맥·최종 수용 기록 보기', full + pre(intervention))}
<div class="review-form"><h3>내 검수 기록</h3><p>인용·표현의 초점 범위를 판단합니다. 이 항목의 판단을 기간 전체의 품질 판정으로 확대하지 않습니다.</p><div class="inputs">{inputs}</div><label class="complete"><input type="checkbox" data-name="completed"> 이 사례 검수 완료</label></div>
{detail('기존 AI 의견 열기 · 독립 판단 후 확인 권장', ai_html)}</section>''')
        empty.append({'review_id': rid, 'original_judgment': None, 'repair_judgment': None if stages['repair_attempt'] else 'not_applicable',
                      'correction_effect': None if stages['repair_attempt'] else 'not_applicable', 'classification': None,
                      'reason': '', 'evidence_ids': '', 'suggested_revision': '', 'completed': False})
    bundle = {'version': 'human_review_packet_v1', 'date_kst': '2026-10-21', 'source_hashes': before,
              'selection': '10 purpose-selected periods, not a random sample or an error-rate estimate',
              'future_outcomes_included': False, 'new_experiment_api_calls': 0, 'new_model_cost_usd': 0,
              'human_reviewed_periods': 0, 'cases': cases}
    OUT.mkdir(parents=True)
    save(OUT / 'cases.json', bundle)
    template = {'version': 'human_review_response_v1', 'packet_sha256': digest(OUT / 'cases.json'),
                'reviewer': '', 'reviewed_at': None, 'human_reviewed_periods': 0, 'rows': empty}
    save(OUT / 'responses_blank.json', template)
    css = '''*{box-sizing:border-box}body{margin:0;background:#f4f5f7;color:#1f2937;font:16px/1.65 system-ui,"Malgun Gothic",sans-serif}main{max-width:1520px;margin:auto;padding:36px 24px}header{max-width:1100px}h1{font-size:32px;letter-spacing:-1px;margin:0}h2{font-size:23px;margin:0}h3{font-size:17px;margin:0 0 12px}h4{margin-bottom:6px}p{margin:10px 0}small{font-size:12px;color:#475569}code,pre{font-family:ui-monospace,Consolas,monospace;overflow-wrap:anywhere}code{font-size:12px;display:block}pre{white-space:pre-wrap;font-size:12px;max-height:480px;overflow:auto;background:#f8fafc;padding:14px}nav{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}nav a{padding:7px 12px;border:1px solid #cbd5e1;border-radius:8px;color:#173d62;background:white;text-decoration:none}section{margin:30px 0 48px;background:white;border:1px solid #d5dce4;border-radius:14px;padding:24px;scroll-margin-top:20px}.case-heading{display:flex;gap:14px;align-items:flex-start}.case-heading p{font-size:13px;color:#526174;margin:5px 0}.number{font-size:22px;color:#1d4f70;background:#e9f1f7;padding:4px 13px;border-radius:8px}.meta{font-size:14px;padding:10px 0;border-bottom:1px solid #e2e8f0}.prompt{padding:14px;background:#edf4f8;border-radius:8px}.compare{display:grid;grid-template-columns:1fr 1fr 1.2fr;gap:18px;margin:24px 0}.compare article{min-width:0;padding:18px;background:#f8fafc;border:1px solid #dfe5eb;border-radius:9px}.quote,.evidence{border-top:1px solid #dce3ec;padding-top:12px;margin-top:14px}.quote p,.evidence p{white-space:pre-wrap;overflow-wrap:anywhere}.quote:first-of-type,.evidence:first-of-type{border-top:0;padding-top:0;margin-top:0}.evidence{font-size:14px}.context-note,.empty{color:#475569;font-size:14px}dl{font-size:12px;display:grid;grid-template-columns:76px 1fr;gap:5px}dt{color:#64748b}dd{margin:0;overflow-wrap:anywhere}details{margin:12px 0;border:1px solid #dbe3ec;border-radius:6px;padding:10px 12px}summary{cursor:pointer;color:#234660;font-size:14px;font-weight:600}.review-form{background:#f1f6f5;padding:18px;border-radius:9px;margin-top:18px}.review-form p{font-size:13px;color:#475569}.inputs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}label{display:block;font-size:14px}.wide{grid-column:1/-1}select,textarea,input[type=text]{display:block;width:100%;margin-top:6px;font:inherit;border:1px solid #aab9c8;background:white;border-radius:5px;padding:9px;color:#1f2937}textarea{resize:vertical}.complete{margin-top:16px}.complete input{width:18px;height:18px;vertical-align:middle}button{font:inherit;border:0;border-radius:7px;padding:10px 16px;background:#174c6b;color:white;cursor:pointer}.toolbar{background:#e8eff3;border:1px solid #c9d8e0;border-radius:10px;padding:18px;margin:20px 0}.toolbar label{max-width:350px}.actions{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-top:14px}#status{font-size:14px}.warning{color:#92400e}.tag{font-size:12px;letter-spacing:2px;color:#526174}.legend{font-size:14px}footer{font-size:13px;color:#64748b}@media(max-width:1000px){.compare{grid-template-columns:1fr}main{padding:22px 12px}section{padding:16px}.inputs{grid-template-columns:1fr}.wide{grid-column:auto}}@media print{body{background:white;font-size:11px}main{padding:0}.toolbar,nav,.review-form{display:none}section{break-before:page;border:0;padding:0}.compare{grid-template-columns:1fr 1fr 1.2fr;gap:8px}.compare article{padding:8px}h2{font-size:18px}details{display:none}}'''
    js = '''const template=JSON.parse(document.getElementById('blank').textContent);
function collect(){const result=structuredClone(template);result.reviewer=document.getElementById('reviewer').value.trim();result.reviewed_at=new Date().toISOString();for(const row of result.rows){const el=document.querySelector('[data-case="'+row.review_id+'"]');for(const input of el.querySelectorAll('[data-name]'))row[input.dataset.name]=input.type==='checkbox'?input.checked:input.value.trim()||null;}result.human_reviewed_periods=result.rows.filter(r=>r.completed).length;return result;}
function validate(result){for(const row of result.rows){if(row.completed&&(!row.original_judgment||!row.repair_judgment||!row.correction_effect||!row.classification||!row.reason))return row.review_id+'의 판단·분류·이유를 채우거나 완료 표시를 해제하세요.';}if(result.human_reviewed_periods&&!result.reviewer)return '검수자 이름 또는 식별자를 입력하세요.';return '';}
document.getElementById('download').addEventListener('click',()=>{const result=collect();const error=validate(result);const status=document.getElementById('status');if(error){status.textContent=error;return;}const blob=new Blob([JSON.stringify(result,null,2)+'\\n'],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='explanation_human_responses_20261021.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status.textContent='JSON 다운로드 요청 · 완료 '+result.human_reviewed_periods+'/10건. 실제 파일 저장을 확인하세요.';});
document.addEventListener('input',()=>{document.getElementById('status').textContent='작성 중 · 완료 표시 '+collect().human_reviewed_periods+'/10건 · 저장하려면 JSON 내려받기';});
window.addEventListener('beforeunload',e=>{if(document.querySelector('input[type=text]').value||collect().rows.some(r=>r.original_judgment||r.reason)){e.preventDefault();e.returnValue='';}});'''
    nav = ''.join(f'<a href="#review_{s[0]:04d}">{i:02d} · {s[0]:04d}</a>' for i, s in enumerate(SPECS, 1))
    page = f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>설명 검수 · 원문과 교정문 대조</title><style>{css}</style></head><body><main>
<header><p class="tag">MAPS / HUMAN REVIEW / 2026.10.21</p><h1>설명 검수 · 원문과 교정문 대조</h1><p>오교정 후보 2건과 미탐·잔존 오류·판정 불가·정상 대조를 포함한 <strong>10개 기간</strong>입니다. 원문과 교정문을 당시 근거에 각각 대조한 뒤 교정 효과를 판단하세요.</p>
<p class="legend">검수 초점 문장은 원문 그대로 표시했습니다. 생략된 필드는 각 사례의 ‘전체 문맥’에서 확인할 수 있습니다. supporting = 선택 예측 지지, opposing = 선택 예측 반대, context_only = 방향 판단에 사용하지 않는 배경입니다. 배수는 % 수익률이 아닙니다.</p>
<p class="legend"><strong>미래 정답·적중·실현 수익률 제외 / 새 실험 API 0 / 신규 모델 비용 $0.</strong> 기존 AI 의견은 접혀 있고 사람 판정은 비어 있습니다. 목적 표본이므로 이 10건으로 전체 오류율을 추정하지 않습니다. 당시 자료를 전달본으로 보존했으며 원자료 판본의 독립 인증은 별도입니다.</p>
<p class="legend">정상: 이 초점 범위에서 근거와 모순 없음. 오류: 수치·기간·역할·인용·계약에 확인 가능한 불일치. 판정 불가: 당시 자료로 참·거짓을 확정할 수 없음. 혼합: 문장별 판단이 다름. 가정의 타당성과 배수의 최적성은 따로 판단합니다.</p></header>
<div class="toolbar"><label>검수자 이름 / 식별자<input id="reviewer" type="text" autocomplete="off"></label><div class="actions"><button id="download" type="button">검수 기록 JSON 내려받기</button><span id="status" role="status" aria-live="polite">작성 전 · 사람 검수 0/10건</span></div><p class="warning">입력은 이 화면에만 남습니다. 닫기 전에 JSON을 내려받으세요. 서버 전송·자동 저장은 없으며 미완료 초안도 내려받을 수 있습니다.</p></div><nav aria-label="사례 바로가기">{nav}</nav>
{''.join(sections)}<footer>입력: outcome-hidden packet.json + 기존 ai_review.json. 원문·교정·최종 수용을 구분했으며 AI 의견을 사람 판정으로 복사하지 않았습니다. cases.json에 근거·출처 해시, responses_blank.json에 빈 응답 양식이 있습니다.</footer>
<script id="blank" type="application/json">{json.dumps(template,ensure_ascii=False).replace('<', chr(92)+'u003c')}</script><script>{js}</script></main></body></html>'''
    (OUT / 'index.html').write_text(page, encoding='utf-8')

    # Structural checks protect source fidelity, selection and the empty human form.
    checks = []
    def check(name, condition):
        assert condition, name
        checks.append(name)
    check('source_hashes_unchanged', before == {str(p.relative_to(ROOT)): digest(p) for p in paths})
    check('ten_unique_periods', len(cases) == len({c['review_id'] for c in cases}) == 10)
    check('all_stage_texts_and_roles_exact', all(c['stages'][s] == decode(rows[c['review_id']][s], texts) for c in cases for s in ('original', 'repair_attempt', 'final')))
    check('all_evidence_quotes_from_own_context', all(e['observation'] in [o for b in c['delivered_context']['basis'].values() for o in b.get('observations', [b])] for c in cases for e in c['evidence']))
    check('adopted_and_rejected_overcorrections_distinct', cases[0]['intervention']['repair_adopted'] and cases[1]['stages']['final'] is None)
    check('no_attempt_is_not_copied_final', sum(c['stages']['repair_attempt'] is None for c in cases) == 3)
    check('prior_ai_details_closed', 'open>' not in page and 'details open' not in page)
    check('human_judgments_blank', not any(r['completed'] or r['original_judgment'] or r['classification'] or r['reason'] for r in empty))
    check('form_complete_count_zero', template['human_reviewed_periods'] == 0)
    forbidden = {'gold', 'labels', 'scores', 'target_close', 'realized_return', 'actual_return', 'direction_hit', 'future_return'}
    def keys(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield k
                yield from keys(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from keys(v)
    check('outcome_keys_absent', not forbidden.intersection(keys(bundle)))
    check('html_no_external_resources', all(x not in page for x in ('<script src=', '<link ', 'fetch(', 'XMLHttpRequest', '<iframe')))
    check('focus_quotes_rendered_verbatim', all(esc(c['stages'][s]['fields'][f]['text']) in page for c in cases for s in ('original', 'repair_attempt') if c['stages'][s] for f in c['focus']['fields']))
    save(OUT / 'validation.json', {'checks_passed': len(checks), 'checks': checks, 'semantic_truth_verified': False,
         'human_reviewed_periods': 0, 'experiment_api_calls': 0, 'new_model_cost_usd': 0,
         'artifact_hashes': {name: digest(OUT / name) for name in ('index.html', 'cases.json', 'responses_blank.json')},
         'generator_sha256': digest(Path(__file__))})
    print(json.dumps({'output': str(OUT), 'cases': len(cases), 'checks_passed': len(checks), 'human_reviewed': 0}, ensure_ascii=False))


if __name__ == '__main__':
    build()
