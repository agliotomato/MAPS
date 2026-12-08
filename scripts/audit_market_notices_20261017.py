"""Reproduce the 2026-10-17 notice audit from preserved public KIND responses.

Offline, stdlib only. This is an audit snapshot, not an eligibility approval or
production corporate-action importer. Existing outputs are never overwritten.
"""
import argparse
import csv
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/market_notice_audit_20261017_v1"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def build():
    groups = [read(BASE / name) for name in (
        "notice_records.json", "batch_exdiv_records.json",
        "global_exdiv_march_records.json", "market_cb_records.json")]
    records = {r["acptno"]: r for group in groups for r in group}
    assert len(records) == sum(map(len, groups)) == 46
    searches = read(BASE / "kind_search_receipts.json")
    searches += [read(BASE / "global_exdiv_probe_receipt.json")]
    for name in ("additional_search_records.json", "category_search_records.json"):
        for result in read(BASE / name):
            assert len(result["items"]) == result["receipts"][0]["total"]
            searches.extend(result["receipts"])
    receipts = searches + [s for r in records.values() for s in r["sources"]]
    receipts += read(BASE / "march_attachment_receipts.json")
    receipts += [read(BASE / "march_pdf_receipt.json")]
    sources = {}
    for receipt in receipts:
        path = Path(receipt["path"])
        assert sha(path) == receipt["sha256"], path
        sources[relative(path)] = receipt | {"path": relative(path)}

    def notice(acptno):
        r = records[acptno]
        published = re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", r["row_text"])[0]
        return {"acptno": acptno, "title": r["title"], "published_at_kst_minute": published,
                "latest_flag_at_retrieval": r["latest_flag"], "body_url": r["sources"][-1]["url"],
                "body_path": relative(r["sources"][-1]["path"])}

    prior = ROOT / "docs/results/evaluation_input_audit_20261017.json"
    audit = read(prior)
    companies = {c["code"]: c for c in audit["companies"]}
    listings = []
    for code, acptno, cancel, listing in (
        ("005930", "20250228000236", "2025-02-20", "2025-03-06"),
        ("005930", "20260409000375", "2026-04-02", "2026-04-14"),
        ("000660", "20260213000951", "2026-02-09", "2026-02-23"),
    ):
        text = records[acptno]["body_text"]
        for field, value in (("발행일(소각일)", cancel), ("변경상장일", listing)):
            rendered = date.fromisoformat(value).strftime("%Y년%m월%d일")
            assert field in text and rendered in text
        match = re.search(r"기명식 보통주 ([\d,]+)주\s*→\s*([\d,]+)주", text)
        before, after = [int(v.replace(",", "")) for v in match.groups()]
        change = next(c for c in companies[code]["listed_share_changes"] if c["observed_date"] == listing)
        assert (before, after, after - before) == (change["before"], change["after"], change["delta"])
        assert "A" + code in text
        listings.append(dict(code=code, cancellation_date=cancel, listing_date=listing,
            calendar_day_gap=(date.fromisoformat(listing) - date.fromisoformat(cancel)).days,
            shares_before=before, shares_after=after, delta=after-before,
            daily_first_reflection_date=change["observed_date"], daily_count_match=True,
            price_split_factor_applied=False, notice=notice(acptno)))

    dividends = []
    dividend_rows = [
        ("005930", "2024-12-31", "20250131000130", "2024-12-27", "20241226000709"),
        ("005930", "2025-03-31", "20250430000094", None, None),
        ("005930", "2025-06-30", "20250731000035", None, None),
        ("005930", "2025-09-30", "20251030000075", None, None),
        ("005930", "2025-12-31", "20260129000004", "2025-12-29", "20251226000690"),
        ("005930", "2026-03-31", "20260430000106", None, None),
        ("000660", "2025-02-28", "20250123000007", "2025-02-27", "20250226000877"),
        ("000660", "2025-05-31", "20250423000596", "2025-05-29", "20250528000380"),
        ("000660", "2025-08-31", "20250723000548", "2025-08-28", "20250827000340"),
        ("000660", "2025-11-30", "20251029000733", "2025-11-27", "20251126000457"),
        ("000660", "2026-02-28", "20260128000591", "2026-02-26", "20260225000958"),
        ("000660", "2026-05-31", "20260422000748", "2026-05-28", "20260527000541"),
    ]
    for code, record_date, record_id, ex_date, ex_id in dividend_rows:
        assert record_date in records[record_id]["body_text"]
        if ex_id:
            text = records[ex_id]["body_text"]
            assert ("삼성전자" if code == "005930" else "SK하이닉스") in text
            assert "기준가격 변동없음" in text
            applied = re.search(r"적용일\s*:?\s*(\d{4})[.-]\s*(\d{1,2})[.-]\s*(\d{1,2})", text)
            assert date(*map(int, applied.groups())).isoformat() == ex_date
        dividends.append(dict(code=code, record_date=record_date, record_notice=notice(record_id),
            official_ex_date=ex_date, ex_notice=notice(ex_id) if ex_id else None,
            ex_date_status="official_notice_confirmed" if ex_id else "pending_primary_ex_date_evidence",
            cash_dividend_price_adjustment=False))

    interruptions = []
    for start_id, end_id in (("20260304000443", "20260304000458"),
                             ("20260309000199", "20260309000233"),
                             ("20260608000202", "20260608000225")):
        times = [re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", records[i]["body_text"])[0]
                 for i in (start_id, end_id)]
        minutes = int((datetime.fromisoformat(times[1]) - datetime.fromisoformat(times[0])).total_seconds()/60)
        assert minutes == 20
        interruptions.append(dict(scope="KOSPI_market_wide_intraday", codes=["005930", "000660"],
            start_kst=times[0], resumption_call_auction_start_kst=times[1], minutes=minutes,
            resumption_note="10-minute call-order collection; this is not the continuous-trading start time",
            start_notice=notice(start_id), end_notice=notice(end_id), skip_daily_session=False))
    dates = {e["start_kst"][:10] for e in interruptions}
    daily_bars = []
    for source in audit["sources"]["prices"]:
        path = ROOT / source["path"]
        assert sha(path) == source["sha256"]
        with path.open(encoding=source["encoding"], newline="") as handle:
            for row in csv.DictReader(handle):
                day = row["일자"].replace("/", "-")
                if day in dates:
                    close, volume = int(row["종가"]), int(row["거래량"])
                    assert close > 0 and volume > 0
                    daily_bars.append(dict(code=source["code"], date=day, close=close, volume=volume))
    assert len(daily_bars) == 6

    reused = [prior, ROOT / "docs/results/corporate_action_review_20261017.json",
              ROOT / "benchmarks/contribution_protocol_v2.json"]
    reused += [ROOT / s["path"] for s in audit["sources"]["prices"]]
    assert read(reused[2])["execution_enabled"] is False
    query_summaries = []
    for s in searches:
        text = Path(s["path"]).read_text(encoding="utf-8")
        total = re.search(r"전체\s*(?:<[^>]+>\s*)*([\d,]+)\s*(?:</[^>]+>\s*)*건", text)
        if not total:
            plain = re.sub(r"<[^>]+>", " ", text)
            total = re.search(r"전체\s*([\d,]+)\s*건", plain)
        query_summaries.append(dict(path=relative(s["path"]), query=s["query"], total=int(total[1].replace(",", ""))))
    assert len(searches) == 28
    halt_queries = [s for s in query_summaries if s["query"]["repIsuSrtCd"] in ("A005930", "A000660")
                    and (s["query"]["reportNm"] in ("정지", "재개")
                         or s["query"]["disclosureType02"] == "0311|0357|0345|0344|0346|")]
    assert len(halt_queries) == 8 and all(s["total"] == 0 for s in halt_queries)
    return dict(
        audit_date_kst="2026-10-17", status="primary_notice_review_partial_coverage_not_eligibility_approval",
        scope=dict(codes=["005930", "000660"], start="2024-10-18", end="2026-06-19",
                   search_date_basis="publication date; effective-date completeness and carry-in not certified"),
        summary=dict(original_listings_matched=3, expected_listings=3, dividend_record_dates=12,
                     official_ex_dates_confirmed=8, ex_dates_pending=4, kospi_intraday_cb_events=3,
                     cb_original_notices=6, cb_daily_bars_present=6, archived_notices=len(records),
                     searched_pages=len(searches), archived_evidence_files=len(sources)),
        listing_changes=listings, dividends=dividends, market_interruptions=interruptions,
        interruption_daily_bars=daily_bars, queries=query_summaries,
        company_specific_halt_result=dict(title_filters=["정지", "재개"], title_matches=0,
            category_codes=["0311", "0357", "0345", "0344", "0346"], category_matches=0,
            category_subperiods=[["2024-10-18", "2025-10-17"], ["2025-10-18", "2026-06-19"]],
            interpretation="No matching company-linked notices in these searches; not a certification of no intraday interruptions"),
        correction_example=dict(original=notice("20250123000011"), correction=notice("20250227000009"),
            original_dps_krw=1305, corrected_dps_krw=1304, record_date_unchanged="2025-02-28",
            use="retrospective audit only; correction cannot be backfilled before its publication"),
        excluded_evidence=[
            "A00593 canonical-code probe: incorrect five-digit search code; excluded from all query counts and findings",
            "Current trading-halt screen has no historical date range; not historical absence evidence",
            "20260327002209 attachment: 157 securities, 3 pages inspected; neither target company/ISIN present; not Samsung ex-date proof",
            "2024-10 Samsung/Hynix cash decisions reference 2024-09-30 outside required effective-date range",
        ],
        pending=[
            "Samsung official ex-dates for record dates 2025-03-31, 2025-06-30, 2025-09-30, 2026-03-31; inspect KRX rights history or KSD SEIBro primary records",
            "Effective-date full-range corporate-action inventory including carry-in, rights issues, mergers/demergers and other unsupported actions",
            "Historical stock trading-status coverage beyond these notice filters, including VI/other intraday mechanisms if required by the final ledger",
            "Historical price/calendar/document vintages, availability timestamps and development-exposure ledger for all 40 inputs",
            "User/team human review; separate approved label references from model/ARIMA inputs",
        ],
        execution_enabled=False, eligible_packets=0, corporate_action_coverage_certified=False,
        historical_vintage_verified=False, human_reviews=0, independent_ai_reviews=0,
        model_api_calls=0, project_experiment_api_cost_usd=0, model_response_reuse=0,
        arima_fits=0, real_gold_generation_runs=0, forecast_scoring_runs=0,
        sources=list(sources.values()), reused_inputs=[dict(path=relative(p), sha256=sha(p)) for p in reused])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = build()
    if args.output:
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    print(json.dumps(result["summary"], ensure_ascii=False))
