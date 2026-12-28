"""A first-run tour anchored to the actual navigation buttons."""

from math import pi
from weakref import proxy

import cairo
from gi.repository import Adw, Gdk, Gtk

from ..services import desktop_integration
from .motion import PioBadge
from .widgets.controls import (
    bind_escape,
    hbox,
    make_button,
    set_accessible_label,
    set_button_text,
    text_label,
    vbox,
)

# A tour should not construct the other views or switch away from a draft.
PAGES = (
    (
        None,
        "Welcome to Productime",
        "I’m Pio. Let’s find the tools you’ll use to plan your day, stay focused and see what you finished.",
        "Your data stays on this device.",
    ),
    (
        "today",
        "Target",
        "Choose Create Target, set your focus and break times, then name each subtask. "
        "Select Start Focus to begin.",
        "Check off each subtask to start your break. Need longer? Add time when the batch ends.",
    ),
    (
        "alarm",
        "Alarm",
        "Set a time, choose the days it repeats and pick a sound. You can snooze the alarm when it rings.",
        "Try a typing, math or click challenge to help you wake up.",
    ),
    (
        "stopwatch",
        "Stopwatch",
        "Press Start to measure time without a deadline. "
        "Use Lap to compare each round while the clock keeps running.",
        "Pause to review your laps before you reset.",
    ),
    (
        "timer",
        "Timer",
        "Set a countdown for a single task. Start it to see the time left in a large view.",
        "You can run several timers at once. Each one has its own alert.",
    ),
    (
        "report",
        "Report",
        "Choose a day, week or month to compare planned time with actual focus. "
        "See which subtasks needed extra time.",
        "Open a target for its subtasks. Timers have a separate history.",
    ),
    (
        "theme",
        "Light and dark modes",
        "Use the sun or moon to switch between light and dark. Your choice applies across Productime.",
        "To follow your desktop, choose System in Settings under Appearance.",
    ),
    (
        "settings",
        "Settings",
        "Adjust sounds and notifications. Lightweight mode turns off animations and button sounds.",
        "Choose Show Welcome Again here to replay this tour.",
    ),
    (
        "pin",
        "Keep alarms running",
        "The pin keeps Productime in the background when you close the window. "
        "Leave it on for alarms and timers.",
        "",
    ),
)


