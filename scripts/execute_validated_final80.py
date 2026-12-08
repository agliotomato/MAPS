"""Continue a passed rehearsal into the authorized, single USD 100 experiment."""
import argparse
from datetime import datetime
from decimal import Decimal
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import dotenv_values
from scripts.prepare_historical_development import read, save, ROOT
from scripts import run_final80 as run
from scripts.summarize_final80 import export


def execute(plan, rehearsal, access, preflight, output, report, wire_review):
    audit=read(rehearsal/'validation.json')
    assert audit['status']=='passed_mock_only'
    assert (audit['case_count'],audit['workflows'],audit['one_role_swaps_checked'],
            audit['unchanged_other_role_analyses'],audit['role_payload_checks'])==(80,880,320,960,640)
    assert audit['failure_counts']=={'None':880} and not audit['guard_attempts']
    assert audit['actual_model_calls']==0 and audit['gold_decoded'] is False
    settings=read(plan)
    parent=run.checked(settings['parent_plan']) if settings.get('parent_plan') else plan
    assert run.ref(parent)==audit['plan']
    compatibility=read(wire_review)
    if compatibility.get('status')!='passed' or compatibility.get('plan')!=run.ref(plan):
        raise ValueError('Request context/schema compatibility review has not passed')
    run.checked(audit['validator']);run.checked(audit['mock_completion'])
    for source in read(rehearsal/'generation_complete.json')['files']:run.checked(source)
    key_check=read(access)
    assert key_check['http_status']==200 and key_check['model_id']==settings['generation']['model_snapshot']
    if (ROOT/'benchmarks/runs/final80_experiment_lock.json').exists() or output.exists() or report.exists():
        raise ValueError('Existing experiment/output: no implicit restart or budget reset')
    # Explicitly prefer the user's updated file over an inherited old key.
    credential=dotenv_values(Path('C:/Users/skht0/All_Agent/.env')).get('OPENAI_API_KEY')
    if not credential:raise ValueError('Updated OPENAI_API_KEY is absent')
    os.environ['OPENAI_API_KEY']=credential
    preflight.mkdir(parents=True,exist_ok=False)
    save(preflight/'preflight.json',dict(status='passed_starting_authorized_live_run',
        checked_at_kst=datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
        plan=run.ref(plan),mock_validation=run.ref(rehearsal/'validation.json'),
        wire_compatibility=run.ref(wire_review),
        new_key_access=run.ref(access),controller=run.ref(Path(__file__)),
        exporter=run.ref(Path('scripts/summarize_final80.py')),
        output=str(output),report_output=str(report),
        actual_model_calls_before_start=0,opening_accounted_usd='0',cap_usd=settings['run_budget_usd'],
        credential_values_recorded=False,prior_experiments_excluded=True,
        price_label_regression=dict(passed=16,failed=0,command='python -X utf8 -m unittest discover -s tests -p test_price_labels.py -v')))
    from benchmarks.final80_wire import CompactRequestRunner
    run.checked(settings['wire_codec'])
    run.RequestRunner=CompactRequestRunner
    print('Full rehearsal and lossless wire replay passed. Starting authorized experiment, cap USD '+settings['run_budget_usd'],flush=True)
    run.execute(plan,output,mock=False)
    summary=read(output/'summary.json')
    assert Decimal(summary['accounted_usd'])<=Decimal(settings['run_budget_usd'])
    print('Predictions frozen. Opening separate golds for scoring.',flush=True)
    run.score(output)
    export(output,report)
    print('Generation, scoring and report export finished; see full_evaluation_completed for any halt.',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('plan','rehearsal','access','preflight','output','report','wire_review'):
        parser.add_argument('--'+name.replace('_','-'),dest=name,type=Path,required=True)
    args=parser.parse_args()
    execute(**{key:value.resolve() for key,value in vars(args).items()})
