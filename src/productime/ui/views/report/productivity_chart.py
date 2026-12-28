"""Planned and actual focus times drawn with Cairo, explorable by pointer and by arrow keys."""

from collections.abc import Callable, Sequence

from gi.repository import Gdk, Gtk, Pango, PangoCairo

from ....domain.formatters import format_duration
from ...motion import Transition
from ...widgets.progress_ring import ThemedArea

PAD_LEFT, PAD_RIGHT, PAD_TOP, PAD_BOTTOM = 46, 14, 34, 28
LABEL_GAP = 8
# Each step splits into four whole-minute grid lines: 5m, 10m, 15m, 30m, 1h, and so on.
SCALE_STEPS = (1200, 2400, 3600, 7200, 14400, 21600, 28800, 43200, 86400)
GRID_LINES = 4


def scale_top(max_seconds: int) -> int:
    """Smallest round ceiling that fits the data, so grid labels stay readable."""
    for step in SCALE_STEPS:
        if max_seconds <= step:
            return step
    return ((max_seconds // 86400) + 1) * 86400


def plot_left(label_widths: Sequence[float]) -> float:
    """Left edge of the plot, far enough right that the widest axis label is never clipped."""
    return max(PAD_LEFT, max(label_widths, default=0) + LABEL_GAP + 2)


class ProductivityChart(ThemedArea):
    def __init__(self, theme, on_focus: Callable[[int | None], None] | None = None):
        super().__init__(theme, accessible_role=Gtk.AccessibleRole.IMG)
        self._labels: Sequence[str] = ()
        self._values: Sequence[int] = ()
        self._growth = Transition(self)
        self._portion = 1
        self._plans = ()
        self._label_every = 1
        self._on_focus = on_focus
        self.focus_index: int | None = None
        self._left: float = PAD_LEFT
        self.set_content_height(320)
        self.set_hexpand(True)
        self.set_focusable(True)
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Productivity chart"])

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda _c, x, _y: self.set_focus_index(self.index_at(x)))
        self.add_controller(motion)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)
        click = Gtk.GestureClick()
        click.connect("pressed", lambda *_: self.grab_focus())
        self.add_controller(click)
        self.set_draw_func(self._draw)

    def set_data(self, labels: Sequence[str], values: Sequence[int], label_every: int = 1, plans=()) -> None:
        if self._labels != tuple(labels) or self._values != tuple(values) or self._plans != tuple(plans):
            self._growth.play(350, self._step)
        self._labels, self._values, self._label_every = tuple(labels), tuple(values), label_every
        self._plans = tuple(plans)
        self.focus_index = None
        self._notify_focus()
        self.queue_draw()

    def _step(self, t):
        self._portion = 1 - (1 - t) ** 3
        self.queue_draw()

    def describe(self, index: int) -> str:
        if self._plans:
            plan, actual = self._plans[index], self._values[index]
            diff = actual - plan
            sign = "+" if diff > 0 else "-" if diff < 0 else ""
            return (
                f"{self._labels[index]} · Planned {format_duration(plan)} · Actual {format_duration(actual)}"
                f" · Difference {sign}{format_duration(abs(diff))}"
            )
        return f"{self._labels[index]}: {format_duration(self._values[index])}"

    def index_at(self, x: float) -> int | None:
        count = len(self._values)
        plot_width = self.get_width() - self._left - PAD_RIGHT
        if count == 0 or plot_width <= 0:
            return None
        step = plot_width / count
        return max(0, min(count - 1, int((x - self._left) / step)))

    def set_focus_index(self, index: int | None) -> None:
        if index == self.focus_index:
            return
        self.focus_index = index
        self._notify_focus()
        self.queue_draw()

    def move_focus(self, delta: int) -> None:
        count = len(self._values)
        if count == 0:
            return
        if self.focus_index is None:
            self.set_focus_index(0 if delta > 0 else count - 1)
        else:
            self.set_focus_index(max(0, min(count - 1, self.focus_index + delta)))

    def _on_key(self, _controller, keyval, _keycode, _state) -> bool:
        count = len(self._values)
        if keyval == Gdk.KEY_Left:
            self.move_focus(-1)
        elif keyval == Gdk.KEY_Right:
            self.move_focus(1)
        elif keyval == Gdk.KEY_Home and count:
            self.set_focus_index(0)
        elif keyval == Gdk.KEY_End and count:
            self.set_focus_index(count - 1)
        else:
            return False
        return True

    def _notify_focus(self) -> None:
        description = self.describe(self.focus_index) if self.focus_index is not None else ""
        self.update_property([Gtk.AccessibleProperty.DESCRIPTION], [description])
        if self._on_focus:
            self._on_focus(self.focus_index)

    def _text(
        self,
        cr,
        text: str,
        x: float,
        y: float,
        token: str,
        size: float = 11,
        align: float = 0.0,
        weight: Pango.Weight = Pango.Weight.NORMAL,
    ) -> tuple[int, int]:
        layout = self.numeric_layout(text, size, weight)
        width, height = layout.get_pixel_size()
        cr.set_source_rgb(*self.theme.rgb(token))
        cr.move_to(x - width * align, y)
        PangoCairo.show_layout(cr, layout)
        return width, height

    def _label_width(self, text: str) -> int:
        return self.numeric_layout(text, 11, Pango.Weight.NORMAL).get_pixel_size()[0]

    def _draw(self, _area, cr, width, height) -> None:
        theme = self.theme
        count = len(self._values)
        if count == 0:
            return
        top = scale_top(max(max(self._values), max(self._plans, default=0)))
        axis = [format_duration(top * line // GRID_LINES) for line in range(GRID_LINES + 1)]
        left = self._left = plot_left([self._label_width(text) for text in axis])
        plot_width = width - left - PAD_RIGHT
        plot_height = height - PAD_TOP - PAD_BOTTOM
        if plot_width <= 0 or plot_height <= 0:
            return
        baseline = PAD_TOP + plot_height
        step = plot_width / count

        def point(index: int) -> tuple[float, float]:
            return left + step * (index + 0.5), baseline - self._portion * plot_height * (
                self._values[index] / top
            )

        cr.set_line_width(1)
        for line in range(GRID_LINES + 1):
            y = baseline - plot_height * line / GRID_LINES
            cr.set_source_rgba(*theme.rgb("text_muted"), 0.35)
            cr.set_dash([4, 4] if line else [])
            cr.move_to(left, y + 0.5)
            cr.line_to(width - PAD_RIGHT, y + 0.5)
            cr.stroke()
            self._text(cr, axis[line], left - LABEL_GAP, y - 8, "text_secondary", align=1.0)
        cr.set_dash([])

        bar = min(40, step * 0.38)
        every = max(self._label_every, int(32 / step) + 1)
        for index, label in enumerate(self._labels):
            x, y = point(index)
            if self.focus_index == index:
                cr.set_source_rgba(*theme.rgb("ring"), 0.12)
                cr.rectangle(x - step / 2, PAD_TOP, step, plot_height)
                cr.fill()
            if self._plans:
                h = self._portion * plot_height * self._plans[index] / top
                cr.set_source_rgb(*theme.rgb("text_muted"))
                cr.rectangle(x - bar - 0.5, baseline - h, bar, h)
                cr.fill()
            cr.set_source_rgb(*theme.rgb("ring"))
            cr.rectangle(x + 0.5 if self._plans else x - bar / 2, y, bar, baseline - y)
            cr.fill()
            if index % every == 0:
                short = label if len(label) <= 5 else str(index + 1)
                self._text(cr, short, x, baseline + 8, "text_secondary", align=0.5)
        if self.focus_index is not None:
            layout = self.numeric_layout(self.describe(self.focus_index), 12, Pango.Weight.MEDIUM)
            layout.set_width(int((width - 16) * Pango.SCALE))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            cr.set_source_rgb(*theme.rgb("text_primary"))
            cr.move_to(8, 4)
            PangoCairo.show_layout(cr, layout)
