"""Exercise the Report view with 100 runs and 1,000 logs in a disposable profile."""

import argparse
import os
import statistics
import subprocess
import tempfile
import time
from datetime import timedelta
from pathlib import Path

import _bootstrap  # noqa: F401

from gtk_harness import SILENT_SINK, pump
from measure import wait
from productime.app import ProductimeApp
from productime.services.clock import FakeClock
from support import EXAMPLE_1, MONDAY_0800, RecordingNotifier


def seed(repo):
    target = repo.create_target(EXAMPLE_1)
    with repo.transaction():
        for i in range(100):
            start = MONDAY_0800 - timedelta(days=i % 10)
            run_id = repo.start_run(target, start)
            for j, batch in enumerate(target.batches):
                when = start + timedelta(hours=j)
                repo.save_activity(run_id, j + 1, {(when.date().isoformat(), when.hour): (3000000, 0, 0, 1)})
                repo.add_focus_log(
                    source_type="target_batch",
                    target_id=target.id,
                    batch_id=batch.id,
                    run_id=run_id,
                    title=batch.subtask_title,
                    tag_label=target.tag_label,
                    started_at=when,
                    ended_at=when + timedelta(minutes=50),
                    duration_seconds=3000,
                    subtask_completed=True,
                )
                if j < 4:
                    repo.add_focus_log(
                        source_type="timer",
                        title="Tea",
                        tag_label="",
                        started_at=when,
                        ended_at=when + timedelta(minutes=5),
                        duration_seconds=300,
                        subtask_completed=False,
                    )
            repo.finish_run(run_id, start + timedelta(hours=6))


def measure(app):
    seed(app.repo)
    app.activate()
    app.window.navigate("report")
    pump(0.5)
    view = app.window.view("report")
    measurements = {"week": [], "day": [], "month": []}
    for cycle in range(10):
        for period, times in measurements.items():
            start = time.monotonic()
            view.set_period(period)
            pump(0)
            times.append(1000 * (time.monotonic() - start))
            pump(0.06)
            if view.report.period != period:
                raise RuntimeError("Period did not update")
        for item in (view.breakdown.get_first_child().get_next_sibling(), view.timers):
            item.set_expanded(True)
            pump(0.04)
            item.set_expanded(False)
        if cycle in (0, 4, 9):
            pump(0.4)
            rss = int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())]))
            print(f"Switch {(cycle + 1) * 3}: {rss / 1024:.1f} MiB RSS", flush=True)
    for period, times in measurements.items():
        print(f"{period} median refresh: {statistics.median(times):.1f} ms")
    start, cpu = time.monotonic(), time.process_time()
    wait(3)
    print(f"Report idle CPU: {100 * (time.process_time() - cpu) / (time.monotonic() - start):.3f}%")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lightweight", action="store_true")
    with tempfile.TemporaryDirectory() as folder:
        app = ProductimeApp(
            data_dir=Path(folder) / "data",
            config_dir=Path(folder) / "config",
            clock=FakeClock(MONDAY_0800),
            show_welcome=False,
            show_splash=False,
            notifier=RecordingNotifier(),
            audio_sink=SILENT_SINK,
        )
        app.register(None)
        if app.get_is_remote():
            raise RuntimeError("Run inside scripts/run-ui-tests.sh --")
        try:
            if parser.parse_args().lightweight:
                app.repo.set_pref("lightweight_mode", "1")
                app.apply_effects()
            measure(app)
        finally:
            app.close_window()
            app.close_services()
