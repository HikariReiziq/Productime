"""Daily, weekly and monthly target progress, focus time and timer history."""

from collections import Counter
from datetime import date, timedelta
from functools import partial
from pathlib import Path

from gi.repository import Gtk

from ....domain.formatters import report_duration
from ....domain.models import ReportSummary
from ....domain.report_insights import ReportInsights
from ....services import backup_service
from ....services.backup_service import BackupError
from ...motion import PioBadge, Transition
from ...widgets.controls import (
    ChoiceGroup,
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
from .rows import (
    LogRow,
    append_page,
    batch_row,
    difference,
    display_logs,
    evidence_row,
    metric,
    row,
    status_chip,
)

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

        self.headline = text_label("", "report-headline", wrap=True)
        self.context = text_label("", "secondary", wrap=True)
        self.advice = text_label("", "body-strong", wrap=True)
        copy = vbox(5, self.headline, self.context, self.advice)
        copy.set_hexpand(True)
        self.evidence_button = Gtk.ToggleButton(label="View evidence", valign=Gtk.Align.CENTER)
        self.evidence_button.add_css_class("secondary")
        self.evidence_button.connect("toggled", self._show_evidence)
        self.evidence = vbox(6)
        self.overview_head = hbox(16, hbox(14, PioBadge("batch", 72), copy), self.evidence_button)
        self.overview = vbox(12, self.overview_head, self.evidence)
        self.overview.add_css_class("card")
        self.overview.add_css_class("report-overview")

        self.task_value = text_label("0", "kpi-value", "numeric", wrap=True)
        self.duration_value = text_label("0m", "kpi-value", "numeric", wrap=True)
        self.targets_value = text_label("", "kpi-value", "numeric", wrap=True)
        self.on_time = text_label("", "kpi-value", "numeric", wrap=True)
        self.task_badge = self._badge("object-select-symbolic", "success")
        self.duration_badge = self._badge("productime-stopwatch-symbolic", "duration")
        self.notes = [text_label("", "small", "secondary", wrap=True) for _ in range(4)]
        self.kpis = self._four_columns(
            self._kpi_card(
                "Targets completed",
                self.targets_value,
                self._badge("productime-today-symbolic", "focus"),
                self.notes[0],
            ),
            self._kpi_card("Subtasks completed", self.task_value, self.task_badge, self.notes[1]),
            self._kpi_card("Focus time", self.duration_value, self.duration_badge, self.notes[2]),
            self._kpi_card(
                "On-time completion",
                self.on_time,
                self._badge("productime-timer-symbolic", "focus"),
                self.notes[3],
            ),
        )

        self.chart_title = text_label("", "section-title", wrap=True)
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
        self.estimates = vbox(12)
        self.estimates.add_css_class("card")
        self.estimate_details = Gtk.Expander()
        self.estimate_details.connect("notify::expanded", self._show_estimates)
        self.insights = vbox(10)
        self.extra_grid = None
        self.insights.add_css_class("card")
        self._open_runs = set()
        self.breakdown = vbox(12)
        self.breakdown.add_css_class("card")
        self.timers = Gtk.Expander()
        self.timers.add_css_class("card")
        self.timers.connect("notify::expanded", self._show_timers)

        self.log_rows = vbox(0)
        log_header = hbox(12, text_label("Focus log", "section-title"))
        log_card = vbox(8, log_header, self.log_rows)
        log_card.add_css_class("card")

        self.log_card = log_card
        self.data_box = vbox(
            18, self.chart_card, self.estimates, self.insights, self.breakdown, log_card, self.timers
        )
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

        self.states = ViewStates(
            vbox(16, self.overview, self.kpis, self.detail), noun="report", on_retry=self.reload
        )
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
    def _kpi_card(title, value, badge, note):
        card = vbox(4, hbox(8, badge, text_label(title, "secondary", wrap=True)), value, note)
        card.add_css_class("card")
        card.add_css_class("kpi-card")
        return card

    def _four_columns(self, first, second, third, fourth):
        left, right = hbox(12, first, second), hbox(12, third, fourth)
        grid = hbox(12, left, right)
        for group in (left, right, grid):
            group.set_homogeneous(True)
        grid.set_orientation(Gtk.Orientation.VERTICAL if self.window.compact else Gtk.Orientation.HORIZONTAL)
        return grid

    def on_shown(self) -> None:
        if self._revision != self.repo.report_revision or self.states.state != "content":
            self.reload()
        else:
            self.next_button.set_sensitive(self._period_end(self.anchor) < self._period_end(self._today()))

    def reload(self) -> None:
        self.states.load(self._fetch, self._render)

    def on_scheduler_changed(self) -> None:
        if self.window.current == "report" and self._revision != self.repo.report_revision:
            self.states.run_now(self._fetch, self._render)

    def tick(self) -> None:
        self.on_scheduler_changed()

    def set_compact(self, compact: bool) -> None:
        for group in (self.kpis, self.overview_head, self.extra_grid):
            if group:
                group.set_orientation(Gtk.Orientation.VERTICAL if compact else Gtk.Orientation.HORIZONTAL)
        self.evidence_button.set_halign(Gtk.Align.START if compact else Gtk.Align.CENTER)

    def _today(self) -> date:
        return self.window.app.clock.now().date()

    def set_period(self, period: str) -> None:
        if self.period == period:
            return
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
        self.duration_value.set_text(report_duration(report.focus_seconds))
        self.analysis = ReportInsights(report)
        if changed:
            self.evidence_button.set_active(False)
            self.estimate_details.set_expanded(False)
            self.timers.set_expanded(False)
            self._open_runs.clear()
        self._overview(report, legacy)
        self._render_runs(report)
        self.log_card.set_visible(bool(focus))
        display_logs(self.log_rows, focus, self.period, changed)
        self.timer_logs = [log for log in report.logs if log.source_type == "timer"]
        self.timers.set_visible(bool(self.timer_logs))
        self.timers.set_label_widget(
            vbox(
                4,
                text_label("Timer activity", "section-title"),
                text_label(
                    f"{len(self.timer_logs)} finished · {report_duration(report.timer_seconds)}",
                    "secondary",
                    wrap=True,
                ),
            )
        )
        self._show_timers(self.timers)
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
            self.legend.set_text("Gray shows the full target plan. Blue shows only focus on this day.")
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
                "Gray counts each plan on the day the batch started. Blue shows focus on each day."
                if runs
                else "Older sessions are grouped by their end date."
            )
            self.chart.set_data(
                report.bucket_labels, report.bucket_seconds, plans=report.planned_buckets if runs else ()
            )

    def _overview(self, report, legacy):
        info = self.analysis
        rate = report.on_time_percent
        self.on_time.set_text(f"{rate:g}%" if rate is not None else "N/A")
        self.notes[0].set_text(
            f"{len(report.runs) - report.targets_done} remaining" if report.runs else "No plans"
        )
        self.notes[1].set_text(f"{info.open_count} open" if report.runs else "Recorded completions")
        self.notes[2].set_text(f"Target focus this {self.period}")
        self.notes[3].set_text(f"{info.on_time} of {info.count} on time" if info.count else info.rating)
        self.overview.set_visible(bool(report.logs or report.runs))
        self.evidence_button.set_visible(bool(report.runs))
        self.headline.set_text(f"{self.period.title()} in review")
        if report.runs:
            noun = "subtask" if report.subtasks_total == 1 else "subtasks"
            summary = (
                f"{report.subtasks_done} of {report.subtasks_total} {noun} complete · {info.open_count} open"
            )
            if info.unknown:
                summary += f" · {info.unknown} unknown"
            if info.count:
                summary += f". {info.on_time} of {info.count} finished without extra time."
            if info.rating and info.count:
                self.headline.set_text(f"{self.period.title()} in review · {info.rating}")
            self.advice.set_text(info.advice)
        elif legacy:
            summary = "These sessions have no saved plan. Only recorded time and check-offs are available."
            self.advice.set_text("Start a new target to compare estimates with actual focus.")
        else:
            summary = "Only standalone timers finished in this period."
            self.advice.set_text("Start a target to track progress on a plan.")
        if report.runs and legacy:
            summary += " Older sessions add focus time only."
        if any(b.partial for b in report.batches):
            summary += " Partial history is excluded from timing reviews."
        self.context.set_text(summary)
        self._show_evidence(self.evidence_button)

    def _show_evidence(self, button):
        clear_box(self.evidence)
        self.evidence.set_visible(button.get_active())
        button.set_label("Hide evidence" if button.get_active() else "View evidence")
        if not button.get_active():
            return
        self.evidence.append(Gtk.Separator())
        self.evidence.append(
            text_label(
                "Progress includes earlier work on these targets through the end of this period. "
                "Timing uses only subtasks finished in this period with complete history. "
                "Any focus extension counts, even on an earlier day. Pauses and breaks do not count.",
                "secondary",
                wrap=True,
            )
        )
        self.evidence.append(
            text_label(
                "From 3 completions, under 50% is rarely on time, 50% to under 80% is sometimes, "
                "and 80% or more is often.",
                "secondary",
                wrap=True,
            )
        )
        if self.analysis.evidence:
            self.evidence.append(text_label("Behind this suggestion", "card-title"))
            append_page(self.evidence, self.analysis.evidence, evidence_row)

    def _show_timers(self, item, *_):
        if not item.get_expanded():
            item.set_child(None)
            return
        rows = vbox(0)
        append_page(rows, self.timer_logs, partial(LogRow, period=self.period))
        item.set_child(rows)

    def _show_estimates(self, item, *_):
        if not item.get_expanded():
            item.set_child(None)
            return
        rows = vbox(0)
        append_page(rows, self.analysis.finished, evidence_row)
        item.set_child(rows)

    def _on_chart_focus(self, index):
        self.chart_focus_label.set_text(
            self.chart.describe(index)
            if index is not None
            else "Hover the chart or use the Left and Right keys to read each point."
        )

    def _hour_focus(self, index):
        self.hour_info.set_text(
            self.hour_chart.describe(index)
            if index is not None
            else "Move over the chart or use the arrow keys to check an hour."
        )

    def _render_runs(self, report):
        for group in (self.estimates, self.insights, self.breakdown):
            clear_box(group)
            group.set_visible(bool(report.runs))
        info = self.analysis
        self._show_estimates(self.estimate_details)
        if not report.runs:
            return
        self.estimates.append(text_label("Estimation review", "section-title"))
        if info.count:
            grid = hbox(
                12,
                metric("Planned focus", report_duration(info.planned)),
                metric("Actual focus", report_duration(info.actual)),
                metric("Difference", difference(info.difference)),
            )
            grid.set_homogeneous(True)
            self.estimates.append(grid)
            if info.count == 1:
                summary = (
                    "One subtask took longer than planned."
                    if info.over
                    else "One subtask finished within plan."
                )
            else:
                summary = f"{info.over} of {info.count} completed subtasks took longer than planned."
            self.estimate_details.set_label_widget(text_label(summary, "body-strong", wrap=True))
            self.estimates.append(self.estimate_details)
            self.estimates.append(
                text_label(
                    "Includes all focus time for these subtasks, even work on earlier days.",
                    "secondary",
                    wrap=True,
                )
            )
        else:
            self.estimates.append(
                text_label(
                    "No subtasks finished with a complete history in this period.", "secondary", wrap=True
                )
            )

        self.insights.append(text_label("Extra focus time", "section-title"))
        self.extra_grid = self._four_columns(
            metric("Extended batches", f"{report.extended_batches} / {report.subtasks_total}"),
            metric("Extensions", str(report.extensions)),
            metric("Extra time used", report_duration(report.extra_seconds)),
            metric(
                "Average per extension", report_duration(info.average) if info.average is not None else "N/A"
            ),
        )
        self.insights.append(self.extra_grid)
        if info.average is None and (report.extra_seconds or report.extensions):
            self.insights.append(
                text_label("Some extra time has no matching request in this period.", "secondary", wrap=True)
            )
        categories = Counter()
        for run in report.runs:
            categories[run.tag] += sum(b.actual_ms for b in run.batches)
        tag, ms = categories.most_common(1)[0]
        if ms:
            self.insights.append(row("Most focus", tag, status_chip(report_duration(ms // 1000), "coding")))
        if info.most_extended:
            run, batch = info.most_extended
            count = batch.extensions
            self.insights.append(
                row(
                    "Most extensions",
                    f"{run.name}  /  {batch.title}",
                    status_chip(f"{count} request" if count == 1 else f"{count} requests", "extended"),
                )
            )
        self.breakdown.append(text_label("Target breakdown", "section-title"))
        append_page(self.breakdown, list(enumerate(report.runs, 1)), self._run_item)

    def _run_item(self, indexed_run):
        i, run = indexed_run
        item = Gtk.Expander()
        item.add_css_class("report-run")
        done = sum(b.completed for b in run.batches)
        stamp = run.started_at[:16].replace("T", " ")
        summary = f"{run.tag}   ·   {stamp}   ·   {done}/{len(run.batches)} subtasks"
        title = text_label(f"{i}. {run.name}", "card-title", wrap=True)
        copy = vbox(4, title, text_label(summary, "secondary", wrap=True))
        copy.set_hexpand(True)
        focus = text_label(report_duration(run.seconds), "body-strong", "numeric", xalign=1)
        status = status_chip("Completed", "success") if run.completed else status_chip("Unfinished", "paused")
        item.set_label_widget(hbox(12, copy, vbox(4, focus, status)))
        item.connect("notify::expanded", self._expand_run, run)
        if run.id in self._open_runs:
            item.set_expanded(True)
        return item

    def _expand_run(self, item, _param, run):
        if not item.get_expanded():
            self._open_runs.discard(run.id)
            item.set_child(None)
            return
        self._open_runs.add(run.id)
        rows = vbox(0)
        rows.add_css_class("batch-list")
        rows.append(
            text_label(
                f"Full plan {report_duration(run.planned_seconds)}   ·   "
                f"Focus in period {report_duration(run.seconds)}",
                "secondary",
                wrap=True,
            )
        )
        append_page(rows, list(enumerate(run.batches, 1)), self._batch_row)
        item.set_child(rows)

    @staticmethod
    def _batch_row(indexed_batch):
        index, batch = indexed_batch
        return batch_row(batch, f"{index}. {batch.title}")

    def log_table(self) -> list[tuple[str, str, str, str, str]]:
        """Visible log rows as (time, title, origin, duration, status)."""
        return [line.values() for line in self.log_rows if isinstance(line, LogRow)]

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
