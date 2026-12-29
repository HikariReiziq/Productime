# Productime maintainer notes

[User guide](README.md) · [Project history](HISTORY.md) · [Fedora CI](.github/workflows/ci.yml)

Use this file when resuming work on Productime. It records decisions that affect more than one
screen, the reasons for them and the tests that catch regressions. Record dated changes in
[HISTORY.md](HISTORY.md). Keep personal data and local development conversations out of both files.

## Current scope

- Productime is an offline-first Fedora Workstation app for GNOME. The UI is in English.
  The desktop ID is `org.productime.Productime`. It identifies the launcher, D-Bus service,
  notifications and search provider.
- At this checkpoint, `main` is **2.0.2** and the published download is **v2.0.0**.
  A push to `main` runs CI. Publishing a release is a separate step.
- The app needs no account or hosted service. Google sign-in, sync and a Windows port were
  discussed but remain outside the current implementation. There is no Android APK build.
- Use Fedora's system Python and native bindings. Keep background work proportional to active
  timers, alerts and visible views. Measure idle and active behaviour separately.

## Where to work

| Change | Start here | Check with |
| --- | --- | --- |
| Launch, shutdown, background mode | [app.py](src/productime/app.py), [desktop integration](src/productime/services/desktop_integration.py) | [Desktop tests](tests/integration/test_desktop_integration.py) |
| Batch layout and transitions | [Target engine](src/productime/domain/target_engine.py), [timeline](src/productime/ui/views/target/vertical_timeline.py) | [Target tests](tests/unit/test_target_engine.py) |
| Clock jumps, suspend, timers and alarms | [Clock](src/productime/services/clock.py), [scheduler](src/productime/services/scheduler_service.py) | [Scheduler tests](tests/integration/test_scheduler.py) |
| Music, previews, loops and button sounds | [Audio service](src/productime/services/audio_service.py) | [Playback](tests/integration/test_audio_playback.py) and [import](tests/integration/test_audio_security.py) |
| Schema, plans and report totals | [Migrations](src/productime/db/migrations.py), [repositories](src/productime/db/repositories.py), [history](src/productime/db/history.py) | [Database](tests/integration/test_database.py) and [history deletion](tests/integration/test_clear_history.py) |
| Timing labels, suggestions and evidence | [ReportInsights](src/productime/domain/report_insights.py), [Report UI](src/productime/ui/views/report/report_view.py) | [Insight tests](tests/unit/test_report_insights.py) and [GTK](tests/ui/test_gtk_app.py) |
| Restore or export | [Validation](src/productime/domain/validation.py), [backup service](src/productime/services/backup_service.py) | [Backup tests](tests/integration/test_backup_service.py) |
| Navigation, Pio, tour or batch dialog | [Main window](src/productime/ui/main_window.py), [tour](src/productime/ui/welcome_dialog.py), [batch dialog](src/productime/ui/views/target/subtask_gate_dialog.py), [artwork](docs/branding/README.md) | [GTK tests](tests/ui/test_gtk_app.py), [contrast](tests/unit/test_contrast.py) and [icons](tests/unit/test_icons.py) |

The domain layer uses pure Python. Database code may use domain types. Services coordinate
storage, time and desktop integration. UI code presents the result. The [static checks](tests/unit/test_static_guards.py)
guard these import boundaries. When exploring a Windows port, start by isolating the Linux
clock, D-Bus, GNOME integration, file locations and packaging from the session logic.

## Session rules

The user controls the hand-off between work and rest. This diagram follows a timed batch
with a scheduled break. A configuration with zero break skips the rest step.

```mermaid
flowchart TD
    work[Focus on a subtask] -->|Time expires| gate{Subtask done?}
    gate -->|Add time if allowed| work
    gate -->|Mark done| rest[Take the planned break]
    rest -->|Break ends| last{Final break?}
    last -->|No| ready[Wait for Start Batch]
    ready --> work
    last -->|Yes| finish[Wait for Finish Target]
```

- A user can check off work early. Reaching zero alone never completes the subtask.
  A quick extension and a custom extension draw from the same snooze allowance.
- A saved target is editable. Each run keeps its original plan so later edits cannot change
  the meaning of an earlier report. Use `target_runs` and `run_hours` for plan and hourly
  detail. Keep older logs usable when that detail is missing.
- The initial duration uses ordinary work and short-break cycles. Long rests replace the
  corresponding short breaks and can extend the projected finish time. Use the domain
  timeline for the editor and the live view.
- Keep pauses, rests and time waiting for confirmation out of focus time. Count standalone
  timers separately. Split actual work across local hour and day boundaries.
- In the UI, active work is blue and active rest is green. Completed rows have a green check.
  Future rows and the editor preview stay grey. During pause the ring, timeline, status,
  header and target card agree. The internal `today` key still opens **Target**.
- Keep the timeline header sized for the longest finish time in both modes. Its panel can be
  narrow even on a wide desktop. Check button and row positions in both the editor and focus
  view with `TimelineSizingTests` before changing the shared layout.

