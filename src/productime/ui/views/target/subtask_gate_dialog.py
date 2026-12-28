"""Shown when a batch timer ends: the break only starts after the subtask is checked off."""

from weakref import proxy

from gi.repository import Gtk

from ....domain.models import TARGET_SNOOZE_MINUTES
from ....domain.target_engine import InvalidTransition
from ....domain.validation import MAX_SNOOZE_MINUTES
from ....services.scheduler_service import SchedulerError
from ...motion import PioBadge
from ...widgets.controls import (
    AppDialog,
    hbox,
    icon_button,
    make_button,
    set_accessible_label,
    set_button_text,
    text_label,
    vbox,
)

LIMIT_REACHED = "No snoozes left. Mark this task done or quit the target."


class SubtaskGateDialog(AppDialog):
    def __init__(self, window):
        super().__init__(window.scheduler.session.target.name, width=460)
        self._window = window
        self._scheduler = window.scheduler
        self.body.set_margin_top(0)
        self.body.set_margin_bottom(10)
        self.body.set_spacing(12)
        self.art = PioBadge("batch", 96, animate=True)
        self.art.set_content_width(160)
        self.heading_label = text_label("", "alert-heading", xalign=0.5, wrap=True)
        self.prompt_label = text_label("", "secondary", xalign=0.5, wrap=True)
        self.prompt_label.set_justify(Gtk.Justification.CENTER)
        gate = proxy(self)
        self.complete_button = make_button(
            "",
            "primary",
            "alert-primary",
            on_click=lambda: gate.complete(),
            icon="object-select-symbolic",
        )
        self.complete_button.set_hexpand(True)

        self.snooze_buttons = {
            minutes: make_button(f"{minutes} min", on_click=lambda m=minutes: gate.snooze(m))
            for minutes in TARGET_SNOOZE_MINUTES
        }
        snooze_row = Gtk.Box(spacing=6, homogeneous=True)
        snooze_row.add_css_class("choice-group")
        snooze_row.add_css_class("fill")
        for button in self.snooze_buttons.values():
            button.set_hexpand(True)
            button.set_tooltip_text(f"Work {button.get_label()} more, then check off")
            snooze_row.append(button)
        self.custom_button = make_button("Custom", "gate-custom", on_click=lambda: gate._custom(True))
        self.presets = hbox(6, snooze_row, self.custom_button)
        self.custom_back = icon_button(
            "go-previous-symbolic",
            "Back to presets",
            "ghost",
            "gate-back",
            on_click=lambda: gate._custom(False),
        )
        self.minutes = Gtk.Entry(
            input_purpose=Gtk.InputPurpose.DIGITS,
            width_chars=4,
            hexpand=True,
            placeholder_text=f"1–{MAX_SNOOZE_MINUTES}",
            xalign=0.5,
        )
        set_accessible_label(self.minutes, f"Extra minutes, 1 to {MAX_SNOOZE_MINUTES}")
        self.minutes.connect("activate", lambda *_: gate._add_time())
        self.minutes.connect("changed", lambda entry: gate._validate_minutes(entry))
        self.add_button = make_button("Add time", "secondary", on_click=lambda: gate._add_time())
        self.add_button.set_sensitive(False)
        self.custom_row = hbox(
            8, self.custom_back, self.minutes, text_label("min", "secondary"), self.add_button
        )
        self.custom_row.set_visible(False)
        self.options = vbox(
            10, text_label("Need more time?", "body-strong", xalign=0.5), self.presets, self.custom_row
        )
        self.snooze_status = text_label("", "secondary", "small", xalign=0.5, wrap=True)
        self.snooze_status.set_justify(Gtk.Justification.CENTER)
        snooze_card = vbox(10, self.options, self.snooze_status)
        snooze_card.add_css_class("option-section")

        self.error_label = text_label("", "error-text", wrap=True, xalign=0.5)
        self.error_label.set_visible(False)
        self.quit_button = make_button(
            "Quit Target", "ghost", "quiet-destructive", on_click=lambda: gate.quit_target()
        )
        self.quit_button.set_halign(Gtk.Align.CENTER)

        for child in (
            vbox(6, self.art, self.heading_label, self.prompt_label),
            self.complete_button,
            snooze_card,
            self.error_label,
            self.quit_button,
        ):
            self.body.append(child)
        self.refresh()

    def refresh(self) -> None:
        session = self._scheduler.session
        if session is None:
            return
        state = session.state
        self.heading_label.set_text(f"Batch {state.batch_index} complete")
        title = session.batch.subtask_title
        self.prompt_label.set_text(
            "Did you finish what you planned?"
            if title == f"Batch {state.batch_index}"
            else f"Did you finish “{title}”?"
        )
        if not state.is_final_batch:
            label = "Mark done & start break" if state.plan.break_ms else "Mark done & start next batch"
        elif state.plan.break_ms:
            label = "Mark done & start final rest"
        else:
            label = "Mark done & finish target"
        set_button_text(self.complete_button, label)

        can_snooze = state.can_snooze
        self.options.set_visible(can_snooze)
        self.options.set_sensitive(can_snooze)
        for button in (*self.snooze_buttons.values(), self.custom_button):
            button.set_sensitive(can_snooze)
        if state.snooze_limit is None:
            status = "Unlimited snoozes for this target."
        elif can_snooze:
            status = (
                "1 snooze left"
                if state.snooze_limit == 1
                else f"{state.snoozes_left} of {state.snooze_limit} snoozes left"
            )
        else:
            status = LIMIT_REACHED
        self.snooze_status.set_text(status)
        if can_snooze:
            self.snooze_status.remove_css_class("error-text")
        else:
            self.snooze_status.add_css_class("error-text")

    def _custom(self, opened: bool) -> None:
        self.custom_row.set_visible(opened)
        self.presets.set_visible(not opened)
        self._show_error("")
        if opened:
            self._validate_minutes(self.minutes)
            self.minutes.grab_focus()
        else:
            self.custom_button.grab_focus()

    def _validate_minutes(self, entry):
        text = entry.get_text().strip()
        valid = (
            0 < len(text) <= len(str(MAX_SNOOZE_MINUTES))
            and text.isascii()
            and text.isdigit()
            and 1 <= int(text) <= MAX_SNOOZE_MINUTES
        )
        self.add_button.set_sensitive(valid)
        self._show_error(f"Enter 1 to {MAX_SNOOZE_MINUTES} minutes." if text and not valid else "")

    def _add_time(self):
        if self.add_button.is_sensitive():
            self.snooze(int(self.minutes.get_text()))

    def _show_error(self, message: str) -> None:
        self.error_label.set_text(message)
        self.error_label.set_visible(bool(message))

    def complete(self) -> None:
        try:
            self._scheduler.complete_subtask()
            self._window.app.audio.interact("success")
        except (SchedulerError, InvalidTransition) as error:
            self._show_error(str(error))

    def snooze(self, minutes: int) -> None:
        try:
            self._scheduler.snooze_session(minutes)
            self._window.app.audio.interact("pause")
        except (SchedulerError, InvalidTransition, ValueError) as error:
            self._show_error(str(error))

    def quit_target(self) -> None:
        self._window.confirm(
            "Quit this target?",
            "Your progress is saved. You can resume the target later from Target.",
            "Quit Target",
            self._scheduler.quit_session,
        )
