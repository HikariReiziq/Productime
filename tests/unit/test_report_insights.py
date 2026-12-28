import unittest

import _bootstrap  # noqa: F401

from productime.domain.formatters import report_duration
from productime.domain.models import BatchResult, ReportSummary, RunResult
from productime.domain.report_insights import ReportInsights


def batch(i, requests=0, actual=60, done=True, **fields):
    return BatchResult(
        str(i),
        "Review",
        60,
        actual_ms=actual * 1000,
        total_ms=actual * 1000,
        extensions=requests,
        total_extensions=requests,
        completed=done,
        completed_in_period=done,
        **fields,
    )


def analyze(*groups):
    runs = tuple(RunResult(str(i), "Research", "Study", "", True, group) for i, group in enumerate(groups))
    return ReportInsights(ReportSummary("week", "", "", 0, 0, (), (), (), runs))


class InsightTests(unittest.TestCase):
    def test_rating_uses_unrounded_counts_and_requires_three_results(self):
        for timely, total, expected in (
            (0, 0, "Not enough data yet"),
            (0, 1, ""),
            (2, 2, ""),
            (1, 3, "Rarely on time"),
            (2, 4, "Sometimes on time"),
            (3, 4, "Sometimes on time"),
            (4, 5, "Often on time"),
            (3, 3, "Often on time"),
            (1000, 2001, "Rarely on time"),
            (1600, 2001, "Sometimes on time"),
        ):
            with self.subTest(timely=timely, total=total):
                info = analyze([batch(i, int(i >= timely)) for i in range(total)])
                self.assertEqual(info.rating, expected)

    def test_two_on_time_with_eight_still_open(self):
        info = analyze([batch(i, done=i < 2) for i in range(10)])
        self.assertEqual((info.on_time, info.count, info.open_count), (2, 2, 8))
        self.assertEqual(len(info.evidence), 8)
        self.assertIn("open subtask", info.advice)

    def test_estimates_match_finished_tasks_even_when_differences_cancel(self):
        info = analyze(
            [
                batch(0, 1, 66, extra_ms=6000),
                batch(1, 0, 54),
                batch(2, actual=35, done=False),
                batch(3, actual=23, partial=True),
            ]
        )
        self.assertEqual((info.planned, info.actual, info.difference, info.over), (120, 120, 0, 1))
        self.assertEqual((info.count, info.on_time, info.average), (2, 1, 6))
        self.assertEqual(report_duration(66), "1m 6s")
        self.assertEqual(report_duration(3666), "1h 1m 6s")

    def test_requested_extension_counts_even_if_unused(self):
        info = analyze([batch(0, 1), batch(1, 1), batch(2), batch(3, done=False)])
        self.assertEqual((info.count, info.on_time, info.over, info.average), (3, 1, 0, 0))
        self.assertIn("Allow more time", info.advice)
        self.assertEqual([b.id for _, b in info.evidence], ["0", "1"])

    def test_suggestion_keeps_reused_batch_ids_separate_and_breaks_ties_in_run_order(self):
        info = analyze(
            [batch(0, 2, 64, extra_ms=4000)],
            [batch(0, 2, 66, extra_ms=6000)],
            [batch(0, 2, 66, extra_ms=6000)],
            [batch(0, 3, partial=True)],
        )
        self.assertEqual(len(info.evidence), 1)
        self.assertEqual(info.evidence[0][0].id, "1")
        self.assertIn("splitting", info.advice)

    def test_partial_or_empty_history_makes_no_claim_about_performance(self):
        info = analyze([batch(0, 3, partial=True), batch(1, partial=True, done=False)])
        self.assertEqual((info.open_count, info.unknown, info.count), (0, 1, 0))
        self.assertFalse(info.evidence)
        self.assertIsNone(info.average)
        self.assertEqual(analyze().rating, "Not enough data yet")
