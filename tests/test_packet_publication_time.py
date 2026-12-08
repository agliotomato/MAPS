"""Synthetic interval/lineage controls; no source approval or live requests."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from benchmarks import contribution as c
from benchmarks.request_runner import run_packets
from evidence_time import filter_evidence, publication_bounds, publication_before_cutoff
from scripts.prepare_common_packet_review_20261017 import publication_mapping

ROOT = Path(__file__).resolve().parents[1]


class PublicationIntervalTests(unittest.TestCase):
    def document(self, value, precision="minute", zone="Asia/Seoul"):
        return dict(id="synthetic", published_at=value, publication_precision=precision,
                    publication_timezone=zone, date_verified=True, content="private synthetic body")

    def candidate(self, value, precision="minute", zone="Asia/Seoul"):
        return publication_mapping(self.document(value, precision, zone))["packet_field_candidate"]

    def packet(self, fields):
        packet = json.loads((ROOT / "benchmarks/contribution_fixture.json").read_text(encoding="utf-8"))
        self.source(packet, "disclosure-1").update(fields)
        return packet

    def source(self, packet, source_id):
        return next(s for s in packet["evidence"] if s["id"] == source_id)

    def test_minute_cutoff_before_equal_after_consistent_across_gates(self):
        for start, zone, accepted in [
            ("2026-04-01T08:59:00+09:00", "Asia/Seoul", True),
            ("2026-04-01T09:00:00+09:00", "Asia/Seoul", False),
            ("2026-04-01T09:01:00+09:00", "Asia/Seoul", False),
            ("2026-03-31T23:59:00Z", "UTC", True),
            ("2026-04-01T00:00:00Z", "UTC", False),
            ("2026-03-31T19:59:00-04:00", "America/New_York", True),
            ("2026-03-31T20:00:00-04:00", "America/New_York", False),
        ]:
            for cutoff in ("2026-04-01T09:00:00+09:00", "2026-04-01T00:00:00Z"):
                with self.subTest(start=start, cutoff=cutoff):
                    doc = self.document(start, zone=zone)
                    visible, excluded = filter_evidence([doc], cutoff)
                    self.assertEqual(bool(visible), accepted)
                    self.assertEqual(bool(excluded), not accepted)
                    packet = self.packet(self.candidate(start, zone=zone))
                    packet["as_of"] = cutoff
                    if accepted:
                        c.validate_packet(packet)
                    else:
                        with self.assertRaisesRegex(ValueError, "strictly available"):
                            c.validate_packet(packet)

    def test_range_cannot_pass_using_only_its_start(self):
        doc = self.document("2026-04-01T08:59:00+09:00")
        for cutoff, accepted in [("2026-04-01T08:59:59.999999+09:00", False),
                                 ("2026-04-01T09:00:00+09:00", True)]:
            visible, excluded = filter_evidence([doc], cutoff)
            self.assertEqual(bool(visible), accepted)
            if excluded:
                self.assertEqual(excluded[0]["reason"], "publication_interval_crosses_cutoff")
                self.assertEqual(excluded[0]["publication_precision"], "minute")
                self.assertNotIn("content", excluded[0])

    def test_exact_instant_does_not_inherit_range_end_equality(self):
        for value, accepted in [("2026-04-01T08:59:59.999999+09:00", True),
                                ("2026-04-01T09:00:00+09:00", False)]:
            fields = self.candidate(value, "timestamp")
            self.assertIsNone(fields["available_until"])
            if accepted:
                c.validate_packet(self.packet(fields))
            else:
                with self.assertRaises(ValueError):
                    c.validate_packet(self.packet(fields))

    def test_local_days_midnight_and_cutoff(self):
        for value, zone, accepted in [("2026-03-31", "Asia/Seoul", True),
                                      ("2026-04-01", "Asia/Seoul", False),
                                      ("2026-03-31", "UTC", True),
                                      ("2026-03-31", "America/New_York", False)]:
            with self.subTest(value=value, zone=zone):
                fields = self.candidate(value, "day", zone)
                visible, _ = filter_evidence([self.document(value, "day", zone)], "2026-04-01T00:00:00Z")
                self.assertEqual(bool(visible), accepted)
                if accepted:
                    c.validate_packet(self.packet(fields))
                else:
                    with self.assertRaises(ValueError):
                        c.validate_packet(self.packet(fields))

    def test_dst_day_duration_and_packet_end_validation(self):
        for day, hours, endpoint in [("2026-03-08", 23, "2026-03-09T04:00:00Z"),
                                      ("2026-11-01", 25, "2026-11-02T05:00:00Z")]:
            with self.subTest(day=day):
                start, end = publication_bounds(day, "date", "America/New_York")
                self.assertEqual(end.astimezone(timezone.utc) - start.astimezone(timezone.utc), timedelta(hours=hours))
                cutoff = datetime.fromisoformat(endpoint)
                self.assertFalse(publication_before_cutoff(start, end, cutoff - timedelta(microseconds=1)))
                self.assertTrue(publication_before_cutoff(start, end, cutoff))
                fields = self.candidate(day, "day", "America/New_York")
                packet = self.packet(fields)
                packet["as_of"] = "2026-11-03T09:00:00+09:00"
                c.validate_packet(packet)
                fields["available_until"] = (start.astimezone(timezone.utc) + timedelta(hours=24)).astimezone(start.tzinfo).isoformat()
                with self.assertRaisesRegex(ValueError, "interval end"):
                    c.validate_packet(self.packet(fields) | {"as_of": packet["as_of"]})

    def test_minute_dst_transition_and_repeated_hour_use_elapsed_time(self):
        examples = [
            ("2026-03-08T01:59:00-05:00", "2026-03-08T03:00:00-04:00"),
            ("2026-11-01T01:59:00-04:00", "2026-11-01T01:00:00-05:00"),
            ("2026-11-01T01:59:00-05:00", "2026-11-01T02:00:00-05:00"),
        ]
        for value, expected in examples:
            with self.subTest(value=value):
                fields = self.candidate(value, zone="America/New_York")
                self.assertEqual(fields["available_until"], expected)
                packet = self.packet(fields) | {"as_of": "2026-11-03T09:00:00+09:00"}
                c.validate_packet(packet)
                start, end = publication_bounds(value, "minute", "America/New_York")
                self.assertEqual(end.astimezone(timezone.utc) - start.astimezone(timezone.utc), timedelta(seconds=60))
                # Within the second occurrence of 01:00, first occurrence is over.
                self.assertTrue(publication_before_cutoff(start, end, end.astimezone(timezone.utc)))

    def test_timezone_missing_conflicting_nonexistent_and_precision_errors(self):
        for value, precision, zone in [
            ("2026-03-08T02:30:00-05:00", "minute", "America/New_York"),
            ("2026-03-09T14:00:00-05:00", "minute", "America/New_York"),
            ("2026-04-01T08:59:01+09:00", "minute", "Asia/Seoul"),
            ("2026-04-01T08:59:00.000001+09:00", "minute", "Asia/Seoul"),
            ("2026-04-01T08:59:00", "minute", "Asia/Seoul"),
            ("2026-04-01T08:59:00+09:00", "minute", None),
            ("2026-03-31T12:00:00+09:00", "date", "Asia/Seoul"),
            ("2011-12-30", "date", "Pacific/Apia"),
            ("2026-04-01", "unknown", "Asia/Seoul"),
        ]:
            with self.subTest(value=value, zone=zone), self.assertRaises(ValueError):
                publication_bounds(value, precision, zone)

    def test_missing_partial_or_tampered_interval_metadata_rejected(self):
        fields = self.candidate("2026-04-01T08:59:00+09:00")
        changes = [lambda s: s.pop("available_until"),
                   lambda s: s.pop("publication_timezone"),
                   lambda s: s.update(publication_timezone=None),
                   lambda s: s.update(available_until=None),
                   lambda s: s.update(available_until="2026-04-01T08:59:59+09:00"),
                   lambda s: s.update(available_until="2026-04-01T09:01:00+09:00"),
                   lambda s: s.update(available_until="2026-04-01T00:00:00Z"),
                   lambda s: s.update(precision="timestamp"),
                   lambda s: s.update(publication_timezone="UTC")]
        for change in changes:
            with self.subTest(change=change):
                packet = self.packet(fields)
                change(self.source(packet, "disclosure-1"))
                with self.assertRaises(ValueError):
                    c.validate_packet(packet)
        packet = self.packet(dict(available_at="2026-04-01T08:59:00+09:00", precision="minute"))
        with self.assertRaises(ValueError):
            c.validate_packet(packet)

    def test_lineage_compares_parent_end_to_child_start_not_child_end(self):
        parent = self.candidate("2026-03-31T15:58:00+09:00")
        for child, accepted in [("2026-03-31T15:58:00+09:00", False),
                                ("2026-03-31T15:59:00+09:00", True)]:
            with self.subTest(child=child):
                packet = self.packet({})
                self.source(packet, "copy-econ").update(parent)
                self.source(packet, "derived-tech").update(self.candidate(child))
                if accepted:
                    c.validate_packet(packet)
                else:
                    with self.assertRaisesRegex(ValueError, "predates its parent"):
                        c.validate_packet(packet)
        # Exact parent at child's start remains allowed, but not one microsecond later.
        for value, accepted in [("2026-03-31T15:59:00+09:00", True),
                                ("2026-03-31T15:59:00.000001+09:00", False)]:
            packet = self.packet({})
            self.source(packet, "copy-econ").update(available_at=value)
            self.source(packet, "derived-tech").update(self.candidate("2026-03-31T15:59:00+09:00"))
            if accepted:
                c.validate_packet(packet)
            else:
                with self.assertRaises(ValueError):
                    c.validate_packet(packet)

    def test_event_and_price_rows_must_exist_by_interval_start(self):
        for when, accepted in [("2026-03-31T16:00:00+09:00", True),
                               ("2026-03-31T16:00:30+09:00", False)]:
            packet = self.packet({})
            source = self.source(packet, "signal-events")
            source.update(self.candidate("2026-03-31T16:00:00+09:00"))
            source.update(kind="event_outcome", payload=dict(window_end_available_at=when, computed_at=when))
            if accepted:
                c.validate_packet(packet)
            else:
                with self.assertRaises(ValueError):
                    c.validate_packet(packet)
        packet = self.packet({})
        self.source(packet, "price-1").update(self.candidate("2026-03-31T15:31:00+09:00"))
        c.validate_packet(packet)
        self.source(packet, "price-1")["payload"]["rows"][-1]["available_at"] = "2026-03-31T15:31:30+09:00"
        with self.assertRaises(ValueError):
            c.validate_packet(packet)

    def test_serialization_model_views_and_hash_preserve_time_metadata(self):
        packet = self.packet(self.candidate("2026-03-31T19:59:00-04:00", zone="America/New_York"))
        before = deepcopy(packet)
        c.validate_packet(json.loads(c.canonical(packet)))
        for role in (None, self.source(packet, "disclosure-1")["role"]):
            model = c.model_packet(packet, role)
            self.assertEqual(self.source(model, "disclosure-1"), self.source(packet, "disclosure-1"))
        self.assertEqual(packet, before)
        changed = deepcopy(packet)
        self.source(changed, "disclosure-1")["available_until"] = "tampered"
        self.assertNotEqual(c.sha(packet), c.sha(changed))

    def test_invalid_interval_rejected_before_runner_or_generation(self):
        bad = self.packet(self.candidate("2026-04-01T09:00:00+09:00"))
        generate = Mock(side_effect=AssertionError("must not generate"))
        for condition in ("single_llm", "generic_panel", "specialist_panel"):
            with self.assertRaises(ValueError):
                c.run_condition(bad, condition, generate, mock=True)
        with self.assertRaises(ValueError):
            c.run_comparison(bad, generate, mock=True)
        generate.assert_not_called()
        runner = Mock()
        with self.assertRaises(ValueError):
            run_packets([self.packet({}), bad], runner)
        self.assertEqual(runner.mock_calls, [])

    def test_valid_minute_packet_reaches_only_mock_and_preserves_input(self):
        packet = self.packet(self.candidate("2026-04-01T08:59:00+09:00"))
        before = deepcopy(packet)
        generate = Mock(side_effect=c.mock_generate)
        result = c.run_condition(packet, "single_llm", generate, mock=True)
        self.assertIsNone(result["failure"])
        self.assertEqual(generate.call_count, 1)
        self.assertEqual(result["accounting"]["model_calls"], 0)
        self.assertEqual(packet, before)

    def test_event_computation_cannot_precede_window_or_parent(self):
        for window, computed, message in [
            ("2026-03-31T16:00:00+09:00", "2026-03-31T15:59:00+09:00", "window"),
            ("2026-03-31T15:58:00+09:00", "2026-03-31T15:59:00+09:00", "parent"),
        ]:
            with self.subTest(message=message):
                packet = self.packet({})
                source = self.source(packet, "signal-events")
                source.update(self.candidate("2026-03-31T16:01:00+09:00"))
                source.update(kind="event_outcome", payload=dict(window_end_available_at=window, computed_at=computed))
                with self.assertRaisesRegex(ValueError, "predates its " + message):
                    c.validate_packet(packet)


if __name__ == "__main__":
    unittest.main()
