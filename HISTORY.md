# Productime history

[User guide](README.md) · [Maintainer notes](MEMORY.md) · [GitHub releases](https://github.com/HikariReiziq/Productime/releases)

This chronology follows the Git commits and the intermediate builds used during development.
The version numbers below describe the code at each milestone. **v2.0.0** is the latest
published release at the time of this update. **v2.0.2** is available on `main`.

## 16 November 2026 · From the first plan to 1.0.0

The first plan tied a focus session to a concrete task. A timer could tell someone when
25 minutes had passed. Productime also needed to know what they intended to finish and
whether they were ready for a break.

| Work | What changed | Git commits |
| --- | --- | --- |
| Requirements and assets | Defined the Fedora desktop scope, session rules and visual design. Added the original icon and six alarm sounds. | `1005472`, `1aab4a7` |
| Python project | Set the package metadata, runtime requirements and style checks. | `6a9d7ef` |
| Domain and storage | Built timeline planning, session transitions, alarm scheduling and wake-up challenges. Added SQLite storage and report aggregation. | `5e73b3e`, `26b1ff4` |
| Desktop services | Connected the scheduler, sound playback, notifications and backup handling to the five GTK views. | `50280fa`, `4ccb9e6` |
| Distribution | Added the per-user installer, source archive, RPM spec, Fedora CI, README and MIT license. | `aed636d`, `0cae4a5`, `a59b8cc` |

The [initial application](https://github.com/HikariReiziq/Productime/tree/a59b8cc6126af7c8f7e498cdd9484b3728f2d2c9) used
native Fedora libraries and local storage. That choice still lets the app work without
a network connection or a sign-in step.

## 16 November 2026 · 1.1.0

[Desktop integration and editing](https://github.com/HikariReiziq/Productime/commit/0ca6762b5b44ff99d119e55fbabd8a5b64e480fe)
moved creation and editing onto full pages. A draft could stay open while the user visited
another mode. Narrow windows gained a bottom navigation bar. The first welcome guide covered
setup, including whether to start at login.

Settings brought together themes, sound, notifications and backups. Dock shortcuts, GNOME
search and notification actions made it possible to reach a saved item or act on an alert
without navigating back through the app.

## 18 November 2026 · 1.2.0

[Session recovery and break controls](https://github.com/HikariReiziq/Productime/commit/d30cff1a22e604769aa788effd1839b861b64cb3)
addressed an interruption during a break. When the break ends, the user chooses when to
begin the next batch. The timeline can show durations or projected clock times.

The app began saving runtime checkpoints on state changes, every 30 seconds and on shutdown.
Targets and timers reopen paused. The Click challenge joined typing and math for alarms.
The alarm database migration preserved existing alarms and supplied a default click count
for older backups.

## 28 December 2026 · Intermediate builds

The local 1.2.1 and 1.3.0 archives document two development steps. Their changes reached
GitHub together in the [v2.0.0 source tree](https://github.com/HikariReiziq/Productime/tree/v2.0.0).
Neither intermediate version has a separate Git tag in this repository.

### 1.2.1 · Reliability audit

| Failure seen in the audit | Change |
| --- | --- |
| An incomplete backup could replace existing data. | Require complete sections, preview counts, ask for confirmation and save a local recovery copy first. |
| Invalid batch ordering could fail after restoration. | Validate the batch sequence before replacing any rows. |
| A newly created alarm could ring for an earlier time. | Settle the old schedule before loading changes. |
| An abnormal exit could undercount focus work. | Persist elapsed work alongside recoverable session progress. The checkpoint interval remains 30 seconds. |
| A calendar clock jump could end a countdown early. | Use the Linux boot clock for elapsed time. Keep calendar scheduling for alarms. |
| Click challenges could trigger repeated database work as the target list grew. | Reduce database reads during successive clicks. |

An existing alarm crossed during sleep or a forward clock change should still ring once.
The distinction between a scheduled time and an elapsed duration matters for both tests and users.

### 1.3.0 · Focus sessions and reports

The Today mode became **Target**. Timers gained a large countdown view. Targets gained local
focus music, longer subtask descriptions and explicit control over the final rest. Clock fields
began limiting typed and pasted input to two digits. Two alert tones and water-drop feedback
expanded the audio choices.

Reports started comparing saved plans with actual focus time, completed targets and subtasks,
and extensions. Day, week and month views keep standalone timer history separate.

## 28 December 2026 · 2.0.0 public release

[Pio and the Fedora release](https://github.com/HikariReiziq/Productime/releases/tag/v2.0.0)
introduced Pio Focus as the launcher icon and Pio Alarm and Clock in their respective modes.
The wordmark highlights *time*. Three welcome scenes pair the animation with short English
messages about making use of time.

Lightweight mode turns off decorative motion and button sounds together. Clear History offers
a date preview before deletion. The release shipped a Fedora 44 RPM, a per-user archive and
SHA-256 checksums from commit `3718104`.

## 28 December 2026 · 2.0.1 on main

[Navigation, the first-run tour and batch controls](https://github.com/HikariReiziq/Productime/commit/fc60d981ba5a49945aa33f456dfcf77ed1d423f0)
added two-tone Pio icons and a nine-step English tour. The highlight follows the real buttons
when the window changes width. An incoming alert takes priority over the tour.

During a target, blue identifies focused work and green identifies a running break.
Completed rows retain a green check. Future and paused rows use neutral colours.
The completion dialog offers four quick extensions and one custom minute field.

[The memory fix](https://github.com/HikariReiziq/Productime/commit/d0358e102bec5282fad8fa337a3d62ffd831d083) followed a stress test.
After 30 replays, GTK callbacks still held 30 closed tours. Two regression tests reproduced
the problem in the tour and the batch dialog. After the fix, the same replay check found
zero retained tours. Both normal and Lightweight modes passed 30 window close and reopen cycles.

Two final local runs each passed **472 tests** (142 unit, 177 integration and 153 GTK).
The second run used the extracted source archive. [Fedora 44 CI](https://github.com/HikariReiziq/Productime/actions/runs/52293166898)
passed the application and packaging jobs. The local desktop update preserved the user database.

### Documentation cleanup

This cleanup kept one 23-second demo, 13 screenshots and the Pio artwork.
The old gallery, redundant screenshots, duplicate GIF and separate welcome recordings remain
in Git history. The [artwork guide](docs/branding/README.md) links the three recordings at
v2.0.0. The [maintainer notes](MEMORY.md) explain why documentation size, installer size and
process memory are different measurements.

## 28 December 2026 · 2.0.2 on main

The [Report](README.md#read-the-report) separates progress from timing. Finishing two
of ten subtasks on time still leaves eight open. Day, Week and Month show both counts,
one suggestion and the subtasks behind it under **View evidence**. Frequency labels
start at three eligible completions. A request for extra focus time counts even when
it happened on an earlier day. Pauses and breaks leave that result unchanged.

Estimation review compares the original estimate with all the focus recorded for a
completed subtask. The breakdown also shows how much of that work fell in the selected
period. Incomplete histories stay out of the comparison. The new layout keeps target
details, focus segments and standalone timers separate. The guide now includes 15
screenshots and a revised Report segment in the 23-second demo.

Long lists load 30 entries at a time and reuse log rows when the period changes.
CSV and JSON exports still include the full period. With 1,000 log entries, median
monthly refresh time fell from 283.4 to 51.2 ms in the local normal-mode test.
After 30 switches, process memory measured 98.8 MiB, down from 121.4 MiB.
The [maintainer notes](MEMORY.md) describe how to repeat the measurements.

Two local runs each passed **484 tests** (148 unit, 180 integration and 156 GTK).
The second used a clean extraction of the Fedora source archive. Updating the desktop
launcher preserved the previous installation and the user database.

## 29 December 2026 · Report header cleanup

CSV and JSON exports moved to **Settings → Data and Backup → Export report**. The row
shows the period selected in Report and defaults to today on a fresh launch. Report
files are for analysis. **Save Backup** and **Restore Backup** still handle recovery.

Both source and archive runs passed **487 tests** each. The new checks cover cancellation
before reading any reports, exporting fresh data for a previously selected month and
preserving an existing file if the database cannot be read.

## 29 December 2026 · Target timeline and audio

Switching from **Duration** to **Clock** could move the buttons and push the batch list down.
In a 1024 px test window, one button grew from 97 to 205 px and the rows moved 37 px.
The editor and focus view now reserve room for the finish time in both modes. The controls
move to a second line together when the panel needs more space.

**Music volume** below the focus controls adjusts the current song without restarting it.
The level is saved for that target. Five soft ticks count down the last seconds of each
focus batch and short break. A single bell marks 30 seconds left in a short break.
The [demo](docs/previews/productime-demo.mp4) includes both sounds.

The source checkout and a clean extraction of the Fedora archive each passed **498 tests**
(148 unit, 186 integration and 164 native GTK). Local package checks covered SHA-256,
the per-user install, update and removal cycle, and a relocated RPM install and removal.
