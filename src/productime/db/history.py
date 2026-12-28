"""Immutable target plans and hourly activity, independent of editable target presets."""

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from ..domain.alarm_schedule import WEEKDAY_SHORT
from ..domain.models import BatchResult, ReportSummary, RunResult


def bounds(period: str, anchor: date):
    if period == "week":
        start = anchor - timedelta(days=anchor.weekday())
        return start, start + timedelta(days=6), WEEKDAY_SHORT
    if period == "month":
        start = anchor.replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        return start, end, tuple(str(i) for i in range(1, end.day + 1))
    if period == "day":
        return anchor, anchor, tuple(f"{hour:02d}" for hour in range(24))
    raise ValueError(f"Unknown report period: {period}")


def split_hours(start: datetime, milliseconds: int):
    """Charge elapsed time to local hours without including an overrun at the gate."""
    while milliseconds:
        boundary = start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        used = min(milliseconds, max(1, round((boundary - start).total_seconds() * 1000)))
        yield start.date().isoformat(), start.hour, used
        milliseconds -= used
        start = boundary


def summarize(conn, period, start, end, labels, logs):
    first, last = start.isoformat(), end.isoformat()
    buckets = [0] * len(labels)
    planned = [0] * len(labels)

    def index(day, hour):
        return hour if period == "day" else (date.fromisoformat(day) - start).days

    # Older releases kept only the end time and total, with no run or hourly breakdown.
    for log in logs:
        if log.source_type == "target_batch" and not log.run_id:
            buckets[index(log.local_date_key, int(log.ended_at[11:13]))] += log.duration_seconds * 1000

    runs = {}
    for row in conn.execute(
        """SELECT * FROM target_runs WHERE id IN
           (SELECT run_id FROM run_hours WHERE day BETWEEN ? AND ?) ORDER BY started_at, rowid""",
        (first, last),
    ):
        runs[row["id"]] = RunResult(
            row["id"],
            row["name"],
            row["tag"],
            row["started_at"],
            bool(row["finished_at"] and row["finished_at"][:10] <= last),
            [
                BatchResult(b["id"], b["title"], b["seconds"], partial=bool(b.get("partial")))
                for b in json.loads(row["plan_json"])
            ],
        )

    # Compare estimates with lifetime work through the cutoff, even for overnight batches.
    seen = set()
    for row in conn.execute(
        """SELECT * FROM run_hours WHERE run_id IN
           (SELECT run_id FROM run_hours WHERE day BETWEEN ? AND ?) AND day <= ?
           ORDER BY run_id, batch_index, day, hour""",
        (first, last, last),
    ):
        key = (row["run_id"], row["batch_index"])
        batch = runs[key[0]].batches[key[1] - 1]
        batch.completed |= bool(row["completed"])
        actual = row["work_ms"] + row["extra_ms"]
        batch.total_ms += actual
        batch.total_extensions += row["extensions"]
        if row["day"] >= first:
            slot = index(row["day"], row["hour"])
            # Count each planned work block once, on the day it was started.
            if key not in seen:
                planned[slot] += batch.planned_seconds
            buckets[slot] += actual
            batch.actual_ms += actual
            batch.extra_ms += row["extra_ms"]
            batch.extensions += row["extensions"]
            batch.completed_in_period |= bool(row["completed"])
        seen.add(key)

    seconds = []
    carry = 0
    for ms in buckets:
        value, carry = divmod(ms + carry, 1000)
        seconds.append(value)
    timer_seconds = sum(log.duration_seconds for log in logs if log.source_type == "timer")
    return ReportSummary(
        period,
        first,
        last,
        sum(log.subtask_completed for log in logs),
        sum(seconds) + timer_seconds,
        labels,
        tuple(seconds),
        logs,
        tuple(runs.values()),
        tuple(planned),
    )


PERIODS = (
    "Today",
    "Yesterday",
    "This Month",
    "Last Month",
    "This Year",
    "Last Year",
    "Custom Range",
    "All History",
)


def deletion_range(period, today, start=None, end=None):
    if period == "Today":
        return today, today
    if period == "Yesterday":
        return (today - timedelta(days=1),) * 2
    if period == "This Month":
        return today.replace(day=1), today
    if period == "Last Month":
        previous = today.replace(day=1) - timedelta(days=1)
        return previous.replace(day=1), previous
    if period == "This Year":
        return date(today.year, 1, 1), today
    if period == "Last Year":
        return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)
    if period == "All History":
        return date.min, today
    if period == "Custom Range" and start and end and start <= end <= today:
        return start, end
    raise ValueError("Choose a valid date range ending today or earlier.")


@dataclass(frozen=True)
class DeletionPreview:
    start: date
    end: date
    protected_id: str | None
    protected: int
    runs: int
    subtasks: int
    timers: int
    seconds: int
    logs: int
    hours: int

    @property
    def has_data(self):
        return bool(self.logs or self.hours)


