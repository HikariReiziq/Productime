"""Today screen: hero card for the live or next target, and the saved target list."""

import sqlite3

from gi.repository import Gtk

from ....domain.formatters import format_duration, format_hm, format_hms
from ....domain.models import Target
from ....domain.target_engine import InvalidTransition
from ....services.scheduler_service import SchedulerError
from ... import pio
from ...widgets.controls import (
    chip,
    clear_box,
    hbox,
    icon_button,
    make_button,
    tag_style,
    text_label,
    vbox,
    wrap_row,
)
from ...widgets.progress_ring import ProgressRing, ThemedArea
from ...widgets.state_panels import StatePanel, ViewStates
from .focus_target_view import PHASE_TEXT, FocusTargetView


class TodayView(Gtk.Box):
    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self.repo = window.app.repo
        self.scheduler = window.scheduler
        self.rows: dict[str, dict] = {}
        self._targets: list[Target] = []

        self.pages = Gtk.Stack()
        self.pages.set_transition_type(Gtk.StackTransitionType.NONE)
        self.pages.set_vhomogeneous(False)
        self.pages.set_hhomogeneous(False)
        self.focus_view = None
        self.pages.add_named(self._build_list_page(), "list")
        self.append(self.pages)

    def _build_list_page(self) -> Gtk.Box:
        self.date_label = text_label("", "secondary")
        self.create_button = make_button(
            "Create Target", "primary", on_click=self.create, icon="list-add-symbolic"
        )
        header = wrap_row(
            vbox(2, text_label("Target", "page-title"), self.date_label),
            self.create_button,
            spacing=12,
            spread=True,
        )

        self._greeting_key = None
        self.greeting = text_label("", "greeting-title", wrap=True)
        self.focus_today = text_label("", "secondary", "numeric", wrap=True)
        greeting_box = vbox(6, self.greeting, self.focus_today)
        greeting_box.set_valign(Gtk.Align.CENTER)
        greeting_box.set_margin_start(24)
        greeting_box.set_margin_end(144)
        drawing = ThemedArea(self.window.app.theme, can_target=False)
        drawing.set_draw_func(lambda area, cr, w, h: pio.banner(cr, w, h, area.theme.dark))
        self.banner = Gtk.Overlay(child=drawing)
        self.banner.set_size_request(-1, 136)
        self.banner.add_css_class("greeting")
        self.banner.set_overflow(Gtk.Overflow.HIDDEN)
        self.banner.add_overlay(greeting_box)
        self.banner.set_measure_overlay(greeting_box, True)
        self.hero = hbox(20)
        self.hero_ring = ProgressRing(self.window.app.theme, size=92, stroke=7, text_px=22)
        self.hero_ring.set_valign(Gtk.Align.CENTER)
        self.hero_label = text_label("Up next", "section-title")
        self.hero.add_css_class("card")
        self.hero_dot = Gtk.Box()
        self.hero_dot.add_css_class("status-dot")
        self.hero_dot.set_valign(Gtk.Align.CENTER)
        self.hero_name = text_label("", "hero-title", ellipsize=True)
        self.hero_name.set_hexpand(True)
        self.hero_time = text_label("", "hero-time", "numeric")
        self.hero_detail = text_label("", "secondary", wrap=True)
        self.hero_chips = wrap_row(spacing=6)
        self.hero_button = make_button("Start Focus", "primary", on_click=self._on_hero_action)
        self.hero_button.set_valign(Gtk.Align.CENTER)
        self.hero.append(self.hero_ring)
        self.hero.append(vbox(8, hbox(8, self.hero_dot, self.hero_name), self.hero_detail, self.hero_chips))
        self.hero.append(self.hero_time)
        self.hero_time.set_valign(Gtk.Align.CENTER)
        self.hero.append(self.hero_button)

        self.list_box = vbox(8)
        content = vbox(
            12, self.hero_label, self.hero, text_label("Saved targets", "section-title"), self.list_box
        )
        empty = StatePanel(
            "No targets yet",
            "Create a time-blocked Pomodoro target to break your work into focused batches.",
            action_label="Create Target",
            on_action=self.create,
            icon="productime-today-symbolic",
        )
        self.states = ViewStates(content, noun="targets", empty=empty, on_retry=self.reload)
        return vbox(16, header, self.banner, self.states)

    def on_shown(self) -> None:
        self.reload()

    def reload(self) -> None:
        self.refresh_greeting()
        self.states.load(self.repo.list_targets, self._render)

    def refresh_greeting(self):
        now = self.window.app.clock.now()
        part = "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
        message = self.window.splash.message
        key = now.date(), part, self.repo.report_revision, message
        if key == self._greeting_key:
            return
        self.date_label.set_text(now.strftime("%A, %d %B %Y"))
        self.greeting.set_text(f"Good {part}!")
        try:
            seconds = self.repo.focus_on(now.date())
        except sqlite3.Error:
            self.focus_today.set_text("Focus time unavailable.")
            return
        self.focus_today.set_text(f"{format_duration(seconds)} of focus today." if seconds else message)
        self._greeting_key = key

    def on_scheduler_changed(self) -> None:
        self.states.run_now(self.repo.list_targets, self._render)
        if self.focus_view is not None and self.pages.get_visible_child_name() == "focus":
            self.focus_view.refresh()
        if self.scheduler.session is None and self.pages.get_visible_child_name() == "focus":
            self.show_list()

    def tick(self) -> None:
        if self.pages.get_visible_child_name() == "focus":
            self.focus_view.tick()
        else:
            self.refresh_greeting()
            session = self.scheduler.session
            if session:
                self.hero_time.set_text(format_hms(session.state.remaining_ms / 1000))

    def set_compact(self, compact: bool) -> None:
        self.hero.set_orientation(Gtk.Orientation.VERTICAL if compact else Gtk.Orientation.HORIZONTAL)
        self.hero.set_spacing(10 if compact else 20)
        self.hero_ring.set_visible(not compact)
        if self.focus_view is not None:
            self.focus_view.set_compact(compact)

    @property
    def editor(self):
        return self.window.editor_for("today")

    def create(self) -> None:
        from .target_editor import TargetEditor

        if self.editor is not None:
            self.window.navigate("today")
            return
        self.show_list()
        editor = TargetEditor(self.window, on_saved=lambda _t: self.reload())
        self.window.open_editor(editor, self.create_button)

    def _render(self, targets: list[Target]) -> None:
        if self.window.current == "today" and self.pages.get_visible_child_name() == "list":
            self.refresh_greeting()
        previous_ids = set(self.rows)
        self._targets = targets
        clear_box(self.list_box)
        self.rows = {}
        if not targets:
            self.states.show_empty()
            return
        for target in targets:
            row = self._build_row(target)
            if previous_ids and target.id not in previous_ids:
                row.add_css_class("entry-arrival")
            self.list_box.append(row)
        self._update_hero()
        self.states.show_content()

    def _hero_target(self) -> Target | None:
        pending = [t for t in self._targets if t.status != "completed"]
        return (pending or self._targets or [None])[0]

    def _update_hero(self) -> None:
        session = self.scheduler.session
        next_target = session.target if session else self._hero_target()
        if next_target is None:
            return
        done = next_target.completed_batches
        count = len(next_target.batches)
        paused = session is not None and session.state.paused
        if paused:
            self.hero.add_css_class("session-paused")
        else:
            self.hero.remove_css_class("session-paused")
        self.hero_ring.set_progress(
            done / max(count, 1), f"{done}/{count}", "Batches", "paused" if paused else "focus"
        )
        self.hero_label.set_text(
            "In progress"
            if session
            else "Up next"
            if next_target.status != "completed"
            else "Ready to repeat"
        )
        clear_box(self.hero_chips)
        if session is not None:
            state, target = session.state, session.target
            self.hero_name.set_text(target.name)
            self.hero_time.set_text(format_hms(state.remaining_ms / 1000))
            self.hero_detail.set_text(session.batch.subtask_title)
            self.hero_chips.append(chip(target.tag_label, tag_style(target.tag_color)))
            self.hero_chips.append(chip(f"Batch {state.batch_index} of {state.batch_count}"))
            self.hero_chips.append(chip(PHASE_TEXT[state.phase], "paused" if paused else ""))
            self.hero_button.set_label("Resume Focus" if paused else "Open Focus")
            self.hero_dot.set_visible(True)
            return
        target = self._hero_target()
        if target is None:
            return
        self.hero_name.set_text(target.name)
        self.hero_time.set_text(format_hms(target.total_timeline_minutes * 60))
        self.hero_detail.set_text("Total time including breaks")
        self.hero_chips.append(chip(target.tag_label, tag_style(target.tag_color)))
        self.hero_chips.append(chip(f"{len(target.batches)} batches"))
        self.hero_button.set_label("Start Again" if target.status == "completed" else "Start Focus")
        # The dot marks a live session, so it is hidden while nothing is running.
        self.hero_dot.set_visible(False)

    def _status_chip(self, target: Target) -> Gtk.Label:
        session = self.scheduler.session
        if session and session.target.id == target.id and session.state.paused:
            return chip("Paused", "paused")
        if target.status == "completed":
            return chip("Completed", "success")
        if target.status == "in_progress":
            return chip(f"In progress: {target.completed_batches} of {len(target.batches)} done", "coding")
        return chip("Planned")

    def _build_row(self, target: Target) -> Gtk.Box:
        well = text_label(target.tag_label[:1].upper(), "icon-well", tag_style(target.tag_color), xalign=0.5)
        well.set_valign(Gtk.Align.CENTER)
        name = text_label(target.name, "card-title", ellipsize=True)
        total = text_label(f"{format_hm(target.total_timeline_minutes)} total", "secondary", "numeric")
        chips = wrap_row(
            chip(target.tag_label, tag_style(target.tag_color)),
            chip(f"{len(target.batches)} batches"),
            self._status_chip(target),
            spacing=6,
        )
        middle = vbox(4, name, total, chips)
        middle.set_hexpand(True)

        live = self.scheduler.session is not None and self.scheduler.session.target.id == target.id
        play = icon_button(
            "media-playback-start-symbolic",
            "Open focus" if live else "Start target",
            on_click=lambda: self.start_target(target.id),
        )
        edit = icon_button("document-edit-symbolic", "Edit target", on_click=lambda: self.edit_target(target))
        edit.set_sensitive(not live)
        delete = icon_button("user-trash-symbolic", "Delete target", on_click=lambda: self.ask_delete(target))
        actions = hbox(0, play, edit, delete)
        actions.set_valign(Gtk.Align.CENTER)

        row = hbox(12, well, middle, actions)
        row.add_css_class("row-card")
        self.rows[target.id] = {
            "row": row,
            "name": name,
            "total": total,
            "play": play,
            "edit": edit,
            "delete": delete,
        }
        return row

    def _on_hero_action(self) -> None:
        if self.scheduler.session is not None:
            self.start_target(self.scheduler.session.target.id)
            return
        target = self._hero_target()
        if target is not None:
            self.start_target(target.id)

    def start_target(self, target_id: str) -> None:
        try:
            self.scheduler.start_target(target_id)
            self.window.app.audio.interact("start")
        except (SchedulerError, InvalidTransition) as error:
            self.window.toast(str(error))
            return
        self.show_focus()

    def edit_target(self, target: Target) -> None:
        from .target_editor import TargetEditor

        editor = TargetEditor(self.window, target=target, on_saved=lambda _t: self.reload())
        self.window.open_editor(editor, self.rows.get(target.id, {}).get("edit"))

    def ask_delete(self, target: Target) -> None:
        self.window.confirm(
            "Delete this target?",
            "The target and its subtasks are removed. Completed work already in your report stays.",
            "Delete Target",
            lambda: self.delete_target(target.id),
        )

    def delete_target(self, target_id: str) -> None:
        session = self.scheduler.session
        if session is not None and session.target.id == target_id:
            self.scheduler.quit_session()
        self.repo.delete_target(target_id)
        self.window.app.audio.interact("pause")
        self.reload()

    def show_focus(self) -> None:
        if self.focus_view is None:
            self.focus_view = FocusTargetView(self.window, on_back=self.show_list)
            self.focus_view.set_compact(self.window.compact)
            self.pages.add_named(self.focus_view, "focus")
        self.focus_view.refresh()
        self.pages.set_visible_child_name("focus")
        self.window.update_tick()

    def show_list(self) -> None:
        self.pages.set_visible_child_name("list")
        self.states.run_now(self.repo.list_targets, self._render)
