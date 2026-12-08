"""Strict publication boundaries; synthetic controls and preserved metadata only."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from benchmarks import contribution as c
from evidence_time import EXCLUSION_REASONS, filter_evidence

ROOT = Path(__file__).resolve().parents[1]


class EvidenceTimeTests(unittest.TestCase):
    def source(self, when, zone="Asia/Seoul", **extra):
        return dict(id="boundary", published_at=when, publication_timezone=zone,
                    date_verified=True, content="synthetic content", **extra)

    def accepted(self, source, cutoff):
        visible, excluded = filter_evidence([source], cutoff)
        self.assertEqual(len(visible) + len(excluded), 1)
        for row in excluded:
            self.assertIn(row["reason"], EXCLUSION_REASONS)
        return bool(visible)

    def test_exact_timestamp_before_equal_after_and_offset_aliases(self):
        cases = [
            ("2026-04-08T08:59:59.999999+09:00", True),
            ("2026-04-08T09:00:00+09:00", False),
            ("2026-04-08T09:00:00.000001+09:00", False),
            ("2026-04-07T23:59:59.999999Z", True),
            ("2026-04-08T00:00:00Z", False),
            ("2026-04-07T19:59:59.999999-04:00", True),
            ("2026-04-07T20:00:00-04:00", False),
        ]
        for cutoff in ("2026-04-08T09:00:00+09:00", "2026-04-08T00:00:00Z"):
            for when, expected in cases:
                with self.subTest(cutoff=cutoff, when=when):
                    self.assertEqual(self.accepted(self.source(when, None), cutoff), expected)

    def test_date_precision_uses_entire_local_day(self):
        cases = [
            ("2026-04-07", "Asia/Seoul", True),
            ("20260407", "Asia/Seoul", True),
            ("2026-04-08", "Asia/Seoul", False),
            ("2026-04-09", "Asia/Seoul", False),
            ("2026-04-07", "UTC", True),  # exclusive end equals 09:00 KST
            ("2026-04-08", "UTC", False),
            ("2026-04-07", "America/New_York", False),
            ("2026-04-06", "America/New_York", True),
        ]
        for cutoff in ("2026-04-08T09:00:00+09:00", "2026-04-08T00:00:00Z"):
            for day, zone, expected in cases:
                with self.subTest(cutoff=cutoff, day=day, zone=zone):
                    self.assertEqual(self.accepted(self.source(day, zone), cutoff), expected)

    def test_dst_local_day_end_is_23_or_25_hours_not_fixed_utc_day(self):
        # NY spring day ends at 04:00Z, autumn day at 05:00Z.
        for day, before_end, end in [
            ("2026-03-08", "2026-03-09T03:59:59.999999Z", "2026-03-09T04:00:00Z"),
            ("2026-11-01", "2026-11-02T04:59:59.999999Z", "2026-11-02T05:00:00Z"),
        ]:
            with self.subTest(day=day):
                source = self.source(day, "America/New_York")
                self.assertFalse(self.accepted(source, before_end))
                self.assertTrue(self.accepted(source, end))
        self.assertFalse(self.accepted(self.source("2025-12-10T19:00:00-05:00", "America/New_York"),
                                       "2025-12-11T09:00:00+09:00"))
        self.assertTrue(self.accepted(self.source("2025-12-10T18:59:59-05:00", "America/New_York"),
                                      "2025-12-11T09:00:00+09:00"))

    def test_unknown_or_naive_times_are_not_invented(self):
        cutoff = "2026-04-08T09:00:00+09:00"
        for source, reason in [
            (self.source(None), "publication_time_unknown"),
            (self.source("2026-04-07", None), "publication_timezone_unknown"),
            (self.source("2026-04-07") | {"date_verified": False}, "publication_date_unverified"),
        ]:
            with self.subTest(reason=reason):
                visible, excluded = filter_evidence([source], cutoff)
                self.assertFalse(visible)
                self.assertEqual(excluded[0]["reason"], reason)
        with self.assertRaises(ValueError):
            filter_evidence([self.source("2026-04-08T08:59:59")], cutoff)
        with self.assertRaises(ValueError):
            filter_evidence([], "2026-04-08T09:00:00")

    def test_filter_preserves_inputs_and_does_not_leak_excluded_content(self):
        sources = [self.source("2026-04-08T08:59:59+09:00", data_as_of="2026-03-31"),
                   self.source("2026-04-08T09:00:00+09:00") | {"id": "equal"}]
        before = deepcopy(sources)
        visible, excluded = filter_evidence(sources, "2026-04-08T09:00:00+09:00")
        self.assertEqual(sources, before)
        self.assertEqual([s["id"] for s in visible], ["boundary"])
        self.assertEqual([s["id"] for s in excluded], ["equal"])
        self.assertNotIn("content", excluded[0])
        visible[0]["content"] = "changed copy"
        self.assertEqual(sources, before)

    def test_preserved_40_cases_match_recorded_publication_gate(self):
        # Time metadata only: no prices, labels, network or historical approval.
        ledger = json.loads((ROOT / "docs/results/evaluation_input_provenance_20261017.json").read_text(encoding="utf-8"))
        sources = {s["id"]: s for s in ledger["documents"]}
        self.assertEqual(len(ledger["cases"]), 40)
        for case in ledger["cases"]:
            with self.subTest(case=case["ledger_case_id"]):
                rows = [sources[k] | {"date_verified": True} for k in case["publication_checks"]]
                visible, _ = filter_evidence(rows, case["cutoff"])
                expected = {k for k, v in case["publication_checks"].items() if v == "recorded_time_only_pass"}
                self.assertEqual({s["id"] for s in visible}, expected)
                self.assertTrue(set(case["selected_document_ids"]) <= expected)


class PacketTimeTests(unittest.TestCase):
    def packet(self, available_at, precision="timestamp", cutoff="2026-04-01T00:00:00Z"):
        packet = json.loads((ROOT / "benchmarks/contribution_fixture.json").read_text(encoding="utf-8"))
        packet["as_of"] = cutoff
        source = next(s for s in packet["evidence"] if s["id"] == "disclosure-1")
        source.update(available_at=available_at, precision=precision)
        return packet

    def test_packet_timestamp_aliases_and_microsecond_boundary(self):
        for cutoff in ("2026-04-01T09:00:00+09:00", "2026-04-01T00:00:00Z"):
            for when, accepted in [
                ("2026-04-01T08:59:59.999999+09:00", True),
                ("2026-03-31T23:59:59.999999Z", True),
                ("2026-04-01T09:00:00+09:00", False),
                ("2026-04-01T00:00:00Z", False),
                ("2026-03-31T20:00:00-04:00", False),
                ("2026-04-01T09:00:00.000001+09:00", False),
            ]:
                with self.subTest(cutoff=cutoff, when=when):
                    if accepted:
                        c.validate_packet(self.packet(when, cutoff=cutoff))
                    else:
                        with self.assertRaisesRegex(ValueError, "strictly available before"):
                            c.validate_packet(self.packet(when, cutoff=cutoff))

    def test_packet_date_end_is_exclusive_but_same_day_is_unknown(self):
        for when, accepted in [
            ("2026-03-31T00:00:00+09:00", True),
            ("2026-03-31T00:00:00Z", True),  # whole UTC day is before cutoff
            ("2026-03-31T00:00:00-04:00", False),
            ("2026-04-01T00:00:00+09:00", False),
            ("2026-04-01T00:00:00Z", False),
        ]:
            with self.subTest(when=when):
                if accepted:
                    c.validate_packet(self.packet(when, "date"))
                else:
                    with self.assertRaisesRegex(ValueError, "strictly available before"):
                        c.validate_packet(self.packet(when, "date"))

    def test_equal_cutoff_rejected_before_any_generation(self):
        for when in ("2026-04-01T09:00:00+09:00", "2026-04-01T00:00:00Z", "2026-03-31T20:00:00-04:00"):
            generate = Mock(side_effect=AssertionError("Generation must not run"))
            for condition in ("single_llm", "generic_panel", "specialist_panel"):
                with self.subTest(when=when, condition=condition), self.assertRaises(ValueError):
                    c.run_condition(self.packet(when), condition, generate, mock=True)
            with self.assertRaises(ValueError):
                c.run_comparison(self.packet(when), generate, mock=True)
            generate.assert_not_called()

    def test_valid_prior_inputs_reach_mock_generation(self):
        for when, precision in [("2026-04-01T08:59:59.999999+09:00", "timestamp"),
                                ("2026-03-31T00:00:00Z", "date")]:
            with self.subTest(when=when):
                packet = self.packet(when, precision)
                before = deepcopy(packet)
                generate = Mock(side_effect=c.mock_generate)
                result = c.run_condition(packet, "single_llm", generate, mock=True)
                self.assertIsNone(result["failure"])
                self.assertEqual(generate.call_count, 1)
                self.assertEqual(result["accounting"]["model_calls"], 0)
                self.assertEqual(packet, before)


if __name__ == "__main__":
    unittest.main()
