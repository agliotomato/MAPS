"""Review preparation cannot masquerade as an approved evaluation input."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from benchmarks.contribution import validate_packet
from benchmarks.request_runner import run_packets
from scripts.prepare_common_packet_review_20261017 import prepare, publication_mapping

ROOT = Path(__file__).resolve().parents[1]


class CommonPacketReviewTests(unittest.TestCase):
    def setUp(self):
        self.inputs = [json.loads((ROOT / p).read_text(encoding="utf-8")) for p in (
            "benchmarks/contribution_protocol_v2.json",
            "docs/results/evaluation_input_provenance_20261017.json",
            "docs/results/evaluation_input_audit_20261017.json")]

    def test_all_40_cases_retained_without_payloads_or_approval(self):
        before = deepcopy(self.inputs)
        result = prepare(*self.inputs)
        self.assertEqual(result["counts"]["cases"], 40)
        self.assertEqual(result["counts"]["document_case_links"], 85)
        self.assertEqual(result["counts"]["planned_role_bindings"], 170)
        self.assertEqual((result["eligible_packets"], result["exported_packets"]), (0, 0))
        for case in result["cases"]:
            self.assertIsNone(case["packet"])
            self.assertIsNone(case["packet_sha256"])
            self.assertIsNone(case["price_mapping"]["rows"])
            self.assertIsNone(case["price_mapping"]["available_at"])
            self.assertIsNone(case["price_mapping"]["adjustment"])
            self.assertEqual({b["role"] for b in case["planned_bindings"]}, {"news", "economy", "market", "semiconductor"})
        self.assertEqual(self.inputs, before)

    def test_shared_news_semiconductor_origins_and_unloaded_text(self):
        result = prepare(*self.inputs)
        for case in result["cases"]:
            bindings = case["planned_bindings"]
            self.assertEqual(len(bindings), len({b["planned_id"] for b in bindings}))
            for news in (b for b in bindings if b["role"] == "news"):
                peer = next(b for b in bindings if b["role"] == "semiconductor" and b["origin"] == news["origin"])
                self.assertEqual(peer["source_ref"], news["source_ref"])
        self.assertTrue(all(d["payload"] is None and d["version_ref"] is None for d in result["documents"]))

    def test_publication_precision_is_preserved_not_invented(self):
        result = prepare(*self.inputs)
        self.assertEqual(sum(d["publication"]["packet_field_candidate"] is not None for d in result["documents"]), 13)
        self.assertEqual(sum(d["publication"]["pending"] is not None for d in result["documents"]), 0)
        for d in result["documents"]:
            if d["publication"]["original_precision"] == "minute":
                candidate = d["publication"]["packet_field_candidate"]
                self.assertEqual(candidate["precision"], "minute")
                self.assertEqual(candidate["publication_timezone"], "America/New_York")
                self.assertIsNotNone(candidate["available_until"])
            self.assertFalse(d["publication"]["historical_availability_certified"])

    def test_dst_day_and_offset_conflict_not_coerced(self):
        doc = {"published_at": "2026-03-08", "publication_precision": "day", "publication_timezone": "America/New_York"}
        for day in ("2026-03-08", "2026-11-01"):
            plan = publication_mapping(doc | {"published_at": day})
            self.assertIsNotNone(plan["packet_field_candidate"])
            self.assertIsNone(plan["pending"])
            self.assertEqual(plan["packet_field_candidate"]["publication_timezone"], "America/New_York")
        self.assertIsNotNone(publication_mapping(doc | {"published_at": "2026-03-09"})["packet_field_candidate"])
        with self.assertRaises(ValueError):
            publication_mapping(doc | {"published_at": "2026-03-09T14:00:00-05:00", "publication_precision": "minute"})

    def test_missing_duplicate_wrong_cohort_and_cutoff_rejected(self):
        changes = [lambda l: l["cases"].pop(),
                   lambda l: l["cases"].append(deepcopy(l["cases"][0])),
                   lambda l: l["cases"][0].update(company_code="042700"),
                   lambda l: l["cases"][0].update(cutoff="2025-11-04T00:00:00+09:00")]
        for change in changes:
            with self.subTest(change=change):
                inputs = deepcopy(self.inputs)
                change(inputs[1])
                with self.assertRaises(ValueError):
                    prepare(*inputs)

    def test_window_and_source_selection_tampering_rejected(self):
        for change in (lambda l: l["cases"][0]["arima_window"].update(observed=251),
                       lambda l: l["cases"][0]["arima_window"].update(raw_date_close_sha256="tampered"),
                       lambda l: l["cases"][0].update(selected_document_ids=["sk_q3"])):
            with self.subTest(change=change):
                inputs = deepcopy(self.inputs)
                change(inputs[1])
                with self.assertRaises(ValueError):
                    prepare(*inputs)

    def test_equal_and_same_day_unknown_publication_not_selected(self):
        for value, precision in (("2025-11-03T09:00:00+09:00", "second"), ("2025-11-03", "day")):
            with self.subTest(value=value):
                inputs = deepcopy(self.inputs)
                inputs[1]["documents"][0].update(published_at=value, publication_precision=precision)
                with self.assertRaisesRegex(ValueError, "time gate"):
                    prepare(*inputs)

    def test_review_cannot_enter_packet_or_request_runner(self):
        review = prepare(*self.inputs)
        for value in (review, *review["cases"]):
            with self.assertRaises(ValueError):
                validate_packet(value)
        runner = Mock()
        with self.assertRaises(ValueError):
            run_packets(review["cases"], runner)
        self.assertEqual(runner.mock_calls, [])

    def test_toggling_flags_does_not_export_or_promote_a_packet(self):
        self.inputs[0]["execution_enabled"] = True
        self.inputs[1]["eligible_packets"] = 40
        for d in self.inputs[1]["documents"]:
            d.update(historical_version_verified=True, human_summary_reviewed=True)
        for case in self.inputs[1]["cases"]:
            case.update(eligible=True, unseen_holdout_certified=True, unlogged_team_exposure="reviewed")
        review = prepare(*self.inputs)
        self.assertFalse(review["execution_enabled"])
        self.assertEqual(review["eligible_packets"], 0)
        self.assertEqual(review["exported_packets"], 0)
        self.assertTrue(all(c["packet"] is None and "document_vintage_unverified" in c["blocking_issues"] for c in review["cases"]))


if __name__ == "__main__":
    unittest.main()
