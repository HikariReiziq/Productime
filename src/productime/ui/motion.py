"""Short, interruptible transitions on the widget's own frame clock."""

import sqlite3
from math import ceil, pi, sin, tau

from gi.repository import Gdk, Gtk

from . import pio


def full_motion(widget):
    return getattr(widget.get_root(), "motion", "full") == "full" and widget.get_settings().get_property(
        "gtk-enable-animations"
    )


class Transition:
    """One animation per owner. Unmapping removes the callback immediately."""

    def __init__(self, widget):
        self.widget = widget
        self.tick_id = 0
        self.done = None
        self.update = None
        widget.connect("unmap", self._unmapped)

    def _unmapped(self, *_):
        if self.tick_id:
            self.cancel()
            self.update(1)
            self.done = None

    def cancel(self):
        if self.tick_id:
            self.widget.remove_tick_callback(self.tick_id)
            self.tick_id = 0
        self.done = None

    def play(self, ms, update, done=None, *, fade=False):
        self.cancel()
        if not self.widget.get_mapped() or (not fade and not full_motion(self.widget)):
            update(1)
            if done:
                done()
            return
        self.start = None
        self.fade = fade
        self.duration = ms * 1000
        self.update = update
        self.done = done
        update(0)
        self.tick_id = self.widget.add_tick_callback(self._tick)

    def _tick(self, widget, clock):
        now = clock.get_frame_time()
        if self.start is None:
            self.start = now
        t = min(1, (now - self.start) / self.duration)
        if not self.fade and not full_motion(widget):
            t = 1
        self.update(t)
        if t < 1:
            return True
        self.tick_id = 0
        done, self.done = self.done, None
        if done:
            done()
        return False


class PioBadge(Gtk.DrawingArea):
    def __init__(self, kind, size=52, *, animate=False):
        super().__init__(
            content_width=size,
            content_height=size,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            accessible_role=Gtk.AccessibleRole.PRESENTATION,
        )
        self.kind = kind
        self.progress = 1
        self.set_draw_func(PioBadge._draw)
        if animate:
            self.motion = Transition(self)
            self.connect("map", lambda badge: badge.motion.play(700, badge._step))

    def _step(self, progress):
        self.progress = progress
        self.queue_draw()

    def _draw(self, cr, w, h):
        t = self.progress
        if self.kind == "batch":
            lift = sin(pi * t)
            pio.pio(
                cr,
                w / 2,
                h * 0.56 - 7 * lift,
                h * 0.38,
                tilt=-0.12 + 0.18 * lift,
                turn=pio.ease(t) * tau,
                blink=lift**24,
            )
            return
        tilt = 0.18 * sin(8 * pi * t) * (1 - t) if self.kind == "alarm" else -0.10
        pio.pio(
            cr,
            w / 2,
            h * 0.54,
            min(w, h) * (0.32 if self.kind == "alarm" else 0.38),
            orbit=False,
            tilt=tilt,
            kind="focus" if self.kind == "rest" else self.kind,
            blink=int(self.kind == "rest"),
            hand=pio.ease(t) * tau,
        )


