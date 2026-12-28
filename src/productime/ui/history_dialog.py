"""Preview and confirm a local calendar range before clearing report history."""

import sqlite3
from datetime import date

from gi.repository import Gtk

from ..db.history import PERIODS, deletion_range
from ..domain.formatters import format_duration
from .widgets.controls import AppDialog, field, make_button, text_label, vbox, wrap_row


class HistoryDialog(AppDialog):
    def __init__(self, window):
        super().__init__("Clear History", width=480)
        self.window = window
        self.period = Gtk.DropDown.new_from_strings(PERIODS)
        self.period.set_selected(PERIODS.index("This Month"))
        self.body.append(field("Period", self.period))
        today = window.app.clock.now().date()
        self.begin = Gtk.Entry(text=today.replace(day=1).isoformat(), max_length=10)
        self.end = Gtk.Entry(text=today.isoformat(), max_length=10)
        self.dates = vbox(8, field("From (YYYY-MM-DD)", self.begin), field("Through (YYYY-MM-DD)", self.end))
        self.body.append(self.dates)
        self.summary = text_label("", "body-strong", "numeric", wrap=True)
        group = vbox(8, self.summary)
        group.add_css_class("card")
        self.body.append(group)
        self.body.append(
            text_label(
                "Saved targets, timers, alarms and current sessions stay intact. "
                "Save a backup first if you might need this history again.",
                "secondary",
                wrap=True,
            )
        )
        self.backup = make_button("Save Backup", "secondary", on_click=window.request_save_backup)
        self.cancel = make_button("Cancel", "ghost", on_click=self.close)
        self.delete = make_button("Delete History", "destructive-action", on_click=self.confirm)
        self.body.append(wrap_row(self.backup, self.cancel, self.delete, spacing=8))
        for entry in (self.begin, self.end):
            entry.connect("changed", self.refresh)
        self.period.connect("notify::selected", self.refresh)
        self.refresh()

    def protected_id(self):
        session = self.window.scheduler.session
        return session.run_id if session else None

    def refresh(self, *_):
        period = PERIODS[self.period.get_selected()]
        custom = period == "Custom Range"
        self.dates.set_visible(custom)
        self.selection = None
        self.delete.set_sensitive(False)
        try:
            dates = (
                [date.fromisoformat(entry.get_text()) for entry in (self.begin, self.end)] if custom else []
            )
            if custom and any(
                value.isoformat() != field.get_text()
                for value, field in zip(dates, (self.begin, self.end), strict=True)
            ):
                raise ValueError("Use YYYY-MM-DD")
            first, last = deletion_range(period, self.window.app.clock.now().date(), *dates)
            p = self.window.app.repo.preview_history_deletion(first, last, self.protected_id())
        except ValueError:
            self.summary.set_text("Enter valid dates in order, ending today or earlier.")
            return
        except sqlite3.Error:
            self.summary.set_text("Could not read the history. Try again.")
            return
        self.selection = p
        self.delete.set_sensitive(p.has_data)
        span = "All history through today" if first == date.min else f"{first:%d %b %Y} to {last:%d %b %Y}"
        details = (
            f"Target sessions  ·  {p.runs}\nCompleted subtasks  ·  {p.subtasks}\n"
            f"Finished timers  ·  {p.timers}\nFocus time  ·  {format_duration(p.seconds)}"
        )
        if not p.has_data:
            details = "No history to clear in this period."
        if p.protected:
            details += "\n\n1 current target session will be kept."
        self.summary.set_text(f"{span}\n\n{details}")

    def confirm(self):
        previous = self.selection
        self.refresh()
        if self.selection != previous or not self.selection:
            self.window.toast("History changed. Review the updated totals.")
            return
        self.window.confirm(
            "Permanently delete this history?",
            self.summary.get_text() + "\n\nThis cannot be undone. Existing backup files will stay on disk.",
            "Delete History",
            lambda: self.commit(previous),
        )

    def commit(self, selection):
        try:
            deleted = self.window.app.repo.delete_history(selection, self.protected_id())
        except sqlite3.Error:
            self.window.show_error("History could not be deleted", "Your saved history is unchanged.")
            return
        if not deleted:
            self.refresh()
            self.window.toast("History changed. Review the updated totals.")
            return
        self.close()
        self.window.reload_views()
        self.window.app.audio.interact("success")
        self.window.toast("History deleted.")
