"""Synthetic current-schema variants; never relabel a saved 14-day forecast as 1-day."""
from copy import deepcopy
import json


def with_one_day_abstention(saved):
    from benchmarks import contribution as c
    value = deepcopy(saved)
    for record in value['analyses']:
        record['input_sha256'] = c.sha(c.model_packet(value['packet'], record['role']))
        record['analysis'].pop('d14')
        record['analysis']['d1'] = dict(primary_evidence_id=None, supporting_evidence_ids=[],
            direction='판단 유보', mechanism='합성 1일 보류: 과거 실험 결과 아님.',
            counter_condition='1일 전망 근거를 추가 확인해야 한다.', missing='1일 모델 응답 없음.')
    final = json.loads(value['raw_final'])
    final['predictions'].pop('14')
    final['predictions']['1'] = dict(direction='ABSTAIN', selected_hypotheses=[], source_ids=[],
        observation='합성 회귀 입력이다.', hypothesis='1일 전망은 판단 유보한다.',
        counter_condition='1일 전망 근거를 추가 확인해야 한다.', limitations='과거 실험 결과 아님.')
    value['raw_final'] = json.dumps(final, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return value
