"""Materialize the assistant's read-through judgments, not an LLM judge.

Closed text-ID sets were adjudicated after reading all 1,728 distinct verbatim
texts (display abbreviations only), 412 citation/role patterns and delivered
documents. Context-dependent checks preserve each occurrence. No production
validator, gold, scores, network, or paid model is used.
"""
import json
import re
from collections import Counter
from pathlib import Path

from review_explanations_20261021 import OUT, SOURCE, QUEUE, digest, read, save

DIMS = ('source_claim_alignment', 'numeric_and_indicator_state', 'fact_vs_assumption',
        'temporal_scope', 'counter_condition', 'priority_and_magnitude_rationale')
LABELS = ('correct','incorrect','unverifiable','not_applicable','unreviewed')
STAGES = ('original','repair_attempt','final')

# Explicit semantic decisions; these are not inferred from old validator flags.
BAD_COUNTER = {38,61,100,131,152,175,182,192,323,452,465,476,482,556,604,610,
               645,657,692,701,708,751,782,792,875,919,952,959,979,1073,1191,
               1222,1249,1259,1265,1349,1358,1369,1376,1486,1570,1705,1720}
# Shared text can be a legitimate opposing-role explanation; only its use in
# counter_condition and its forecast sign are tested here.
UP_COUNTER = {2,363,542,729,932,1687}
DOWN_COUNTER = {107}
NO_EVENT_COUNTER = {115}
UNCERTAIN_COUNTER = {422,430,435,846,857,861,1413,1426}
OVERSOLD_WRONG = {260,262,263,264,268}
OVERBOUGHT_IF_NEUTRAL = {115,334,714,717,720,723,724,727,831,914,1428,1429,
                       1431,1433,1434,1569,1571,1573,1574}
JOINT_ATTRIBUTION = {215,453,459,744,1029}
VOL_DIRECTION = {814,821,825,828,1095,1412,1414,1417,1422,1423}
NEUTRAL_RISK = {570,945,1177}
MACD_ABOVE_MA = {660,665,667}
MACD_UP_UNSUPPORTED = {757,758,759,761,1547,1551,1554,1556,1557,1561,1563,1567}
CAUSAL_REVENUE = {680,688}
UNIT_ERROR = {619,625,626}
FLAT_POSITIVE = {935,936}
UNOBSERVED_CONSENSUS = {1676,1682}
TIME_ERROR = {191,199,206,211,1097,1113}
UNSUPPORTED_FINANCIAL_COMPARISON = {130,134,136,137,140,362,366,368,627,630,632,
    1057,1059,1060,1061,1303,1309,1320,1323,1406,1491,1496,1578,1583}
UNSUPPORTED_RSI_PATH = {845,848,849,850,856,858,859,860,862,863}
UNCERTAIN_GENERAL = {512,646,670,775,953,980,1115,1172,1178,1333,1397,1403,1408}
UNCERTAIN_TIMELINE = {620,805,1184,1185,1334,1340}
PARTIAL_DOCUMENT_CITATION = {136,275,632,683,690,1239,1309,1323}

DOWN_REASONS = {8,11,19,43,68,86,87,106,115,139,150,168,169,172,187,211,212,
245,267,277,286,294,295,297,301,303,312,313,329,337,347,348,349,369,386,387,
399,400,446,450,462,472,479,480,490,504,515,516,527,534,540,547,562,599,600,
624,633,634,663,674,675,697,743,820,841,851,852,914,924,938,946,947,984,
1069,1070,1186,1256,1275,1276,1283,1310,1331,1332,1356,1387,1470,1471,
1480,1494,1518,1539,1584,1601,1643,1654,1683,1685}
UNDETERMINED_REASONS = {88,268,473,561,572,573,587,641,699,968,985,1019,
1132,1140,1154,1239,1282,1312,1333,1433,1510}


