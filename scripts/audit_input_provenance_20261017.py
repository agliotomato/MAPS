"""Offline, audit-only ledger. No prices/labels/packets/predictions are generated.

Reuses preserved MAPS / All_Agent metadata and hashes; never certifies a
historical version from a later download. Output files must be new paths.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
KST = ZoneInfo("Asia/Seoul")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def publication_bounds(source):
    value = source["published_at"]
    zone = ZoneInfo(source["publication_timezone"])
    if source["publication_precision"] == "day":
        start = datetime.fromisoformat(value).replace(tzinfo=zone)
        end = start + timedelta(days=1)
    else:
        start = datetime.fromisoformat(value)
        if start.tzinfo is None:
            raise ValueError("Naive publication timestamp")
        end = start + timedelta(minutes=1) if source["publication_precision"] == "minute" else start
    return start, end


def time_gate(source, cutoff):
    start, end = publication_bounds(source)
    if not source.get("date_verified"):
        return "publication_unverified"
    if source["data_as_of"] > cutoff.astimezone(KST).date().isoformat():
        return "observation_after_cutoff"
    # Day/minute metadata describes a half-open interval, not an invented instant.
    if not (end <= cutoff if end > start else start < cutoff):
        return "not_proven_strictly_before_cutoff"
    return "recorded_time_only_pass"


def select_documents(sources, code, cutoff):
    relevant = [s for s in sources if not s["company_codes"] or code in s["company_codes"]]
    decisions = {s["id"]: time_gate(s, cutoff) for s in relevant}
    visible = [s for s in relevant if decisions[s["id"]] == "recorded_time_only_pass"]
    chosen = []
    def latest(family):
        rows = [s for s in visible if s["family"] == family]
        key = (lambda s: (s["data_as_of"], s["published_at"][:10], bool(s.get("periodic_filing")))) if family != "fomc" else (lambda s: s["published_at"])
        if not rows:
            return None
        rows.sort(key=key)
        if len(rows) > 1 and key(rows[-1]) == key(rows[-2]):
            raise ValueError("Unresolved document selection tie")
        return rows[-1]
    financial = latest("earnings")
    if financial:
        chosen.append(financial["id"])
    guidance = latest("guidance")
    if guidance and (not financial or guidance["data_as_of"] > financial["data_as_of"]):
        chosen.append(guidance["id"])
    fed = latest("fomc")
    if fed:
        chosen.append(fed["id"])
    return chosen, decisions


def build(legacy):
    inventory = {}
    checks = []
    def check(name, condition):
        if not condition:
            raise ValueError(name)
        checks.append(name)
    def record(path, expected=None):
        path = Path(path).resolve()
        key = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()
        actual = digest(path)
        entry = inventory.setdefault(key, {"path": key, "sha256": actual, "prior_record_sha256": None})
        if expected:
            check("hash:" + key, actual == expected)
            entry["prior_record_sha256"] = expected
        return key
    def read(path, expected=None):
        record(path, expected)
        return json.loads(Path(path).read_text(encoding="utf-8"))
    runs = legacy / "benchmarks/runs"
    protocol = read(ROOT / "benchmarks/contribution_protocol_v2.json")
    record(ROOT / "evidence_time.py")
    dates = read(ROOT / "docs/results/evaluation_data_audit_20261016.json")
    prices = read(ROOT / "docs/results/evaluation_input_audit_20261017.json")
    scope = runs / "domestic_evaluation_scope_20261008_v1"
    manifest = read(scope / "manifest.json")
    registry_path = "benchmarks/runs/domestic_evaluation_followup_20261008_v3/sources.json"
    registry = read(legacy / registry_path, manifest["inputs"][registry_path])
    draft = read(scope / "inputs.document_draft.json", manifest["outputs"]["inputs.document_draft.json"])
    selection = read(scope / "selection_audit.json", manifest["outputs"]["selection_audit.json"])
    read(scope / "source_review.json", manifest["outputs"]["source_review.json"])
    policy_path = "benchmarks/domestic/evidence_scope_v1.json"
    policy = read(legacy / policy_path, manifest["inputs"][policy_path])
    read(legacy / "benchmarks/runs/domestic_protocol_20261006_v1/candidates.json",
         manifest["inputs"]["benchmarks/runs/domestic_protocol_20261006_v1/candidates.json"])
    codes = protocol["companies"]
    source_rows = [s for s in registry["sources"] if s["family"] in policy["source_families"] and (not s["company_codes"] or set(codes) & set(s["company_codes"]))]
    documents = []
    for s in source_rows:
        raw_ref = record(legacy / s["raw_path"], s["raw_sha256"])
        verified_files = []
        for f in s["verification_files"]:
            path = legacy / f["path"]
            ref = record(path, f["sha256"])
            content = path.read_text(encoding="utf-8")
            check("anchors:" + s["id"] + ":" + f["path"], all(a in content for a in f["anchors"]))
            verified_files.append({"file_ref": ref, "anchors": f["anchors"]})
        start, end = publication_bounds(s)
        documents.append({k: s[k] for k in ("id", "title", "company_codes", "domains", "family", "published_at", "publication_precision", "publication_timezone", "data_as_of", "date_basis", "retrieved_at", "raw_format", "content_kind", "source_url_or_original_path")} | {
            "publication_interval_kst": {"start_inclusive": start.astimezone(KST).isoformat(), "end_exclusive": end.astimezone(KST).isoformat()},
            "raw_file_ref": raw_ref, "verification_files": verified_files,
            "summary_utf8_sha256": hashlib.sha256(s["content"].encode("utf-8")).hexdigest(),
            "snapshot_preserved": True, "contemporary_version_ref": None,
            "historical_version_verified": s["historical_version_verified"],
            "human_summary_reviewed": s["human_summary_reviewed"],
            "date_conflict": s.get("date_conflict"), "eligible": False,
        })
    check("13_relevant_documents", len(documents) == 13)
    check("no_historical_or_human_approval", all(not s["historical_version_verified"] and not s["human_summary_reviewed"] for s in documents))

    price_sources = []
    for s in prices["sources"]["prices"]:
        price_sources.append({"code": s["code"], "file_ref": record(ROOT / s["path"], s["sha256"]), "retrieved_at": s["retrieved_at"], "source_url": s["source_url"], "adjusted": s["adjusted"], "available_at": None, "contemporary_version_ref": None, "historical_version_verified": False})
    calendars = []
    receipts = {2025: runs / "domestic_price_validation_20261006_v1/calendar_receipt.json", 2026: runs / "domestic_evaluation_readiness_20261007_v1/calendar_2026_receipt_retry.json"}
    for year, s in zip((2024, 2025, 2026), prices["sources"]["calendars"]):
        p = Path(s["path"])
        ref = record(p if p.is_absolute() else ROOT / p, s["sha256"])
        receipt = read(receipts[year]) if year in receipts else s
        check("calendar_receipt_hash:" + str(year), receipt["sha256"] == s["sha256"])
        calendars.append({"year": year, "file_ref": ref, "retrieved_at": receipt.get("retrieved_at", receipt.get("retrieved_at_utc")), "available_at": None, "contemporary_version_ref": None, "historical_version_verified": False})

    exposure = []
    def event(event_id, date, category, paths, description):
        refs = [record(p) for p in paths]
        exposure.append({"id": event_id, "record_date": date, "exact_exposure_time": None,
                         "date_basis": "preserved dated audit/run record; not file mtime or an invented first-view timestamp",
                         "category": category, "evidence_files": refs, "description": description})
    event("E01", "2026-10-08", "document_selection_and_preprocessing_development", [scope / "manifest.json", scope / "selection_audit.json", scope / "inputs.document_draft.json"], "40/40 are a subset of 60 historical draft cases. AI-curated summaries and selection/order rules inspected; not a live forecast.")
    mock = runs / "domestic_evaluation_execution_prep_20261008_v2"
    mock_manifest = read(mock / "manifest.json")
    mock_inputs = read(mock / "inputs.mock.json", mock_manifest["outputs"]["inputs.mock.json"])
    mock_summary = read(mock / "summary.json", mock_manifest["outputs"]["summary.json"])
    draft_ref = "benchmarks/runs/domestic_evaluation_scope_20261008_v1/inputs.document_draft.json"
    check("mock_reuses_preserved_draft", mock_manifest["inputs"][draft_ref] == digest(scope / "inputs.document_draft.json"))
    check("mock_no_live_calls_or_real_gold", mock_summary["real_model_calls"] == mock_summary["gold_labels_generated"] == 0)
    event("E02", "2026-10-08", "execution_mock_development", [mock / "manifest.json", mock / "summary.json", mock / "inputs.mock.json"], "60 old cases / 180 workflows / 660 mock positions; current cohort is 40 of those cases. Zero real model calls. Old horizons/cutoff are not v2 predictions.")
    scoring = runs / "domestic_evaluation_scoring_prep_20261010_v1"
    scoring_manifest = read(scoring / "manifest.json")
    scoring_summary = read(scoring / "summary.json", scoring_manifest["outputs"]["summary.json"])
    check("scoring_reuses_preserved_draft", scoring_manifest["inputs"][draft_ref] == digest(scope / "inputs.document_draft.json"))
    check("scoring_no_live_calls_or_real_gold", scoring_summary["real_model_calls"] == scoring_summary["real_gold_labels_generated"] == 0)
    event("E03", "2026-10-10", "synthetic_scoring_development", [scoring / "manifest.json", scoring / "summary.json"], "Saved mocks and index-based synthetic labels tested scorer/statistics. Not observed stock outcomes or live forecasting performance.")
    old_prices = runs / "domestic_evaluation_prices_20261008_v1/audit_summary.json"
    old_price_audit = read(old_prices)
    event("E04", "2026-10-08", "retrospective_price_audit", [old_prices, runs / "domestic_evaluation_prices_20261008_v1/methodology.json"], "Historical and future endpoint price values were processed/available in data review. This does not prove every value was consciously viewed or used to tune a model.")
    event("E05", "2026-10-16", "retrospective_v2_endpoint_audit", [ROOT / "docs/results/evaluation_data_audit_20261016.json"], "V2 prior-close and 1/7/30-day endpoints numerically compared; price-outcome data review exposure, not a generated forecast/label score.")
    event("E06", "2026-10-17", "retrospective_price_calendar_corporate_action_audit", [ROOT / "docs/results/evaluation_input_audit_20261017.json", ROOT / "docs/results/corporate_action_effective_audit_20261017.json", ROOT / "docs/results/hynix_february_dates_audit_20261017.json"], "40 price windows / 120 endpoints checked with later KRX downloads. Corporate-action findings are audit-only; occurrence before cutoff does not make a later disclosure available then.")
    event("E07", "2026-10-17", "provenance_ledger_review", [ROOT / "scripts/audit_input_provenance_20261017.py"], "This ledger rechecks metadata/hashes and date selection; no price values, labels, model responses or outcome-conditioned case selection generated.")

    live_inventory = []
    live_pairs = set()
    for p in sorted(runs.glob("domestic_live_development_20261006_*/results.json")):
        results = read(p)
        ids = sorted({row["case_id"] for row in results})
        for case_id in ids:
            m = re.fullmatch(r"KR-DEVELOPMENT-(\d{8})-(\d{6})", case_id)
            check("known_live_id:" + case_id, m is not None)
            day = datetime.strptime(m[1], "%Y%m%d").date().isoformat()
            live_pairs.add((day, m[2]))
        live_inventory.append({"file_ref": record(p), "recorded_case_ids": ids, "recorded_workflows": len(results)})
    check("eight_domestic_live_archives", len(live_inventory) == 8)
    # Separate later diagnostics: recorded case dates, not an exhaustive live-request audit.
    later_inputs = []
    for name in ("contribution_live_prepare_20261015_v2", "peer_review_20261016_prepare_v2"):
        p = runs / name / "inputs.json"
        rows = read(p)
        if isinstance(rows, dict):
            rows = rows["cases"]
        later_inputs.append({"file_ref": record(p), "kind": "prepared_input_not_proof_of_every_execution", "case_metadata": [{k: row.get("packet", row)[k] for k in ("id", "company_code", "as_of")} for row in rows]})
    plan_path = runs / "price_chronology_20261016_prepare_v1/plan.json"
    plan = read(plan_path)
    later_inputs.append({"file_ref": record(plan_path), "kind": "retrospective_price_diagnostic_plan", "case_count": len(plan["cases"]), "analysis_dates": sorted({x["anchor"] for x in plan["cases"]}), "development_last_outcome": plan["development_last_outcome"]})
    independent_path = runs / "independent_reasoning_20261015_prepared_v1/stored_real/input.json"
    independent = read(independent_path)
    later_inputs.append({"file_ref": record(independent_path), "kind": "stored_real_tool_input", "context": independent["context"], "limits": "2026-10-13 current-information development, after all planned cutoffs; not a historical evaluation packet."})

    draft_map = {x["id"]: x for x in draft["cases"]}
    old_selections = {x["id"]: x["selected_ids"] for x in selection["cases"]}
    mock_ids = {x["id"] for x in mock_inputs["cases"]}
    windows = {(w["analysis_date"], w["code"]): w for w in prices["windows"]}
    date_map = {x["analysis_date"]: x for x in dates["date_rows"]}
    cases = []
    for day in protocol["cases"]["analysis_dates"]:
        for code in codes:
            old_id = f"KR-EVALUATION-{day.replace('-', '')}-{code}"
            cutoff = datetime.fromisoformat(day + "T09:00:00+09:00")
            chosen, decisions = select_documents(source_rows, code, cutoff)
            check("draft_and_mock_identity:" + old_id, old_id in draft_map and old_id in mock_ids)
            check("draft_selection_identity:" + old_id, [x["id"] for x in draft_map[old_id]["evidence"]] == old_selections[old_id])
            window = windows[(day, code)]
            check("prior_252_window:" + old_id, window["observed"] == window["expected"] == 252 and window["end"] == date_map[day]["base_session"] < day)
            check("matched_v2_cutoff:" + old_id, date_map[day]["as_of"] == cutoff.isoformat())
            cases.append({"ledger_case_id": f"MAPS-V2-{day.replace('-', '')}-{code}", "legacy_case_id": old_id,
                          "analysis_date": day, "company_code": code, "cutoff": cutoff.isoformat(), "legacy_cutoff": draft_map[old_id]["as_of"],
                          "base_session": date_map[day]["base_session"], "arima_window": {k: window[k] for k in ("start", "end", "expected", "observed", "raw_date_close_sha256")},
                          "price_source_code": code, "calendar_years": [2024, 2025, 2026], "selected_document_ids": chosen, "legacy_selected_document_ids": old_selections[old_id],
                          "document_selection_changed": chosen != old_selections[old_id], "publication_checks": decisions,
                          "exposure_event_ids": [e["id"] for e in exposure],
                          "exact_case_in_scanned_domestic_live_results": (day, code) in live_pairs,
                          "unlogged_team_exposure": "unknown_requires_declaration", "outcome_conditioned_tuning": "not_established_by_these_records",
                          "unseen_holdout_certified": False, "common_packet_sha256": None, "eligible": False,
                          "blocking_issue_ids": ["P01", "P02", "P03", "P04", "P05", "P06"]})
    expected = {(d, c) for d in protocol["cases"]["analysis_dates"] for c in codes}
    check("exact_40_case_cohort", len(cases) == len(expected) == 40 and set(windows) == expected)
    check("execution_gate_unchanged", protocol["execution_enabled"] is False and protocol["cases"]["eligible_packets"] == 0)
    check("legacy_price_audit_case_coverage", {c["legacy_case_id"] for c in cases}.issubset({r["id"] for r in old_price_audit["cases"]}))
    # Meaningful boundaries absent from the actual 13 documents: equality and day precision.
    fixture = {"published_at": "2026-04-08T09:00:00+09:00", "publication_precision": "second", "publication_timezone": "Asia/Seoul", "data_as_of": "2026-03-31", "date_verified": True}
    cutoff = datetime.fromisoformat("2026-04-08T09:00:00+09:00")
    check("exact_cutoff_excluded", time_gate(fixture, cutoff) != "recorded_time_only_pass")
    check("one_second_before_allowed", time_gate(fixture | {"published_at": "2026-04-08T08:59:59+09:00"}, cutoff) == "recorded_time_only_pass")
    check("same_day_day_only_excluded", time_gate(fixture | {"published_at": "2026-04-08", "publication_precision": "day"}, cutoff) != "recorded_time_only_pass")
    check("prior_day_day_only_allowed", time_gate(fixture | {"published_at": "2026-04-07", "publication_precision": "day"}, cutoff) == "recorded_time_only_pass")
    counts = Counter(s for c in cases for s in c["selected_document_ids"])
    return {"audit_date_kst": "2026-10-17", "status": "ledger_prepared_not_historical_input_approval", "is_model_input": False,
            "execution_enabled": False, "eligible_packets": 0, "human_reviews": 0, "new_model_api_calls": 0, "new_network_calls": 0, "new_experiment_cost_usd": 0,
            "new_labels_generated": 0, "model_responses_reused": 0, "arima_fits": 0,
            "source_selection_rule": "Audit reapplication of preserved earnings/guidance/FOMC scope, to v2 09:00 strict cutoff. Not a frozen v2 model packet or adoption of old 60-day price window / old question.",
            "counts": {"cases": len(cases), "dates": len(expected) // len(codes), "documents": len(documents), "selected_document_links": sum(counts.values()), "selected_document_case_counts": dict(counts), "changed_document_selections": sum(c["document_selection_changed"] for c in cases), "cases_with_document_and_mock_exposure": len(cases), "cases_with_retrospective_price_audit_exposure": len(cases), "cases_in_scanned_domestic_live_results": sum(c["exact_case_in_scanned_domestic_live_results"] for c in cases)},
            "documents": documents, "price_sources": price_sources, "calendars": calendars, "exposure_events": exposure,
            "domestic_live_inventory": live_inventory, "later_diagnostic_inputs": later_inputs, "cases": cases,
            "pending": [
                {"id": "P01", "item": "Prices/calendar: original availability and contemporary revision history, not October retrieval timestamps.", "dependency": "external_version_evidence"},
                {"id": "P02", "item": "13 document originals/contemporary versions and human summary checks; macro observation periods are not release dates.", "dependency": "external_version_evidence_and_human_review"},
                {"id": "P03", "item": "Exposure adjudication: teammate/manual/other logs and outcome-conditioned tuning unknown. These 40 cases cannot be certified unseen. Retrospective diagnostic scope or a fresh cohort requires an explicit protocol revision before forecasts; never silently delete cases.", "dependency": "team_declaration_and_protocol_decision"},
                {"id": "P04", "item": "Corporate-action/market-status completeness plus deferred official explanations. 2/6 label reason, remaining deliveries, 73 shares/settlement and Samsung four ex-dividend dates stay waiting.", "dependency": "external_official_material"},
                {"id": "P05", "item": "Build and human-review identical v2 common packets only after source approval. No packet hash exists; old questions/cutoff/horizons/price windows must not be reused.", "dependency": "P01_P02_P03_P04"},
                {"id": "P06", "item": "Production time filter currently allows an exact timestamp equal to cutoff. This audit excludes equality; no selected real document hits it. Add strict-before behavior and boundary checks in the packet build path before freezing.", "dependency": "independent_implementation_work"}],
            "limitations": ["Hashes certify preserved bytes, not historical availability or source truth.", "Publication interval pass is necessary, not sufficient, for input eligibility.", "No fresh held-out claim: mock/preprocessing and retrospective price review exposure are recorded separately from actual response tuning.", "Eight domestic live result archives are a bounded exact-case check. Later input metadata is not a complete audit of every live request, alias, human view or external tool.", "Later diagnostics include 2026-10-13 current information, after this cohort. Absence of exact case overlap cannot remove broader knowledge or pretrained-model contamination.", "No new labels or price values are emitted. Existing audits contain outcome prices and must stay outside generation.", "Shared earnings documents for news and semiconductor roles are one source, not independent evidence.", "Only the recorded price-window hashes are reused; completed numerical 252-session checks were not rerun."],
            "source_files": list(inventory.values()), "validation": {"checks_passed": len(checks), "checks": checks}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy-root", type=Path, default=ROOT.parent / "All_Agent")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and args.output.exists():
        raise FileExistsError(args.output)
    result = build(args.legacy_root.resolve())
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print(json.dumps({"counts": result["counts"], "source_files": len(result["source_files"]), "checks_passed": result["validation"]["checks_passed"], "eligible_packets": result["eligible_packets"], "execution_enabled": result["execution_enabled"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
