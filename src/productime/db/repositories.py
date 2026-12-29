"""Parameterized CRUD and report aggregation over the Productime database."""

import json
import sqlite3
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from datetime import date, datetime

from ..domain import target_engine, validation
from ..domain.models import (
    DEFAULT_SOUND_ID,
    Alarm,
    AlarmDraft,
    FocusLog,
    ReportSummary,
    Sound,
    Target,
    TargetBatch,
    TargetConfig,
    TargetDraft,
    TimerDraft,
    TimerPreset,
)
from ..domain.validation import ValidationError
from . import history

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
LOG_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S"


def new_id() -> str:
    return uuid.uuid4().hex


def _now_text() -> str:
    return datetime.now().strftime(TIMESTAMP_FORMAT)


class Repository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.report_revision = 0
        self._in_transaction = False

    @contextmanager
    def transaction(self):
        """Only the outer operation may commit. SQLite begins on the first write."""
        if self._in_transaction:
            yield
            return
        self._in_transaction = True
        try:
            with self.conn:
                yield
        finally:
            self._in_transaction = False

    def list_sounds(self) -> list[Sound]:
        rows = self.conn.execute("SELECT * FROM sounds ORDER BY source_type = 'custom', rowid").fetchall()
        return [self._sound(row) for row in rows]

    def get_sound(self, sound_id: str) -> Sound | None:
        row = self.conn.execute("SELECT * FROM sounds WHERE id = ?", (sound_id,)).fetchone()
        return self._sound(row) if row else None

    def add_sound(self, sound: Sound) -> None:
        with self.transaction():
            self.conn.execute(
                "INSERT INTO sounds (id, display_name, source_type, file_path, duration_seconds)"
                " VALUES (?, ?, ?, ?, ?)",
                (sound.id, sound.display_name, sound.source_type, sound.file_path, sound.duration_seconds),
            )

    def delete_sound(self, sound_id: str) -> None:
        """Remove a custom sound, first moving everything that used it to the default sound."""
        with self.transaction():
            row = self.conn.execute(
                "SELECT 1 FROM sounds WHERE id = ? AND source_type = 'custom'", (sound_id,)
            ).fetchone()
            if not row:
                return
            for statement in (
                "UPDATE targets SET sound_id = ? WHERE sound_id = ?",
                "UPDATE alarms SET sound_id = ? WHERE sound_id = ?",
                "UPDATE timers SET sound_id = ? WHERE sound_id = ?",
            ):
                self.conn.execute(statement, (DEFAULT_SOUND_ID, sound_id))
            self.conn.execute("DELETE FROM sounds WHERE id = ?", (sound_id,))

    def _require_sound(self, sound_id: str) -> None:
        if self.get_sound(sound_id) is None:
            raise ValidationError("sound_id", "That sound is no longer available. Choose another.")

    @staticmethod
    def _sound(row: sqlite3.Row) -> Sound:
        return Sound(
            row["id"],
            row["display_name"],
            row["source_type"],
            row["file_path"],
            float(row["duration_seconds"] or 0),
        )

    def list_targets(self) -> list[Target]:
        rows = self.conn.execute(
            "SELECT t.*, m.path, m.volume FROM targets t "
            "LEFT JOIN target_music m ON m.target_id=t.id ORDER BY t.created_at DESC, t.rowid DESC"
        ).fetchall()
        if not rows:
            return []
        batches = self._group_batches()
        return [self._target(row, batches.pop(row["id"], [])) for row in rows]

    def _group_batches(self) -> dict[str, list[sqlite3.Row]]:
        grouped = {}
        for batch in self.conn.execute("SELECT * FROM target_batches ORDER BY target_id, batch_index"):
            grouped.setdefault(batch["target_id"], []).append(batch)
        return grouped

    def get_target(self, target_id: str) -> Target | None:
        row = self.conn.execute(
            "SELECT t.*, m.path, m.volume FROM targets t "
            "LEFT JOIN target_music m ON m.target_id=t.id WHERE t.id = ?",
            (target_id,),
        ).fetchone()
        if row is None:
            return None
        batches = self.conn.execute(
            "SELECT * FROM target_batches WHERE target_id = ? ORDER BY batch_index", (target_id,)
        ).fetchall()
        return self._target(row, batches)

    def create_target(self, draft: TargetDraft) -> Target:
        draft = validation.validate_target_draft(draft)
        self._require_sound(draft.sound_id)
        target_id = new_id()
        config = draft.config
        with self.transaction():
            self.conn.execute(
                "INSERT INTO targets (id, name, tag_label, tag_color, target_total_minutes,"
                " work_minutes, short_break_minutes, long_rest_enabled, long_rest_every,"
                " long_rest_minutes, snooze_limit, sound_id, status, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'planned', ?, ?)",
                (
                    target_id,
                    draft.name,
                    draft.tag_label,
                    validation.tag_color(draft.tag_label),
                    config.target_total_minutes,
                    config.work_minutes,
                    config.short_break_minutes,
                    int(config.long_rest_enabled),
                    config.long_rest_every,
                    config.long_rest_minutes,
                    draft.snooze_limit,
                    draft.sound_id,
                    _now_text(),
                    _now_text(),
                ),
            )
            self._insert_batches(target_id, draft)
            self._save_music(target_id, draft)
        return self.get_target(target_id)

    def update_target(self, target_id: str, draft: TargetDraft) -> Target:
        draft = validation.validate_target_draft(draft)
        self._require_sound(draft.sound_id)
        config = draft.config
        with self.transaction():
            self.conn.execute(
                "UPDATE targets SET name = ?, tag_label = ?, tag_color = ?, target_total_minutes = ?,"
                " work_minutes = ?, short_break_minutes = ?, long_rest_enabled = ?,"
                " long_rest_every = ?, long_rest_minutes = ?, snooze_limit = ?, sound_id = ?,"
                " status = 'planned', updated_at = ? WHERE id = ?",
                (
                    draft.name,
                    draft.tag_label,
                    validation.tag_color(draft.tag_label),
                    config.target_total_minutes,
                    config.work_minutes,
                    config.short_break_minutes,
                    int(config.long_rest_enabled),
                    config.long_rest_every,
                    config.long_rest_minutes,
                    draft.snooze_limit,
                    draft.sound_id,
                    _now_text(),
                    target_id,
                ),
            )
            self.conn.execute("DELETE FROM target_batches WHERE target_id = ?", (target_id,))
            self._insert_batches(target_id, draft)
            self._save_music(target_id, draft)
        return self.get_target(target_id)

    def _save_music(self, target_id, draft):
        self.conn.execute("DELETE FROM target_music WHERE target_id = ?", (target_id,))
        if draft.music_path:
            self.conn.execute(
                "INSERT INTO target_music VALUES (?, ?, ?)", (target_id, draft.music_path, draft.music_volume)
            )

    def set_music_volume(self, target_id: str, volume: int) -> None:
        with self.transaction():
            self.conn.execute("UPDATE target_music SET volume = ? WHERE target_id = ?", (volume, target_id))

    def _insert_batches(self, target_id: str, draft: TargetDraft) -> None:
        slots = target_engine.build_timeline(draft.config, draft.subtask_titles)
        self.conn.executemany(
            "INSERT INTO target_batches (id, target_id, batch_index, subtask_title,"
            " planned_work_minutes, planned_break_minutes, break_type) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    new_id(),
                    target_id,
                    slot.batch_index,
                    slot.subtask_title,
                    slot.work_minutes,
                    slot.break_minutes,
                    slot.break_type,
                )
                for slot in slots
            ],
        )

    def delete_target(self, target_id: str) -> None:
        with self.transaction():
            self.conn.execute("DELETE FROM targets WHERE id = ?", (target_id,))

    def set_target_status(self, target_id: str, status: str) -> None:
        with self.transaction():
            self.conn.execute(
                "UPDATE targets SET status = ?, updated_at = ? WHERE id = ?",
                (status, _now_text(), target_id),
            )

    def save_batch_progress(self, batch: TargetBatch) -> None:
        with self.transaction():
            self.conn.execute(
                "UPDATE target_batches SET status = ?, actual_work_seconds = ?,"
                " snooze_seconds_used = ?, snooze_count = ?, completed_at = ? WHERE id = ?",
                (
                    batch.status,
                    batch.actual_work_seconds,
                    batch.snooze_seconds_used,
                    batch.snooze_count,
                    batch.completed_at,
                    batch.id,
                ),
            )

    def reset_target_progress(self, target_id: str) -> None:
        with self.transaction():
            self.conn.execute(
                "UPDATE target_batches SET status = 'pending', actual_work_seconds = 0,"
                " snooze_seconds_used = 0, snooze_count = 0, completed_at = NULL WHERE target_id = ?",
                (target_id,),
            )
            self.conn.execute(
                "UPDATE targets SET status = 'planned', updated_at = ? WHERE id = ?",
                (_now_text(), target_id),
            )

    @staticmethod
    def _target(row: sqlite3.Row, batches: list[sqlite3.Row]) -> Target:
        return Target(
            id=row["id"],
            name=row["name"],
            tag_label=row["tag_label"],
            tag_color=row["tag_color"],
            config=TargetConfig(
                row["target_total_minutes"],
                row["work_minutes"],
                row["short_break_minutes"],
                bool(row["long_rest_enabled"]),
                row["long_rest_every"],
                row["long_rest_minutes"],
            ),
            snooze_limit=row["snooze_limit"],
            sound_id=row["sound_id"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            music_path=row["path"],
            music_volume=row["volume"] if row["path"] else 40,
            batches=[
                TargetBatch(
                    id=b["id"],
                    target_id=b["target_id"],
                    batch_index=b["batch_index"],
                    subtask_title=b["subtask_title"],
                    planned_work_minutes=b["planned_work_minutes"],
                    planned_break_minutes=b["planned_break_minutes"],
                    break_type=b["break_type"],
                    status=b["status"],
                    actual_work_seconds=b["actual_work_seconds"],
                    snooze_seconds_used=b["snooze_seconds_used"],
                    snooze_count=b["snooze_count"],
                    completed_at=b["completed_at"],
                )
                for b in batches
            ],
        )

    def list_alarms(self) -> list[Alarm]:
        rows = self.conn.execute("SELECT * FROM alarms ORDER BY hour_24, minute, rowid").fetchall()
        return [self._alarm(row) for row in rows]

    def get_alarm(self, alarm_id: str) -> Alarm | None:
        row = self.conn.execute("SELECT * FROM alarms WHERE id = ?", (alarm_id,)).fetchone()
        return self._alarm(row) if row else None

    def create_alarm(self, draft: AlarmDraft) -> Alarm:
        draft = validation.validate_alarm_draft(draft)
        self._require_sound(draft.sound_id)
        alarm_id = new_id()
        with self.transaction():
            self.conn.execute(
                "INSERT INTO alarms (id, name, hour_24, minute, repeat_days_json, sound_id,"
                " snooze_interval_minutes, snooze_limit, mission_mode, mission_count,"
                " mission_difficulty, enabled, mission_clicks, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (alarm_id, *self._alarm_values(draft), _now_text()),
            )
        return self.get_alarm(alarm_id)

    def update_alarm(self, alarm_id: str, draft: AlarmDraft) -> Alarm:
        draft = validation.validate_alarm_draft(draft)
        self._require_sound(draft.sound_id)
        with self.transaction():
            self.conn.execute(
                "UPDATE alarms SET name = ?, hour_24 = ?, minute = ?, repeat_days_json = ?,"
                " sound_id = ?, snooze_interval_minutes = ?, snooze_limit = ?, mission_mode = ?,"
                " mission_count = ?, mission_difficulty = ?, enabled = ?, mission_clicks = ? WHERE id = ?",
                (*self._alarm_values(draft), alarm_id),
            )
        return self.get_alarm(alarm_id)

    @staticmethod
    def _alarm_values(draft: AlarmDraft) -> tuple:
        return (
            draft.name,
            draft.hour_24,
            draft.minute,
            json.dumps(list(draft.repeat_days)),
            draft.sound_id,
            draft.snooze_interval_minutes,
            draft.snooze_limit,
            draft.mission_mode,
            draft.mission_count,
            draft.mission_difficulty,
            int(draft.enabled),
            draft.mission_clicks,
        )

    def set_alarm_enabled(self, alarm_id: str, enabled: bool) -> None:
        with self.transaction():
            self.conn.execute("UPDATE alarms SET enabled = ? WHERE id = ?", (int(enabled), alarm_id))

    def delete_alarm(self, alarm_id: str) -> None:
        with self.transaction():
            self.conn.execute("DELETE FROM alarms WHERE id = ?", (alarm_id,))

    @staticmethod
    def _alarm(row: sqlite3.Row) -> Alarm:
        try:
            days = tuple(int(d) for d in json.loads(row["repeat_days_json"]) if 1 <= int(d) <= 7)
        except ValueError, TypeError:
            days = ()
        return Alarm(
            id=row["id"],
            name=row["name"],
            hour_24=row["hour_24"],
            minute=row["minute"],
            repeat_days=days,
            sound_id=row["sound_id"],
            snooze_interval_minutes=row["snooze_interval_minutes"],
            snooze_limit=row["snooze_limit"],
            mission_mode=row["mission_mode"],
            mission_count=row["mission_count"],
            mission_difficulty=row["mission_difficulty"],
            enabled=bool(row["enabled"]),
            created_at=row["created_at"],
            mission_clicks=row["mission_clicks"],
        )

    def list_timers(self) -> list[TimerPreset]:
        rows = self.conn.execute("SELECT * FROM timers ORDER BY created_at, rowid").fetchall()
        return [self._timer(row) for row in rows]

    def get_timer(self, timer_id: str) -> TimerPreset | None:
        row = self.conn.execute("SELECT * FROM timers WHERE id = ?", (timer_id,)).fetchone()
        return self._timer(row) if row else None

    def create_timer(self, draft: TimerDraft) -> TimerPreset:
        draft = validation.validate_timer_draft(draft)
        self._require_sound(draft.sound_id)
        timer_id = new_id()
        with self.transaction():
            self.conn.execute(
                "INSERT INTO timers (id, name, duration_seconds, sound_id, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (timer_id, draft.name, draft.duration_seconds, draft.sound_id, _now_text()),
            )
        return self.get_timer(timer_id)

    def update_timer(self, timer_id: str, draft: TimerDraft) -> TimerPreset:
        draft = validation.validate_timer_draft(draft)
        self._require_sound(draft.sound_id)
        with self.transaction():
            self.conn.execute(
                "UPDATE timers SET name = ?, duration_seconds = ?, sound_id = ? WHERE id = ?",
                (draft.name, draft.duration_seconds, draft.sound_id, timer_id),
            )
        return self.get_timer(timer_id)

    def delete_timer(self, timer_id: str) -> None:
        with self.transaction():
            self.conn.execute("DELETE FROM timers WHERE id = ?", (timer_id,))

    @staticmethod
    def _timer(row: sqlite3.Row) -> TimerPreset:
        return TimerPreset(
            row["id"], row["name"], row["duration_seconds"], row["sound_id"], row["created_at"]
        )

    def pending_run(self, target: Target) -> str | None:
        row = self.conn.execute(
            "SELECT id, plan_json FROM target_runs WHERE target_id=? AND finished_at IS NULL"
            " ORDER BY rowid DESC LIMIT 1",
            (target.id,),
        ).fetchone()
        if row and [b["id"] for b in json.loads(row["plan_json"])] == [b.id for b in target.batches]:
            return row["id"]
        return None

    def start_run(self, target: Target, now: datetime) -> str:
        run_id = new_id()
        plan = [
            {"id": b.id, "title": b.subtask_title, "seconds": b.planned_work_minutes * 60}
            for b in target.batches
        ]
        self.conn.execute(
            "INSERT INTO target_runs(id,target_id,name,tag,started_at,plan_json) VALUES(?,?,?,?,?,?)",
            (
                run_id,
                target.id,
                target.name,
                target.tag_label,
                now.strftime(LOG_TIMESTAMP_FORMAT),
                json.dumps(plan, ensure_ascii=False),
            ),
        )
        return run_id

    def save_activity(self, run_id, batch_index, hours):
        self.report_revision += 1
        self.conn.executemany(
            """INSERT INTO run_hours VALUES(?,?,?,?,?,?,?,?)
               ON CONFLICT(run_id,batch_index,day,hour) DO UPDATE SET
               work_ms=work_ms+excluded.work_ms, extra_ms=extra_ms+excluded.extra_ms,
               extensions=extensions+excluded.extensions, completed=MAX(completed,excluded.completed)""",
            [(run_id, batch_index, day, hour, *values) for (day, hour), values in hours.items()],
        )

    def finish_run(self, run_id, now):
        self.conn.execute(
            "UPDATE target_runs SET finished_at=? WHERE id=?", (now.strftime(LOG_TIMESTAMP_FORMAT), run_id)
        )
        self.report_revision += 1

    def add_focus_log(
        self,
        *,
        source_type: str,
        title: str,
        tag_label: str,
        started_at: datetime,
        ended_at: datetime,
        duration_seconds: int,
        subtask_completed: bool,
        target_id: str | None = None,
        batch_id: str | None = None,
        run_id: str | None = None,
    ) -> FocusLog:
        self.report_revision += 1
        log = FocusLog(
            id=new_id(),
            source_type=source_type,
            target_id=target_id,
            batch_id=batch_id,
            run_id=run_id,
            title=title,
            tag_label=tag_label,
            started_at=started_at.strftime(LOG_TIMESTAMP_FORMAT),
            ended_at=ended_at.strftime(LOG_TIMESTAMP_FORMAT),
            duration_seconds=max(0, int(duration_seconds)),
            subtask_completed=bool(subtask_completed),
            local_date_key=ended_at.strftime("%Y-%m-%d"),
        )
        with self.transaction():
            self.conn.execute(
                "INSERT INTO focus_logs (id, source_type, target_id, batch_id, title, tag_label,"
                " started_at, ended_at, duration_seconds, subtask_completed, local_date_key, run_id)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    log.id,
                    log.source_type,
                    log.target_id,
                    log.batch_id,
                    log.title,
                    log.tag_label,
                    log.started_at,
                    log.ended_at,
                    log.duration_seconds,
                    int(log.subtask_completed),
                    log.local_date_key,
                    log.run_id,
                ),
            )
        return log

    def preview_history_deletion(self, start: date, end: date, protected_id=None):
        return history.preview(self.conn, start, end, protected_id)

    def delete_history(self, selection: history.DeletionPreview, protected_id=None) -> bool:
        with self.transaction():
            if not self.conn.in_transaction:
                self.conn.execute("BEGIN IMMEDIATE")
            if not selection.has_data or selection != self.preview_history_deletion(
                selection.start, selection.end, protected_id
            ):
                return False
            history.remove(self.conn, selection)
        self.report_revision += 1
        return True

    def focus_on(self, day: date) -> int:
        """The Target home total, without loading report rows or their full plans."""
        key = day.isoformat()
        return self.conn.execute(
            """SELECT
           COALESCE((SELECT SUM(work_ms+extra_ms)/1000 FROM run_hours WHERE day=?),0)
           + COALESCE((SELECT SUM(duration_seconds) FROM focus_logs WHERE local_date_key=?
                AND source_type='target_batch' AND run_id IS NULL),0)""",
            (key, key),
        ).fetchone()[0]

    def report(self, period: str, anchor: date) -> ReportSummary:
        start, end, labels = history.bounds(period, anchor)
        rows = self.conn.execute(
            "SELECT l.*, COALESCE(r.name,t.name, '') AS target_name FROM focus_logs l"
            " LEFT JOIN targets t ON t.id = l.target_id LEFT JOIN target_runs r ON r.id=l.run_id"
            " WHERE l.local_date_key BETWEEN ? AND ? ORDER BY l.ended_at DESC, l.rowid DESC",
            (start.isoformat(), end.isoformat()),
        ).fetchall()
        logs = tuple(self._log(row) for row in rows)

        return history.summarize(self.conn, period, start, end, labels, logs)

    @staticmethod
    def _log(row: sqlite3.Row) -> FocusLog:
        keys = row.keys()
        return FocusLog(
            id=row["id"],
            source_type=row["source_type"],
            target_id=row["target_id"],
            batch_id=row["batch_id"],
            run_id=row["run_id"],
            title=row["title"],
            tag_label=row["tag_label"],
            started_at=row["started_at"],
            ended_at=row["ended_at"],
            duration_seconds=row["duration_seconds"],
            subtask_completed=bool(row["subtask_completed"]),
            local_date_key=row["local_date_key"],
            target_name=row["target_name"] if "target_name" in keys else "",
        )

    def get_pref(self, key: str, default: str) -> str:
        row = self.conn.execute("SELECT value FROM app_preferences WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_pref(self, key: str, value: str) -> None:
        with self.transaction():
            self.conn.execute(
                "INSERT INTO app_preferences (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def get_runtime(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM runtime_state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set_runtime(self, key: str, value: str | None) -> None:
        """Store or, with None, forget one piece of runtime state."""
        with self.transaction():
            if value is None:
                self.conn.execute("DELETE FROM runtime_state WHERE key = ?", (key,))
            else:
                self.conn.execute(
                    "INSERT INTO runtime_state (key, value) VALUES (?, ?)"
                    " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )

    def export_rows(self) -> dict:
        """Plain rows for a JSON backup. Bundled sounds are reseeded, so only custom ones go out."""

        def fetch(sql: str) -> list[dict]:
            return [dict(row) for row in self.conn.execute(sql).fetchall()]

        targets = fetch("SELECT * FROM targets ORDER BY created_at, rowid")
        batches = self._group_batches()
        for target in targets:
            target["batches"] = []
            for batch in batches.pop(target["id"], []):
                item = dict(batch)
                del item["target_id"]
                target["batches"].append(item)
        runs = fetch("SELECT * FROM target_runs ORDER BY rowid")
        for run in runs:
            run["plan"] = json.loads(run.pop("plan_json"))
        alarms = fetch("SELECT * FROM alarms ORDER BY rowid")
        for alarm in alarms:
            alarm["repeat_days"] = json.loads(alarm.pop("repeat_days_json") or "[]")
        return {
            "sounds": fetch(
                "SELECT id, display_name, source_type, file_path, duration_seconds FROM sounds"
                " WHERE source_type = 'custom' ORDER BY rowid"
            ),
            "targets": targets,
            "target_runs": runs,
            "run_hours": fetch("SELECT * FROM run_hours ORDER BY rowid"),
            "alarms": alarms,
            "timers": fetch("SELECT * FROM timers ORDER BY rowid"),
            "focus_logs": fetch("SELECT * FROM focus_logs ORDER BY ended_at, rowid"),
            "preferences": {
                row["key"]: row["value"]
                for row in self.conn.execute("SELECT key, value FROM app_preferences").fetchall()
            },
        }

    def replace_all(self, data: dict, sound_file_exists: Callable[[dict], bool]) -> None:
        """Swap in validated backup rows. One transaction: any failure leaves the old data."""
        self.report_revision += 1
        with self.transaction():
            for statement in (
                "DELETE FROM runtime_state",
                "DELETE FROM app_preferences",
                "DELETE FROM focus_logs",
                "DELETE FROM target_runs",
                "DELETE FROM target_batches",
                "DELETE FROM targets",
                "DELETE FROM alarms",
                "DELETE FROM timers",
            ):
                self.conn.execute(statement)

            known = {
                row["id"] for row in self.conn.execute("SELECT id FROM sounds WHERE source_type = 'bundled'")
            }
            for sound in data["sounds"]:
                if sound_file_exists(sound):
                    known.add(sound["id"])
                    self.conn.execute(
                        "INSERT OR REPLACE INTO sounds (id, display_name, source_type, file_path,"
                        " duration_seconds) VALUES (?, ?, 'custom', ?, ?)",
                        (sound["id"], sound["display_name"], sound["file_path"], sound["duration_seconds"]),
                    )

            def usable(sound_id: str) -> str:
                return sound_id if sound_id in known else DEFAULT_SOUND_ID

            for t in data["targets"]:
                self.conn.execute(
                    "INSERT INTO targets (id, name, tag_label, tag_color, target_total_minutes,"
                    " work_minutes, short_break_minutes, long_rest_enabled, long_rest_every,"
                    " long_rest_minutes, snooze_limit, sound_id, status, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        t["id"],
                        t["name"],
                        t["tag_label"],
                        t["tag_color"],
                        t["target_total_minutes"],
                        t["work_minutes"],
                        t["short_break_minutes"],
                        t["long_rest_enabled"],
                        t["long_rest_every"],
                        t["long_rest_minutes"],
                        t["snooze_limit"],
                        usable(t["sound_id"]),
                        t["status"],
                        t["created_at"],
                        t["updated_at"],
                    ),
                )
                self.conn.executemany(
                    "INSERT INTO target_batches (id, target_id, batch_index, subtask_title,"
                    " planned_work_minutes, planned_break_minutes, break_type, status,"
                    " actual_work_seconds, snooze_seconds_used, snooze_count, completed_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            b["id"],
                            t["id"],
                            b["batch_index"],
                            b["subtask_title"],
                            b["planned_work_minutes"],
                            b["planned_break_minutes"],
                            b["break_type"],
                            b["status"],
                            b["actual_work_seconds"],
                            b["snooze_seconds_used"],
                            b["snooze_count"],
                            b["completed_at"],
                        )
                        for b in t["batches"]
                    ],
                )
            self.conn.executemany(
                "INSERT INTO alarms (id, name, hour_24, minute, repeat_days_json, sound_id,"
                " snooze_interval_minutes, snooze_limit, mission_mode, mission_count,"
                " mission_difficulty, enabled, created_at, mission_clicks)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        a["id"],
                        a["name"],
                        a["hour_24"],
                        a["minute"],
                        json.dumps(a["repeat_days"]),
                        usable(a["sound_id"]),
                        a["snooze_interval_minutes"],
                        a["snooze_limit"],
                        a["mission_mode"],
                        a["mission_count"],
                        a["mission_difficulty"],
                        a["enabled"],
                        a["created_at"],
                        a["mission_clicks"],
                    )
                    for a in data["alarms"]
                ],
            )
            self.conn.executemany(
                "INSERT INTO timers (id, name, duration_seconds, sound_id, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                [
                    (t["id"], t["name"], t["duration_seconds"], usable(t["sound_id"]), t["created_at"])
                    for t in data["timers"]
                ],
            )
            self.conn.executemany(
                "INSERT INTO focus_logs (id, source_type, target_id, batch_id, title, tag_label,"
                " started_at, ended_at, duration_seconds, subtask_completed, local_date_key, run_id)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        log["id"],
                        log["source_type"],
                        log["target_id"],
                        log["batch_id"],
                        log["title"],
                        log["tag_label"],
                        log["started_at"],
                        log["ended_at"],
                        log["duration_seconds"],
                        log["subtask_completed"],
                        log["local_date_key"],
                        log.get("run_id"),
                    )
                    for log in data["focus_logs"]
                ],
            )
            self.conn.executemany(
                "INSERT INTO target_runs VALUES(?,?,?,?,?,?,?)",
                [
                    (
                        r["id"],
                        r["target_id"],
                        r["name"],
                        r["tag"],
                        r["started_at"],
                        r["finished_at"],
                        json.dumps(r["plan"], ensure_ascii=False),
                    )
                    for r in data["target_runs"]
                ],
            )
            self.conn.executemany(
                "INSERT INTO run_hours VALUES(:run_id,:batch_index,:day,:hour,"
                ":work_ms,:extra_ms,:extensions,:completed)",
                data["run_hours"],
            )
            for key, value in data["preferences"].items():
                self.conn.execute(
                    "INSERT INTO app_preferences (key, value) VALUES (?, ?)"
                    " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )
