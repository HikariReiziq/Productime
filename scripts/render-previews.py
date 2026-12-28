"""Render the app's native artwork. FFmpeg is only needed for making preview movies."""

import argparse
import subprocess
import sys
from pathlib import Path

import cairo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from productime.ui.pio import logo, pio, scene  # noqa: E402


def icons():
    for size in (64, 128, 256, 512):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        pio(cairo.Context(surface), size * 0.5, size * 0.56, size * 0.39, orbit=False)
        surface.write_to_png(
            str(ROOT / f"packaging/icons/hicolor/{size}x{size}/apps/org.productime.Productime.png")
        )
        if size <= 128:
            surface.write_to_png(str(ROOT / f"src/productime/ui/icons/productime-brand-{size}.png"))
    directory = ROOT / "docs/branding"
    directory.mkdir(parents=True, exist_ok=True)
    for name in ("wordmark", "wordmark-dark", "pio-focus", "pio-clock", "pio-alarm"):
        width, height = (720, 200) if name.startswith("wordmark") else (512, 512)
        for ext in ("svg", "png"):
            path = str(directory / f"{name}.{ext}")
            surface = (
                cairo.SVGSurface(path, width, height)
                if ext == "svg"
                else cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
            )
            cr = cairo.Context(surface)
            if name.startswith("wordmark"):
                logo(cr, name.endswith("dark"))
            else:
                kind = name.removeprefix("pio-")
                pio(
                    cr,
                    256,
                    287 if kind == "focus" else 261,
                    172 if kind == "alarm" else 200,
                    orbit=False,
                    kind=kind,
                    tilt=0 if kind == "alarm" else -0.11,
                )
            if ext == "png":
                surface.write_to_png(path)
            surface.finish()


def render(out):
    out.mkdir(exist_ok=True, parents=True)
    width, height = 1920, 1080
    for i, name in enumerate(("start-small", "find-your-focus", "keep-growing")):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        output = out / f"productime-{name}.mp4"
        with subprocess.Popen(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "bgra",
                "-s",
                "1920x1080",
                "-r",
                "60",
                "-i",
                "-",
                "-i",
                str(ROOT / "Assets/ui-water-drop.wav"),
                "-af",
                "adelay=600,apad",
                "-t",
                "3.35",
                "-c:v",
                "libx264",
                "-threads",
                "3",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                "17",
                "-movflags",
                "+faststart",
                str(output),
            ],
            stdin=subprocess.PIPE,
        ) as encoder:
            for frame in range(201):
                scene(
                    cairo.Context(surface),
                    width,
                    height,
                    i,
                    (frame - 180) / 20 if frame >= 180 else min(1, frame / 120),
                    closing=frame >= 180,
                )
                encoder.stdin.write(surface.get_data())
        if encoder.returncode:
            raise SystemExit(encoder.returncode)
        print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icons", action="store_true")
    parser.add_argument("--movies", type=Path)
    args = parser.parse_args()
    if args.icons:
        icons()
    if args.movies:
        render(args.movies)
