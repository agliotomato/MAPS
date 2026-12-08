"""Prepare a human review worksheet from saved files; never grant approval.

Read summaries/extracts to locate review targets. No web, model, price or label run.
Existing outputs are refused; the output schema cannot serve as a build manifest.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evidence_time import publication_before_cutoff

LEDGER = ROOT / 'docs/results/evaluation_input_provenance_20261017.json'
CROSSWALK = ROOT / 'docs/results/packet_source_crosswalk_20261017.json'
LEGACY = Path('C:/Users/skht0/All_Agent')
REGISTRY = LEGACY / 'benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json'
DRAFT = LEGACY / 'benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json'
DETAILS = {
    'samsung_q3': ('연결 매출86.1·영업이익12.2조원과 DS 매출33.1·영업이익7.0조원의 단위·범위가 맞는가?',
                   'HBM3E 판매/서버SSD 수요·일회성 비용과 HBM4 샘플/2026년 양산 계획을 구분했는가?'),
    'sk_q3': ('매출24.4489·영업이익11.3834·순이익12.5975조원을 서로 바꾸거나 확정 실적으로 표현하지 않았는가?',
              '4분기 HBM4 출하·다음 해 판매/투자 확대를 당시 계획으로 보존하고 K-IFRS 잠정치 한계를 적었는가?'),
    'fed_oct_statement': ('0.25%p 인하와 목표3.75~4.00%, Miran/Schmid의 서로 다른 반대 방향이 원 성명과 같은가?',
                          '12월1일 자산축소 종료 결정·고용 하방 위험·높은 물가를 당시 결정/평가로 표현했는가?'),
    'samsung_fy25': ('4분기93.8/20.1, 연간333.6/43.6, DS44.0/16.4조원을 매출/영업이익·기간별로 정확히 구분했는가?',
                     '01-08 잠정치와 01-29 실적 발표를 별도 판본으로 유지하고 후속 비교 수치로 소급 교체하지 않았는가?'),
    'samsung_q1_26': ('연결 매출133.9/영업이익57.2, DS 매출81.7/영업이익53.7조원을 구분했는가?',
                      'HBM4·SOCAMM2 판매 개시와 2분기 HBM4E 샘플 공급 계획을 실현/전망으로 나눴는가?'),
    'samsung_q4_guidance': ('대표값93/20조원과 매출92~94·영업이익19.9~20.1조원 범위/중앙값을 정확히 옮겼는가?',
                            '잠정 추정치임을 유지하고 01-29의93.8/20.1조원 발표로 덮어쓰지 않았는가?'),
    'samsung_q1_guidance': ('대표값133/57.2조원과 매출132~134·영업이익57.1~57.3조원 범위/중앙값을 정확히 옮겼는가?',
                            '잠정 추정치임을 유지하고 04-30의133.9/57.2조원 발표와 섞지 않았는가?'),
    'sk_fy25': ('연간97.1467/47.2063/42.9479조원과 4분기32.8267/19.1696/15.2460조원을 매출/영업이익/순이익 순으로 구분했는가?',
                'HBM·서버 일반 메모리 수요 설명은 회사 발표의 설명으로 한정하고 주가 상승 원인으로 확대하지 않았는가?'),
    'sk_q1_26': ('매출52.5763·영업이익37.6103·순이익40.3459조원의 숫자·단위·기간이 맞는가?',
                 'AI 인프라 수요와 HBM/서버DRAM/eSSD 판매 설명을 원문 수준으로 유지하고 목록/본문 날짜 차이를 숨기지 않았는가?'),
    'fed_dec25': ('0.25%p 인하와 목표3.50~3.75%가 맞으며 유지 결정으로 잘못 옮기지 않았는가?',
                  '고용 하방 위험·높은 물가·향후 자료와 위험 균형에 따른 조정을 확정 전망으로 바꾸지 않았는가?'),
    'fed_jan26': ('목표3.50~3.75% 유지가 맞으며 인하로 표현하지 않았는가?',
                  '견조한 활동·낮은 고용 증가·실업률 안정 조짐·높은 물가의 조건부 표현이 보존됐는가?'),
    'fed_mar26': ('목표3.50~3.75% 유지와 경제/고용/물가의 표현이 성명과 같은가?',
                  '중동 상황의 영향은 불확실하다는 평가를 실제 영향 확인으로 바꾸지 않았는가?'),
    'fed_apr26': ('목표3.50~3.75% 유지와 에너지 가격/물가 설명이 성명에 있는 내용인가?',
                  '중동·전망 불확실성을 이후 실현 결과 또는 한국 종목 가격 반응으로 확대하지 않았는가?'),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def prepare():
    cache = {}
    def raw(path):
        path = path.resolve()
        if path not in cache:
            cache[path] = path.read_bytes()
        return cache[path]
    def read(path):
        return json.loads(raw(path).decode('utf-8'))
    ledger, cross, registry, draft = map(read, (LEDGER, CROSSWALK, REGISTRY, DRAFT))
    prior = {(ROOT / x['path']).resolve(): x['sha256'] for x in ledger['source_files']}
    prior.update({(ROOT / x['path']).resolve(): x['observed_sha256'] for x in cross['file_inventory']})
    sources = {s['id']: (i, s) for i, s in enumerate(registry['sources'])}
    drafts = {r['id']: (i, r) for i, r in enumerate(draft['cases'])}
    documents, selected_links = [], 0
    for doc in ledger['documents']:
        source_id = doc['id']
        index, source = sources[source_id]
        asset = next(a for a in cross['assets'] if a['asset_id'] == 'doc:' + source_id)
        summary_hash = sha(source['content'].encode('utf-8'))
        assert summary_hash == doc['summary_utf8_sha256'] == asset['recorded_summary_utf8_sha256']
        encoded = json.dumps(source['content'], ensure_ascii=False)
        lines = raw(REGISTRY).decode('utf-8').splitlines()
        summary_lines = [i+1 for i, line in enumerate(lines) if '"content": ' + encoded in line]
        assert len(summary_lines) == 1, 'ambiguous registry content line'
        summary_ref = dict(file=REGISTRY.as_posix(), pointer=f'/sources/{index}/content',
                           line=summary_lines[0], utf8_sha256=summary_hash)
        raw_file = Path(doc['raw_file_ref'])
        assert sha(raw(raw_file)) == source['raw_sha256']
        raw_ref = dict(file=raw_file.as_posix(), sha256=sha(raw(raw_file)),
                       format=doc['raw_format'], selector=doc['source_url_or_original_path'])
        extracts = []
        for f in doc['verification_files']:
            path = Path(f['file_ref'])
            lines = raw(path).decode('utf-8').splitlines()
            anchors = [dict(text=a, lines=[i+1 for i, line in enumerate(lines) if a in line]) for a in f['anchors']]
            assert all(a['lines'] for a in anchors), 'missing saved search anchor'
            extracts.append(dict(file=path.as_posix(), sha256=sha(raw(path)), anchors=anchors))
        uses = []
        for case in cross['cases']:
            if source_id not in case['selected_document_ids']:
                continue
            old_id = case['id'].replace('MAPS-V2-', 'KR-EVALUATION-')
            ci, old = drafts[old_id]
            matches = [(i, e) for i, e in enumerate(old['evidence']) if e['id'] == source_id]
            assert len(matches) == 1
            ei, evidence = matches[0]
            assert evidence['content'] == source['content'], 'case summary differs from registry'
            pub = asset['publication']
            start = datetime.fromisoformat(pub['start_inclusive'])
            end = datetime.fromisoformat(pub['end_exclusive']) if pub['end_exclusive'] else None
            assert publication_before_cutoff(start, end, datetime.fromisoformat(case['as_of']))
            uses.append(dict(case_id=case['id'], cutoff=case['as_of'], legacy_case_id=old_id,
                             summary_copy_pointer=f'/cases/{ci}/evidence/{ei}/content',
                             recorded_time_pass=True, historical_availability_approved=False))
        selected_links += len(uses)
        pub = asset['publication']
        time_note = doc['date_basis']
        if source_id == 'sk_q1_26':
            time_note += ' 목록425행의 해당 기사 URL과436행의 날짜를 함께 대조한다.467행의 다른 날짜 검색 결과와 혼동하지 않는다.'
        if source_id == 'samsung_q1_26':
            time_note += ' 08:55 표기가 최초 공개인지 수정 시각인지 확인하기 전 날짜 정밀도를 유지한다.'
        questions = [
            ('C1', 'content', f'{doc["title"]}의 발행 주체·문서 종류·관측 종료일{doc["data_as_of"]}가 요약과 맞는가?'),
            ('C2', 'content', DETAILS[source_id][0]),
            ('C3', 'content', DETAILS[source_id][1]),
            ('C4', 'content', '원문 없는 인과·과장·중요 한계 누락, 이후 주가/실적/정책 결과, 현재 페이지 AI Summary·추천 기사 혼입이 없는가?'),
            ('A1', 'availability', '발표 표기와 원 시간대를 확인했는가? ' + time_note),
            ('A2', 'availability', '기록된 전체 공개 범위가 연결된 모든 사례의09:00 KST 이전이라는 근거가 있는가? 수집시각을 공개시각으로 대체하지 않았는가?'),
            ('V1', 'historical_version', '해당 cutoff 전에 존재한 원문/공식 아카이브·배포기록과 지금 보존한 내용이 같은가? 판본 식별자·보존시각·내용 비교 근거를 적었는가?'),
            ('V2', 'historical_version', '정정/수정 이력·후속 확정치와 최초 판본을 구분하고 요약이 참조한 판본을 고정했는가? 미확인 이력을 수정 없음으로 처리하지 않았는가?'),
        ]
        reviews = []
        for qid, category, question in questions:
            locations = ['summary', 'raw_source', 'supporting_extracts'] if category == 'content' else ['raw_source', 'supporting_extracts']
            reviews.append(dict(id=qid, category=category, question=question, candidate_location_fields=locations,
                status='pending', reviewer=None, reviewed_at=None, evidence_refs=[], notes=None))
        documents.append(dict(id=source_id, title=doc['title'], company_codes=doc['company_codes'],
            family=doc['family'], roles=asset['roles'], official_url=doc['source_url_or_original_path'],
            raw_source=raw_ref, supporting_extracts=extracts, summary=summary_ref,
            legacy_summary_file=DRAFT.as_posix(), uses=uses, publication=pub,
            publication_conflict=doc['date_conflict'], retrieved_at=doc['retrieved_at'],
            observation_period_end=doc['data_as_of'], normalization=asset['normalization'],
            approval_categories={k:'pending' for k in ('content','availability','historical_version')},
            reviewer=None, reviewed_at=None, contemporary_version_ref=None, approval_subject_sha256=None,
            questions=reviews, status='pending_human_review'))
    inventory = []
    for path, data in cache.items():
        digest = sha(data)
        if path in prior:
            assert digest == prior[path], 'preserved file changed: ' + str(path)
        inventory.append(dict(file=path.as_posix(), sha256=digest, prior_sha256=prior.get(path),
                              prior_hash_matched=digest == prior[path] if path in prior else None))
    assert len(documents) == 13 and set(DETAILS) == {d['id'] for d in documents}
    assert selected_links == 85 and len({u['case_id'] for d in documents for u in d['uses']}) == 40
    assert all(len(d['questions']) == 8 and all(q['status']=='pending' for q in d['questions']) for d in documents)
    return dict(format='maps_document_human_checklist_v1', status='prepared_not_reviewed',
        is_model_input=False, execution_enabled=False, eligible_packets=0, approved_documents=0,
        counts=dict(documents=13, cases=40, document_case_links=85, questions=104, approval_categories=39,
                    raw_source_files=len({d['raw_source']['file'] for d in documents}),
                    supporting_files=len({e['file'] for d in documents for e in d['supporting_extracts']}),
                    source_files_hashed=len(inventory), prior_hash_matches=sum(x['prior_hash_matched'] is True for x in inventory)),
        documents=documents, input_files=inventory,
        validation=dict(summary_hash_matches=13, selected_summary_copies_equal=selected_links,
            cases_preserved=40, all_question_results_pending=True, recorded_time_checks=selected_links,
            historical_availability_authenticated=False),
        new_exposure_event=dict(id='E09', record_date='2026-10-17', exact_first_view_time=None,
            category='saved_summary_and_extract_locator_review', document_ids=[d['id'] for d in documents],
            affected_cases=sorted({u['case_id'] for d in documents for u in d['uses']}),
            containers_parsed=dict(registry_entries=len(registry['sources']), legacy_draft_cases=len(draft['cases'])),
            beyond_selected_scope='Containers also include other sources/cases; preparatory inspection may expose them. No unseen claim.',
            human_review=False, model_input_loaded=False),
        execution=dict(network_calls=0, model_api_calls=0, project_api_cost_usd=0, model_payload_loads=0,
            human_reviews=0, independent_ai_reviews=0, arima_fits=0, labels_generated=0,
            forecasts_generated=0, production_code_changes=0))


def link(label, path, line=None):
    return f'[{label}](<{path}' + (f':{line}' if line else '') + '>)'


def render(data):
    lines = ['# 문서13개 사람 검수용 체크시트', '',
        '**2026-10-17 · 준비 완료 / 사람 검수·승인 대기.** 원문·보조 추출문·기존 요약의 위치를 연결했다. '
        '13문서의8질문씩104항목과 내용/공개시각/당시 판본39개 판정은 모두 대기다. 실제 적격 입력은0/40이다.', '',
        '## 작성 방법', '',
        '- 각 문서의 기존 요약 링크를 열고 보존 원문과 대조한다. 보조 추출문은 검색을 돕는 자료이며 원문 전체와 같다고 가정하지 않는다.',
        '- 각 질문에 `확인 / 수정 필요 / 대기` 중 하나와 근거 파일·행 또는 JSON Pointer, 검수자, 시각, 메모를 남긴다. 모르면 대기로 둔다.',
        '- 아래 질문의 숫자와 표현은 **기존 요약의 검수 대상**이며 이번에 사실로 승인한 내용이 아니다. 링크/검색어/해시 일치는 위치 확인이다.',
        '- 문서별 세 판정과 검수자·시각·판본 근거가 갖춰져도 이 체크시트는 생성기 승인 파일이 아니다. 정규화 파일 생성 후 새 해시로 별도 승인을 연결한다.',
        '- 공식 URL은 기존 원 출처 식별용이다. 현재 페이지를 새로 열어 얻은 내용만으로 과거 판본을 인증하지 않는다. 이번 신규 웹 조회는 없다.', '',
        '기존 요약은 `sources.json`의 `content`에 있다. 사례별 복사본은 `inputs.document_draft.json`에 있다. '
        '**구 초안의 다음날00시 cutoff·7/14/30거래일 질문은 이번09시·1/7/30달력일 규약과 다르므로 재사용하지 않는다.** '
        '아래 JSON Pointer는 요약 위치만 가리킨다.', '',
        '[기계 판독 체크시트](results/document_human_checklist_20261017.json) · '
        '[위치/무결성 검증](results/document_human_checklist_validation_20261017.json) · '
        '[40개 입력 대응표](COMMON_PACKET_SOURCE_MAP_20261017.md)', '',
        '## 문서 목록', '', '| 문서 | 연결 사례 | 기록된 공개값 | 세 판정 |', '|---|---:|---|---|']
    for d in data['documents']:
        lines.append(f'| [{d["id"]}](#{d["id"].replace("_", "-")}) · {d["title"]} | {len(d["uses"])} | '
                     f'{d["publication"]["original_value"]} | 내용/시각/판본 모두 대기 |')
    for d in data['documents']:
        pub = d['publication']; first = d['uses'][0]
        start = datetime.fromisoformat(pub['start_inclusive']).astimezone(ZoneInfo('Asia/Seoul')).isoformat()
        end = datetime.fromisoformat(pub['end_exclusive']).astimezone(ZoneInfo('Asia/Seoul')).isoformat()
        lines += ['', '## ' + d['id'].replace('_', '-'), '', '**' + d['title'] + '**', '',
            '- 원 출처: [공식 발표](' + d['official_url'] + '). 보존본: ' +
            link(d['raw_source']['format'], d['raw_source']['file']) + '.',
            '- 기존 요약: ' + link('레지스트리 해당 행', d['summary']['file'], d['summary']['line']) +
            ' · JSON Pointer `' + d['summary']['pointer'] + '`.',
            '- 첫 사례 복사본: ' + link('구 초안', d['legacy_summary_file']) + ' · `' +
            first['summary_copy_pointer'] + '`. 전체' + str(len(d['uses'])) + '개 연결 위치는 JSON `uses`에 있다.']
        for e in d['supporting_extracts']:
            anchor_text = '; '.join('`' + a['text'] + '` → ' + ','.join(map(str,a['lines'])) + '행' for a in e['anchors'])
            lines.append('- 보조 검색 위치: ' + link(Path(e['file']).name, e['file'], e['anchors'][0]['lines'][0]) + ' — ' + anchor_text)
        lines += [f'- 공개 범위: **[{start}, {end}) KST** · 원 시간대 `{pub["original_timezone"]}` · 정밀도 `{pub["original_precision"]}`.',
            f'- 관측 종료일 `{d["observation_period_end"]}` / 수집시각 `{d["retrieved_at"]}`. 수집시각은 공개시각이 아니다.',
            '- 적용 사례: ' + ', '.join('`' + u['case_id'] + '`' for u in d['uses']) + '.',
            '- 요약 UTF-8 SHA-256: `' + d['summary']['utf8_sha256'] + '`. 정규화 파일 해시와 구분한다.',
            '- 검수자: **대기** / 검수시각(시간대 포함): **대기** / 당시 판본 근거: **대기**.', '',
            '| 번호·영역 | 확인 질문 | 판정 / 근거·메모 |', '|---|---|---|']
        for q in d['questions']:
            name={'content':'내용','availability':'시각','historical_version':'판본'}[q['category']]
            lines.append(f'| {q["id"]}·{name} | {q["question"]} | 대기 / ___ |')
        lines += ['', '**문서 종합: 내용 대기 · 공개시각 대기 · 당시 판본 대기.**', '']
    lines += ['## 검증 범위와 다음 작업', '',
        '기존 요약13개 UTF-8 해시와 선택된 사례의85복사본이 일치하며, 보조14파일의 검색어 위치를 연결했다. '
        '기록된 시간 범위로85연결이 cutoff 전임을 확인했으나 당시 공개 사실을 인증하지 않는다. '
        '원본12파일을 포함한 전체 입력 해시는 기계 판독 JSON에 있다. 질문104개를 사람 검수104건으로 세지 않는다.', '',
        '요약 레지스트리31항목·구 초안60사례를 파싱해 대상13문서/40사례를 연결했다. '
        '선택 범위 밖 자료의 준비 열람 가능성까지 E09로 기록한다. 보조 추출문을 읽었으며 '
        '이는 사람 승인·독립 AI 사실 검토·모델 입력 적재와 다르다. 기존E01~E08과 미노출 미인증 상태를 유지한다.', '',
        '- 바로 시작: 첫 문서 `samsung_q3`의 C1~C4를 사람이 원문/요약과 대조하고 근거·메모를 작성한다. '
        '기계적으로 준비 가능한 후속 작업은 가격40창·달력40대상의 공개시각/판본/조정 근거 체크시트다.',
        '- 공식 자료/사람 판단 대기: 13문서 내용 검수·당시 판본, 하이닉스 Q1 목록04-22/본문04-23, '
        '삼성전자 Q1 08:55 표기의 성격. 가격/달력·기업행동 범위·팀 노출 승인도 별도다.',
        '- 사용자 지정 대기: 삼성전자 배당락4건, 하이닉스73주 취득일/정산·남은 보상 수량·02-06 표기 이유. 이번 재조회/문의 없음.',
        '- 기존 요약이나 원본을 수정할 때는 새 검수 판본을 만들어 변경 이유·이전/이후 해시를 남긴다. '
        '그 수정으로 영향을 받는 사례를 `uses`에서 찾아 다시 검수한다. 이전 실험/증거는 덮어쓰지 않는다.', '',
        '생산 코드·평가 규칙은 변경하지 않았다. 모델/API·네트워크·실제 정답/예측 생성0, 추가 프로젝트 API 비용$0. '
        '앞서 통과한 전체183개 회귀는 반복하지 않았다.', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json-output', required=True)
    parser.add_argument('--markdown-output', required=True)
    args = parser.parse_args()
    paths = [Path(args.json_output), Path(args.markdown_output)]
    if paths[0].resolve() == paths[1].resolve() or any(p.exists() for p in paths):
        raise FileExistsError('Use two distinct new output paths')
    data = prepare()
    texts = [json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', render(data)]
    for path, text in zip(paths, texts):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
    print(json.dumps(data['counts'], ensure_ascii=False))


if __name__ == '__main__':
    main()
