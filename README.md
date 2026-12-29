<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/branding/wordmark-dark.png">
    <img src="docs/branding/wordmark.png" width="420" alt="Productime. Make time productive.">
  </picture>

  <p><strong>A focus timer that asks what you finished.</strong><br>
  Plan a study or work session, check off each subtask and compare your plan with the time it took.</p>

  <p>Fedora Workstation 44+ · GNOME · Offline · No account required</p>

  <a href="https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/productime-2.0.0-1.fc44.noarch.rpm"><img alt="Download Productime 2.0.0 RPM for Fedora 44" src="https://img.shields.io/badge/Fedora_44-Download_RPM_2.0.0-2461EE?style=for-the-badge&amp;logo=fedora&amp;logoColor=white"></a>

  <p><a href="#install">Install</a> · <a href="#your-first-target">First target</a> · <a href="#read-the-report">Report</a> · <a href="#screenshots">Screenshots</a> · <a href="#tech-stack">Tech stack</a> · <a href="#documentation">Documentation</a></p>

  <a href="docs/previews/productime-demo.mp4"><img src="docs/screenshots/v2/focus.png" width="920" alt="A four-batch presentation plan with a countdown and a timeline of work and breaks"></a>

  <p><a href="docs/previews/productime-demo.mp4"><strong>Watch the 23-second demo</strong></a> · 1080p MP4 · Sample session with time compressed</p>
</div>

