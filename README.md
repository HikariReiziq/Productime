<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/branding/wordmark-dark.png">
    <img src="docs/branding/wordmark.png" width="460" alt="Productime. Make time productive.">
  </picture>

  <p>Plan a study session, work through each subtask and see where your time went.<br>
  A native, offline-first desktop app for Fedora and GNOME.</p>

  <a href="https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/productime-2.0.0-1.fc44.noarch.rpm"><img alt="Download Productime 2.0.0 for Fedora 44, RPM" src="https://img.shields.io/badge/Download_for_Fedora_44-2.0.0_RPM-2461EE?style=for-the-badge&amp;logo=fedora&amp;logoColor=white"></a>

  <p><a href="https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/productime-2.0.0.tar.gz">Install without admin access (.tar.gz)</a> ·
  <a href="https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/SHA256SUMS">SHA256SUMS</a> ·
  <a href="https://github.com/HikariReiziq/Productime/releases/latest">Latest release</a> ·
  <a href="#install">Installation guide</a></p>

  <a href="docs/previews/productime-demo.mp4"><img src="docs/demo.gif" width="880" alt="Pio welcomes you, then a research presentation becomes four timed tasks. The report shows one completed subtask."></a>

  <p><a href="docs/previews/productime-demo.mp4"><strong>Watch the 23-second demo</strong></a> · 1080p MP4 · Sample session with time compressed</p>
</div>

## Try the new quick tour

