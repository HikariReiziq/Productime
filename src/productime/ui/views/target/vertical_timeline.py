"""Vertical batch and rest timeline. Text rows are widgets; the spine and nodes are Cairo."""

import math
from collections.abc import Callable, Collection, Sequence
from datetime import datetime, timedelta
from functools import cache

from gi.repository import Gio, GLib, Gtk

from ....domain import target_engine
from ....domain.formatters import format_clock, format_clock_range, format_hm, format_range
from ....domain.models import TargetBatch, TargetPhase, TimelineSlot
from ...motion import Transition
from ...widgets.controls import ChoiceGroup, chip, hbox, text_label, vbox, wrap_row
from ...widgets.progress_ring import ThemedArea

NODE_WIDTH = 28
BREAK_TITLES = {"short": "Short break", "long": "Long rest"}
CLOCK_PREF = "timeline_clock"
# While the clock view is on screen, its times move with the real clock.
CLOCK_REFRESH_SECONDS = 20


@cache
def desktop_uses_24h() -> bool:
    """Follow the GNOME clock format; a desktop without that setting gets the 24-hour clock."""
    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup("org.gnome.desktop.interface", True) if source else None
    if schema is None or not schema.has_key("clock-format"):
        return True
    return Gio.Settings.new("org.gnome.desktop.interface").get_string("clock-format") != "12h"


def slots_from_batches(batches: Sequence[TargetBatch]) -> list[TimelineSlot]:
    """Rebuild cumulative minute markers for a saved target."""
    slots, cursor = [], 0
    for batch in batches:
        end = cursor + batch.planned_work_minutes
        slots.append(
            TimelineSlot(
                batch.batch_index,
                batch.subtask_title,
                batch.planned_work_minutes,
                batch.planned_break_minutes,
                batch.break_type,
                cursor,
                end,
            )
        )
        cursor = end + batch.planned_break_minutes
    return slots


def _row_state(session, index, work, completed):
    if session is None:
        return "plan"
    if index != session.batch_index:
        return "done" if index in completed else "upcoming"
    phase = session.phase
    if phase in (TargetPhase.READY_FOR_NEXT, TargetPhase.AWAITING_FINAL_CONFIRMATION, TargetPhase.COMPLETED):
        return "done"
    if phase in (TargetPhase.RESTING, TargetPhase.PAUSED_REST):
        if work:
            return "done"
    elif not work:
        return "upcoming"
    elif phase is TargetPhase.AWAITING_SUBTASK_GATE:
        return "waiting"
    return "paused" if session.paused else "active"


