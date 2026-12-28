"""Daily, weekly and monthly target progress, focus time and timer history."""

from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from gi.repository import Gtk

from ....domain.formatters import format_duration
from ....domain.models import FocusLog, ReportSummary
from ....services import backup_service
from ....services.backup_service import BackupError
from ...motion import Transition
from ...widgets.controls import (
    ChoiceGroup,
    chip,
    clear_box,
    hbox,
    icon_button,
    make_button,
    text_label,
    vbox,
    wrap_row,
)
from ...widgets.state_panels import StatePanel, ViewStates
from .productivity_chart import ProductivityChart

EMPTY_TEXT = {
    "day": "No focus sessions on this day",
    "week": "No focus sessions in this week",
    "month": "No focus sessions in this month",
}


class ReportView(Gtk.Box):
    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self.window = window
        self.repo = window.app.repo
        self.reveal = Transition(self)
        self._revision = -1
        self.period = "day"
        self.anchor: date = window.app.clock.now().date()
        self.report: ReportSummary | None = None

        self.csv_button = make_button("Export CSV", "secondary", on_click=lambda: self.export("csv"))
        self.json_button = make_button("Export JSON", "secondary", on_click=lambda: self.export("json"))
        header = wrap_row(
            text_label("My Productivity", "page-title"),
            hbox(8, self.csv_button, self.json_button),
            spacing=12,
            spread=True,
        )

        self.previous_button = icon_button(
            "go-previous-symbolic", "Previous period", on_click=lambda: self.step(-1)
        )
        self.next_button = icon_button("go-next-symbolic", "Next period", on_click=lambda: self.step(1))
        self.period_label = text_label("", "body-strong", "numeric", xalign=0.5)
        self.period_label.set_hexpand(True)
        self.period_group = ChoiceGroup(
            [("day", "Day"), ("week", "Week"), ("month", "Month")],
            "day",
            on_change=self.set_period,
            segmented=True,
            label="Report period",
        )
        navigation = wrap_row(
            hbox(4, self.previous_button, self.period_label, self.next_button),
            self.period_group,
            spacing=12,
            spread=True,
        )

        self.task_value = text_label("0", "kpi-value", "numeric")
        self.duration_value = text_label("0m", "kpi-value", "numeric")
        self.targets_value = text_label("", "kpi-value", "numeric")
        self.on_time = text_label("", "kpi-value", "numeric")
        self.task_badge = self._badge("object-select-symbolic", "success")
        self.duration_badge = self._badge("productime-stopwatch-symbolic", "duration")
        self.progress_row = Gtk.Box(spacing=12, homogeneous=True)
        self.time_row = Gtk.Box(spacing=12, homogeneous=True)
        self.progress_row.append(
            self._kpi_card(
                "Targets completed", self.targets_value, self._badge("productime-today-symbolic", "success")
            )
        )
        self.progress_row.append(self._kpi_card("Subtasks completed", self.task_value, self.task_badge))
        self.time_row.append(self._kpi_card("Focus time", self.duration_value, self.duration_badge))
        self.time_row.append(
            self._kpi_card(
                "On-time completion", self.on_time, self._badge("object-select-symbolic", "success")
            )
        )
        self.context = text_label("", "secondary", wrap=True)
        kpis = vbox(12, self.progress_row, self.time_row, self.context)

        self.chart_title = text_label("", "section-title")
        self.chart_focus_label = text_label("", "secondary", "numeric", wrap=True)
        self.chart = ProductivityChart(window.app.theme, on_focus=self._on_chart_focus)
        self.legend = text_label("", "secondary", wrap=True)
        self.chart_card = vbox(8, self.chart_title, self.legend, self.chart, self.chart_focus_label)
        self.chart_card.add_css_class("card")
        self.hour_info = text_label("", "secondary", wrap=True)
        self.hour_chart = ProductivityChart(window.app.theme, on_focus=self._hour_focus)
        self.hours = Gtk.Expander(label="Focus by hour")
        self.hours.set_child(vbox(6, self.hour_chart, self.hour_info))
        self.chart_card.append(self.hours)
        self.insights = vbox(10)
        self.insights.add_css_class("card")
        self._open_runs = set()
        self.breakdown = vbox(12)
        self.breakdown.add_css_class("card")
        self.timers = Gtk.Expander()
        self.timers.add_css_class("card")

        self.log_rows = vbox(0)
        log_header = hbox(12, text_label("Focus log", "section-title"))
        log_card = vbox(8, log_header, self.log_rows)
        log_card.add_css_class("card")

        self.log_card = log_card
        self.data_box = vbox(18, self.chart_card, self.insights, self.breakdown, log_card, self.timers)
        self.empty_panel = StatePanel(
            EMPTY_TEXT["day"],
            "Subtasks you check off and timers you finish are recorded here automatically.",
            action_label="Plan a Target",
            on_action=lambda: window.navigate("today"),
            icon="productime-report-symbolic",
        )
        self.detail = Gtk.Stack()
        self.detail.set_transition_type(Gtk.StackTransitionType.NONE)
        self.detail.set_vhomogeneous(False)
        self.detail.set_hhomogeneous(False)
        self.detail.add_named(self.data_box, "data")
        self.detail.add_named(self.empty_panel, "empty")

        self.states = ViewStates(vbox(18, kpis, self.detail), noun="report", on_retry=self.reload)
        self.append(header)
        self.append(navigation)
        self.append(self.states)

    @staticmethod
    def _badge(icon: str, kind: str) -> Gtk.Box:
        badge = Gtk.Box()
        badge.add_css_class("kpi-badge")
        badge.add_css_class(kind)
        badge.set_size_request(32, 32)
        badge.set_halign(Gtk.Align.START)
        badge.set_valign(Gtk.Align.START)
        image = Gtk.Image.new_from_icon_name(icon)
        image.set_hexpand(True)
        image.set_halign(Gtk.Align.CENTER)
        badge.append(image)
        # The centered icon expands inside the badge; this keeps that from stretching the badge itself.
        badge.set_hexpand(False)
        return badge

    @staticmethod
    def _kpi_card(title: str, value: Gtk.Label, badge: Gtk.Box) -> Gtk.Box:
        texts = vbox(4, text_label(title, "secondary", wrap=True), value)
        texts.set_hexpand(True)
        card = hbox(12, badge, texts)
        card.add_css_class("card")
        card.add_css_class("kpi-card")
        return card

    def on_shown(self) -> None:
        self.reload()

    def reload(self) -> None:
        self.states.load(self._fetch, self._render)

    def on_scheduler_changed(self) -> None:
        if self.window.current == "report" and self._revision != self.repo.report_revision:
            self.states.run_now(self._fetch, self._render)

    def tick(self) -> None:
        self.on_scheduler_changed()

    def set_compact(self, compact: bool) -> None:
        for row in (self.progress_row, self.time_row):
            row.set_orientation(Gtk.Orientation.VERTICAL if compact else Gtk.Orientation.HORIZONTAL)

    def _today(self) -> date:
        return self.window.app.clock.now().date()

    def set_period(self, period: str) -> None:
        self.period = period
        self.reload()

    def step(self, direction: int) -> None:
        if self.period == "month":
            first = self.anchor.replace(day=1)
            moved = (first + timedelta(days=32 if direction > 0 else -1)).replace(day=1)
        else:
            moved = self.anchor + timedelta(days=direction * (7 if self.period == "week" else 1))
        if direction > 0 and moved > self._period_end(self._today()):
            return
        self.window.app.audio.interact()
        self.anchor = moved
        self.reload()

    def _period_end(self, day: date) -> date:
        if self.period == "month":
            return (day.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        if self.period == "week":
            return day - timedelta(days=day.weekday()) + timedelta(days=6)
        return day

    def _fetch(self) -> ReportSummary:
        return self.repo.report(self.period, self.anchor)

    def _reveal_values(self, t):
        for label in (self.targets_value, self.task_value, self.duration_value, self.on_time):
            label.set_opacity(0.5 + 0.5 * t)

    def _render(self, report: ReportSummary) -> None:
        changed = not self.report or (self.report.period, self.report.start_date) != (
            report.period,
            report.start_date,
        )
        self.report = report
        self._revision = self.repo.report_revision
        start, end = date.fromisoformat(report.start_date), date.fromisoformat(report.end_date)
        if self.period == "day":
            title = start.strftime("%a, %d %b %Y")
        elif self.period == "month":
            title = start.strftime("%B %Y")
        else:
            title = f"{start:%d %b} to {end:%d %b %Y}"
        self.period_label.set_text(title)
        self.next_button.set_sensitive(end < self._period_end(self._today()))
        runs = report.runs
        focus = [log for log in report.logs if log.source_type == "target_batch"]
        legacy = [log for log in focus if not log.run_id]
        self.targets_value.set_text(f"{report.targets_done} / {len(runs)}" if runs else "N/A")
        self.task_value.set_text(
            f"{report.subtasks_done} / {report.subtasks_total}" if runs else str(report.task_completed)
        )
        self.duration_value.set_text(format_duration(report.focus_seconds))
        rate = report.on_time_percent
        self.on_time.set_text(f"{rate:g}%" if rate is not None else "N/A")
        description = (
            "Progress through the end of this period for targets you worked on. "
            "On time means checked off without extra time."
        )
        if runs:
            description = (
                f"{report.targets_done / len(runs):.0%} of targets and "
                f"{report.subtasks_done / report.subtasks_total:.0%} of subtasks completed. " + description
            )
        if legacy:
            completed = sum(log.subtask_completed for log in legacy)
            description += (
                f" Older logs contribute focus time and {completed} completions. Their plans are unavailable."
            )
        if any(b.partial for b in report.batches):
            description += (
                " Cleared history can leave gaps. Partial batches are excluded from the on-time rate."
            )
        self.context.set_text(description)
        self.context.set_visible(bool(runs or legacy))
        self.states.show_content()
        if changed:
            self.reveal.play(220, self._reveal_values)
        if not report.logs and not runs:
            self.empty_panel.title_label.set_text(EMPTY_TEXT[self.period])
            self.detail.set_visible_child_name("empty")
            return
        self.detail.set_visible_child_name("data")
        self.chart_card.set_visible(bool(focus or runs))
        self.hours.set_visible(self.period == "day" and bool(runs))
        labels = [f"{label}:00" for label in report.bucket_labels]
        if self.period == "day" and runs:
            self.chart_title.set_text("Planned and actual focus by target")
            self.legend.set_text("Gray shows the plan. Blue shows focus that day. See targets below.")
            self.chart.set_data(
                [f"{i}. {r.name}" for i, r in enumerate(runs, 1)],
                [r.seconds for r in runs],
                plans=[r.planned_seconds for r in runs],
            )
            self.hour_chart.set_data(labels, report.bucket_seconds, label_every=4)
        elif self.period == "day":
            self.chart_title.set_text("Recorded focus time")
            self.legend.set_text("Older sessions are grouped by their end time.")
            self.chart.set_data(labels, report.bucket_seconds, label_every=4)
        else:
            self.chart_title.set_text("Planned and actual focus by day" if runs else "Recorded focus by day")
            self.legend.set_text(
                "Gray shows the plan for batches started that day. Blue shows actual focus."
                if runs
                else "Older sessions are grouped by their end date."
            )
            self.chart.set_data(
                report.bucket_labels, report.bucket_seconds, plans=report.planned_buckets if runs else ()
            )
        self._render_runs(report)
        self.log_card.set_visible(bool(focus))
        self._render_logs(focus)
        timers = [log for log in report.logs if log.source_type == "timer"]
        self.timers.set_label(
            f"Timer activity · {len(timers)} finished · {format_duration(report.timer_seconds)}"
        )
        self.timers.set_visible(bool(timers))
        self.timers.set_child(
            vbox(
                8,
                *(
                    text_label(
                        f"{log.ended_at[:16].replace('T', ' ')}   {log.title}   ·   "
                        f"{format_duration(log.duration_seconds)}",
                        wrap=True,
                    )
                    for log in timers
                ),
            )
        )

    def _hour_focus(self, index):
        self.hour_info.set_text(
            self.hour_chart.describe(index)
            if index is not None
            else "Move over the chart or use the arrow keys to check an hour."
        )

    def _render_runs(self, report):
        clear_box(self.insights)
        clear_box(self.breakdown)
        self.insights.set_visible(bool(report.runs))
        self.breakdown.set_visible(bool(report.runs))
        if not report.runs:
            return
        self.insights.append(text_label("Extra focus time", "section-title"))
        average = (
            format_duration(round(report.extra_seconds / report.extensions)) if report.extensions else "N/A"
        )
        for name, value in (
            ("Extended batches", f"{report.extended_batches} / {report.subtasks_total}"),
            ("Extensions", str(report.extensions)),
            ("Extra time used", format_duration(report.extra_seconds)),
            ("Average per extension", average),
        ):
            label = text_label(name, "secondary", wrap=True)
            label.set_hexpand(True)
            self.insights.append(hbox(8, label, text_label(value, "body-strong", "numeric")))
        categories = Counter()
        for run in report.runs:
            categories[run.tag] += run.seconds
        tag, seconds = categories.most_common(1)[0]
        if seconds:
            self.insights.append(text_label(f"Most focus: {tag} · {format_duration(seconds)}", wrap=True))
        most = max(report.batches, key=lambda b: b.extensions)
        if most.extensions:
            self.insights.append(text_label(f"Most extensions: {most.title} ({most.extensions})", wrap=True))
        self.breakdown.append(text_label("Target breakdown", "section-title"))
        for i, run in enumerate(report.runs, 1):
            item = Gtk.Expander()
            done = sum(b.completed for b in run.batches)
            title = text_label(f"{i}. {run.name}", "body-strong", ellipsize=True)
            title.set_tooltip_text(run.name)
            summary = f"{done}/{len(run.batches)} subtasks · {format_duration(run.seconds)} focus"
            item.set_label_widget(vbox(3, title, text_label(summary, "secondary", wrap=True)))
            item.connect("notify::expanded", self._expand_run, run)
            self.breakdown.append(item)
            if run.id in self._open_runs:
                item.set_expanded(True)

    def _expand_run(self, item, _param, run):
        if not item.get_expanded():
            self._open_runs.discard(run.id)
            return
        self._open_runs.add(run.id)
        if item.get_child():
            return
        rows = vbox(10)
        rows.add_css_class("entry-arrival")
        rows.append(
            text_label(
                f"{run.started_at.replace('T', ' ')} · {run.tag} · "
                f"{format_duration(run.planned_seconds)} planned",
                "secondary",
                wrap=True,
            )
        )
        for i, batch in enumerate(run.batches, 1):
            status = "Done" if batch.completed else "Open"
            if batch.partial:
                status = "Partial history"
            title = text_label(f"{i}. {batch.title}", "body-strong", wrap=True)
            details = (
                f"{status} · Plan {format_duration(batch.planned_seconds)} · "
                f"Actual {format_duration(batch.seconds)} · Extra {format_duration(batch.extra_seconds)}"
            )
            rows.append(vbox(3, title, text_label(details, "secondary", wrap=True)))
        item.set_child(rows)

    def _on_chart_focus(self, index: int | None) -> None:
        if index is None:
            self.chart_focus_label.set_text(
                "Hover the chart or use the Left and Right keys to read each point."
            )
        else:
            self.chart_focus_label.set_text(self.chart.describe(index))

    def _render_logs(self, logs: tuple[FocusLog, ...]) -> None:
        clear_box(self.log_rows)
        for log in logs:
            when = log.ended_at[11:16]
            if self.period == "month":
                when = f"{log.local_date_key[8:10]} {when}"
            elif self.period == "week":
                when = f"{date.fromisoformat(log.local_date_key):%a} {when}"
            time_label = text_label(when, "secondary", "numeric")
            time_label.set_size_request(72, -1)
            time_label.set_valign(Gtk.Align.START)
            title = text_label(log.title, "body-strong", ellipsize=True)
            origin = log.target_name or ("Timer" if log.source_type == "timer" else "Deleted target")
            texts = vbox(2, title, text_label(origin, "secondary", "small", ellipsize=True))
            texts.set_hexpand(True)
            duration = text_label(format_duration(log.duration_seconds), "numeric")
            if log.subtask_completed:
                status = chip("Completed", "success")
            elif log.source_type == "timer":
                status = chip("Timer")
            else:
                status = chip("Partial", "rest")
            row = hbox(10, time_label, texts, duration, status)
            row.add_css_class("table-row")
            self.log_rows.append(row)

    def log_table(self) -> list[tuple[str, str, str, str, str]]:
        """Visible log rows as (time, title, origin, duration, status)."""
        rows, row = [], self.log_rows.get_first_child()
        while row is not None:
            time_label = row.get_first_child()
            texts = time_label.get_next_sibling()
            duration = texts.get_next_sibling()
            status = duration.get_next_sibling()
            rows.append(
                (
                    time_label.get_text(),
                    texts.get_first_child().get_text(),
                    texts.get_last_child().get_text(),
                    duration.get_text(),
                    status.get_text(),
                )
            )
            row = row.get_next_sibling()
        return rows

    def export(self, kind: str) -> None:
        if self.report is None:
            return
        span = self.report.start_date
        if self.report.end_date != self.report.start_date:
            span += f"_to_{self.report.end_date}"
        self.window.app.file_chooser.save_file(
            self.window,
            f"Export report as {kind.upper()}",
            f"productime-report-{span}.{kind}",
            lambda path: self.export_to(kind, path),
        )

    def export_to(self, kind: str, path: Path) -> None:
        writer = backup_service.write_report_csv if kind == "csv" else backup_service.write_report_json
        try:
            writer(self.report, path)
        except BackupError as error:
            self.window.show_error("Report could not be exported", str(error))
            return
        self.window.toast(f"Report exported to {path.name}")