**The screenshots and demo show v2.0.1 on `main`.** The published downloads above install
v2.0.0. To try the new interface on Fedora, [run the current source](#development).

Choose **Show me around** on first launch. A blue ring and arrow point to each of the five
modes, then the theme, Settings and background controls. In a narrow window the guide follows
the buttons to the bottom bar and header. Use **Back**, **Next** or the arrow keys to move.
**Skip** or **Escape** leaves your settings alone. **Get Started** applies your choices.

![The guide points to the Alarm button and explains repeating alarms and wake-up challenges](docs/screenshots/v2/quick-tour.png)

Already use Productime? Open **Settings → About → Show Welcome Again**. The tour leaves
your current page and drafts in place. If an alert needs attention, it interrupts the guide.

## A session in Productime

Suppose you have two hours to prepare a presentation. Choose **Target**, enter the title and
select **25 / 5**. Give each of the four batches a concrete goal, such as comparing the findings
of three papers. The timeline shows exactly where the breaks fit. Switch between **Duration**
and **Clock** to check when you will finish.

![A four-batch research presentation in dark mode with the remaining time and the clock timeline](docs/screenshots/v2/focus.png)

- **Start Focus** opens the countdown. Choose a local song in the editor to loop it during work.
  It pauses for alerts and stops for breaks. Each batch starts the song from the beginning.
- **Blue** shows the current focus block. **Green** marks a running break. Completed rows have
  a check mark. Pausing turns the session indicators grey and keeps your place on the timeline.
- **Mark done** checks off the subtask and starts the scheduled break. To keep working, choose
  **1, 3, 5 or 10 minutes** or select **Custom**, enter 1 to 120 minutes and press **Add time**.
  Each extension counts toward the snooze limit you set for that target.
- The final break chimes once at zero. Choose **Finish Target** when you want to close it.
- **Report** shows targets and subtasks completed out of the total, time spent focusing and
  how often you needed extensions. Switch between day, week and month or export CSV or JSON.

<details>
<summary>How the numbers work</summary>

Each run keeps its original plan. Progress reflects work through the end of the selected period,
even if you edit or remove a saved target later. Older logs without a plan still count toward
focus time and recorded completions.

Focus time includes extra work and excludes pauses, breaks and standalone timers. Work across
midnight is split by local day. The on-time rate counts completed subtasks that needed no extension.
For example, three of four completed without an extension gives 75%.

The daily chart compares the plan with work on that day. Weekly and monthly charts put each
planned batch on the day it started. Expand a target to see individual subtasks, or open
**Focus by hour** on a daily report.

</details>

## Five tools in one window

| Mode | What you can do |
| --- | --- |
| Target | Plan Pomodoro batches, custom breaks and subtasks of up to 160 characters. |
| Alarm | Schedule repeat days and limit snoozes. Choose a typing, math or click challenge to dismiss an alarm. |
| Stopwatch | Record laps and compare each split with the previous one. |
| Timer | Save multiple countdowns, expand one to a large display and choose its looping alert. |
| Report | Compare planned and actual focus, review extra time and see timer history separately. |

### Screenshots

| Batch complete | Custom extra time | Quick tour on a narrow screen |
| --- | --- | --- |
| ![Pio and four quick choices for extending a batch](docs/screenshots/v2/batch-complete.png) | ![An editable minute field with a back arrow and Add time](docs/screenshots/v2/custom-minutes.png) | ![The guide points to Report in the bottom bar](docs/screenshots/v2/compact-tour.png) |

| Create a target | Review the month |
| --- | --- |
| ![Study target with four named subtasks](docs/screenshots/v2/editor.png) | ![Monthly progress and focus chart](docs/screenshots/v2/month-display.png) |
| **Alarm** | **Timer** |
| ![Morning study and evening alarms](docs/screenshots/v2/alarm.png) | ![Large countdown in dark mode](docs/screenshots/v2/timer-display.png) |

<details>
<summary>See Pio, the stopwatch, settings and the compact layout</summary>

| Welcome | Target |
| --- | --- |
| ![Pio Focus and a message about time](docs/screenshots/v2/welcome.png) | ![A running target and saved plans](docs/screenshots/v2/home.png) |
| **Break** | **Stopwatch** |
| ![Pio resting after the first batch](docs/screenshots/v2/rest.png) | ![Lap times and split differences](docs/screenshots/v2/stopwatch.png) |
| **Break paused** | **Check off a subtask** |
| ![A grey progress ring and pause marker on the current break](docs/screenshots/v2/paused-rest.png) | ![Checking off the second subtask before a break](docs/screenshots/v2/check-off.png) |
| **Lightweight mode** | **Clear History** |
| ![Animation and interaction settings disabled together](docs/screenshots/v2/settings.png) | ![History preview by date range](docs/screenshots/v2/history.png) |

<img src="docs/screenshots/v2/compact.png" width="280" alt="Target page at 420 pixels with navigation at the bottom">

</details>

## What changed in 2.0

Pio greets you with a different thought about time on each ordinary launch. The message stays
on the Target banner until you log focus time today. Click or press Escape to skip the two-second
intro. Alerts, search results, quick actions and background starts bypass it.

Watch the three welcome scenes in [Start Small](docs/previews/productime-start-small.mp4),
[Find Your Focus](docs/previews/productime-find-your-focus.mp4) and
[Keep Growing](docs/previews/productime-keep-growing.mp4). The app draws them locally with Cairo.

### Lightweight mode

Turn on **Settings → Appearance → Lightweight mode** to stop decorative animations and interaction
sounds together. Your alarm, timer, batch alerts and focus music keep their own settings. Turn the
switch off to restore your previous choices. The stopwatch refreshes ten times per second in this
mode and still records laps using the system clock.

For individual controls, select **Full**, **Reduced** or **Off** under **Motion**, disable
**Welcome animation**, or change **Sound → Interaction sounds**. **Mute all sounds** also silences alerts.

### Measured resource use

| Scenario | Normal | Lightweight |
| --- | ---: | ---: |
| Idle on Target | 95.0 MiB | 85.9 MiB |
| Six-batch focus session | 104.0 MiB | 89.9 MiB |
| Focus with local PCM WAV playback | 108.1 MiB | 96.7 MiB |
| Idle after using all five modes | 116.5 MiB | 111.9 MiB |
| CPU while idle on Target | 0.016% | 0.017% |
| CPU with the stopwatch visible | 5.32% | 1.19% |

These are observations from separate Productime 2.0.1 processes on Fedora 45 with Python 3.15,
a headless Wayland session, the Cairo renderer and a silent GStreamer output. The table
shows resident memory (RSS) and process CPU sampled over three seconds after each view
settled. Hardware, screen size, audio codecs and the display backend affect the results.

## Install

Productime targets Fedora Workstation 44 or newer with GNOME. The interface is in English.
Choose one installation method. Back up your data before an upgrade.

### Fedora RPM

Download the [RPM](https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/productime-2.0.0-1.fc44.noarch.rpm)
and [SHA256SUMS](https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/SHA256SUMS)
into the same folder. Open a terminal there and check that verification reports `OK`.

```bash
sha256sum --check --ignore-missing SHA256SUMS
sudo dnf install ./productime-2.0.0-1.fc44.noarch.rpm
```

Open **Productime** from the app grid. Use the same command with a newer RPM to update.
To uninstall, run `sudo dnf remove productime`.

### Per-user installation

Download the [archive](https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/productime-2.0.0.tar.gz)
and [SHA256SUMS](https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/SHA256SUMS)
into the same folder. Check for `OK` before extracting.

```bash
sha256sum --check --ignore-missing SHA256SUMS
tar -xzf productime-2.0.0.tar.gz
cd productime-2.0.0
./scripts/install-local.sh
```

The installer writes to your user profile. To update, run it from the new archive. To uninstall
while keeping your data, run `./scripts/install-local.sh --uninstall` from the extracted folder.

If the installer reports missing libraries, the Fedora packages are `python3` (3.14 or newer),
`python3-gobject`, `python3-cairo`, `gtk4`, `libadwaita`, `gstreamer1`,
`gstreamer1-plugins-base`, `gstreamer1-plugins-good` and `libnotify`.

## Your data and your time

Productime works without an account. The database, imported sounds and recovery copy live under
`~/.local/share/productime/` by default. A custom `XDG_DATA_HOME` changes that location.

- **Save Backup** in **Settings → Data and Backup** exports a JSON file. It contains activities,
  reports, sound references and settings. Choose your local focus songs again after a restore.
  Audio files, private focus music paths and live countdowns stay out of portable backups.
- **Restore Backup** checks the file (up to 64 MiB) and shows a summary before replacing data.
  Restoring stops active sessions. An empty backup can clear all activities. Productime first
  saves one recovery copy at `recovery/before-restore.json`. Restore that copy to undo the change.
  If saving it fails, the original data stays in place.
- **Clear History** lets you review a day, month, year, custom range or all history through today.
  Save a backup first if you might need those entries again. Current sessions and saved items
  stay intact. Partial batches left after deletion are excluded from the on-time rate.

**Alarms require Productime to be running.** Enable **Start at login** and **Keep running when
closed** to let pending alarms work in the background. The app rings once for an active alarm
crossed during sleep or a forward clock change. Timers, focus sessions and the stopwatch count
time asleep and ignore calendar clock adjustments.

Targets and timers reopen paused after a normal quit. During a countdown, Productime saves progress
every 30 seconds and on state changes. A crash can lose progress since the last save. Stopwatch
laps last until you quit.

<details>
<summary>Keyboard shortcuts and GNOME integration</summary>

| Keys | Action |
| --- | --- |
| Ctrl+1 through Ctrl+5 | Target, Alarm, Stopwatch, Timer, Report |
| Ctrl+N | Create an item in the current mode |
| Tab, Shift+Tab, Enter, Space | Move between and activate controls |
| Escape | Skip the intro or tour, close an editor or collapse a ringing alert to its bar |
| Left, Right during the tour | Go back or advance one step |
| Left, Right, Home, End | Explore a report chart |
| Ctrl+Q | Quit Productime |

Right-click the dock icon for quick actions. GNOME search can find saved targets and timers when
the search provider is installed. Log out and back in once after installation if needed.
The typing challenge accepts one character per key press. Input methods that commit several
characters together are treated like a paste.

</details>

## Development

[![CI](https://github.com/HikariReiziq/Productime/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/HikariReiziq/Productime/actions/workflows/ci.yml)

The app uses Python, GTK 4, libadwaita, Cairo, GStreamer and SQLite. Use Fedora's system Python.
The UI tests run the native app under a private Wayland display with Mutter and D-Bus.

```bash
git clone https://github.com/HikariReiziq/Productime.git
cd Productime
./scripts/run-dev.sh

ruff check src tests scripts
ruff format --check src tests scripts
python3 scripts/check-emdash.py
python3 -m unittest discover -s tests/unit -v
dbus-run-session -- python3 -m unittest discover -s tests/integration -v
scripts/run-ui-tests.sh
scripts/run-ui-tests.sh -- python3 tests/ui/measure.py
scripts/run-ui-tests.sh -- python3 tests/ui/measure.py --lightweight
scripts/build-fedora.sh
```

Add `--cycles` to either measurement command for 30 close and reopen cycles. The build creates
a source archive and checksums in `dist/`, plus an RPM when `rpmbuild` is installed.
See the [Pio artwork](docs/branding/) for icon and preview instructions.

## License and credits

Productime's code is available under the [MIT License](LICENSE). The supplied audio files and
their edits retain their own terms. Interface Chime and Urgent Tone use Mixkit samples 2576 and
2976. The water effects use Joe Bou Khalil's *Liquid Surface Hydrodynamics* sample 566160.