class WelcomeDialog(Gtk.Overlay):
    def __init__(self, window):
        super().__init__(accessible_role=Gtk.AccessibleRole.DIALOG)
        self._window = window
        self._app = window.app
        self.finished = False
        self.page_index = 0
        self.previous_focus = window.get_focus()
        self.shade = Gtk.DrawingArea(hexpand=True, vexpand=True)
        self.shade.set_draw_func(self._draw)
        self.set_child(self.shade)

        self.position = text_label("", "muted", "numeric")
        self.position.set_hexpand(True)
        # GTK owns the child callbacks. They must not keep the whole tour alive after removal.
        tour = proxy(self)
        self.skip_button = make_button("Skip", "ghost", on_click=lambda: tour.close())
        self.back_button = make_button("Back", "secondary", on_click=lambda: tour.go(-1))
        self.next_button = make_button("Next", "primary", on_click=lambda: tour._on_next())
        self.next_button.set_hexpand(True)
        self.pio = PioBadge("batch", 100, animate=True)
        self.pio.set_content_width(160)
        self.icon = Gtk.Image(pixel_size=48, accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.icon.add_css_class("welcome-art")
        self.icon_box = hbox(0, self.icon)
        self.icon_box.add_css_class("welcome-art-well")
        self.icon_box.set_halign(Gtk.Align.CENTER)
        self.icon.set_hexpand(True)
        self.heading = text_label("", "welcome-title", xalign=0.5, wrap=True)
        self.explanation = text_label("", "tour-detail", xalign=0.5, wrap=True)
        self.tip = text_label("", "secondary", "tour-tip", xalign=0.5, wrap=True)
        for label in (self.heading, self.explanation, self.tip):
            label.set_justify(Gtk.Justification.CENTER)
        self.choices = Adw.PreferencesGroup()
        replay = self._app.repo.get_pref("onboarding_done", "0") == "1"
        self.autostart_row = Adw.SwitchRow(
            title="Start at login",
            use_markup=False,
            active=not replay or desktop_integration.autostart_enabled(self._app.config_dir),
        )
        self.keep_running_row = Adw.SwitchRow(
            title="Keep running when closed",
            use_markup=False,
            active=window.keep_running_when_closed(),
        )
        self.choices.add(self.autostart_row)
        self.choices.add(self.keep_running_row)
        self.card = vbox(
            14,
            hbox(8, self.position, self.skip_button),
            self.pio,
            self.icon_box,
            self.heading,
            self.explanation,
            self.tip,
            self.choices,
            hbox(10, self.back_button, self.next_button),
        )
        self.card.add_css_class("tour-card")
        self.scroll = Gtk.ScrolledWindow(propagate_natural_height=True, valign=Gtk.Align.CENTER)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_child(self.card)
        clamp = Adw.Clamp(maximum_size=456, tightening_threshold=420)
        clamp.set_child(self.scroll)
        clamp.set_margin_start(16)
        clamp.set_margin_end(16)
        clamp.set_margin_top(58)
        clamp.set_margin_bottom(68)
        self.add_overlay(clamp)
        bind_escape(self)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        self._update()

    @staticmethod
    def _key(controller, key, code, state):
        if key in (Gdk.KEY_Left, Gdk.KEY_Right):
            controller.get_widget().go(1 if key == Gdk.KEY_Right else -1)
            return True
        return False

    def anchor(self):
        name = PAGES[self.page_index][0]
        if name is None:
            return None
        w = self._window
        tool = {"theme": w.theme_button, "pin": w.pin_button, "settings": w.settings_icon}.get(name)
        return tool(w.compact) if tool else w.nav_button(name, w.compact)

    def _draw(self, area, cr, width, height):
        button = self.anchor()
        cr.set_source_rgba(0.015, 0.04, 0.10, 0.68)
        cr.paint()
        if not button:
            return
        ok, bounds = button.compute_bounds(area)
        if not ok:
            return
        x = bounds.get_x() + bounds.get_width() / 2
        y = bounds.get_y() + bounds.get_height() / 2
        cr.translate(x, y)
        cr.arc(0, 0, 23, 0, 2 * pi)
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.fill_preserve()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.set_source_rgb(0.49, 0.74, 1)
        cr.set_line_width(3)
        cr.stroke()
        if self._window.compact:
            cr.rotate(pi / 2 if y < height / 2 else -pi / 2)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.move_to(41, -6)
        cr.line_to(34, 0)
        cr.line_to(41, 6)
        cr.move_to(34, 0)
        cr.line_to(54, 0)
        cr.stroke()

    def go(self, delta):
        self.page_index = max(0, min(len(PAGES) - 1, self.page_index + delta))
        self._update()
        self.next_button.grab_focus()

    def _update(self):
        _, title, detail, tip = PAGES[self.page_index]
        button = self.anchor()
        self.position.set_text(f"Quick tour   {self.page_index + 1} / {len(PAGES)}")
        self.pio.set_visible(button is None)
        self.icon_box.set_visible(button is not None)
        if button:
            self.icon.set_from_icon_name(button.get_icon_name())
        self.heading.set_text(title)
        self.explanation.set_text(detail)
        self.tip.set_text(tip)
        self.tip.set_visible(bool(tip))
        last = self.page_index == len(PAGES) - 1
        self.choices.set_visible(last)
        self.back_button.set_visible(self.page_index > 0)
        label = "Get Started" if last else "Next" if self.page_index else "Show me around"
        set_button_text(self.next_button, label)
        set_accessible_label(self, f"{self.position.get_text()}. {title}. {detail} {tip}")
        self.scroll.get_vadjustment().set_value(0)
        self.shade.queue_draw()

    def _on_next(self):
        if self.page_index < len(PAGES) - 1:
            self.go(1)
            return
        try:
            desktop_integration.set_autostart(self._app.config_dir, self.autostart_row.get_active())
        except OSError as error:
            self._window.toast(f"Start at login could not be set: {error}")
        self._window.set_keep_running(self.keep_running_row.get_active())
        self.finished = True
        self.close()

    def close(self, *, remember=True):
        window = self._window
        if window.welcome_dialog is not self:
            return
        window.welcome_dialog = None
        window.root.set_can_focus(True)
        window.root.set_can_target(True)
        self.shade.set_draw_func(None)
        self.get_parent().remove_overlay(self)
        if self.previous_focus and self.previous_focus.get_mapped():
            self.previous_focus.grab_focus()
        if remember:
            self._app.repo.set_pref("onboarding_done", "1")
