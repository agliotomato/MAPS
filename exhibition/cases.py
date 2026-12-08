"""Public views of the two exhibition cases. Replay only reads bundled JSON."""

import json
from pathlib import Path


AS_OF = "2026-09-18"
CASES = {"005930": "삼성전자", "000660": "SK하이닉스"}
DATA = Path(__file__).with_name("case_data")

DOCUMENT_TITLES = {
    "samsung_q2": "삼성전자 · 2026년 2분기 실적 발표",
    "samsung_samsung_and_mistral_ai_announce_strategic_partnership_for_intelligence_driven_semiconductor_infrastructure":
        "삼성전자 · 미스트랄 AI와 반도체 인프라 협력",
    "samsung_samsung_electronics_and_asml_expand_strategic_collaboration_for_next_generation_semiconductor_manufacturing":
        "삼성전자 · ASML과 차세대 반도체 제조 협력",
    "hynix_q2": "SK하이닉스 · 2026년 2분기 실적 발표",
    "hynix_indiana": "SK하이닉스 · 미국 인디애나 HBM 생산기지 착공",
    "hynix_share_buyback_and_retirement": "SK하이닉스 · 자사주 매입·소각 계획",
    "hynix_ai_infra_summit_2026": "SK하이닉스 · AI 인프라 서밋 기술 발표",
    "hynix_future_forum_2026": "SK하이닉스 · 2026 퓨처 포럼",
    "bok_august": "한국은행 · 8월 통화정책방향",
    "fomc_september": "미국 연방준비제도 · 9월 FOMC 성명",
}

INDICATORS = {
    "MA20": "20일 이동평균", "MA30": "30일 이동평균", "MA60": "60일 이동평균",
    "RSI14": "14일 상대강도지수(RSI)", "MACD": "MACD", "MACD_Signal": "MACD 시그널",
    "MACD_Hist": "MACD 히스토그램", "Volatility_20D": "20일 변동성",
    "Volume": "거래량", "Volume_Ratio_20D": "20일 대비 거래량",
    "Foreign_5D": "외국인 5일 수급", "Foreign_20D": "외국인 20일 수급",
    "Institution_5D": "기관 5일 수급", "Institution_20D": "기관 20일 수급",
}


def _bundle(code):
    if code not in CASES:
        raise ValueError("지원하지 않는 종목입니다.")
    return json.loads((DATA / f"{code}.json").read_bytes())


def load_packet(code):
    return _bundle(code)["packet"]


def replay(code):
    return _bundle(code)["replay"]


def evidence_catalog(packet):
    from domain_reasoning import prepare

    company = CASES[packet["company_code"]]
    context, observations, _ = prepare(packet["S1"], packet["task"])
    catalog = {}
    for key, item in observations.items():
        meta = item["metadata"]
        quote = item["quote"]
        date = meta.get("published_at") or meta.get("published_date") or meta.get("as_of")
        if item["kind"] == "price":
            title = f"{company} · 종가"
            date = json.loads(quote)["Date"]
        elif item["kind"] == "computed_price_observation":
            title = f"{company} · 과거 관측 구간 수익률"
            date = context["base_date"]
        elif item["kind"] == "metric":
            indicator = item["source_id"].rsplit(":", 1)[-1]
            title = f"{company} · {INDICATORS.get(indicator, indicator)}"
        else:
            title = DOCUMENT_TITLES.get(meta.get("doc_id")) or meta.get("title") or "자료 발췌"
            if ":metric:" in item["source_id"]:
                title += " · 실적 수치"
        catalog[key] = {"id": key, "title": title, "quote": quote, "date": (date or "")[:10]}
    return catalog


def agent_view(record, catalog):
    analysis = record["analysis"]
    findings = []
    for index, finding in enumerate(analysis["findings"]):
        if record.get("finding_review", {}).get(str(index)):
            continue
        citations = [catalog[key] for key in dict.fromkeys(finding["evidence_ids"])]
        findings.append({
            "text": finding["impact_channel"], "counter": finding["counter_condition"],
            "uncertainty": finding["uncertainty"], "citations": citations,
        })
    missing = [catalog[key]["title"] if key in catalog else key for key in analysis["missing_data"]]
    summary = findings[0]["text"] if findings else "제공된 자료에서 이 분야의 결론을 뒷받침할 근거가 부족합니다."
    return {
        "role": record["role"], "summary": summary, "summary_label": "실시간 분석",
        "findings": findings, "missing": missing,
        "withheld_count": len(analysis["findings"]) - len(findings) + len(record.get("withheld_findings", [])),
    }


def report_view(code, question, mode, report, catalog):
    if hasattr(report, "model_dump"):
        report = report.model_dump()
    if report["context"]["target"] != CASES[code] or report["context"]["as_of"] != AS_OF:
        raise ValueError("리포트의 종목 또는 자료 기준일이 다릅니다.")
    horizons = []
    for days in (1, 7, 30):
        trace = report["evidence_trace"]["horizons"][str(days)]
        forecast = report["forecasts"][f"d{days}"] or {}
        identifiers = dict.fromkeys(
            cite["observation_id"] for cite in trace["accepted_citations"] if cite["reference_valid"]
        )
        horizons.append({
            "days": days, "status": trace["status"], "direction": forecast.get("direction"),
            "percent": forecast.get("expected_return_pct"), "reason": forecast.get("rationale") or
                "이 기간의 전망은 근거 검증을 통과하지 못해 표시를 보류합니다.",
            "counter": forecast.get("counter_condition") or "", "limits": forecast.get("limitations") or "",
            "citations": [catalog[key] for key in identifiers],
        })
    seven_day = horizons[1]
    return {
        "code": code, "company": CASES[code], "as_of": AS_OF, "mode": mode, "question": question,
        "analyses": [agent_view(row, catalog) for row in report["analyses"]],
        "answer": seven_day["reason"], "answer_citations": seven_day["citations"], "horizons": horizons,
    }
