"""JSON backup and restore, plus CSV and JSON report export."""

import io
import json
import os
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from ..db.repositories import Repository
from ..domain import validation
from ..domain.formatters import format_duration
from ..domain.models import ReportSummary
from ..domain.validation import BACKUP_FORMAT, BACKUP_VERSION, ValidationError

RECOVERY_PATH = Path("recovery/before-restore.json")
MAX_BACKUP_BYTES = 64 * 1024 * 1024
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
CSV_HEADER = (
    "Date",
    "Started",
    "Ended",
    "Source",
    "Target",
    "Subtask",
    "Tag",
    "Duration (seconds)",
    "Duration",
    "Completed",
    "Run ID",
    "Planned seconds",
    "Period batch seconds",
    "Extra seconds",
    "Extensions",
    "On time",
    "Period focus seconds",
    "Period timer seconds",
    "Targets completed",
    "Total targets",
    "Subtasks completed",
    "Total subtasks",
    "On-time percent",
)


class BackupError(Exception):
    """A backup or export could not be read or written. The message is safe to show."""


@contextmanager
def _staged_write(path: Path, text: str):
    """Publish a private, fully written file only if the enclosed operation succeeds."""
    path = Path(path)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        yield
        os.replace(temp, path)
    except OSError as error:
        raise BackupError("The file could not be written. Check the folder and free space.") from error
    finally:
        temp.unlink(missing_ok=True)


def _atomic_write(path: Path, text: str) -> None:
    with _staged_write(path, text):
        pass


def build_backup(repo: Repository, exported_at: datetime | None = None) -> dict:
    stamp = (exported_at or datetime.now()).strftime("%Y-%m-%dT%H:%M:%S")
    return {"format": BACKUP_FORMAT, "version": BACKUP_VERSION, "exported_at": stamp, **repo.export_rows()}


def write_backup(repo: Repository, path: Path, exported_at: datetime | None = None) -> None:
    payload = build_backup(repo, exported_at)
    _atomic_write(path, _backup_text(payload))


def _backup_text(payload: dict) -> str:
    _validated(payload)
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if len(text.encode("utf-8")) > MAX_BACKUP_BYTES:
        raise BackupError("The backup exceeds the 64 MiB restore limit.")
    return text


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise BackupError("The backup repeats a field or section.")
    return fields


def read_backup(path: Path) -> dict:
    """Load and fully validate a backup. Nothing is written while this runs."""
    path = Path(path)
    try:
        with path.open("rb") as handle:
            if os.fstat(handle.fileno()).st_size > MAX_BACKUP_BYTES:
                raise BackupError("That file is too large to be a Productime backup.")
            raw = handle.read(MAX_BACKUP_BYTES + 1)
        if len(raw) > MAX_BACKUP_BYTES:
            raise BackupError("That file is too large to be a Productime backup.")
        text = raw.decode("utf-8")
        del raw
    except (OSError, UnicodeDecodeError) as error:
        raise BackupError("That file could not be read as a backup.") from error
    try:
        payload = json.loads(text, object_pairs_hook=_unique_fields)
        del text
    except (ValueError, RecursionError) as error:
        raise BackupError("That file is not valid JSON.") from error
    return _validated(payload)


def _validated(payload: object) -> dict:
    try:
        return validation.validate_backup(payload)
    except ValidationError as error:
        raise BackupError(error.message) from error


def restore_backup(repo: Repository, library, data: dict) -> None:
    """Replace stored data with a validated backup. Custom sounds whose files are
    missing on this machine are dropped and their users fall back to the default sound."""
    data = _validated(data)
    recovery = library.sounds_dir.parent / RECOVERY_PATH
    try:
        if recovery.parent.is_symlink():
            raise BackupError("The recovery folder cannot be a symbolic link.")
        recovery.parent.mkdir(mode=0o700, exist_ok=True)
        text = _backup_text(build_backup(repo))
        # Keep the previous recovery file until all inserts succeed. A failed rename
        # still rolls back SQLite, even when the selected file is the recovery itself.
        with repo.transaction(), _staged_write(recovery, text):
            repo.replace_all(data, library.file_exists)
    except (OSError, BackupError) as error:
        raise BackupError("Could not save a recovery copy. Check the data folder and free space.") from error


def csv_cell(value: object) -> str:
    """Prefix cells a spreadsheet would run as a formula, so exported text stays text."""
    text = str(value)
    if text.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


