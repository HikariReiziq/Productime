"""Runtime state for targets, timers, alarms, and the stopwatch.

Countdowns use elapsed time including suspend. Alarms follow local calendar time.
"""

import json
import random
import sqlite3
from collections.abc import Callable
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from ..db.history import split_hours
from ..db.repositories import TIMESTAMP_FORMAT, Repository
from ..domain import alarm_schedule, mission_engine, target_engine, validation
from ..domain import stopwatch_engine as stopwatch
from ..domain.formatters import format_alarm_time
from ..domain.mission_engine import MathProblem
from ..domain.models import Alarm, Target, TargetBatch, TargetPhase
from ..domain.target_engine import BatchPlan, SessionState
from .clock import Clock

NS_PER_MS = 1_000_000
PERSIST_INTERVAL_MS = 30_000
# Upper bound between polls while something is pending, in case a resume signal is missed.
MAX_WAKEUP_MS = 30_000

_COUNTING = (TargetPhase.WORKING, TargetPhase.SNOOZING, TargetPhase.RESTING)
_ACTIVE = (
    *_COUNTING,
    TargetPhase.AWAITING_SUBTASK_GATE,
    TargetPhase.READY_FOR_NEXT,
    TargetPhase.AWAITING_FINAL_CONFIRMATION,
)
_PAUSED = (TargetPhase.PAUSED_WORK, TargetPhase.PAUSED_REST)
SESSION_KEY = "target_session"
TIMERS_KEY = "timers"
_SNAPSHOT_FIELDS = (
    "batch_index",
    "remaining_ms",
    "phase_total_ms",
    "worked_ms",
    "snoozed_ms",
    "snooze_count",
)
# A saved moment longer than a day is corrupt, not a real countdown.
_MAX_SNAPSHOT_MS = 24 * 60 * 60 * 1000
_COUNTDOWN_MS = (1000, 2000, 3000, 4000, 5000)
_SHORT_BREAK_MS = (*_COUNTDOWN_MS, 30_000)


def _cue_deadlines(state: SessionState) -> tuple[int, ...]:
    if state.phase in (TargetPhase.WORKING, TargetPhase.SNOOZING):
        return _COUNTDOWN_MS
    if state.phase is TargetPhase.RESTING and state.plan.break_type == "short":
        return _SHORT_BREAK_MS
    return ()


class SchedulerError(Exception):
    """A requested action is not possible right now. The message is safe to show."""


@dataclass
class TargetSession:
    target: Target
    state: SessionState
    segment_started: datetime
    logged_ms: int = 0
    run_id: str | None = None
    hours: dict = field(default_factory=dict)

    def record(self, now, work=0, extra=0, extensions=0, completed=0):
        key = (now.date().isoformat(), now.hour)
        a, b, c, d = self.hours.get(key, (0, 0, 0, 0))
        self.hours[key] = (a + work, b + extra, c + extensions, max(d, completed))

    @property
    def batch(self) -> TargetBatch:
        return self.target.batches[self.state.batch_index - 1]

    @property
    def next_batch(self) -> TargetBatch | None:
        index = self.state.batch_index
        return self.target.batches[index] if index < len(self.target.batches) else None


@dataclass
class TimerRun:
    timer_id: str
    name: str
    sound_id: str
    duration_ms: int
    remaining_ms: int
    status: str
    started_at: datetime
    sequence: int = 0


@dataclass
class RingingAlarm:
    alarm: Alarm
    snooze_count: int
    rang_at: datetime
    sequence: int
    pool: list[str] = field(default_factory=list)
    prompts: list[str] = field(default_factory=list)
    problems: list[MathProblem] = field(default_factory=list)
    mission_index: int = 0
    clicks_needed: int = 0
    clicks_done: int = 0

    @property
    def mission_total(self) -> int:
        return len(self.prompts) or len(self.problems) or self.clicks_needed

    @property
    def mission_pending(self) -> bool:
        if self.clicks_needed:
            return self.clicks_done < self.clicks_needed
        return self.mission_index < self.mission_total

    @property
    def current_prompt(self) -> str | None:
        if not self.mission_pending:
            return None
        if self.prompts:
            return self.prompts[self.mission_index]
        return self.problems[self.mission_index].text


@dataclass
class SnoozedAlarm:
    alarm: Alarm
    snooze_count: int
    remaining_ms: int


@dataclass(frozen=True)
class Alert:
    kind: str
    key: str
    sound_id: str
    title: str
    ref_id: str


@dataclass(frozen=True)
class MissionResult:
    correct: bool
    finished: bool


