"""Report rows are built only when the user asks to see them."""

from datetime import date
from functools import partial

from gi.repository import Gtk

from ....domain.formatters import report_duration
from ...widgets.controls import hbox, make_button, text_label, vbox

PAGE_SIZE = 30


def append_page(box, items, render, start=0, limit=PAGE_SIZE):
    end = start + limit
    for item in items[start:end]:
        box.append(render(item))
    if end < len(items):
        more = make_button(f"Show more ({len(items) - end} left)", "secondary")
        more.connect("clicked", _next_page, items, render, end)
        box.append(more)


def _next_page(button, items, render, start):
    box = button.get_parent()
    previous = button.get_prev_sibling()
    box.remove(button)
    append_page(box, items, render, start)
    if previous:
        previous.get_next_sibling().child_focus(Gtk.DirectionType.TAB_FORWARD)


def difference(seconds):
    sign = "+" if seconds > 0 else "-" if seconds < 0 else ""
    return sign + report_duration(abs(seconds))


def metric(title, value):
    return vbox(
        4, text_label(title, "secondary", wrap=True), text_label(value, "report-number", "numeric", wrap=True)
    )


def status_chip(text, kind):
    label = text_label(text, "chip", kind, xalign=0.5)
    label.set_valign(Gtk.Align.CENTER)
    return label


def row(title, detail, *end):
    texts = vbox(4, text_label(title, "body-strong", wrap=True), text_label(detail, "secondary", wrap=True))
    texts.set_hexpand(True)
    line = hbox(10, texts, *end)
    line.add_css_class("table-row")
    return line


def batch_row(batch, title):
    if batch.partial:
        return row(
            title,
            f"Recorded in period · {report_duration(batch.seconds)}",
            status_chip("Partial history", "paused"),
        )
    total = batch.total_ms // 1000
    detail = f"Plan {report_duration(batch.planned_seconds)}"
    if batch.actual_ms != batch.total_ms:
        detail += f"   ·   This period {report_duration(batch.seconds)}   ·   Total {report_duration(total)}"
    else:
        detail += f"   ·   Actual {report_duration(total)}"
    if batch.completed:
        detail += f"   ·   Difference {difference(total - batch.planned_seconds)}"
    labels = vbox(4, status_chip("Done", "success") if batch.completed else status_chip("Open", "paused"))
    labels.set_valign(Gtk.Align.CENTER)
    if batch.total_extensions:
        unit = "extension" if batch.total_extensions == 1 else "extensions"
        labels.append(status_chip(f"{batch.total_extensions} {unit}", "extended"))
        if batch.total_extensions != batch.extensions:
            detail += f"   ·   {batch.extensions} extensions in period"
    if batch.extra_ms:
        detail += f"   ·   Extra in period {report_duration(batch.extra_seconds)}"
    return row(title, detail, labels)


def evidence_row(pair):
    run, batch = pair
    stamp = run.started_at[:16].replace("T", " ")
    return batch_row(batch, f"{run.name}  /  {batch.title}   ·   {stamp}")


class LogRow(Gtk.Box):
    def __init__(self, log, period):
        super().__init__(spacing=10)
        self.add_css_class("table-row")
        self.when = text_label("", "secondary", "numeric")
        self.when.set_size_request(72, -1)
        self.when.set_valign(Gtk.Align.START)
        self.title = text_label("", "body-strong", wrap=True)
        self.origin = text_label("", "secondary", "small", wrap=True)
        texts = vbox(2, self.title, self.origin)
        texts.set_hexpand(True)
        self.duration = text_label("", "numeric")
        self.status = status_chip("", "")
        self.status.set_size_request(88, -1)
        for widget in (self.when, texts, self.duration, self.status):
            self.append(widget)
        self.update_log(log, period)

    def update_log(self, log, period):
        when = log.ended_at[11:16]
        timer = log.source_type == "timer"
        if period == "month" or timer:
            when = f"{date.fromisoformat(log.local_date_key):%d %b}\n{when}"
        elif period == "week":
            when = f"{date.fromisoformat(log.local_date_key):%a} {when}"
        self.when.set_text(when)
        self.title.set_text(log.title)
        self.origin.set_text("Timer" if timer else log.target_name or "Deleted target")
        self.duration.set_text(report_duration(log.duration_seconds))
        if timer:
            status, kind = "Finished", "coding"
        elif log.subtask_completed:
            status, kind = "Completed", "success"
        else:
            status, kind = "Partial", "paused"
        if self.status.get_text() != status:
            self.status.set_text(status)
            self.status.set_css_classes(["chip", kind])

    def values(self):
        return tuple(w.get_text() for w in (self.when, self.title, self.origin, self.duration, self.status))


def display_logs(box, logs, period, reset):
    # Period changes reuse the visible rows. A checkpoint also keeps the user's place.
    used = 0
    for line in list(box):
        if isinstance(line, LogRow) and used < len(logs) and (not reset or used < PAGE_SIZE):
            line.update_log(logs[used], period)
            used += 1
        else:
            box.remove(line)
    append_page(box, logs, partial(LogRow, period=period), used, max(0, PAGE_SIZE - used))