**Which version am I looking at?** The [public release](https://github.com/HikariReiziq/Productime/releases/tag/v2.0.0) is v2.0.0.
The guide and demo cover **v2.0.2 on main**. [Run the current source](#run-from-source)
to try the updated Report, the guided tour and the new extra-time controls.

## The problem

You set a timer for 25 minutes to review three papers. It rings halfway through the second
paper. If you start a break now, your calendar shows a completed focus block, but you still
need to remember which work is unfinished and how much longer it took.

## How Productime helps

Give each focus block a specific outcome. When the timer rings, Productime waits for you to
check it off or add time. The report keeps the original plan and shows which subtasks needed
an extension. You can use that information to plan the next session.

| Mode | When to use it | Example |
| --- | --- | --- |
| **Target** | Work toward an outcome in timed batches | Compare three papers, then draft a slide for each finding. |
| **Alarm** | Start at a particular time or on repeating days | Set a weekday alarm with a typing, math or click challenge. |
| **Stopwatch** | Measure a task before estimating it | Record a lap for each practice presentation. |
| **Timer** | Count down to a deadline | Run separate countdowns for a reading sprint and a tea break. |
| **Report** | Review a day, week or month | Compare planned and actual focus time. Check timer history separately. |

## Install

Choose one method. The downloads below are for Fedora Linux. The app uses the desktop's
system libraries. Package sizes exclude any dependencies that Fedora needs to install.

| v2.0.0 download | Size | Choose this if |
| --- | ---: | --- |
| [Fedora 44 RPM](https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/productime-2.0.0-1.fc44.noarch.rpm) | 5.93 MiB | You want DNF to manage the installation. |
| [Per-user archive](https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/productime-2.0.0.tar.gz) | 6.40 MiB | You want to install in your home directory. |
| [SHA256SUMS](https://github.com/HikariReiziq/Productime/releases/download/v2.0.0/SHA256SUMS) | 191 bytes | Verify either download before installing. |

Download your package and `SHA256SUMS` into the same folder. Open a terminal there and run
`sha256sum --check --ignore-missing SHA256SUMS`. Check that your file reports `OK`.
Before upgrading, save a backup, finish any stopwatch laps you need and quit with **Ctrl+Q**.

**For the RPM**, run the following command and open Productime from the GNOME app grid.

```bash
sudo dnf install ./productime-2.0.0-1.fc44.noarch.rpm
```

**For a per-user installation**, extract the archive and run its installer.

```bash
tar -xzf productime-2.0.0.tar.gz
cd productime-2.0.0
./scripts/install-local.sh
```

<details>
<summary>Dependencies, upgrades and removal</summary>

The local installer needs Fedora's `python3` (3.14+), `python3-gobject`, `python3-cairo`,
`gtk4`, `libadwaita` (1.7+), `gstreamer1`, `gstreamer1-plugins-base`,
`gstreamer1-plugins-good` and `libnotify`. The RPM declares its dependencies.

To update, repeat your installation method with the new package. To remove the RPM, run
`sudo dnf remove productime`. For a per-user installation, run
`./scripts/install-local.sh --uninstall` from the extracted directory. The local installer
keeps your saved data.

</details>

## Your first target

1. Open **Target → Create Target**. Enter a name such as *Prepare Friday's presentation*.
2. Set a two-hour duration, choose **25 / 5** and leave long rests off. The timeline shows
   four batches with 100 minutes of work and 20 minutes of breaks, including the final rest.
3. Name each subtask. For example, *Read the abstracts*, *Compare the methods*, *Draft the slides*
   and *Rehearse the talk*. Each title can hold up to 160 characters.
4. Optionally choose a local song under **Focus music**. It loops during work and stops for breaks.
   Select **Save Target**, then **Start Focus**.
5. Switch between **Duration** and **Clock** to check the remaining plan. The active
   work block is blue, breaks are green and a paused session turns grey.
6. At the end of a batch, mark the subtask done or extend it. Confirm the next batch when
   you're ready. After the last break, choose **Finish Target**.

### Music and countdown sounds

If you chose a song, use **Music volume** below the focus controls to adjust it while you work,
pause or take a break. Productime remembers the level for that target. Set it to **0%** to
silence the song while keeping the countdown and alerts audible.

Each focus batch and short break ends with five soft ticks, one per second. A bell also rings
once with 30 seconds left in a short break. Extensions repeat the cues. Long rests keep their
usual end alert. Use **Settings → Sound → Volume** for the cues and alerts, or **Mute all sounds**
to silence Productime. The countdown still works in Lightweight mode and in the background.

### Need more time?

Choose **1, 3, 5 or 10 min** for a quick extension. For another duration, choose
**Custom**, type 1 to 120 minutes and press **Add time** or **Enter**. Each extension uses
one snooze from the target's allowance.

| Batch complete | Custom minutes | Tour on a narrow screen |
| --- | --- | --- |
| ![Pio above the check-off button and four extension presets](docs/screenshots/v2/batch-complete.png) | ![A single field for extra minutes, a back arrow and Add time](docs/screenshots/v2/custom-minutes.png) | ![A blue ring and arrow highlight Report on the bottom bar](docs/screenshots/v2/compact-tour.png) |

## Read the report

Open **Report** and choose **Day**, **Week** or **Month**. In this sample month, you
finished **8 of 10 subtasks**. Six of those eight needed no extra time, so the on-time
rate is **75%**. Two subtasks are still open. Select **View evidence** to see which
subtasks led to Pio's suggestion.

![Monthly overview with eight completed subtasks, a 75% on-time rate and the planned and actual focus chart](docs/screenshots/v2/month-display.png)

| To answer this question | Look here |
| --- | --- |
| How much of my plan did I finish? | **Target breakdown** shows the original plan for each run. Expand a target to see its subtasks. Confirm the final rest to finish the target. |
| Was my estimate close? | **Estimation review** compares the full time spent on completed subtasks with their original estimates. Expand the summary to see individual differences. |
| Where did I need more time? | **Extra focus time** separates extension requests from the time you used. In the example, three requests added 12 minutes of work. |
| Where did the time go? | **Focus log** lists recorded work segments. **Timer activity** lists standalone countdowns separately. **Show more** loads the next 30 entries. |
| How do I save this period? | Go to [Settings → Data and Backup](#data-backups-and-alarms) and expand **Export report** to choose CSV or JSON. |

| Estimates and target details | Focus log and timer history |
| --- | --- |
| ![Two of eight completed subtasks went over plan. Net difference was six minutes](docs/screenshots/v2/report-details.png) | ![Aligned dates, times, names and statuses for work and timers](docs/screenshots/v2/report-activity.png) |

<details>
<summary>How Productime counts time and completions</summary>

**Progress** includes all work through the end of the period for targets with activity
in that period. Editing a saved target leaves earlier plans intact. Weeks run Monday
through Sunday. Months follow the local calendar.

**Focus time** counts work in the selected period. Pauses, breaks, waiting for confirmation
and standalone timers are separate. A 25-minute subtask that took 20 minutes yesterday
and 10 today contributes **10 minutes today**. If you finished it today, Estimation review
compares **30 minutes total** with the **25-minute plan**, a difference of **+5 minutes**.
The daily chart shows full target plans alongside that day's focus. Weekly and monthly
charts place a batch's plan on its start date and split work across the days it occurred.
Explore the bars with the arrow keys or open **Focus by hour** on a day.

**On time** means you checked off a subtask without requesting extra focus time, even on
an earlier day. Only subtasks finished in the period with complete history qualify.
A request counts even if you immediately stop. Extending a break has no effect.
Older entries without a plan still contribute recorded focus. Partial history stays
out of the timing and estimation reviews.

Productime shows numbers alone for one or two eligible completions. Starting with three,
it uses **Rarely on time** below 50%, **Sometimes on time** from 50% to below 80% and
**Often on time** from 80% up. These labels describe how often you needed an extension.
The app cannot measure the quality of your work.

</details>

<details>
<summary>Research behind the design</summary>

[Harkin and colleagues (2016)](https://eprints.whiterose.ac.uk/id/eprint/87431/) found
that monitoring progress helped people reach goals across 138 studies. That motivated
showing both finished and remaining work. [Roy and colleagues (2008)](https://pubmed.ncbi.nlm.nih.gov/18808280/)
found that feedback on actual durations can improve estimates for similar tasks.
The review keeps each estimate next to the recorded time.

When you extend a batch repeatedly, Pio suggests breaking it down.
[Kruger and Evans (2004)](https://www.sciencedirect.com/science/article/pii/S002210310300177X)
found that listing the parts of a complex task can reduce estimation bias.
The sample minimum, thresholds and suggestion rules are Productime design choices.
All calculations run locally.

</details>

## Tour and shortcuts

On first launch choose **Show me around**. Follow the [highlighted buttons](docs/screenshots/v2/quick-tour.png)
through the five modes, theme, settings and background controls. Use **Back**, **Next** or the
arrow keys. **Skip** and **Escape** leave your choices unchanged. **Get Started** applies them.
Replay the tour from **Settings → About → Show Welcome Again**.

<details>
<summary>Keyboard shortcuts and GNOME integration</summary>

| Keys | Action |
| --- | --- |
| Ctrl+1 through Ctrl+5 | Open Target, Alarm, Stopwatch, Timer or Report |
| Ctrl+N | Create an item in the current mode when available |
| Tab, Shift+Tab, Enter, Space | Move between controls and activate them |
| Escape | Skip the intro or tour, close an editor or collapse an alert to its bar |
| Left, Right, Home, End | Explore a report chart |
| Ctrl+Q | Quit Productime, including background alerts |

Right-click the dock icon for quick actions. GNOME search can find saved targets and timers
when the search provider is installed. Log out and back in once after installation if needed.
The typing challenge accepts one character per key press.

</details>

## Data, backups and alarms

Productime stores data locally under `~/.local/share/productime/` or `$XDG_DATA_HOME/productime/`.
In **Settings → Data and Backup** you can manage it without an account.

- **Export report** saves a CSV spreadsheet or JSON file for analysis. Choose a period in
  **Report**, then check the dates under **Export report**. The default is today until you
  select a period. Both formats include all entries, even those behind **Show more**.
- **Save Backup** writes a portable JSON file with activities, reports, settings and sound references.
  Keep your audio files separately. Local music paths and live countdowns stay on the device.
- **Restore Backup** accepts JSON created by **Save Backup**. It validates the file (up to
  64 MiB) and shows a summary. Confirming stops active sessions and replaces data.
  A valid empty backup can clear your activities. Productime
  first saves one recovery copy at `recovery/before-restore.json`. If that fails, your data stays
  in place. Choose local focus songs again after restoring.
- **Clear History** [previews the affected entries](docs/screenshots/v2/history.png) for a day,
  month, year, custom range or all history through today. It preserves saved items and active
  sessions. Back up first if you may need those records.

**Alarms need Productime to be running.** Enable **Start at login** and **Keep running when closed**
for background alerts. An active alarm crossed during sleep or a forward clock change rings once.
Countdowns and the stopwatch include sleep time and ignore calendar clock adjustments.

Targets and timers reopen paused after a normal quit. Productime saves progress every 30 seconds,
on state changes and on normal exit. A crash can lose work since the last save. Stopwatch laps
last until you quit.

## Lightweight mode

Enable [Settings → Appearance → Lightweight mode](docs/screenshots/v2/settings.png) to turn off
decorative animation and button sounds. Alerts and focus music keep their own settings.
The stopwatch display refreshes ten times per second in this mode. You can also adjust
**Motion**, **Welcome animation** and **Interaction sounds** individually.

| Measured in v2.0.2 | Normal | Lightweight |
| --- | ---: | ---: |
| Idle on Target | 96.6 MiB | 85.4 MiB |
| Active focus session | 103.6 MiB | 89.4 MiB |
| Focus with local WAV playback | 107.6 MiB | 96.3 MiB |
| Idle after visiting all five modes | 116.8 MiB | 111.6 MiB |
| CPU while idle on Target | 0.014% | 0.018% |
| CPU with stopwatch visible | 7.46% | 1.40% |

These are process measurements on Fedora 45 with Python 3.15, headless Wayland, Cairo
and silent GStreamer output. Each sample covers three seconds after the view settled.
Memory is resident RAM (RSS). Hardware, codecs and display settings affect the results.

In a separate test with 100 target runs and 1,000 logs, the median monthly Report refresh
in normal mode took **51.2 ms** on v2.0.2 and **283.4 ms** on v2.0.1. After 30 period
switches the process used 98.8 MiB and 121.4 MiB respectively. This measures local data
and widget updates. Display and animation time can vary.
See the [test setup and results](MEMORY.md#performance-checks).

## Screenshots

The images use sample data. Select any image for a closer look.

<details>
<summary>First launch, planning and breaks</summary>

| Guided tour | Target editor | Paused break |
| --- | --- | --- |
| ![The tour points to a navigation control](docs/screenshots/v2/quick-tour.png) | ![Subtask editor and timeline preview](docs/screenshots/v2/editor.png) | ![A paused break with neutral timeline colours](docs/screenshots/v2/paused-rest.png) |

</details>

<details>
<summary>Alarm, Stopwatch and Timer</summary>

| Alarm | Stopwatch | Timer |
| --- | --- | --- |
| ![Scheduled alarms](docs/screenshots/v2/alarm.png) | ![Stopwatch with recorded laps](docs/screenshots/v2/stopwatch.png) | ![Large countdown display](docs/screenshots/v2/timer-display.png) |

</details>

<details>
<summary>Settings and history</summary>

| Lightweight mode | Clear History |
| --- | --- |
| ![Appearance and sound preferences](docs/screenshots/v2/settings.png) | ![Preview before clearing activity](docs/screenshots/v2/history.png) |

</details>

## Tech stack

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Application | Python 3.14+, PyGObject | Session state, validation and event handling |
| Desktop | GTK 4, libadwaita, Cairo | Native controls, responsive navigation, countdown rings, charts and Pio |
| Timing | Linux `CLOCK_BOOTTIME`, local calendar time | Elapsed time for countdowns and wall time for alarms |
| Audio | GStreamer | Alarm loops, interaction sounds and local focus music |
| Storage | SQLite in WAL mode | Saved plans, progress checkpoints and reports |
| Integration | D-Bus, libnotify, XDG | GNOME notifications, search, login and desktop shortcuts |
| Delivery | Bash, RPM, GitHub Actions | Per-user installer, Fedora packages and automated tests |

## Run from source

[![Fedora CI](https://github.com/HikariReiziq/Productime/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/HikariReiziq/Productime/actions/workflows/ci.yml)

With the Fedora dependencies installed, fetch only the latest snapshot of `main`.

```bash
git clone --depth 1 --single-branch --branch main https://github.com/HikariReiziq/Productime.git
cd Productime
./scripts/run-dev.sh
```

Quit any installed instance first. A source checkout uses the same desktop identity and
default data folder. For a full contributor checkout, omit `--depth 1 --single-branch --branch main`.
The release packages skip the documentation gallery, video and Git history.

## Documentation

Read the [online guide](https://github.com/HikariReiziq/Productime#readme) for screenshots
and project notes if you opened this file from an installed package.

| I want to… | Open |
| --- | --- |
| See a mode in use | [Screenshot gallery](#screenshots) · [Report examples](#read-the-report) |
| Follow the project from the first plan to v2.0.2 | [Project history](HISTORY.md) |
| Understand design decisions, test or build a package | [Maintainer notes](MEMORY.md) |
| Inspect the icons and welcome scenes | [Pio artwork](docs/branding/README.md) |
| Check public downloads and release notes | [GitHub Releases](https://github.com/HikariReiziq/Productime/releases) |

## License and credits

Productime's code uses the [MIT License](LICENSE). Audio files and their edits retain their
own terms. Interface Chime and Urgent Tone use Mixkit samples 2576 and 2976. The water effects
use Joe Bou Khalil's *Liquid Surface Hydrodynamics* sample 566160.