class Scheduler:
    def __init__(
        self,
        repo: Repository,
        clock: Clock,
        audio,
        notifier,
        rng: random.Random | None = None,
        arm_wakeup: Callable[[int | None], None] | None = None,
    ):
        self.repo = repo
        self.clock = clock
        self.audio = audio
        self.notifier = notifier
        # Mission prompts only need to be unpredictable to a sleepy user, not to an attacker.
        self._rng = rng or random.Random()  # noqa: S311
        self._arm_wakeup = arm_wakeup
        self._listeners: list[Callable[[], None]] = []

        self.session: TargetSession | None = None
        self.last_completed_target: Target | None = None
        self.timers: dict[str, TimerRun] = {}
        self.ringing: list[RingingAlarm] = []
        self.snoozed: dict[str, SnoozedAlarm] = {}
        self.stopwatch = stopwatch.initial()

        self._alarms: list[Alarm] = repo.list_alarms()
        self._fired: set[str] = set()
        self._sequence = 0
        self._final_chime_pending = False
        self._progress_dirty = False
        self._since_snapshot_ms = 0
        self._elapsed_ns = clock.elapsed_ns()
        self._wall = clock.now()
        self._restore_session()
        self._restore_timers()

    def subscribe(self, listener: Callable[[], None]) -> None:
        self._listeners.append(listener)

    def unsubscribe(self, listener: Callable[[], None]) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _emit(self) -> None:
        for listener in list(self._listeners):
            listener()

    def _after_change(self) -> None:
        self._save_snapshot()
        self._publish()

    def _publish(self) -> None:
        self._sync_alert()
        self._emit()
        self._rearm()

    @contextmanager
    def _target_change(self):
        """Keep batch progress, report entries and the restart snapshot together."""
        previous = replace(self.session, hours=self.session.hours.copy()) if self.session else None
        completed = self.last_completed_target
        try:
            with self.repo.transaction():
                yield
                self._save_snapshot()
        except sqlite3.Error:
            self.session = previous
            self.last_completed_target = completed
            if previous:
                previous.target = self.repo.get_target(previous.target.id)
                self._progress_dirty = True
            raise
        self.audio.stop_target_cue()
        self._publish()

    def _rearm(self) -> None:
        if self._arm_wakeup:
            self._arm_wakeup(self.next_wakeup_ms())

    def _next_sequence(self) -> int:
        self._sequence += 1
        return self._sequence

    def poll(self) -> None:
        """Consume elapsed time and fire anything that became due."""
        now = self.clock.elapsed_ns()
        elapsed_ms, leftover_ns = divmod(max(0, now - self._elapsed_ns), NS_PER_MS)
        self._elapsed_ns = now - leftover_ns
        previous_wall, self._wall = self._wall, self.clock.now()

        before = self.session.state if self.session else None
        changed = False
        with self.repo.transaction():
            if elapsed_ms:
                changed |= self._advance_session(elapsed_ms)
                changed |= self._advance_timers(elapsed_ms)
                changed |= self._advance_snoozed(elapsed_ms)
            if self._wall > previous_wall:
                changed |= self._check_alarms(previous_wall, self._wall)
            self._since_snapshot_ms += elapsed_ms
            if changed or (self.has_live_countdown() and self._since_snapshot_ms >= PERSIST_INTERVAL_MS):
                self._save_snapshot()
        if changed:
            self._sync_alert()
            self._emit()
        if before and self.session and before.phase is self.session.state.phase:
            remaining = self.session.state.remaining_ms
            # After suspend, only the currently displayed second is still relevant.
            second = ((remaining + 999) // 1000) * 1000
            if second < before.remaining_ms and second in _cue_deadlines(before) and not self.current_alert():
                self.audio.target_cue("bell" if second == 30_000 else "countdown")
        self._rearm()

    def next_wakeup_ms(self) -> int | None:
        candidates = []
        if self.session and self.session.state.phase in _COUNTING:
            state = self.session.state
            candidates.append(state.remaining_ms)
            for deadline in reversed(_cue_deadlines(state)):
                if deadline < state.remaining_ms:
                    candidates.append(state.remaining_ms - deadline)
                    break
        candidates.extend(r.remaining_ms for r in self.timers.values() if r.status == "running")
        if candidates:
            candidates.append(PERSIST_INTERVAL_MS - self._since_snapshot_ms)
        candidates.extend(s.remaining_ms for s in self.snoozed.values())
        upcoming = self.next_alarm()
        if upcoming:
            delta_ms = int((upcoming[1] - self._wall).total_seconds() * 1000)
            candidates.append(max(0, delta_ms) + 20)
        if not candidates:
            return None
        return max(1, min(min(candidates), MAX_WAKEUP_MS))

    def has_live_countdown(self) -> bool:
        """True while a visible countdown is moving, which is when the UI needs a 1 Hz repaint."""
        return bool(
            (self.session and self.session.state.phase in _COUNTING)
            or any(r.status == "running" for r in self.timers.values())
        )

    def has_background_work(self) -> bool:
        return bool(
            (self.session and self.session.state.phase in _ACTIVE)
            or any(r.status in ("running", "expired") for r in self.timers.values())
            or self.stopwatch.status is stopwatch.StopwatchStatus.RUNNING
            or self.ringing
            or self.snoozed
            or any(alarm.enabled for alarm in self._alarms)
        )

    def current_alert(self) -> Alert | None:
        if self.ringing:
            entry = self.ringing[0]
            return Alert(
                "alarm",
                f"alarm:{entry.alarm.id}:{entry.sequence}",
                entry.alarm.sound_id,
                entry.alarm.name,
                entry.alarm.id,
            )
        session = self.session
        if session and session.state.phase is TargetPhase.AWAITING_SUBTASK_GATE:
            state = session.state
            return Alert(
                "gate",
                f"gate:{session.target.id}:{state.batch_index}:{state.snooze_count}",
                session.target.sound_id,
                session.batch.subtask_title,
                session.target.id,
            )
        if session and session.state.phase is TargetPhase.READY_FOR_NEXT:
            state = session.state
            return Alert(
                "ready",
                f"ready:{session.target.id}:{state.batch_index}:{state.rest_extensions}",
                session.target.sound_id,
                session.next_batch.subtask_title,
                session.target.id,
            )
        expired = sorted((r for r in self.timers.values() if r.status == "expired"), key=lambda r: r.sequence)
        if expired:
            run = expired[0]
            key = f"timer:{run.timer_id}:{run.sequence}"
            return Alert("timer", key, run.sound_id, run.name, run.timer_id)
        if session and session.state.phase is TargetPhase.AWAITING_FINAL_CONFIRMATION:
            target = session.target
            return Alert("final", f"final:{target.id}", target.sound_id, target.name, target.id)
        return None

    def _sync_alert(self) -> None:
        alert = self.current_alert()
        if alert and alert.kind == "final":
            if self.audio.alert_sound_id:
                self.audio.stop_alert()
            if self._final_chime_pending:
                self._final_chime_pending = False
                self.audio.chime(alert.sound_id)
        elif alert is None:
            self.audio.stop_alert()
        else:
            self.audio.start_alert(alert.sound_id)

    def _require_session(self) -> TargetSession:
        if self.session is None:
            raise SchedulerError("No target is running.")
        return self.session

    def _build_session(self, target: Target) -> TargetSession:
        batch = next((b for b in target.batches if b.status != "completed"), target.batches[0])
        plans = tuple(
            BatchPlan(b.planned_work_minutes * 60_000, b.planned_break_minutes * 60_000, b.break_type)
            for b in target.batches
        )
        state = target_engine.start_session(
            plans,
            target.snooze_limit,
            batch_index=batch.batch_index,
            worked_ms=batch.actual_work_seconds * 1000,
            snoozed_ms=batch.snooze_seconds_used * 1000,
            snooze_count=batch.snooze_count,
        )
        run_id = self.repo.pending_run(target) if target.status == "in_progress" else None
        return TargetSession(target, state, self.clock.now(), state.worked_ms + state.snoozed_ms, run_id)

    def _restore_session(self) -> None:
        """Bring back an unfinished target paused, so launching the app never starts a countdown.

        The moment saved when the app closed keeps the exact time left in work, snooze, or rest.
        Without it, saved batch progress still restores the work done.
        """
        raw = self.repo.get_runtime(SESSION_KEY)
        try:
            data = json.loads(raw) if raw else {}
        except ValueError, RecursionError:
            data = {}
        if not isinstance(data, dict):
            data = {}
        targets = [t for t in self.repo.list_targets() if t.status == "in_progress" and t.batches]
        if not targets:
            return
        target = next((t for t in targets if t.id == data.get("target_id")), targets[0])
        session = self._build_session(target)
        state = self._saved_state(session, data)
        if state is None and all(b.status == "completed" for b in target.batches):
            state = replace(
                session.state,
                phase=TargetPhase.AWAITING_FINAL_CONFIRMATION,
                batch_index=len(target.batches),
                remaining_ms=0,
                phase_total_ms=0,
                worked_ms=target.batches[-1].actual_work_seconds * 1000,
                snoozed_ms=target.batches[-1].snooze_seconds_used * 1000,
            )
        session.state = target_engine.suspend(state or session.state)
        total_ms = session.state.worked_ms + session.state.snoozed_ms
        # Legacy snapshots did not distinguish reported time from unsaved work.
        session.logged_ms = total_ms
        if state and state.batch_index == session.state.batch_index:
            logged = data.get("logged_ms")
            if type(logged) is int and 0 <= logged <= total_ms:
                session.logged_ms = logged
                if logged < total_ms:
                    with suppress(KeyError, TypeError, ValueError):
                        session.segment_started = datetime.fromisoformat(data["segment_started"])
        self.session = session

    def _saved_state(self, session: TargetSession, data: dict) -> SessionState | None:
        """The saved moment for this target, or None when it is missing, stale, or malformed."""
        target = session.target
        if data.get("target_id") != target.id:
            return None
        try:
            values = [data[name] for name in _SNAPSHOT_FIELDS] + [data.get("rest_extensions", 0)]
            if not all(type(value) is int and 0 <= value <= _MAX_SNAPSHOT_MS for value in values):
                return None
            phase = TargetPhase(data["phase"])
            resume = TargetPhase(data["resume_phase"]) if data.get("resume_phase") else None
        except ValueError, KeyError, TypeError, AttributeError:
            return None
        batch_index = values[0]
        if phase in (TargetPhase.IDLE, TargetPhase.COMPLETED) or not 1 <= batch_index <= len(target.batches):
            return None
        if phase is TargetPhase.READY_FOR_NEXT and batch_index == len(target.batches):
            return None
        if phase is TargetPhase.AWAITING_FINAL_CONFIRMATION and batch_index != len(target.batches):
            return None
        batch = target.batches[batch_index - 1]
        if data.get("batch_id", batch.id) != batch.id:
            return None
        plans = session.state.plans
        return SessionState(
            phase,
            batch_index,
            plans,
            target.snooze_limit,
            values[5],
            values[1],
            values[2],
            values[3],
            values[4],
            resume,
            values[6],
        )

    def _save_snapshot(self) -> None:
        """Record where the running target and timers stand, so closing the app loses no time."""
        with self.repo.transaction():
            if self.session and self._progress_dirty:
                self._persist_progress()
            self._save_runtime()
        self._since_snapshot_ms = 0

    def _save_runtime(self) -> None:
        session = self.session
        if session is None:
            self.repo.set_runtime(SESSION_KEY, None)
        else:
            state = session.state
            snapshot = {name: getattr(state, name) for name in _SNAPSHOT_FIELDS}
            snapshot.update(
                target_id=session.target.id,
                batch_id=session.batch.id,
                logged_ms=session.logged_ms,
                segment_started=session.segment_started.isoformat(),
                phase=state.phase.value,
                resume_phase=state.resume_phase.value if state.resume_phase else None,
                rest_extensions=state.rest_extensions,
            )
            self.repo.set_runtime(SESSION_KEY, json.dumps(snapshot))
        runs = [
            {"timer_id": run.timer_id, "remaining_ms": run.remaining_ms, "status": run.status}
            for run in self.timers.values()
            if run.status in ("running", "paused")
        ]
        self.repo.set_runtime(TIMERS_KEY, json.dumps(runs) if runs else None)

    def _restore_timers(self) -> None:
        """Timers that were counting reopen paused at the time they had left."""
        raw = self.repo.get_runtime(TIMERS_KEY)
        if raw is None:
            return
        try:
            runs = json.loads(raw)
            for run in runs:
                preset = self.repo.get_timer(run["timer_id"])
                remaining = run["remaining_ms"]
                if preset is None or type(remaining) is not int:
                    continue
                duration_ms = preset.duration_seconds * 1000
                if not 0 < remaining <= duration_ms:
                    continue
                self.timers[preset.id] = TimerRun(
                    preset.id,
                    preset.name,
                    preset.sound_id,
                    duration_ms,
                    remaining,
                    "paused",
                    self.clock.now(),
                )
        except ValueError, KeyError, TypeError:
            self.timers.clear()

    def start_target(self, target_id: str) -> None:
        self.poll()
        if self.session is not None:
            if self.session.target.id != target_id:
                raise SchedulerError("Another target is in progress. Quit it before starting a new one.")
            if self.session.state.phase in _PAUSED:
                self.resume_session()
            return
        target = self.repo.get_target(target_id)
        if target is None or not target.batches:
            raise SchedulerError("That target no longer exists.")
        with self._target_change():
            if target.status == "completed" or all(b.status == "completed" for b in target.batches):
                self.repo.reset_target_progress(target_id)
                target = self.repo.get_target(target_id)
            self.session = self._build_session(target)
            self.repo.set_target_status(target_id, "in_progress")
            target.status = "in_progress"
            self.last_completed_target = None
            self._begin_segment()

    def _begin_segment(self) -> None:
        session = self.session
        session.segment_started = self.clock.now()
        session.logged_ms = session.state.worked_ms + session.state.snoozed_ms
        session.record(session.segment_started)
        self._persist_progress()

    def _persist_progress(self) -> None:
        session = self.session
        batch, state = session.batch, session.state
        batch.actual_work_seconds = state.worked_ms // 1000
        batch.snooze_seconds_used = state.snoozed_ms // 1000
        batch.snooze_count = state.snooze_count
        if batch.status != "completed":
            batch.status = "active"
        if session.run_id is None:
            session.run_id = self.repo.start_run(session.target, self.clock.now())
        if session.hours:
            self.repo.save_activity(session.run_id, batch.batch_index, session.hours)
            session.hours = {}
        self.repo.save_batch_progress(batch)
        self._progress_dirty = False

    def _log_segment(self, completed: bool) -> None:
        """Write the work done since the last log entry, so resumed batches are never double counted."""
        session = self.session
        total_ms = session.state.worked_ms + session.state.snoozed_ms
        seconds = total_ms // 1000 - session.logged_ms // 1000
        if seconds <= 0 and not completed:
            return
        self.repo.add_focus_log(
            source_type="target_batch",
            title=session.batch.subtask_title,
            tag_label=session.target.tag_label,
            started_at=session.segment_started,
            ended_at=self.clock.now(),
            duration_seconds=max(0, seconds),
            subtask_completed=completed,
            target_id=session.target.id,
            batch_id=session.batch.id,
            run_id=session.run_id,
        )
        session.logged_ms = total_ms

    def _advance_session(self, elapsed_ms: int) -> bool:
        session = self.session
        if session is None:
            return False
        before = session.state
        after = target_engine.advance(before, elapsed_ms)
        if after is before:
            return False
        session.state = after
        if before.phase in (TargetPhase.WORKING, TargetPhase.SNOOZING):
            used = before.remaining_ms - after.remaining_ms
            start = self._wall - timedelta(milliseconds=elapsed_ms)
            for day, hour, ms in split_hours(start, used):
                key = (day, hour)
                work, extra, extensions, done = session.hours.get(key, (0, 0, 0, 0))
                if before.phase is TargetPhase.WORKING:
                    work += ms
                else:
                    extra += ms
                session.hours[key] = (work, extra, extensions, done)
            self._progress_dirty = True
        if after.phase is before.phase and after.batch_index == before.batch_index:
            return False

        if after.phase is TargetPhase.AWAITING_SUBTASK_GATE:
            self._notify_gate()
        elif after.phase is TargetPhase.READY_FOR_NEXT:
            self._notify_ready()
        elif after.phase is TargetPhase.AWAITING_FINAL_CONFIRMATION:
            self._final_chime_pending = True
            self.notifier.notify(
                "target-final",
                "Final break is over",
                session.target.name,
                buttons=(("Open", "app.present", None),),
            )
        elif after.phase is TargetPhase.COMPLETED:
            self._complete_target()
        elif after.batch_index != before.batch_index:
            self._begin_segment()
            self.notifier.notify(
                "target-batch",
                f"Batch {after.batch_index} started",
                session.batch.subtask_title,
                buttons=(("Open", "app.present", None),),
            )
        return True

    def complete_subtask(self) -> None:
        self.poll()
        session = self._require_session()
        # Validate the transition first so a rejected check-off writes nothing.
        after = target_engine.complete_subtask(session.state)
        with self._target_change():
            batch = session.batch
            session.record(self.clock.now(), completed=1)
            batch.status = "completed"
            batch.completed_at = self.clock.now().strftime(TIMESTAMP_FORMAT)
            self._persist_progress()
            self._log_segment(completed=True)
            session.state = after
            self.notifier.withdraw("target-gate")
            if after.phase is TargetPhase.COMPLETED:
                self._complete_target()
            elif after.batch_index != batch.batch_index:
                self._begin_segment()

    def start_next_batch(self) -> None:
        """Start the next batch once the user is back: after a break ran out, or to end it early."""
        self.poll()
        session = self._require_session()
        with self._target_change():
            session.state = target_engine.start_next_batch(session.state)
            self.notifier.withdraw("target-ready")
            self._begin_segment()

    def extend_rest(self, minutes: int) -> None:
        self.poll()
        session = self._require_session()
        minutes = validation.validate_snooze_minutes(minutes)
        with self._target_change():
            session.state = target_engine.extend_rest(session.state, minutes)
            self.notifier.withdraw("target-ready")

    def snooze_session(self, minutes: int) -> None:
        self.poll()
        session = self._require_session()
        minutes = validation.validate_snooze_minutes(minutes)
        with self._target_change():
            session.state = target_engine.snooze(session.state, minutes)
            session.record(self.clock.now(), extensions=1)
            self._persist_progress()
            self.notifier.withdraw("target-gate")

    def pause_session(self) -> None:
        self.poll()
        session = self._require_session()
        with self._target_change():
            session.state = target_engine.pause(session.state)
            self._persist_progress()

    def resume_session(self) -> None:
        self.poll()
        session = self._require_session()
        with self._target_change():
            session.state = target_engine.resume(session.state)

    def finish_target(self) -> None:
        self.poll()
        session = self._require_session()
        with self._target_change():
            session.state = target_engine.finish_target(session.state)
            self._complete_target()

    def quit_session(self) -> None:
        self.poll()
        self._require_session()
        with self._target_change():
            self._persist_progress()
            self._log_segment(completed=False)
            self.notifier.withdraw("target-gate")
            self.notifier.withdraw("target-ready")
            self.session = None

    def _complete_target(self) -> None:
        target = self.session.target
        self.session.record(self.clock.now())
        self._persist_progress()
        self.repo.finish_run(self.session.run_id, self.clock.now())
        self._final_chime_pending = False
        self.notifier.withdraw("target-final")
        self.repo.set_target_status(target.id, "completed")
        target.status = "completed"
        self.last_completed_target = target
        self.session = None
        self.notifier.notify(
            "target-done", "Target complete", target.name, buttons=(("Open", "app.present", None),)
        )

    def timer_run(self, timer_id: str) -> TimerRun | None:
        return self.timers.get(timer_id)

    def start_timer(self, timer_id: str) -> None:
        self.poll()
        preset = self.repo.get_timer(timer_id)
        if preset is None:
            raise SchedulerError("That timer no longer exists.")
        duration_ms = preset.duration_seconds * 1000
        self.timers[timer_id] = TimerRun(
            timer_id,
            preset.name,
            preset.sound_id,
            duration_ms,
            duration_ms,
            "running",
            self.clock.now(),
        )
        self.notifier.withdraw(f"timer-{timer_id}")
        self._after_change()

    def restart_timer(self, timer_id: str) -> None:
        self.start_timer(timer_id)

    def _require_timer(self, timer_id: str, status: str) -> TimerRun:
        run = self.timers.get(timer_id)
        if run is None or run.status != status:
            raise SchedulerError(f"That timer is not {status}.")
        return run

    def pause_timer(self, timer_id: str) -> None:
        self.poll()
        self._require_timer(timer_id, "running").status = "paused"
        self._after_change()

    def resume_timer(self, timer_id: str) -> None:
        self.poll()
        self._require_timer(timer_id, "paused").status = "running"
        self._after_change()

    def reset_timer(self, timer_id: str) -> None:
        self.poll()
        self.timers.pop(timer_id, None)
        self.notifier.withdraw(f"timer-{timer_id}")
        self._after_change()

    def dismiss_timer(self, timer_id: str) -> None:
        self.reset_timer(timer_id)

    def forget_timer(self, timer_id: str) -> None:
        """Drop runtime state for a timer that was edited or deleted."""
        if self.timers.pop(timer_id, None) is not None:
            self._after_change()

    def _advance_timers(self, elapsed_ms: int) -> bool:
        changed = False
        for run in self.timers.values():
            if run.status != "running":
                continue
            run.remaining_ms = max(0, run.remaining_ms - elapsed_ms)
            if run.remaining_ms == 0:
                self._expire_timer(run)
                changed = True
        return changed

    def _expire_timer(self, run: TimerRun) -> None:
        run.status = "expired"
        run.sequence = self._next_sequence()
        self.repo.add_focus_log(
            source_type="timer",
            title=run.name,
            tag_label="Timer",
            started_at=run.started_at,
            ended_at=self.clock.now(),
            duration_seconds=run.duration_ms // 1000,
            subtask_completed=False,
        )
        self.notifier.notify(
            f"timer-{run.timer_id}",
            "Timer finished",
            run.name,
            urgent=True,
            buttons=(
                ("Stop", "app.timer-stop", run.timer_id),
                ("Restart", "app.timer-restart", run.timer_id),
            ),
        )

    def refresh_alarms(self) -> None:
        """Reload alarms after any create, edit, toggle, delete, or restore."""
        # Only the old schedule was active during the gap since the last poll.
        self.poll()
        self._alarms = self.repo.list_alarms()
        known = {alarm.id for alarm in self._alarms}
        self.ringing = [entry for entry in self.ringing if entry.alarm.id in known]
        self.snoozed = {key: value for key, value in self.snoozed.items() if key in known}
        self._after_change()

    def is_alarm_locked(self, alarm_id: str) -> bool:
        """A ringing or snoozed alarm cannot be edited away to dodge its mission."""
        return alarm_id in self.snoozed or any(e.alarm.id == alarm_id for e in self.ringing)

    def next_alarm(self) -> tuple[Alarm, datetime] | None:
        upcoming = [
            (alarm_schedule.next_ring(a.hour_24, a.minute, a.repeat_days, self._wall), a)
            for a in self._alarms
            if a.enabled
        ]
        if not upcoming:
            return None
        when, alarm = min(upcoming, key=lambda pair: pair[0])
        return alarm, when

    def next_ring_for(self, alarm: Alarm) -> datetime:
        return alarm_schedule.next_ring(alarm.hour_24, alarm.minute, alarm.repeat_days, self._wall)

    def _check_alarms(self, previous: datetime, now: datetime) -> bool:
        rang = False
        for alarm in self._alarms:
            if not alarm.enabled or self.is_alarm_locked(alarm.id):
                continue
            due = alarm_schedule.due_between(alarm.hour_24, alarm.minute, alarm.repeat_days, previous, now)
            if due is None:
                continue
            key = alarm_schedule.minute_key(alarm.id, due)
            # Guards the case where the wall clock moves back and crosses the same minute again.
            if key in self._fired:
                continue
            if len(self._fired) > 512:
                self._fired.clear()
            self._fired.add(key)
            self._ring(alarm, snooze_count=0)
            rang = True
        return rang

    def _ring(self, alarm: Alarm, snooze_count: int) -> None:
        entry = RingingAlarm(alarm, snooze_count, self.clock.now(), self._next_sequence())
        if alarm.mission_mode == "typing":
            entry.pool = mission_engine.pick_session_pool(self._rng)
            entry.prompts = mission_engine.pick_typing_prompts(entry.pool, alarm.mission_count, self._rng)
        elif alarm.mission_mode == "math":
            entry.problems = mission_engine.generate_math_set(
                alarm.mission_difficulty, alarm.mission_count, self._rng
            )
        elif alarm.mission_mode == "click":
            entry.clicks_needed = alarm.mission_clicks
        self.ringing.append(entry)
        if not alarm.repeat_days and alarm.enabled:
            self.repo.set_alarm_enabled(alarm.id, False)
            alarm.enabled = False
        self.notifier.notify(
            f"alarm-{alarm.id}",
            alarm.name,
            f"Alarm set for {format_alarm_time(alarm.hour_24, alarm.minute)}",
            urgent=True,
            buttons=self._alarm_buttons(entry),
        )

    def _alarm_buttons(self, entry: RingingAlarm) -> tuple:
        alarm = entry.alarm
        # A mission cannot be answered from a notification, so that button opens the window instead.
        if entry.mission_total:
            buttons = [("Open Mission", "app.present", None)]
        else:
            buttons = [("Stop", "app.alarm-stop", alarm.id)]
        if alarm.snooze_limit is None or entry.snooze_count < alarm.snooze_limit:
            buttons.append((f"Snooze {alarm.snooze_interval_minutes} min", "app.alarm-snooze", alarm.id))
        return tuple(buttons)

    def _notify_gate(self) -> None:
        session = self.session
        buttons = [("Check Off", "app.gate-complete", None)]
        if session.state.can_snooze:
            buttons.append(("Snooze 5 min", "app.gate-snooze", 5))
        self.notifier.notify(
            "target-gate",
            f"Batch {session.state.batch_index} time is up",
            f'Check off "{session.batch.subtask_title}" to start your break.',
            urgent=True,
            buttons=tuple(buttons),
        )

    def _notify_ready(self) -> None:
        session = self.session
        state, upcoming = session.state, session.next_batch
        buttons = [(f"Start Batch {state.batch_index + 1}", "app.ready-start", None)]
        if state.can_extend_rest:
            buttons.append(("Rest 5 min", "app.ready-extend", 5))
        self.notifier.notify(
            "target-ready",
            "Break is over",
            f'Next up: "{upcoming.subtask_title}". Start when you are back.',
            urgent=True,
            buttons=tuple(buttons),
        )

    def _ringing_entry(self, alarm_id: str) -> RingingAlarm:
        for entry in self.ringing:
            if entry.alarm.id == alarm_id:
                return entry
        raise SchedulerError("That alarm is not ringing.")

    def _silence(self, entry: RingingAlarm) -> None:
        self.ringing.remove(entry)
        self.notifier.withdraw(f"alarm-{entry.alarm.id}")

    def can_snooze_alarm(self, alarm_id: str) -> bool:
        try:
            entry = self._ringing_entry(alarm_id)
        except SchedulerError:
            return False
        limit = entry.alarm.snooze_limit
        return limit is None or entry.snooze_count < limit

    def snooze_alarm(self, alarm_id: str) -> None:
        self.poll()
        entry = self._ringing_entry(alarm_id)
        if not self.can_snooze_alarm(alarm_id):
            raise SchedulerError("Snooze limit reached. Stop the alarm to continue.")
        self._silence(entry)
        self.snoozed[alarm_id] = SnoozedAlarm(
            entry.alarm, entry.snooze_count + 1, entry.alarm.snooze_interval_minutes * 60_000
        )
        self._after_change()

    def _advance_snoozed(self, elapsed_ms: int) -> bool:
        due = []
        for alarm_id, entry in self.snoozed.items():
            entry.remaining_ms = max(0, entry.remaining_ms - elapsed_ms)
            if entry.remaining_ms == 0:
                due.append(alarm_id)
        for alarm_id in due:
            entry = self.snoozed.pop(alarm_id)
            self._ring(entry.alarm, entry.snooze_count)
        return bool(due)

    def submit_mission(self, alarm_id: str, answer: str) -> MissionResult:
        """Check one mission answer here, so the dialog never holds the expected value."""
        self.poll()
        entry = self._ringing_entry(alarm_id)
        if not entry.mission_pending:
            return MissionResult(True, True)
        if entry.prompts:
            correct = mission_engine.check_typing(entry.prompts[entry.mission_index], answer)
        else:
            correct = mission_engine.check_math(entry.problems[entry.mission_index], answer)
        if not correct:
            return MissionResult(False, False)
        entry.mission_index += 1
        if entry.mission_pending:
            self._emit()
            return MissionResult(True, False)
        self._silence(entry)
        self._after_change()
        return MissionResult(True, True)

    def register_click(self, alarm_id: str) -> MissionResult:
        """Count one press of a click mission. Only the scheduler decides when it is done."""
        self.poll()
        entry = self._ringing_entry(alarm_id)
        if not entry.clicks_needed:
            raise SchedulerError("This alarm has no click mission.")
        if entry.mission_pending:
            entry.clicks_done += 1
        if entry.mission_pending:
            return MissionResult(True, False)
        self._silence(entry)
        self._after_change()
        return MissionResult(True, True)

    def stop_alarm(self, alarm_id: str) -> None:
        self.poll()
        entry = self._ringing_entry(alarm_id)
        if entry.mission_pending:
            raise SchedulerError("Complete the mission to stop this alarm.")
        self._silence(entry)
        self._after_change()

    def _elapsed_ms(self) -> int:
        return self.clock.elapsed_ns() // NS_PER_MS

    def stopwatch_elapsed_ms(self) -> int:
        return stopwatch.elapsed_ms(self.stopwatch, self._elapsed_ms())

    def stopwatch_start(self) -> None:
        self.poll()
        self.stopwatch = stopwatch.start(self.stopwatch, self._elapsed_ms())
        self._after_change()

    def stopwatch_pause(self) -> None:
        self.poll()
        self.stopwatch = stopwatch.pause(self.stopwatch, self._elapsed_ms())
        self._after_change()

    def stopwatch_resume(self) -> None:
        self.poll()
        self.stopwatch = stopwatch.resume(self.stopwatch, self._elapsed_ms())
        self._after_change()

    def stopwatch_lap(self) -> None:
        self.poll()
        self.stopwatch = stopwatch.lap(self.stopwatch, self._elapsed_ms())
        self._after_change()

    def stopwatch_clear(self) -> None:
        self.stopwatch = stopwatch.clear(self.stopwatch)
        self._after_change()

    @contextmanager
    def prepare_restore(self):
        """Include current focus in the recovery copy, rolling it back on a failed restore."""
        self.poll()
        session = self.session
        if session is None:
            yield
            return
        logged = session.logged_ms
        hours, run_id = session.hours, session.run_id
        try:
            with self.repo.transaction():
                self._persist_progress()
                self._log_segment(completed=False)
                yield
        finally:
            session.logged_ms = logged
            session.hours, session.run_id = hours, run_id
            self._progress_dirty = True

    def reset_runtime(self) -> None:
        """Forget in-memory sessions after a backup restore replaced the stored data."""
        self.audio.stop_target_cue()
        self.session = None
        self.last_completed_target = None
        self.timers.clear()
        self.ringing.clear()
        self.snoozed.clear()
        self._fired.clear()
        self._final_chime_pending = False
        self._progress_dirty = False
        self._since_snapshot_ms = 0
        self._elapsed_ns = self.clock.elapsed_ns()
        self._wall = self.clock.now()
        self._alarms = self.repo.list_alarms()
        self._restore_session()
        self._publish()

    def shutdown(self) -> None:
        """Save the running target and timers so the next launch resumes them where they stood."""
        self._arm_wakeup = None
        self.poll()
        with self.repo.transaction():
            if self.session is not None:
                if self._progress_dirty:
                    self._persist_progress()
                self._log_segment(completed=False)
            self._save_snapshot()


class SleepMonitor:
    """Calls back when systemd-logind reports the machine woke from suspend."""

    def __init__(self, on_resume: Callable[[], None]):
        from gi.repository import Gio, GLib

        self._on_resume = on_resume
        self._bus = None
        self._subscription = 0
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            # No system bus (containers, some CI): the next poll still counts suspend time.
            return
        self._subscription = self._bus.signal_subscribe(
            "org.freedesktop.login1",
            "org.freedesktop.login1.Manager",
            "PrepareForSleep",
            "/org/freedesktop/login1",
            None,
            Gio.DBusSignalFlags.NONE,
            self._on_signal,
        )

    def _on_signal(self, _bus, _sender, _path, _interface, _signal, parameters) -> None:
        (going_to_sleep,) = parameters.unpack()
        if not going_to_sleep:
            self._on_resume()

    def close(self) -> None:
        if self._bus is not None and self._subscription:
            self._bus.signal_unsubscribe(self._subscription)
            self._subscription = 0