## Report rules

- Count each run separately. A saved preset can have several runs with identical batch
  titles and IDs. The run ID and batch identify the original plan. Report reads the logs,
  relevant plans and hourly activity in three queries. Expanding rows needs no SQL.
- Progress is cumulative through the selected period end for runs with activity in that period.
  A final break can leave all subtasks checked off while the target still awaits confirmation.
  Focus and extra time use the period's local hours. The chart assigns a planned batch to its
  first recorded hour. Avoid subtracting full plans from a single day's work.
- Only complete histories with a check-off in the period enter the timing and estimation
  reviews. A focus extension requested at any point through that check-off counts even
  when its extra time used is zero. Rest extensions have no effect. Omit the average when
  extra time could belong to an earlier request. Compare the sum of original estimates
  with full recorded focus for those same subtasks. Keep the count of overruns visible
  because positive and negative differences can cancel.
- Compare counts before rounding. Use no frequency label below three eligible completions.
  Below 50% is rarely, 50% to under 80% sometimes, and at least 80% often. These are
  product rules. The [user guide](README.md#read-the-report) links the underlying research.
- Give one suggestion. Prefer a batch extended at least twice in the period, resolving
  ties by time used and then original run and batch order. Next consider a majority of
  extensions among at least three eligible results, then open work, then final rest or
  planning similar work. Keep the supporting rows tied to that choice.
- Preserve separate units for period time and cumulative time. Keep seconds in displayed
  durations. A [community report on rounding](https://github.com/super-productivity/super-productivity/issues/9190)
  illustrates why hidden seconds can make a correct difference look wrong.
  [Super Productivity](https://super-productivity.com/docs/explanation/how-time-is-logged/)
  and [Toggl Track](https://support.toggl.com/en-us/article/summary-report-1emjk2m/) informed
  the split between the period summary and expandable details.
- Build 30 rows at a time. Reuse visible focus log widgets when switching periods and
  preserve the loaded focus page during checkpoints. Keep exports in **Settings → Data and
  Backup → Export report**. Show the last selected period, defaulting to today without
  creating the Report view. Read the full period only after a destination is chosen.
  The UI page size must never limit CSV or JSON.

## Clocks and recovery

| Situation | Expected behaviour |
| --- | --- |
| Calendar time jumps forward | Active alarms crossed in the interval ring once. Elapsed countdowns stay on Linux `CLOCK_BOOTTIME`. |
| A laptop wakes | Sleep counts toward elapsed time. Check alarms that fell due during sleep. |
| An alarm is created after a long idle interval | Poll the old schedule before loading the new one, so a new alarm cannot fire for the past. |
| A countdown is active | Save checkpoints every 30 seconds, at transitions and on normal shutdown. A crash can lose work after the last checkpoint. |
| A target or timer reopens | Restore saved remaining time in a paused state. Stopwatch laps live only in the running process. |
| An alert arrives during the tour | Remove the tour without saving tentative choices. Give the alert priority. |

The scheduler picks its next wake-up from pending deadlines. Avoid adding a permanent polling
loop or database work on every animation frame. Click challenges should not reload all saved
targets on every press.

## Data and audio boundaries

- [paths.py](src/productime/paths.py) resolves the user data directory, normally
  `~/.local/share/productime/`. The SQLite database is `productime.db`. The per-user program
  directory is `productime-app/` beside the data directory. Updating the program must preserve
  the database, imported sounds and recovery copy.
- The current SQLite schema is version 3. Portable backups use `productime-backup` version 2.
  The validator also accepts supported version 1 data. Keep migrations and backup compatibility
  tests separate.
- Validate the entire backup, including required sections, unique keys and ordered batch
  indices, before replacing data. Show a summary, ask for confirmation and save one recovery
  copy at `recovery/before-restore.json`. Abort if the recovery copy cannot be saved.
- A report export is for analysis. Restore accepts a backup file. Backups exclude live
  countdowns, audio bytes and private focus music paths. Reconnect local songs after restore.
- Clear History previews the date range and protects the current run. An incomplete history
  must not inflate the on-time completion rate.
- Use GStreamer for sound. Focus music loops only while working and yields to alerts.
  Lightweight mode disables decorative motion and interaction sounds. It preserves the
  user's alert and music settings. Global mute also silences alerts.
- The live music slider updates the session and GStreamer gain immediately. Coalesce changes
  for 300 ms and flush at transitions and shutdown. Update only `target_music.volume`.
  Saving a complete target draft would replace the running batches.
- Schedule Target cues from remaining boot time, including when the window is hidden.
  Work, extra work and short breaks tick at 5 through 1 seconds. Short breaks also ring
  once at 30 seconds. Skip missed seconds after suspend. Cues use alert volume and their
  own short-lived PCM pipeline so a quiet song or disabled interaction sounds cannot mute them.
- GTK callbacks can keep removed widgets alive. Test both the dialog and its Pio badge after
  closing. The tour should follow the actual navigation buttons without constructing every
  mode or discarding drafts.

## Validation

Run from the repository root on Fedora. Install the runtime dependencies listed in the
[installation guide](README.md#install), plus Ruff, Mutter, D-Bus and the accessibility tools
listed in [CI](.github/workflows/ci.yml). The GTK runner uses a private Wayland session when
Mutter and `dbus-run-session` are present. Without them it can use your current display.

```bash
ruff check src tests scripts
ruff format --check src tests scripts
python3 scripts/check-emdash.py
python3 -m unittest discover -s tests/unit -v
dbus-run-session -- python3 -m unittest discover -s tests/integration -v
scripts/run-ui-tests.sh
```

For a release candidate, repeat the suites from a clean extraction of the new source archive.
Check focus, pause, short and final rests, custom minutes, an alarm interrupting the tour and
a compact window. Include normal and Lightweight modes. Silent test output cannot establish
the loudness or quality of physical speakers.

### Performance checks

```bash
scripts/run-ui-tests.sh -- python3 tests/ui/measure.py
scripts/run-ui-tests.sh -- python3 tests/ui/measure.py --lightweight
scripts/run-ui-tests.sh -- python3 tests/ui/measure.py --cycles
scripts/run-ui-tests.sh -- python3 tests/ui/measure.py --lightweight --cycles
scripts/run-ui-tests.sh -- python3 tests/ui/measure_report.py
scripts/run-ui-tests.sh -- python3 tests/ui/measure_report.py --lightweight
```

The first pair samples separate processes with a disposable profile and silent audio.
The second pair exercises 30 window close and reopen cycles each. The tour and batch
lifetime tests in the GTK suite cover a different case, releasing widgets after dismissal.
Compare measurements on the same host and renderer. Keep observed values separate from
performance guarantees.

The final pair seeds 100 runs across ten days, with 600 focus entries and 400 timers.
It switches periods 30 times and expands a target and the timer list after each month.
Timings cover the period change through processing pending GTK events. The display can
paint additional frames afterward. For a comparison use the same script in both checkouts.

| Fedora 45, Python 3.15.2, headless Wayland | Day median | Week median | Month median | RSS after 30 switches | Idle CPU in Report |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2.0.1 normal | 34.7 ms | 75.2 ms | 283.4 ms | 121.4 MiB | 0.049% |
| 2.0.2 normal | 6.8 ms | 12.2 ms | 51.2 ms | 98.8 MiB | 0.040% |
| 2.0.1 Lightweight | 39.1 ms | 76.7 ms | 299.7 ms | 118.8 MiB | 0.026% |
| 2.0.2 Lightweight | 26.3 ms | 30.5 ms | 53.0 ms | 98.0 MiB | 0.038% |

The real-process idle test checks initial startup against 100 MiB. After loading all
modes, GTK and audio libraries can remain resident. See the separate measurements in
[Lightweight mode](README.md#lightweight-mode).

## Packaging and repository size

```bash
mkdir -p dist
export PRODUCTIME_DIST="$(mktemp -d "$PWD/dist/check.XXXXXXXX")"
scripts/build-fedora.sh
(cd "$PRODUCTIME_DIST" && sha256sum --check SHA256SUMS)
scripts/run-ui-tests.sh -- scripts/test-package.sh "$PRODUCTIME_DIST"/productime-*.tar.gz
```

Use a fresh output folder for each candidate so the archive pattern matches one file.
The [build script](scripts/build-fedora.sh) creates a source archive and adds an RPM when
`rpmbuild` is installed. The [RPM spec](packaging/rpm/productime.spec) and
[local installer](scripts/install-local.sh) use Fedora libraries and install the application,
sounds, icons and desktop integration. The package smoke test installs, launches, updates
and removes the app in a disposable profile.

| What you measure | What it contains | How to check |
| --- | --- | --- |
| Latest Git tree | Source, tests, sounds and current documentation | `git ls-tree -rl HEAD` |
| Full clone | Objects from earlier commits, including removed media | `git count-objects -vH` in a fresh clone |
| Local output | Ignored builds and previews from past work | `du -sh dist` |
| User download | A compressed RPM or source archive | `ls -lh "$PRODUCTIME_DIST"` |
| Runtime memory | Loaded code, GTK widgets and active pipelines | Run the performance checks above |

Keep draft screenshots and preview renders under `dist/`. Keep one demo and current screenshots
linked from the README. Preserve original artwork and audio separately from disposable previews.
The build skips `docs/`, `.git/` and `dist/`. Removing screenshots makes the latest checkout
smaller. Use the [shallow clone](README.md#run-from-source) to avoid downloading older media.

Before publishing, compare the version in [pyproject.toml](pyproject.toml),
[the Python package](src/productime/__init__.py) and the RPM spec. Verify the downloaded
artifacts against `SHA256SUMS` before pointing the README at a new public version.