def report_to_csv(report: ReportSummary) -> str:
    import csv

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    batches = {(r.id, b.id): (r, b) for r in report.runs for b in r.batches}
    metrics = _metrics(report)
    totals = tuple(
        metrics[k]
        for k in (
            "focus_seconds",
            "timer_seconds",
            "targets_done",
            "targets_total",
            "subtasks_done",
            "subtasks_total",
            "on_time_percent",
        )
    )

    def write(fields, batch):
        details = ("",) * 5
        if batch:
            details = (
                batch.planned_seconds,
                batch.seconds,
                batch.extra_seconds,
                batch.extensions,
                ("no" if batch.extended_before_end else "yes")
                if batch.completed_in_period and not batch.partial
                else "",
            )
        writer.writerow([csv_cell(cell) for cell in (*fields, *details, *totals)])

    for log in report.logs:
        # A batch can have several stopped segments. Include its totals just once.
        _, batch = batches.pop((log.run_id, log.batch_id), (None, None))
        write(
            (
                log.local_date_key,
                log.started_at[11:],
                log.ended_at[11:],
                "Target" if log.source_type == "target_batch" else "Timer",
                log.target_name,
                log.title,
                log.tag_label,
                log.duration_seconds,
                format_duration(log.duration_seconds),
                "yes" if log.subtask_completed else "no",
                log.run_id or "",
            ),
            batch,
        )
    # An active or overnight batch can have saved progress but no log ending in this period.
    for run, batch in batches.values():
        if batch.actual_ms or batch.extensions or batch.completed_in_period:
            write(
                (
                    "",
                    "",
                    "",
                    "Target",
                    run.name,
                    batch.title,
                    run.tag,
                    "",
                    "",
                    "yes" if batch.completed_in_period else "no",
                    run.id,
                ),
                batch,
            )
    return buffer.getvalue()


def _metrics(report: ReportSummary) -> dict:
    return {
        "focus_seconds": report.focus_seconds,
        "timer_seconds": report.timer_seconds,
        "targets_done": report.targets_done,
        "targets_total": len(report.runs),
        "subtasks_done": report.subtasks_done,
        "subtasks_total": report.subtasks_total,
        "on_time_percent": report.on_time_percent,
        "extensions": report.extensions,
        "extra_seconds": report.extra_seconds,
        "extended_batches": report.extended_batches,
        "average_extension_seconds": round(report.extra_seconds / report.extensions)
        if report.extensions
        else None,
    }


def report_to_dict(report: ReportSummary) -> dict:
    return {
        "format": "productime-report",
        "period": report.period,
        **_metrics(report),
        "planned_buckets": list(report.planned_buckets),
        "runs": [
            {
                "id": r.id,
                "name": r.name,
                "tag": r.tag,
                "completed": r.completed,
                "started_at": r.started_at,
                "planned_seconds": r.planned_seconds,
                "seconds": r.seconds,
                "batches": [
                    {
                        "id": b.id,
                        "title": b.title,
                        "planned_seconds": b.planned_seconds,
                        "seconds": b.seconds,
                        "extra_seconds": b.extra_seconds,
                        "extensions": b.extensions,
                        "completed": b.completed,
                        "partial": b.partial,
                    }
                    for b in r.batches
                ],
            }
            for r in report.runs
        ],
        "start_date": report.start_date,
        "end_date": report.end_date,
        "task_completed": report.task_completed,
        "total_seconds": report.total_seconds,
        "buckets": [
            {"label": label, "seconds": seconds}
            for label, seconds in zip(report.bucket_labels, report.bucket_seconds, strict=True)
        ],
        "logs": [
            {
                "date": log.local_date_key,
                "run_id": log.run_id,
                "started_at": log.started_at,
                "ended_at": log.ended_at,
                "source_type": log.source_type,
                "target_name": log.target_name,
                "title": log.title,
                "tag_label": log.tag_label,
                "duration_seconds": log.duration_seconds,
                "subtask_completed": log.subtask_completed,
            }
            for log in report.logs
        ],
    }


def write_report_csv(report: ReportSummary, path: Path) -> None:
    _atomic_write(path, report_to_csv(report))


def write_report_json(report: ReportSummary, path: Path) -> None:
    _atomic_write(path, json.dumps(report_to_dict(report), indent=2, ensure_ascii=False) + "\n")
