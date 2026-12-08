"""Reproduce the Oct 17 retrospective input audit; never emits model packets/gold.

Run from the MAPS root. Source receipts fix the input bytes. --output refuses
overwrite so original audit results remain intact; omit it to inspect stdout.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "outputs/evaluation_input_audit_20261017_v1"
FIELDS = {"open": "시가", "high": "고가", "low": "저가", "close": "종가", "volume": "거래량"}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified_source(receipt):
    path = Path(receipt["path"])
    if not path.is_absolute():
        path = ROOT / path
    actual = digest(path.read_bytes())
    if actual != receipt["sha256"]:
        raise ValueError(f"Source hash changed: {path}")
    return path


def audit():
    protocol = read_json(ROOT / "benchmarks/contribution_protocol_v2.json")
    prior = read_json(ROOT / "docs/results/evaluation_data_audit_20261016.json")
    receipts = read_json(DATA / "krx_price_receipts.json")
    calendars = [read_json(DATA / "calendar_2024_receipt.json")]
    calendars += [prior["sources"][f"calendar_{year}"] for year in (2025, 2026)]
    holidays = {r["calnd_dd"] for src in calendars
                for r in read_json(verified_source(src))["block1"]}
    first, last = date(2024, 1, 1), date(2026, 6, 19)
    sessions = [(first + timedelta(days=i)).isoformat()
                for i in range((last - first).days + 1)
                if (first + timedelta(days=i)).weekday() < 5
                and (first + timedelta(days=i)).isoformat() not in holidays]
    dates = protocol["cases"]["analysis_dates"]
    assert len(dates) == len(set(dates)) == 20
    assert all(d in sessions for d in dates)
    windows = {d: [s for s in sessions if s < d][-252:] for d in dates}
    assert all(len(w) == 252 for w in windows.values())
    scope_start = min(w[0] for w in windows.values())
    old_source = prior["sources"]["price_rows"]
    old = {c["company_code"]: {r["date"]: r for r in c["rows"]}
           for c in read_json(verified_source(old_source))["companies"]}
    result = {
        "audit_date_kst": "2026-10-17",
        "status": "retrospective_numerical_audit_not_historical_eligibility",
        "sources": {"prices": receipts, "calendars": calendars, "legacy_prices": old_source},
        "source_hashes_checked": len(receipts) + len(calendars) + 1,
        "protocol_sha256": digest((ROOT / "benchmarks/contribution_protocol_v2.json").read_bytes()),
        "required_range": {"start": scope_start, "end": last.isoformat()},
        "companies": [], "windows": [], "endpoint_presence": [],
        "execution_enabled": protocol["execution_enabled"],
        "eligible_packets": protocol["cases"]["eligible_packets"],
        "historical_vintage_verified": False,
        "corporate_action_coverage_certified": False,
        "official_suspension_notices_reviewed": False,
        "arima_fit_runs": 0, "model_api_calls": 0,
        "limitations": [
            "Collected in October 2026; observed dates are not available_at evidence.",
            "Retrospective official holidays are not a pre-cutoff calendar vintage.",
            "Complete positive OHLCV does not certify no intraday halt or corporate action.",
            "Raw closes are not certified split-only ARIMA inputs until action review closes.",
            "Endpoint presence only: no direction labels, scores or forecasts generated.",
            "Future/outcome rows must remain outside model generation inputs.",
        ],
    }
    for receipt in receipts:
        code = receipt["code"]
        with verified_source(receipt).open(encoding="cp949", newline="") as handle:
            rows = list(csv.DictReader(handle))
        counts = Counter(r["일자"].replace("/", "-") for r in rows)
        bars = {r["일자"].replace("/", "-"): {k: int(r[v]) for k, v in FIELDS.items()}
                | {"listed_shares": int(r["상장주식수"])} for r in rows}
        expected = [s for s in sessions if receipt["query_start"] <= s <= receipt["query_end"]]
        bad = []
        changes = []
        previous = None
        for day, bar in sorted(bars.items()):
            if any(bar[f] <= 0 for f in ("open", "high", "low", "close")):
                bad.append({"date": day, "issue": "nonpositive_price"})
            if not (bar["low"] <= min(bar["open"], bar["close"])
                    <= max(bar["open"], bar["close"]) <= bar["high"]):
                bad.append({"date": day, "issue": "ohlc_order"})
            if bar["volume"] <= 0:
                bad.append({"date": day, "issue": "nonpositive_volume"})
            if previous and bar["listed_shares"] != previous[1]:
                changes.append({"observed_date": day, "previous_date": previous[0],
                                "before": previous[1], "after": bar["listed_shares"],
                                "delta": bar["listed_shares"] - previous[1],
                                "meaning": "KRX first changed daily listed-share count; not effective date"})
            previous = (day, bar["listed_shares"])
        comparisons = {}
        overlap = sorted(set(bars) & set(old[code]))
        for provider in ("stored", "naver", "yahoo"):
            diffs, missing, compared = [], [], 0
            for day in overlap:
                observed = ({"close": old[code][day]["stored_close"]} if provider == "stored"
                            else old[code][day][provider]["observed"])
                for field in (["close"] if provider == "stored" else FIELDS):
                    value = observed.get(field)
                    if value is None:
                        missing.append({"date": day, "field": field})
                        continue
                    compared += 1
                    if Decimal(str(value)) != Decimal(bars[day][field]):
                        diffs.append({"date": day, "field": field, "archived": str(value),
                                      "krx": bars[day][field]})
            comparisons[provider] = {"rows": len(overlap), "fields_compared": compared,
                                     "differences": diffs, "missing": missing}
        result["companies"].append({
            "code": code, "rows": len(rows), "first": min(bars), "last": max(bars),
            "expected_sessions": len(expected),
            "required_scope_rows": sum(scope_start <= s <= last.isoformat() for s in bars),
            "duplicates": {d: n for d, n in counts.items() if n > 1},
            "missing_sessions": sorted(set(expected) - set(bars)),
            "unexpected_sessions": sorted(set(bars) - set(expected)),
            "bar_issues": bad, "listed_share_changes": changes,
            "archived_comparisons": comparisons,
        })
        for day, window in windows.items():
            absent = [s for s in window if s not in bars]
            old_count = sum(s in old[code] and old[code][s]["stored_close_valid"] for s in window)
            payload = [[s, bars[s]["close"]] for s in window if s in bars]
            result["windows"].append({"code": code, "analysis_date": day,
                "start": window[0], "end": window[-1], "expected": 252,
                "observed": len(payload), "missing_dates": absent,
                "legacy_valid_rows": old_count, "legacy_missing_rows": 252 - old_count,
                "raw_date_close_sha256": digest(json.dumps(payload, separators=(",", ":")).encode()),
                "historical_eligible": False})
            for horizon in (1, 7, 30):
                nominal = (date.fromisoformat(day) + timedelta(days=horizon)).isoformat()
                target = next(s for s in sessions if s >= nominal)
                result["endpoint_presence"].append({"code": code, "analysis_date": day,
                    "horizon_calendar_days": horizon, "base_date": window[-1],
                    "nominal_target": nominal, "scheduled_target": target,
                    "base_present": window[-1] in bars, "target_present": target in bars,
                    "suspension_adjusted": False})
    result["summary"] = {
        "raw_rows": sum(c["rows"] for c in result["companies"]),
        "required_scope_rows": sum(c["required_scope_rows"] for c in result["companies"]),
        "windows": len(result["windows"]),
        "complete_raw_windows": sum(w["observed"] == 252 for w in result["windows"]),
        "complete_legacy_windows": sum(w["legacy_valid_rows"] == 252 for w in result["windows"]),
        "legacy_rows_min": min(w["legacy_valid_rows"] for w in result["windows"]),
        "legacy_rows_max": max(w["legacy_valid_rows"] for w in result["windows"]),
        "endpoint_pairs": len(result["endpoint_presence"]),
        "complete_endpoint_pairs": sum(e["base_present"] and e["target_present"] for e in result["endpoint_presence"]),
    }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = audit()
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as output:
            output.write(text)
        print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    else:
        print(text, end="")