class TimelineNode(ThemedArea):
    """One segment of the spine with its node. Purely visual: the row text carries the meaning."""

    def __init__(self, theme, kind: str, state: str, first: bool, last: bool):
        super().__init__(theme, accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.kind, self.state, self._first, self._last = kind, state, first, last
        self.check = 1
        self.animation = Transition(self)
        self.set_content_width(NODE_WIDTH)
        self.set_content_height(40)
        # The node fills its whole row, so each segment of the spine meets the next one.
        self.set_valign(Gtk.Align.FILL)
        self.set_draw_func(self._draw)

    def update(self, state, last):
        previous = self.state
        self.state, self._last = state, last
        if previous != state and state == "done":
            self.animation.play(280, self._check)
        self.queue_draw()

    def _check(self, t):
        self.check = t
        self.queue_draw()

    def _draw(self, _area, cr, width, height) -> None:
        theme = self.theme
        center_x, center_y = width / 2, height / 2
        cr.set_line_width(2)
        cr.set_source_rgb(*theme.rgb("neutral"))
        if not self._first:
            cr.move_to(center_x, 0)
            cr.line_to(center_x, center_y)
            cr.stroke()
        if not self._last:
            cr.move_to(center_x, center_y)
            cr.line_to(center_x, height)
            cr.stroke()

        if self.state == "done":
            cr.set_source_rgb(*theme.rgb("success_text"))
            cr.arc(center_x, center_y, 8, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgb(*theme.rgb("bg_surface"))
            cr.set_line_width(2)
            cr.set_dash([max(0.01, 12 * self.check), 14])
            cr.move_to(center_x - 3.5, center_y + 0.2)
            cr.line_to(center_x - 1, center_y + 2.8)
            cr.line_to(center_x + 3.8, center_y - 2.6)
            cr.stroke()
            return

        current = self.state in ("active", "paused", "waiting")
        radius = 8 if current else {"work": 6, "short": 4, "long": 5}[self.kind]
        cr.set_source_rgb(*theme.rgb("bg_surface"))
        if self.state == "plan" and self.kind != "work":
            cr.set_source_rgb(*theme.rgb("neutral"))
            cr.rectangle(center_x - radius, center_y - radius, radius * 2, radius * 2)
            cr.fill()
            return
        cr.arc(center_x, center_y, radius + 2, 0, 2 * math.pi)
        cr.fill()
        ink = "ring" if self.kind == "work" else "rest_text"
        cr.set_source_rgb(*theme.rgb(ink if self.state == "active" else "neutral"))
        cr.set_line_width(3 if current else 2)
        cr.arc(center_x, center_y, radius, 0, 2 * math.pi)
        cr.stroke()
        if self.state in ("active", "waiting"):
            cr.arc(center_x, center_y, 3, 0, 2 * math.pi)
            cr.fill()
        elif self.state == "paused":
            cr.set_line_width(2)
            for offset in (-2, 2):
                cr.move_to(center_x + offset, center_y - 3.5)
                cr.line_to(center_x + offset, center_y + 3.5)
            cr.stroke()


class VerticalTimeline(Gtk.Box):
    """Batch and rest rows with their minutes from the start, or, in clock mode, the time of day.

    ``origin`` returns the moment that minute zero of the plan falls on. The owner decides it:
    now for a plan being written, and the live session's position for a running target.
    """

    def __init__(self, app, origin: Callable[[], datetime] | None = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._theme = app.theme
        self._repo = app.repo
        self._origin = origin
        self._parts = {}
        self._active = None
        self.change_mode = Transition(self)
        self._entries: list[tuple[str, str, str, str]] = []
        self._ranges: list[tuple[Gtk.Label, int, int]] = []
        self._total_minutes = 0
        self._last_times = None
        self._refresh_id = 0
        self.nodes: list[TimelineNode] = []
        self.total_label = text_label("", "total-badge", "numeric")
        self.change_duration = Transition(self.total_label)
        self.total_label.set_halign(Gtk.Align.START)
        self.total_label.set_valign(Gtk.Align.CENTER)
        # Reserve the longest clock caption in both modes, even before the first switch.
        self._total_slot = Gtk.Stack(valign=Gtk.Align.CENTER)
        self._total_slot.add_child(self.total_label)
        self._clock_size = text_label("", "total-badge", "numeric")
        self._total_slot.add_child(self._clock_size)
        self.mode_group = ChoiceGroup(
            [
                ("duration", "Duration", None, "Show minutes from the start of the plan"),
                ("clock", "Clock", None, "Show the time of day each block starts and ends"),
            ],
            "clock" if self._clock_preferred() else "duration",
            on_change=self._on_mode,
            segmented=True,
            label="Timeline times",
        )
        self.mode_group.set_visible(origin is not None)
        self.message_label = text_label("", "secondary", wrap=True)
        self.message_label.set_visible(False)
        self.rows = vbox(0)
        self.append(wrap_row(self._total_slot, self.mode_group, spacing=8, spread=True))
        self.append(self.message_label)
        self.append(self.rows)
        self.connect("map", lambda _w: self._on_map())
        self.connect("unmap", lambda _w: self._stop_refresh())

    @property
    def clock_mode(self) -> bool:
        return self._origin is not None and self.mode_group.get_value() == "clock"

    def _clock_preferred(self) -> bool:
        return self._repo.get_pref(CLOCK_PREF, "0") == "1"

    def _on_map(self) -> None:
        # Another timeline may have switched the shared choice while this one was hidden.
        wanted = "clock" if self._clock_preferred() else "duration"
        if self.mode_group.get_value() != wanted:
            self.mode_group.set_value(wanted, notify=False)
        self.refresh_clock()

    def _on_mode(self, mode: object) -> None:
        self._repo.set_pref(CLOCK_PREF, "1" if mode == "clock" else "0")
        self.change_mode.play(180, self._fade_times)
        self.refresh_clock()

    def _fade_times(self, t):
        for label, _, _ in self._ranges:
            label.set_opacity(0.45 + 0.55 * t)

    def set_progress(self, portion):
        if self._active:
            self._active.set_fraction(max(0, min(1, portion)))

    def _sync_refresh(self) -> None:
        wanted = self.clock_mode and self.get_mapped()
        if wanted and not self._refresh_id:
            self._refresh_id = GLib.timeout_add_seconds(CLOCK_REFRESH_SECONDS, self._on_refresh_timer)
        elif not wanted:
            self._stop_refresh()

    def _stop_refresh(self) -> None:
        if self._refresh_id:
            GLib.source_remove(self._refresh_id)
            self._refresh_id = 0

    def _on_refresh_timer(self) -> bool:
        self._apply_times()
        return True

    def refresh_clock(self) -> None:
        """Rewrite every time label for the current mode and moment, without rebuilding rows."""
        self._apply_times()
        self._sync_refresh()

    def _apply_times(self) -> None:
        origin = self._origin() if self.clock_mode else None
        twenty_four = desktop_uses_24h()
        key = (origin.replace(second=0, microsecond=0) if origin else None, twenty_four)
        if self._last_times == key:
            return
        self._last_times = key
        for index, (label, start, end) in enumerate(self._ranges):
            if origin is None:
                text = format_range(start, end)
            else:
                text = format_clock_range(
                    origin + timedelta(minutes=start), origin + timedelta(minutes=end), twenty_four
                )
            label.set_text(text)
            kind, title, _old, state = self._entries[index]
            self._entries[index] = (kind, title, text, state)
        total = f"Total Timeline: {format_hm(self._total_minutes)}"
        if self._origin is not None:
            longest = "00:00" if twenty_four else "12:00 AM"
            self._clock_size.set_text(f"{total}, ends {longest}")
        if origin is not None:
            total += f", ends {format_clock(origin + timedelta(minutes=self._total_minutes), twenty_four)}"
        self.total_label.set_text(total)

    @property
    def total_text(self) -> str:
        return self.total_label.get_text()

    def entries(self) -> list[tuple[str, str, str, str]]:
        """(kind, title, minute range, state) per row, top to bottom."""
        return list(self._entries)

    def show_message(self, text: str) -> None:
        self._active = None
        self._last_times = None
        self._entries = []
        self._ranges = []
        self.nodes = []
        for row, *_ in self._parts.values():
            self.rows.remove(row)
        self._parts.clear()
        self._total_slot.set_visible(False)
        self.message_label.set_text(text)
        self.message_label.set_visible(True)

    @staticmethod
    def _work_title(slot: TimelineSlot) -> str:
        title = slot.subtask_title.strip()
        return f"Batch {slot.batch_index}: {title}" if title else f"Batch {slot.batch_index}"

    def set_slots(
        self,
        slots: Sequence[TimelineSlot],
        *,
        session: target_engine.SessionState | None = None,
        completed: Collection[int] = (),
    ) -> None:
        self.message_label.set_visible(False)
        self._total_slot.set_visible(True)
        total_minutes = target_engine.total_minutes(slots)
        if self._total_minutes and self._total_minutes != total_minutes:
            self.change_duration.play(200, lambda t: self.total_label.set_opacity(0.5 + 0.5 * t))
        self._total_minutes = total_minutes
        self._last_times = None
        self._entries = []
        self._ranges = []
        self.nodes = []
        self._active = None
        previous, self._parts = self._parts, {}
        total = sum(2 if s.break_minutes else 1 for s in slots)
        snoozes = session.snooze_count if session else 0
        last_row = None
        for slot in slots:
            index = slot.batch_index
            work_end = slot.cumulative_end_minute
            blocks = [("work", self._work_title(slot), slot.cumulative_start_minute, work_end)]
            if slot.break_minutes:
                blocks.append(
                    (slot.break_type, BREAK_TITLES[slot.break_type], work_end, slot.break_end_minute)
                )
            for kind, title, start, end in blocks:
                work = kind == "work"
                state = _row_state(session, index, work, completed)
                key = index, kind
                parts = previous.pop(key, None)
                if not parts:
                    parts = self._build_row(kind, state, not self.nodes)
                    self.rows.insert_child_after(parts[0], last_row)
                    if self.get_mapped():
                        parts[0].add_css_class("fresh")
                self._parts[key] = parts
                last_row, node, label, times, duration, snooze, progress = parts
                label.set_text(title)
                label.set_tooltip_text(title)
                duration.set_text(f"{end - start}m")
                if node.state != state:
                    last_row.remove_css_class(node.state)
                last_row.add_css_class(state)
                active = state in ("active", "paused")
                if active:
                    self._active = progress
                progress.set_visible(active)
                snooze.set_visible(bool(active and work and snoozes))
                if snooze.get_visible():
                    snooze.set_text(f"Snoozed {snoozes}x")
                self.nodes.append(node)
                node.update(state, len(self.nodes) == total)
                self._ranges.append((times, start, end))
                self._entries.append((kind, title, "", state))
        for row, *_ in previous.values():
            self.rows.remove(row)
        self._apply_times()

    def _build_row(self, kind, state, first):
        label = text_label("", "timeline-title" if kind == "work" else "secondary", ellipsize=True, wrap=True)
        label.set_lines(2)
        times = text_label("", "timeline-range", "numeric")
        progress = Gtk.ProgressBar()
        texts = vbox(2, label, times, progress)
        texts.set_hexpand(True)
        texts.set_valign(Gtk.Align.CENTER)
        texts.add_css_class("timeline-texts")
        duration = chip("")
        duration.add_css_class("timeline-duration")
        snooze = chip("", "alert")
        duration.set_valign(Gtk.Align.CENTER)
        snooze.set_valign(Gtk.Align.CENTER)
        node = TimelineNode(self._theme, kind, state, first, False)
        row = hbox(8, node, texts, duration, snooze)
        row.add_css_class("timeline-row")
        if kind != "work":
            row.add_css_class("rest")
        return row, node, label, times, duration, snooze, progress