def preview(conn, start, end, protected_id):
    if start > end:
        raise ValueError("Start date must not follow end date.")
    args = (start.isoformat(), end.isoformat(), protected_id)
    activity = conn.execute(
        """
        SELECT count(*),count(DISTINCT run_id),total(completed),total(work_ms+extra_ms)
        FROM run_hours WHERE day BETWEEN ? AND ? AND run_id IS NOT ?""",
        args,
    ).fetchone()
    logs = conn.execute(
        """
        SELECT count(*),count(DISTINCT CASE WHEN run_id IS NULL AND source_type='target_batch'
            THEN coalesce(target_id,id) END),
            total(CASE WHEN run_id IS NULL THEN subtask_completed ELSE 0 END),
            total(source_type='timer'),
            total(CASE WHEN run_id IS NULL AND source_type='target_batch' THEN duration_seconds ELSE 0 END)
        FROM focus_logs WHERE local_date_key BETWEEN ? AND ? AND (run_id IS NULL OR run_id IS NOT ?)""",
        args,
    ).fetchone()
    protected = conn.execute(
        "SELECT EXISTS(SELECT 1 FROM run_hours WHERE day BETWEEN ? AND ? AND run_id=?)", args
    ).fetchone()[0]
    return DeletionPreview(
        start,
        end,
        protected_id,
        protected,
        activity[1] + logs[1],
        int(activity[2] + logs[2]),
        int(logs[3]),
        int(activity[3] // 1000 + logs[4]),
        logs[0],
        activity[0],
    )


def remove(conn, selection):
    """Delete local days, retaining the hourly facts on both sides of a cut."""
    first, last = selection.start.isoformat(), selection.end.isoformat()
    args = (first, last, selection.protected_id)
    conn.execute(
        """DELETE FROM focus_logs WHERE local_date_key BETWEEN ? AND ?
                    AND (run_id IS NULL OR run_id IS NOT ?)""",
        args,
    )
    # Remove whole runs in one pass. The foreign key cascades to their hourly rows.
    conn.execute(
        """
        DELETE FROM target_runs WHERE id IN (
            SELECT run_id FROM run_hours WHERE day BETWEEN ? AND ? AND run_id IS NOT ?)
        AND NOT EXISTS (SELECT 1 FROM run_hours WHERE run_id=target_runs.id AND (day < ? OR day > ?))
        AND NOT EXISTS (SELECT 1 FROM focus_logs WHERE run_id=target_runs.id)
        """,
        (*args, first, last),
    )
    affected = conn.execute(
        """
        SELECT DISTINCT run_id,batch_index FROM run_hours
        WHERE day BETWEEN ? AND ? AND run_id IS NOT ?""",
        args,
    ).fetchall()
    conn.execute("DELETE FROM run_hours WHERE day BETWEEN ? AND ? AND run_id IS NOT ?", args)
    # Only runs intersecting the selection may be removed. A reusable target is independent.
    by_run = {}
    for run_id, index in affected:
        by_run.setdefault(run_id, set()).add(index)
    for run_id, indices in by_run.items():
        remaining = conn.execute(
            """SELECT batch_index,total(CASE WHEN day>?
                    THEN work_ms+extra_ms ELSE 0 END) FROM run_hours
                    WHERE run_id=? GROUP BY batch_index""",
            (last, run_id),
        ).fetchall()
        if not remaining:
            conn.execute("DELETE FROM focus_logs WHERE run_id=?", (run_id,))
            conn.execute("DELETE FROM target_runs WHERE id=?", (run_id,))
            continue
        plan = json.loads(
            conn.execute("SELECT plan_json FROM target_runs WHERE id=?", (run_id,)).fetchone()[0]
        )
        kept = {i: int(ms // 1000) for i, ms in remaining}
        for index in indices:
            batch = plan[index - 1]
            batch["partial"] = 1
            if index not in kept:
                conn.execute("DELETE FROM focus_logs WHERE run_id=? AND batch_id=?", (run_id, batch["id"]))
                continue
            # A stopped segment can end after midnight and include time we just removed.
            # Count later, whole segments first. Only trim the one crossing the boundary.
            budget = kept[index]
            for log in conn.execute(
                """SELECT id,started_at,duration_seconds FROM focus_logs
                    WHERE run_id=? AND batch_id=? AND local_date_key>? ORDER BY ended_at DESC,rowid DESC""",
                (run_id, batch["id"], last),
            ).fetchall():
                if log["started_at"][:10] <= last:
                    next_day = (selection.end + timedelta(days=1)).isoformat()
                    conn.execute(
                        "UPDATE focus_logs SET started_at=?,duration_seconds=? WHERE id=?",
                        (next_day + "T00:00:00", min(budget, log["duration_seconds"]), log["id"]),
                    )
                budget = max(0, budget - log["duration_seconds"])
        conn.execute(
            """UPDATE target_runs SET plan_json=?,
             finished_at=CASE WHEN substr(finished_at,1,10) BETWEEN ? AND ? THEN NULL ELSE finished_at END
             WHERE id=?""",
            (json.dumps(plan, ensure_ascii=False), first, last, run_id),
        )
