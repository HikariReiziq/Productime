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

Run these commands in the repository root. Only the preview videos need FFmpeg with libx264.

```bash
python3 scripts/render-previews.py --icons
python3 scripts/render-previews.py --movies docs/previews
```
