"""Explain recorded progress and estimates without inferring the quality of the work."""

from .models import ReportSummary


class ReportInsights:
    def __init__(self, report: ReportSummary):
        pairs = [(r, b) for r in report.runs for b in r.batches]
        self.finished = [(r, b) for r, b in pairs if b.on_time is not None]
        self.count = len(self.finished)
        self.on_time = sum(b.on_time for _, b in self.finished)
        self.planned = sum(b.planned_seconds for _, b in self.finished)
        self.actual = sum(b.total_ms for _, b in self.finished) // 1000
        self.over = sum(b.total_ms // 1000 > b.planned_seconds for _, b in self.finished)
        self.difference = self.actual - self.planned
        remaining = [(r, b) for r, b in pairs if not b.completed and not b.partial]
        self.open_count = len(remaining)
        self.unknown = sum(b.partial and not b.completed for _, b in pairs)
        self.most_extended = max(
            ((r, b) for r, b in pairs if b.extensions and not b.partial),
            key=lambda pair: (pair[1].extensions, pair[1].extra_ms),
            default=None,
        )
        self.average = report.average_extension_seconds

        self.evidence = self.finished
        if self.most_extended and self.most_extended[1].extensions >= 2:
            run, batch = self.most_extended
            self.advice = (
                f"You extended “{batch.title}” {batch.extensions} times. "
                "Try splitting it into smaller steps next time."
            )
            self.evidence = [(run, batch)]
        elif self.count >= 3 and self.on_time * 2 < self.count:
            self.advice = "Most finished subtasks needed extra time. Allow more time for similar work."
            self.evidence = [(r, b) for r, b in self.finished if not b.on_time]
        elif remaining:
            self.advice = "Pick one open subtask to finish in your next focus session."
            self.evidence = remaining
        elif self.unknown or not self.count:
            self.advice = "Finish a subtask with a complete history to review its timing."
        elif report.targets_done < len(report.runs):
            self.advice = "Check whether your target still needs final rest confirmation."
        else:
            self.advice = "Use these focus times to plan your next similar target."

    @property
    def rating(self) -> str:
        if not self.count:
            return "Not enough data yet"
        if self.count < 3:
            return ""
        # Compare the counts before rounding the percentage for display.
        if self.on_time * 2 < self.count:
            return "Rarely on time"
        if self.on_time * 5 < self.count * 4:
            return "Sometimes on time"
        return "Often on time"
