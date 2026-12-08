"""Offline human-review regressions and source-linked before/after evidence.

This runner imports no experiment client, price labels, or scoring module.
Use a new output directory for each verification; source artifacts are read-only.
"""
import argparse
import asyncio
import hashlib
import io
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

import domain_reasoning as d
from test_human_review_regressions import saved_case, wire, PACKET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--test-module', action='append', help='Explicit regression modules; use the frozen-packet module for an outcome-excluded run.')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    connect = socket.socket.connect
    def offline(sock, address):
        # Windows asyncio's wakeup pipe is implemented with loopback sockets.
        if isinstance(address, tuple) and address[0] in ('127.0.0.1', '::1'):
            return connect(sock, address)
        raise AssertionError('External network forbidden in this local verification')
    cases = []
    with patch.object(socket.socket, 'connect', offline):
        modules = args.test_module or ['test_human_review_regressions', 'test_citation_scope', 'test_negation_citation']
        suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in modules)
        log = io.StringIO()
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        for identifier in ('review_0052','review_0214','review_0036','review_0008'):
            case, original, payload = saved_case(identifier)
            revised = d.grounded_explanation(original, payload)
            record = dict(case=identifier, title=case['title'],
                scope='human-reviewed focus, not whole-period correctness or forecast performance',
                original=original.model_dump(), local_revision=revised.model_dump(),
                original_issues=d.forecast_semantic_issues(original,payload),
                revised_issues=d.forecast_semantic_issues(revised,payload),
                changes=revised.explanation_normalization or [],
                number_preserved=original.expected_return_pct == revised.expected_return_pct,
                multiplier_preserved=original.scale_multiple == revised.scale_multiple,
                counter_preserved=original.counter_condition == revised.counter_condition,
                citations_and_roles_preserved=[r.model_dump(exclude={'reason'}) for r in original.evidence_roles]
                    == [r.model_dump(exclude={'reason'}) for r in revised.evidence_roles])
            if case['stages']['repair_attempt']:
                _, attempted, _ = saved_case(identifier,'repair_attempt')
                record['archived_attempt_issues_now'] = d.forecast_semantic_issues(attempted,payload)
                _, _, legacy = saved_case(identifier,policy='evidence_roles_v15')
                async def replay(*unused):
                    return {'d'+case['horizon']: {k:v for k,v in wire(attempted).items() if k!='scale_multiple'}}
                forecasts, errors, audit = asyncio.run(d.repair_forecast_explanations(
                    {'d'+case['horizon']:wire(original)},legacy,replay))
                record['archived_patch_replay'] = dict(
                    mode='saved v15 envelope and saved attempted patch; local mock only',
                    repair_requested=audit is not None,
                    focused_horizon_accepted=getattr(forecasts,'d'+case['horizon']) is not None,
                    accepted=(audit or {}).get('accepted_horizons', []), rejection=(audit or {}).get('rejected_patch_errors'),
                    remaining_errors=errors)
            else:
                async def forbidden(*unused):
                    raise AssertionError('Focused local correction unexpectedly requested a model')
                forecasts, errors, _ = asyncio.run(d.repair_forecast_explanations(
                    {'d'+case['horizon']:wire(original,explicit=True)},payload,forbidden))
                record['current_wire_replay'] = dict(
                    mode='v32 shape adaptation of reviewed relative roles; no generated effects',
                    focused_horizon_accepted=getattr(forecasts,'d'+case['horizon']) is not None,
                    omitted_horizons_not_part_of_test=[h for h in errors if h!=case['horizon']])
            cases.append(record)
    sources = [PACKET, ROOT/'domain_reasoning.py', ROOT/'tests/test_human_review_regressions.py',
               ROOT/'scripts/compare_retrospective_evaluations.py',
               ROOT/'outputs/explanation_human_review_20261021_v1/human_decisions_20261021_v4.json']
    summary = dict(new_experiment_api_calls=0,new_model_responses=0,new_model_cost_usd=0,
        future_outcomes_used=False,test_modules=modules,tests=dict(run=result.testsRun,failures=len(result.failures),errors=len(result.errors)),
        sources={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        cases=cases,limits=['Selected regression cases, not a holdout accuracy estimate.',
                          'Bounded text recognition; unmatched or ambiguous claims still need review.',
                          'Multiple timestamps bypass the single-snapshot rule; that does not certify persistence.'])
    (output/'tests.log').write_text(log.getvalue(),encoding='utf-8')
    (output/'results.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary['tests']))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
