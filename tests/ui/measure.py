"""Measure a live GTK process in a disposable profile. Run each mode as a separate process."""

import argparse
import os
import subprocess
import tempfile
import time
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import _bootstrap  # noqa: F401

from gi.repository import GLib

from productime.app import ProductimeApp
from support import EXAMPLE_1, RecordingNotifier, alarm_draft, make_wav, timer_draft


def wait(seconds):
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


def sample(name, seconds=3):
    wait(1.5)
    start, cpu = time.monotonic(), time.process_time()
    wait(seconds)
    load = 100 * (time.process_time() - cpu) / (time.monotonic() - start)
    rss = int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())])) / 1024
    print(f"{name}: RSS {rss:.1f} MiB, CPU {load:.3f}%", flush=True)
    return rss


def measure(app, root, cycles):
    s = app.scheduler
    later = app.clock.now() + timedelta(hours=2)
    alarm = app.repo.create_alarm(alarm_draft(hour_24=later.hour, minute=later.minute))
    s.refresh_alarms()
    app._start_hidden = True
    app.activate()
    sample("Background alarm")
    start = time.monotonic()
    app.activate()
    w = app.window
    while w.splash.mode and time.monotonic() - start < 5:
        wait(0.02)
    if w.splash.mode:
        raise RuntimeError("Welcome did not finish")
    print(f"Activation including welcome: {time.monotonic() - start:.2f}s")
    sample("Idle")
    if cycles:
        for i in range(1, 31):
            w.close()
            wait(0.08 if app.lightweight else 0.55)
            if w.get_visible():
                raise RuntimeError("Window still visible after close")
            app.activate()
            wait(0.12 if app.lightweight else 2.35)
            if not w.get_visible() or w.splash.animation.tick_id or app.audio._effect.has_pipeline:
                raise RuntimeError("Incomplete welcome or lingering effect")
            if i in (1, 10, 20, 30):
                sample(f"Cycle {i}", 0.5)
        return
    app.repo.delete_alarm(alarm.id)
    s.refresh_alarms()
    today = w.view("today")
    today.start_target(app.repo.create_target(EXAMPLE_1).id)
    sample("Focus")
    w.close()
    sample("Hidden focus")
    app.activate()
    wait(2.3)
    s.quit_session()
    song = make_wav(root / "song.wav", seconds=2)
    today.start_target(app.repo.create_target(replace(EXAMPLE_1, music_path=str(song))).id)
    sample("Focus with music")
    if app.audio._music.state != "playing":
        raise RuntimeError("Focus music did not play")
    s.quit_session()
    w.navigate("stopwatch")
    s.stopwatch_start()
    sample("Stopwatch")
    w.navigate("today")
    sample("Hidden stopwatch")
    s.stopwatch_pause()
    w.navigate("timer")
    timer = app.repo.create_timer(timer_draft(duration_seconds=6))
    s.start_timer(timer.id)
    sample("Timer")
    wait(2)
    sample("Timer alert")
    s.dismiss_timer(timer.id)
    for name in ("alarm", "report", "today"):
        w.navigate(name)
        wait(0.5)
    sample("Idle after all modes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lightweight", action="store_true")
    parser.add_argument("--cycles", action="store_true")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        app = ProductimeApp(
            data_dir=root / "data",
            config_dir=root / "config",
            show_welcome=False,
            notifier=RecordingNotifier(),
            audio_sink="fakesink sync=true",
        )
        app.register(None)
        if app.get_is_remote():
            raise RuntimeError("Run inside scripts/run-ui-tests.sh --")
        try:
            if options.lightweight:
                app.repo.set_pref("lightweight_mode", "1")
                app.apply_effects()
            measure(app, root, options.cycles)
        finally:
            app.close_window()
            app.close_services()
