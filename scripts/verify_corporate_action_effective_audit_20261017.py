"""Verify the saved effective-date audit without network calls or source edits."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "docs/results/corporate_action_effective_audit_20261017.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_hash(item):
    path = ROOT / item["path"]
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != item["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {item['path']}")


def verify():
    audit = read(RESULT)
    verify_hash(audit["evidence_manifest"])
    manifest = read(ROOT / audit["evidence_manifest"]["path"])
    for group in ("sources", "inputs", "collection_metadata"):
        paths = [item["path"] for item in manifest[group]]
        if len(paths) != len(set(paths)):
            raise ValueError(f"Duplicate paths: {group}")
        for item in manifest[group]:
            verify_hash(item)
    for query in audit["queries"]:
        if query["reported_count"] != query["unique_count"]:
            raise ValueError(f"Incomplete query: {query['name']}")
    events = audit["prior_events_with_date_roles"]
    tables = [event for event in events if "execution_rows" in event]
    for event in tables:
        rows = event["execution_rows"]
        if sum(row["common_shares"] for row in rows) != event["actual_common_shares"]:
            raise ValueError(f"Disposal total mismatch: {event['prior_ledger_index']}")
        dates = sorted({row["date"] for row in rows})
        if dates != event["actual_dates"] or dates[0] != event["start"] or dates[-1] != event["end"]:
            raise ValueError(f"Disposal date mismatch: {event['prior_ledger_index']}")
    protocol = read(ROOT / "benchmarks/contribution_protocol_v2.json")
    if protocol["execution_enabled"] or audit["execution_enabled"] or audit["eligible_packets"]:
        raise ValueError("Audit must not enable evaluation")
    new_sources = sum(item["provenance"] != "reused_notice" for item in manifest["sources"])
    reused_sources = len(manifest["sources"]) - new_sources
    summary = audit["summary"]
    if (new_sources, reused_sources, len(tables)) != (
        summary["new_raw_response_files"], summary["reused_raw_response_files"],
        summary["original_disposal_tables_reviewed"],
    ):
        raise ValueError("Summary counts do not match evidence")
    return {
        "status": "passed",
        "new_raw_hashes_verified": new_sources,
        "reused_raw_hashes_verified": reused_sources,
        "reused_input_hashes_verified": len(manifest["inputs"]),
        "collection_metadata_hashes_verified": len(manifest["collection_metadata"]),
        "disposal_table_totals_and_date_ranges_checked": len(tables),
        "execution_enabled": False,
        "limits": "Integrity/arithmetic checks only; semantic facts are primary-agent review, not independent or human approval.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional new JSON file; refuses overwrite")
    args = parser.parse_args()
    result = verify()
    payload = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(payload)
    print(payload, end="")
