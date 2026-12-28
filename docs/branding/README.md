# Pio and the Productime wordmark

| Focus | Alarm | Clock |
| --- | --- | --- |
| ![Pio with the focus ring](pio-focus.png) | ![Pio with twin bells](pio-alarm.png) | ![Pio as an analog clock](pio-clock.png) |
| Launcher, Target and welcome | Alarms | Timers |

The spelling is **Productime**. The final four letters share the same blue as the timer.
The welcome changes the penultimate letter of *Productive* from v to m. The large wordmark
pairs the name with *Make time productive.*

![Productime on light surfaces](wordmark.png)
![Productime on dark surfaces](wordmark-dark.png)

Use the [light](wordmark.svg) or [dark](wordmark-dark.svg) SVG on the matching background.
The lettering uses Adwaita Sans. The launcher and the illustrations share the Cairo drawing
code in [pio.py](../../src/productime/ui/pio.py).

## Welcome scenes

Productime draws the scenes with Cairo at runtime. The original v2.0.0 recordings remain
available in [Start Small](https://github.com/HikariReiziq/Productime/blob/v2.0.0/docs/previews/productime-start-small.mp4),
[Find Your Focus](https://github.com/HikariReiziq/Productime/blob/v2.0.0/docs/previews/productime-find-your-focus.mp4)
and [Keep Growing](https://github.com/HikariReiziq/Productime/blob/v2.0.0/docs/previews/productime-keep-growing.mp4).

Run these commands in the repository root. The first regenerates the launcher icons and
Pio artwork. The second writes local previews to the ignored build folder and needs
FFmpeg with libx264.

```bash
python3 scripts/render-previews.py --icons
python3 scripts/render-previews.py --movies dist/previews
```
