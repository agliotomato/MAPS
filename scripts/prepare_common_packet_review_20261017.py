"""Prepare a review manifest, never an executable/model-input packet.

Reads saved metadata only. No prices, document bodies, labels, network or model
calls. Missing evidence remains missing even if a review flag is toggled.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evidence_time import filter_evidence, publication_bounds


def publication_mapping(document):
    """Keep recorded precision; a range endpoint is not a publication instant."""
    precision = document["publication_precision"]
    zone = ZoneInfo(document["publication_timezone"])
    raw = document["published_at"]
    start, end = publication_bounds(raw, precision, zone.key)
    candidate = {"available_at": start.isoformat(),
                 "available_until": end.isoformat() if end else None,
                 "precision": {"day": "date", "second": "timestamp"}.get(precision, precision),
                 "publication_timezone": document["publication_timezone"]}
    return {"original_value": raw, "original_precision": precision,
            "original_timezone": document["publication_timezone"],
            "start_inclusive": start.isoformat(), "end_exclusive": end.isoformat() if end else None,
            "packet_field_candidate": candidate, "pending": None,
            "historical_availability_certified": False}


def indexed(rows, key):
    result = {}
    for row in rows:
        value = key(row)
        if value in result:
            raise ValueError("Duplicate identity: " + str(value))
        result[value] = row
    return result


def prepare(protocol, ledger, price_audit):
    expected = {(day, code) for day in protocol["cases"]["analysis_dates"] for code in protocol["companies"]}
    key = lambda row: (row["analysis_date"], row["company_code"])
    cases = indexed(ledger["cases"], key)
    windows = indexed(price_audit["windows"], lambda row: (row["analysis_date"], row["code"]))
    if (len(expected) != protocol["cases"]["company_date_packets"]
            or set(cases) != expected or set(windows) != expected):
        raise ValueError("Cohort incomplete or changed; never silently drop cases")
    documents = indexed(ledger["documents"], lambda row: row["id"])
    prices = indexed(ledger["price_sources"], lambda row: row["code"])
    calendars = indexed(ledger["calendars"], lambda row: row["year"])
    files = indexed(ledger["source_files"], lambda row: row["path"])
    document_plans = []
    for source_id, doc in documents.items():
        if doc["family"] not in ("earnings", "guidance", "fomc"):
            raise ValueError("Unreviewed document family")
        roles = ["economy"] if doc["family"] == "fomc" else ["news", "semiconductor"]
        document_plans.append({"source_id": source_id, "roles": roles,
            "proposed_kind": "economy" if roles == ["economy"] else "news",
            "shared_origin": source_id, "parents": [],
            "publication": publication_mapping(doc), "observation_period_end": doc["data_as_of"],
            "publication_basis": doc["date_basis"], "publication_conflict": doc["date_conflict"],
            "source_ref": doc["source_url_or_original_path"],
            "preserved_file": doc["raw_file_ref"], "preserved_file_sha256": files[doc["raw_file_ref"]]["sha256"],
            "preserved_format": doc["raw_format"], "summary_kind": doc["content_kind"],
            "summary_sha256": doc["summary_utf8_sha256"], "retrieved_at": doc["retrieved_at"],
            "version_ref": doc["contemporary_version_ref"],
            "historical_version_verified": doc["historical_version_verified"],
            "human_summary_reviewed": doc["human_summary_reviewed"],
            "availability_basis": None, "payload": None, "payload_status": "approved_content_not_loaded"})
    plans = {d["source_id"]: d for d in document_plans}
    reviews = []
    for day in protocol["cases"]["analysis_dates"]:
        for code in protocol["companies"]:
            case, window = cases[(day, code)], windows[(day, code)]
            cutoff = day + "T09:00:00+09:00"
            if datetime.fromisoformat(case["cutoff"]) != datetime.fromisoformat(cutoff):
                raise ValueError("Cutoff changed")
            if (window["observed"] != 252 or window["expected"] != 252
                    or not window["start"] <= window["end"] < day
                    or case["base_session"] != window["end"]
                    or any(case["arima_window"][k] != window[k] for k in case["arima_window"])):
                raise ValueError("Price window does not match preserved audit")
            selected = case["selected_document_ids"]
            if not selected or len(selected) != len(set(selected)):
                raise ValueError("Empty or duplicate document selection")
            rows = [documents[source_id] for source_id in selected]
            if any(d["company_codes"] and code not in d["company_codes"] for d in rows):
                raise ValueError("Document belongs to another company")
            # Saved ledger metadata, not new source certification. Model payloads
            # are not loaded. Invoke the corrected production library directly.
            visible, excluded = filter_evidence(rows, cutoff)
            if excluded or {d["id"] for d in visible} != set(selected):
                raise ValueError("Selected document no longer passes recorded time gate")
            bindings = [{"planned_id": f"price:{code}", "role": "market", "origin": f"krx:{code}", "source_ref": code}]
            for source_id in selected:
                plan = plans[source_id]
                # Also check the entire uncertainty interval, not its start only.
                end = plan["publication"]["end_exclusive"]
                if end and datetime.fromisoformat(end) > datetime.fromisoformat(cutoff):
                    raise ValueError("Publication interval crosses cutoff")
                bindings += [{"planned_id": f"{source_id}:{role}", "role": role,
                              "origin": source_id, "source_ref": source_id} for role in plan["roles"]]
            price = prices[code]
            blocking = ["model_payload_not_built", "common_packet_not_frozen"]
            if price["available_at"] is None:
                blocking.append("price_availability_unverified")
            if not price["historical_version_verified"] or not price["contemporary_version_ref"]:
                blocking.append("price_vintage_unverified")
            if not price_audit["corporate_action_coverage_certified"]:
                blocking.append("corporate_action_coverage_unapproved")
            if any(calendars[y]["available_at"] is None or not calendars[y]["contemporary_version_ref"]
                   or not calendars[y]["historical_version_verified"] for y in case["calendar_years"]):
                blocking.append("calendar_availability_or_vintage_unverified")
            if any(not plans[s]["historical_version_verified"] or not plans[s]["version_ref"] for s in selected):
                blocking.append("document_vintage_unverified")
            if any(not plans[s]["human_summary_reviewed"] for s in selected):
                blocking.append("document_content_review_pending")
            if any(plans[s]["publication"]["pending"] for s in selected):
                blocking.append("publication_precision_mapping_pending")
            if not case["unseen_holdout_certified"] or case["unlogged_team_exposure"] != "reviewed":
                blocking.append("exposure_policy_decision_pending")
            reviews.append({"case_id": case["ledger_case_id"], "identity_mapping": {
                "id": case["ledger_case_id"], "company_code": code, "as_of": cutoff},
                "planned_bindings": bindings, "selected_document_ids": selected,
                "price_mapping": {"file_ref": price["file_ref"], "file_sha256": files[price["file_ref"]]["sha256"],
                    "window": {k: window[k] for k in ("start", "end", "observed", "raw_date_close_sha256")},
                    "csv_columns": {"trade_date": "일자", "close": "종가", "volume": "거래량"},
                    "available_at": price["available_at"], "version_ref": price["contemporary_version_ref"],
                    "source_ref": price["source_url"], "rows": None, "expected_sessions": None,
                    "adjustment": None, "corporate_action_review": None},
                "calendar_refs": [calendars[y]["file_ref"] for y in case["calendar_years"]],
                "exposure_event_refs": case["exposure_event_ids"], "blocking_issues": blocking,
                "packet": None, "packet_sha256": None, "eligible": False})
    return {"format": "maps_common_packet_review_v1", "is_model_input": False,
        "status": "review_only_not_packet_export", "execution_enabled": False,
        "eligible_packets": 0, "exported_packets": 0, "protocol_id": protocol["protocol_id"],
        "counts": {"cases": len(reviews), "documents": len(documents),
            "document_case_links": sum(len(c["selected_document_ids"]) for c in reviews),
            "planned_role_bindings": sum(len(c["planned_bindings"]) for c in reviews),
            "blocking_case_counts": dict(Counter(x for c in reviews for x in c["blocking_issues"]))},
        "documents": document_plans, "calendars": ledger["calendars"], "cases": reviews,
        "limits": ["Review schema is deliberately rejected by validate_packet; this command has no export/enable flag.",
            "Approval flags alone cannot build payloads, prove source facts or authorize execution.",
            "Price/date-close hashes are not whole-packet hashes; source hashes are not historical versions.",
            "Same earnings origin serves news and semiconductor; do not count the copies as independent evidence.",
            "Audit findings, later corporate-action reports, target prices/labels and reviewer comments stay outside model payloads.",
            "No document body, CSV row, calendar session or raw data file is read; only preserved metadata is reused."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    paths = [ROOT / "benchmarks/contribution_protocol_v2.json",
             ROOT / "docs/results/evaluation_input_provenance_20261017.json",
             ROOT / "docs/results/evaluation_input_audit_20261017.json"]
    loaded = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    if loaded[2]["protocol_sha256"] != hashlib.sha256(paths[0].read_bytes()).hexdigest():
        raise ValueError("Price audit protocol differs; review before preparing")
    result = prepare(*loaded)
    result["inputs"] = [{"path": p.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths]
    result["code"] = [{"path": p.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                      for p in (Path(__file__).resolve(), ROOT / "evidence_time.py",
                                ROOT / "benchmarks/contribution.py", ROOT / "benchmarks/arima.py")]
    with args.output.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(result["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