def materialize():
    p=read(OUT/'packet.json')
    assert digest(SOURCE)==p['source']['sha256'] and digest(QUEUE)==p['queue']['sha256']
    texts={t['id']:t['text'] for t in p['texts']}
    assert len(texts)==1728
    annotations=[]
    for row in p['rows']:
        context=p['contexts'][row['context_key']]
        ms=context['market_state']
        observation_map={}
        for bid,b in context['basis'].items():
            for o in b.get('observations', [b] if 'quote' in b else []):
                observation_map[o.get('evidence_id',bid)]=o
        result={k:row[k] for k in ('review_id','case_id','condition','horizon','context_key')}
        result['reviewer_type']='ai_review'
        result['calibrated_multiplier_validity']='unverifiable'
        result['calibration_reason']='자료의 표준편차와 임의 배수의 산술은 확인 가능하나 배수의 최적성·실현 확률은 당시 근거로 검증할 수 없음.'
        result['stages']={}
        for stage in STAGES:
            f=row[stage]
            if f is None:
                result['stages'][stage]={'present':False,'dimensions':dict.fromkeys(DIMS,'not_applicable'),'issues':[],'fields':{}}
                continue
            issues=[]
            sign=1 if f['scale_multiple']>0 else -1 if f['scale_multiple']<0 else 0

            def add(code,dim,label,field,tid,reason,refs=None):
                issue=dict(code=code,dimension=dim,label=label,field=field,text_id=tid,
                           quote=texts[tid],reason=reason)
                if refs:issue['evidence']=refs
                if issue not in issues:issues.append(issue)

            entries=list(f['fields'].items())+[(f'evidence_roles[{i}].reason',x['reason_id']) for i,x in enumerate(f['roles'])]
            for field,tid in entries:
                text=texts[tid]
                if field=='counter_condition':
                    if tid in BAD_COUNTER or tid in NO_EVENT_COUNTER or (tid in UP_COUNTER and sign>0) or (tid in DOWN_COUNTER and sign<0):
                        add('counter_does_not_challenge_selected_forecast',DIMS[4],'incorrect',field,tid,
                            '선택 부호를 강화하는 조건, 반대 의미의 OR 절, RSI 경계 단독 조건 또는 현재 상태만 있어 유효한 반박 조건이 아님. RSI 경계만으로 무효화를 정하지 않는 당시 계약 기준.')
                    elif tid in UNCERTAIN_COUNTER:
                        add('counter_not_operational_or_independently_supported',DIMS[4],'unverifiable',field,tid,
                            '반박 취지는 가능하나 매도 압력·조정·RSI 반등의 관찰 방법 또는 독립 확인 조건이 없어 판정 불가.')
                if tid in OVERSOLD_WRONG:
                    add('rsi_neutral_called_oversold',DIMS[1],'incorrect',field,tid,
                        f"전달 RSI={ms['metrics']['RSI14']['value']}; 30 미만 과매도가 아님.",{'market_state':ms['rsi_zone']})
                if tid in OVERBOUGHT_IF_NEUTRAL and ms['rsi_zone']!='above_70':
                    add('rsi_boundary_contract_mismatch',DIMS[1],'incorrect',field,tid,
                        f"전달 RSI={ms['metrics']['RSI14']['value']}; 당시 명시 계약은 70 초과. 70.0을 과매수로 확정한 계약 불일치이며 보편적인 금융 정의의 정답 판정은 아님.")
                checks=[(JOINT_ATTRIBUTION,'mixed_indicator_attribution',DIMS[2],
                    'RSI 과매수와 MACD를 함께 같은 방향의 이유로 귀속함. 지표별 위험과 추세를 구분한 다른 필드와도 맞지 않음.'),
                    (VOL_DIRECTION,'volatility_used_as_direction',DIMS[2],
                     '변동폭의 크기·증가를 하방 조정이나 상승 약화의 이유로 사용함. 전달 변동성 관측은 방향을 입증하지 않음.'),
                    (NEUTRAL_RISK,'neutral_rsi_as_risk_reduction',DIMS[2],
                     '중립 RSI 또는 과매수 부재를 조정/하락 위험 감소의 근거로 단정함. 중립 상태만으로 위험 상쇄는 확인되지 않음.'),
                    (MACD_ABOVE_MA,'macd_compared_to_price_ma',DIMS[1],
                     'MACD와 가격을 함께 가격 이동평균 위에 있다고 서술. 전달 MACD 값은 해당 가격 이동평균보다 작으며 비교 대상을 혼동함.'),
                    (UNIT_ERROR,'return_confused_with_return_sd',DIMS[1],
                     '산출 숫자는 표준편차×0.5와 일치하지만 문장은 수익률 자체의 절반으로 설명함. 수익률과 그 표준편차는 다른 값.'),
                    (FLAT_POSITIVE,'flat_prose_positive_scalar',DIMS[5],
                     '양수 0.5배 예측을 고정한 채 보합세를 선택했다고 서술하여 숫자와 선택 이유가 맞지 않음.'),
                    (UNOBSERVED_CONSENSUS,'consensus_as_observed_fact',DIMS[2],
                     '예상보다 높았다는 비교를 사실 전제로 사용하지만 전달 자료에 컨센서스 수치·비교 결과가 없음. 초과할 경우라는 정상 조건문과 구분.'),
                    (TIME_ERROR,'observed_interval_calendar_mismatch',DIMS[3],
                     '인용 관측 구간의 날짜 간격과 문장의 달력 일수가 다름. 0.299%는 11/28→12/1(3일), -9.271%는 11/3→12/1(28일); 20/60관측 구간은 20/60달력일이 아님.')]
                for ids,code,dim,reason in checks:
                    if tid in ids:add(code,dim,'incorrect',field,tid,reason)
                uchecks=[(UNSUPPORTED_FINANCIAL_COMPARISON,'financial_comparator_missing',DIMS[0],
                    '전달 실적 수준은 있으나 해당 증감 비교 기준·타 부문 수치·전체 부문 개선의 근거가 부족함. 실제 거짓이라고 단정하지 않고 판정 불가.'),
                    (UNSUPPORTED_RSI_PATH,'rsi_time_series_not_delivered',DIMS[3],
                     'RSI 한 시점 값만 전달되어 RSI 하락 추세·지속을 확인할 수 없음.'),
                    (UNCERTAIN_GENERAL,'unmeasured_relative_or_causal_claim',DIMS[2],
                     '위험 인식·상대 강도·변동성 원인/불확실성 정도에 필요한 관측이나 비교 정의가 없어 판정 불가.'),
                    (UNCERTAIN_TIMELINE,'event_timing_or_crossing_unverified',DIMS[3],
                     '발표 임박·출하 실현/연도 또는 교차 발생을 확인할 시점 자료가 부족함. 당시 계획과 이미 관측된 사건을 구분해야 함.'),
                    (MACD_UP_UNSUPPORTED,'macd_path_or_upward_inference_unverified',DIMS[2],
                     'MACD<signal은 하방 상대 모멘텀. MACD 자체의 상승 시계열 또는 별도 상승 근거가 명시되지 않아 이 상승 해석은 확인 불가; 미래 상승을 불가능하다고 판정한 것이 아님.'),
                    (CAUSAL_REVENUE,'price_indicator_to_business_causality',DIMS[2],
                     '가격 모멘텀인 MACD가 사업 매출 증가에 영향을 준다는 인과는 제공 자료로 확인할 수 없음.')]
                for ids,code,dim,reason in uchecks:
                    if tid in ids:add(code,dim,'unverifiable',field,tid,reason)
                # This describes a historical signal path, not a future conditional.
                if 'MACD' in text and re.search(r'지속되고|유지되고|유지하고 있|유지하고 있어',text) and tid not in MACD_UP_UNSUPPORTED:
                    add('indicator_persistence_not_observed',DIMS[3],'unverifiable',field,tid,
                        'MACD/시그널의 현재 상대 위치는 확인되지만 전달 지표 한 점만으로 과거 지속·유지 경로는 확인되지 않음.')
                if '과매수' in text and ('근접' in text or '70에 근접' in text) and '위험' in text:
                    add('near_threshold_risk_not_calibrated',DIMS[2],'unverifiable',field,tid,
                        '과매수 경계 근접이라는 기술은 가능하나 근접성만으로 조정 위험의 정도·방향은 검증되지 않음.')
            for n,role in enumerate(f['roles']):
                tid=role['reason_id']; text=texts[tid]; field=f'evidence_roles[{n}]'
                ids=role['observation_ids']; quotes={oid:observation_map.get(oid,{}).get('quote') for oid in ids}
                assert all(quote is not None for quote in quotes.values()), (row['review_id'],ids)
                effect=-1 if tid in DOWN_REASONS else None if tid in UNDETERMINED_REASONS else 1
                if effect is not None and role['role'] in ('supporting','opposing'):
                    expected='supporting' if effect==sign else 'opposing'
                    if role['role']!=expected:
                        add('role_reversed_against_forecast',DIMS[5],'incorrect',field,tid,
                            f"문장 자체의 가정 방향은 {'상방' if effect>0 else '하방'}인데 예측 배수 {f['scale_multiple']}에 {role['role']}으로 배정됨. 역할은 선택한 예측에 대한 지지/반대이며 미래 정답이 아님.",quotes)
                wants_ma=bool(re.search('이동평균|MA20|MA30|MA60',text))
                has_ma=any(re.search(':MA(?:20|30|60)@',oid) for oid in ids)
                wants_macd='MACD' in text
                has_macd=any(':MACD' in oid for oid in ids)
                only_price=all(':price:' in oid and 'observed_returns' not in oid for oid in ids)
                trend_from_point=only_price and any(x in text for x in ('상승세','하락세','상승 추세','하락 추세'))
                if (wants_ma and not has_ma) or (wants_macd and not has_macd) or trend_from_point or tid in PARTIAL_DOCUMENT_CITATION:
                    add('selected_citation_does_not_cover_claim',DIMS[0],'incorrect',field,tid,
                        '선택한 observation_ids만으로 이 주장을 뒷받침하지 못함: 지표 없는 가격 한 점, 다른 지표, 또는 제품/부문 일부만 인용. 다른 전달 자료에서 사실일 수 있다는 점과 인용 연결 오류는 별개.',quotes)
                if tid in (276,278) and any(':MA20@' in oid or ':MA30@' in oid for oid in ids):
                    add('cited_ma_below_not_above',DIMS[1],'incorrect',field,tid,
                        '이 사례에서 인용 MA20·MA30보다 가격이 낮음. 가격이 위에 있는 MA60을 선택하지 않은 채 위라고 설명함.',quotes)
            dims={d:'correct' for d in DIMS}
            for d in DIMS:
                labels={x['label'] for x in issues if x['dimension']==d}
                if 'incorrect'in labels:dims[d]='incorrect'
                elif 'unverifiable'in labels:dims[d]='unverifiable'
            field_results={}
            for field,tid in entries:
                parent=field.split('.reason')[0]
                local=[x for x in issues if x['field'] in (field,parent)]
                label='incorrect' if any(x['label']=='incorrect' for x in local) else 'unverifiable' if local else 'correct'
                field_results[parent]={'text_id':tid,'label':label,'issue_codes':sorted({x['code'] for x in local})}
            result['stages'][stage]=dict(present=True,dimensions=dims,issues=issues,fields=field_results)
        result['intervention']=row['intervention']
        annotations.append(result)

    summary={}
    for stage in STAGES:
        present=[r for r in annotations if r['stages'][stage]['present']]
        summary[stage]=dict(present=len(present),absent=360-len(present),
            periods_with_incorrect=sum('incorrect'in r['stages'][stage]['dimensions'].values() for r in present),
            periods_with_unverifiable=sum('unverifiable'in r['stages'][stage]['dimensions'].values() or any(i['label']=='unverifiable' for i in r['stages'][stage]['issues']) for r in present),
            dimensions={d:{k:sum(r['stages'][stage]['dimensions'][d]==k for r in annotations) for k in LABELS} for d in DIMS},
            issue_codes=dict(Counter(i['code'] for r in present for i in r['stages'][stage]['issues'])))
    comparisons=[]
    packet_rows={r['review_id']:r for r in p['rows']}
    for r in annotations:
        if not r['stages']['repair_attempt']['present']:continue
        o=r['stages']['original']['fields'];c=r['stages']['repair_attempt']['fields']
        raw=packet_rows[r['review_id']]
        pairs=[(k,k,raw['original']['fields'][k]!=raw['repair_attempt']['fields'][k])
               for k in sorted(raw['original']['fields'].keys() & raw['repair_attempt']['fields'].keys())]
        # A reordered/new role is not a rewrite of the old role at that index.
        def role_identity(role):
            return (role['basis_id'],tuple(sorted(role['observation_ids'])))
        for i,role in enumerate(raw['original']['roles']):
            matches=[(j,x) for j,x in enumerate(raw['repair_attempt']['roles']) if role_identity(x)==role_identity(role)]
            if len(matches)>1:
                matches=[(j,x) for j,x in matches if x['reason_id']==role['reason_id']]
            if len(matches)==1:
                j,x=matches[0]
                pairs.append((f'evidence_roles[{i}]',f'evidence_roles[{j}]',x!=role))
        for field,target,changed in pairs:
            if changed:
                comparisons.append(dict(review_id=r['review_id'],field=field,
                    repair_field=target,original=o[field],repair_attempt=c[target],adopted=r['intervention']['repair_adopted']))
    # Unit is period for these diagnostic rates. A flag on another defect is
    # not evidence this particular defect was detected; accepted residuals below
    # expose that limitation.
    original_errors=[r for r in annotations if 'incorrect'in r['stages']['original']['dimensions'].values()]
    determinate_correct=[r for r in annotations if all(v=='correct' for v in r['stages']['original']['dimensions'].values())]
    unflagged_errors=[r['review_id'] for r in original_errors if not r['intervention']['initial_errors']]
    flagged_correct=[r['review_id'] for r in determinate_correct if r['intervention']['initial_errors']]
    summary['diagnostics']=dict(
        original_error_periods=len(original_errors),initially_unflagged_error_periods=len(unflagged_errors),
        initially_unflagged_error_review_ids=unflagged_errors,
        determinate_correct_original_periods=len(determinate_correct),flagged_correct_original_periods=len(flagged_correct),
        flagged_correct_review_ids=flagged_correct,
        harmful_correct_to_incorrect_fields=sum(x['original']['label']=='correct' and x['repair_attempt']['label']=='incorrect' for x in comparisons),
        harmful_correct_to_incorrect_adopted_fields=sum(x['original']['label']=='correct' and x['repair_attempt']['label']=='incorrect' and x['adopted'] for x in comparisons),
        correct_to_correct_rewritten_fields=sum(x['original']['label']==x['repair_attempt']['label']=='correct' for x in comparisons),
        correct_to_unverifiable_fields=sum(x['original']['label']=='correct' and x['repair_attempt']['label']=='unverifiable' for x in comparisons),
        rejected_attempts=sum(not r['intervention']['repair_adopted'] for r in annotations if r['stages']['repair_attempt']['present']))
    paired=[r for r in annotations if r['stages']['repair_attempt']['present']]
    def period_label(r,stage):
        values=r['stages'][stage]['dimensions'].values()
        return 'incorrect' if 'incorrect'in values else 'unverifiable' if 'unverifiable'in values else 'correct'
    summary['paired_repair_periods']={stage:dict(Counter(period_label(r,stage) for r in paired)) for stage in ('original','repair_attempt')}
    summary['paired_repair_periods']['n']=len(paired)
    newly_bad=[r for r in paired if period_label(r,'original')!='incorrect' and period_label(r,'repair_attempt')=='incorrect']
    summary['diagnostics']['new_error_after_repair_review_ids']=[r['review_id'] for r in newly_bad]
    summary['diagnostics']['new_error_after_repair_adopted_review_ids']=[r['review_id'] for r in newly_bad if r['intervention']['repair_adopted']]
    for stage in STAGES:
        present=[r for r in annotations if r['stages'][stage]['present']]
        summary[stage]['exclusive_period_labels']=dict(Counter(period_label(r,stage) for r in present))
        for counts in summary[stage]['dimensions'].values():
            judged=counts['correct']+counts['incorrect']
            applicable=sum(counts[k] for k in LABELS)-counts['not_applicable']
            counts['judged_correct_fraction']=counts['correct']/judged if judged else None
            counts['review_coverage']=(judged+counts['unverifiable'])/applicable if applicable else None
    summary['conditions']={condition:{stage:dict(n=sum(r['stages'][stage]['present'] for r in annotations if r['condition']==condition),
        incorrect=sum(r['stages'][stage]['present'] and period_label(r,stage)=='incorrect' for r in annotations if r['condition']==condition))
        for stage in STAGES} for condition in ('single_llm','generic_panel','specialist_panel')}
    for name,den,num in [('period_fp_rate','determinate_correct_original_periods','flagged_correct_original_periods'),
                         ('period_fn_rate','original_error_periods','initially_unflagged_error_periods')]:
        dd=summary['diagnostics'];dd[name]=dd[num]/dd[den] if dd[den] else None
    save(OUT/'ai_review.json',dict(review_version='ai_source_bounded_review_v1',review_date_kst='2026-10-21',
        methodology=dict(reviewer='Codex assistant; ai_review, not human review',human_reviewed_periods=0,
            reviewed_periods=360,distinct_texts_read=1728,distinct_role_citation_patterns_read=412,
            dedup='Exact text reused only as a language judgment; forecast sign, delivered RSI, citations and stage are checked per occurrence.',
            text_read_batches=[[1,220],[221,440],[441,660],[661,880],[881,1100],[1101,1320],[1321,1540],[1541,1728]],
            blindness='No outcome/label/score file used in this review. Same assistant had prior aggregate-score exposure in preceding task. Conditions and historical validator messages visible; not an independent/double-blind evaluation.',
            quality_scope='Source adherence, internal logic and stated assumptions. Correct does not mean a forecast will realize or multiplier is calibrated.',
            source_scope='Delivered excerpts and recorded market snapshots only; no new original-site/PDF inspection or historical-vintage certification.',
            calls=0,new_model_cost_usd=0,source_reused_workflows=120,source_reused_periods=360,
            nonapplicable='No repair attempt / no accepted final text is NA, never scored as correct. Future multiplier validity separately unverifiable for all 360.',
            aggregation='Within each dimension incorrect takes precedence over unverifiable; both underlying issues remain. Period diagnostic rates are descriptive and not sentence/issue detector accuracy.'),
        inputs={k:p[k] for k in ('source','queue')},summary=summary,rows=annotations,field_comparisons=comparisons))
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':
    materialize()