class WelcomeOverlay(Gtk.DrawingArea):
    def __init__(self, window):
        super().__init__(visible=False, focusable=True, hexpand=True, vexpand=True)
        self.window = window
        self.variant = 0
        self.message = pio.MESSAGES[0]
        self.mode = None
        self.animation = Transition(self)
        self.set_draw_func(self.draw_scene)
        click = Gtk.GestureClick()
        click.connect("pressed", lambda *_: self.skip())
        self.add_controller(click)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._key)
        window.add_controller(keys)
        self.connect("unmap", lambda *_: self.cancel())

    def _key(self, controller, key, code, state):
        if self.mode in (None, "celebrate"):
            return False
        if key in (Gdk.KEY_Escape, Gdk.KEY_Return, Gdk.KEY_space):
            self.skip()
        elif key == Gdk.KEY_q and state & Gdk.ModifierType.CONTROL_MASK:
            self.window.app.quit_app()
        return True

    def skip(self):
        done = self.animation.done
        self.cancel()
        if done:
            done()

    def cancel(self):
        if self.mode is None:
            return
        self.mode = None
        self.animation.cancel()
        self.set_visible(False)
        self.window.root.set_can_target(True)
        if self.previous and self.previous.get_mapped():
            self.previous.grab_focus()
        self.previous = None

    def next_greeting(self):
        # Only a regular open consumes a message, even when the animation is off.
        repo = self.window.app.repo
        index = 0
        try:
            key = repo.get_runtime("next_welcome")
            if key and key.isascii() and key.isdecimal() and len(key) <= 2:
                index = int(key) % len(pio.MESSAGES)
            repo.set_runtime("next_welcome", str((index + 1) % len(pio.MESSAGES)))
        except sqlite3.Error:
            pass
        self.variant = index % 3
        self.message = pio.MESSAGES[index]
        self.window.view("today").refresh_greeting()

    def play(self, mode, done=None, preview=False):
        w = self.window
        if (
            not w.get_mapped()
            or w.motion == "off"
            or w.scheduler.current_alert()
            or (not preview and (not w.app.show_splash or not w.splash_enabled))
        ):
            return False
        if mode == "celebrate" and (self.mode or not full_motion(w)):
            return False
        self.cancel()
        self.mode = mode
        self.previous = w.get_focus() if mode != "celebrate" else None
        self.reduced = not full_motion(w)
        self.sounded = mode != "intro" or self.reduced or done is not None
        self.progress = 0
        self.set_halign(Gtk.Align.END if mode == "celebrate" else Gtk.Align.FILL)
        self.set_valign(Gtk.Align.START if mode == "celebrate" else Gtk.Align.FILL)
        self.set_size_request(160 if mode == "celebrate" else -1, 180 if mode == "celebrate" else -1)
        self.set_can_target(mode != "celebrate")
        self.set_visible(True)
        if mode != "celebrate":
            w.root.set_can_target(False)
            self.grab_focus()
            self.update_property(
                [Gtk.AccessibleProperty.LABEL],
                [f"Productime. {self.message} Press Escape to skip."],
            )

        def complete():
            self.cancel()
            if done:
                done()

        duration = {"intro": 2000, "outro": 350, "celebrate": 800}[mode]
        self.animation.play(170 if self.reduced else duration, self._update, complete, fade=True)
        return True

    def _update(self, t):
        self.progress = t
        if not self.sounded and t >= 0.3 and self.get_mapped():
            self.sounded = True
            self.window.app.audio.interact("drop")
        if self.reduced:
            self.set_opacity(1 - t if self.mode == "intro" else t)
        elif self.mode == "celebrate":
            self.set_opacity(1 - pio.ease((t - 0.65) / 0.35))
        else:
            self.set_opacity(1 - pio.ease((t - 0.89) / 0.11) if self.mode == "intro" else pio.ease(t / 0.24))
        self.queue_draw()

    def draw_scene(self, area, cr, w, h):
        t = self.progress
        if self.mode == "celebrate":
            pio.pio(cr, w - 77, 112 - 32 * sin(pi * t), 38, tilt=0.24 * sin(2 * pi * t), star=1 + sin(pi * t))
        elif self.mode:
            pio.scene(
                cr,
                w,
                h,
                self.variant,
                1 if self.reduced else t,
                self.window.app.theme.dark,
                self.mode == "outro" and not self.reduced,
                self.message,
            )


class NavigationMotion(Gtk.DrawingArea):
    """Follow the active item in either orientation without changing its hit area."""

    def __init__(self, window):
        super().__init__(visible=False, can_target=False, halign=Gtk.Align.START, valign=Gtk.Align.START)
        self.window = window
        self.transition = Transition(self)
        self.set_draw_func(self._draw)

    def move(self, old, new):
        if not full_motion(self.window) or not self.window.get_mapped():
            return

        def center(key):
            button = self.window.nav_button(key, self.window.compact)
            ok, bounds = button.compute_bounds(self.window.root)
            if ok:
                return bounds.get_x() + bounds.get_width() / 2, bounds.get_y() + bounds.get_height() / 2

        start, end = center(old), center(new)
        if start and end:
            # Allocate only the path between the two buttons, including the orbit.
            x1, y1 = start
            x2, y2 = end
            left, top = max(0, int(min(x1, x2)) - 24), max(0, int(min(y1, y2)) - 24)
            self.set_margin_start(left)
            self.set_margin_top(top)
            self.set_size_request(ceil(abs(x1 - x2)) + 49, ceil(abs(y1 - y2)) + 49)
            self.start, self.end = (x1 - left, y1 - top), (x2 - left, y2 - top)
            self.set_visible(True)
            self.transition.play(220, self._step, lambda: self.set_visible(False))

    def _step(self, t):
        self.t = t
        self.queue_draw()

    def _draw(self, area, cr, w, h):
        t = pio.ease(self.t)
        x, y = (a + (b - a) * t for a, b in zip(self.start, self.end, strict=True))
        cr.set_source_rgba(*self.window.app.theme.rgb("nav_active_icon"), 0.13 * sin(pi * t))
        cr.set_line_width(24)
        cr.rectangle(x - 10, y - 10, 20, 20)
        cr.set_line_join(1)
        cr.stroke()
        pio.oval(cr, x + 18 * sin(2 * pi * t), y - 17 + 8 * sin(pi * t), 4, 4, (*pio.LIME, sin(pi * t)))
