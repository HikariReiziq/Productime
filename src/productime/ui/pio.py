"""Original vector artwork shared by the app, launcher icons and offline previews."""

from math import cos, pi, sin, tau

import cairo

TAGLINE = "Make time productive."
MESSAGES = (
    "This moment will never come again.",
    "Today is another chance to begin.",
    "Your future starts with this hour.",
    "Take the chance while it's yours.",
    "What deserves your next hour?",
    "Small efforts today become tomorrow's progress.",
    "Time passes. Choose what matters.",
    "Give yourself time to grow.",
    "Make time for the life you want.",
    "You still have time. Start now.",
    "This could be your turning point.",
    "How will you spend today?",
    "Small steps. Big progress.",
    "One thing at a time.",
    "Your future starts today.",
)
BLUE = (0.14, 0.37, 0.98)
MINT = (0.41, 0.9, 0.78)
LIME = (0.75, 0.96, 0.25)
GOLD = (1, 0.75, 0.18)
NAVY = (0.04, 0.11, 0.28)


def ease(x):
    x = max(0, min(1, x))
    return x * x * (3 - 2 * x)


def oval(cr, x, y, rx, ry, color):
    cr.save()
    cr.translate(x, y)
    cr.scale(max(0.01, rx), max(0.01, ry))
    cr.arc(0, 0, 1, 0, tau)
    cr.restore()
    cr.set_source_rgba(*color)
    cr.fill()


def sparkle(cr, x, y, size):
    cr.save()
    cr.translate(x, y)
    cr.set_source_rgb(*GOLD)
    cr.move_to(0, -size)
    for _ in range(4):
        cr.curve_to(0.16 * size, -0.23 * size, 0.23 * size, -0.16 * size, size, 0)
        cr.rotate(pi / 2)
    cr.fill()
    cr.restore()


WHITE = (1, 1, 1)
RIM = (0.08, 0.24, 0.67)


def _line(cr, color, width, *points):
    cr.set_line_width(width)
    cr.set_source_rgb(*color)
    cr.move_to(*points[0])
    for point in points[1:]:
        cr.line_to(*point)
    cr.stroke()


def _face(cr, kind, blink, turn):
    alarm = kind == "alarm"
    if alarm:
        for side in (-1, 1):
            cr.save()
            cr.scale(side, 1)
            _line(cr, RIM, 21, (53, 60), (69, 94))
            _line(cr, RIM, 15, (47, -52), (77, -91))
            cr.translate(78, -92)
            cr.rotate(0.66)
            cr.arc(0, 0, 39, pi, tau)
            cr.set_source_rgb(*BLUE)
            cr.fill()
            _line(cr, BLUE, 10, (-34, 1), (34, 1))
            cr.restore()
        _line(cr, RIM, 12, (0, -99), (0, -114))
        _line(cr, GOLD, 21, (-12, -115), (12, -115))
    elif kind == "focus":
        _line(cr, RIM, 28, (0, -100), (0, -119))
        _line(cr, BLUE, 24, (-22, -121), (22, -121))
    oval(cr, 0, 4, 100, 100, RIM)
    body = cairo.RadialGradient(-43, -63, 4, -21, -27, 136)
    body.add_color_stop_rgb(0, 0.42, 0.81, 1)
    body.add_color_stop_rgb(0.52, 0.18, 0.55, 1)
    body.add_color_stop_rgb(1, 0.13, 0.30, 0.96)
    cr.set_source(body)
    cr.arc(0, 0, 100, 0, tau)
    cr.fill()
    if kind == "focus":
        cr.arc_negative(0, 0, 75, -pi / 2, -tau - 0.32)
        cr.set_source_rgb(*WHITE)
        cr.set_line_width(16)
        cr.stroke()
        oval(cr, 53, -53, 13, 13, LIME)
    else:
        if alarm:
            oval(cr, 0, 0, 82, 82, (0.97, 0.99, 1))
        else:
            for _ in range(4):
                _line(cr, WHITE, 9, (0, -74), (0, -66))
                cr.rotate(pi / 2)
        hand = BLUE if alarm else WHITE
        _line(cr, hand, 14, (-32, -31), (0, -8), (52 * cos(turn - 0.65), 52 * sin(turn - 0.65) - 8))
        oval(cr, 0, -8, 10, 10, hand)
    for eye in (-27, 27):
        oval(cr, eye, 0 if kind == "focus" else 30, 10, 20 - 18 * blink, NAVY)


def pio(cr, x, y, r, *, blink=0, tilt=-0.11, stretch=1, orbit=True, turn=0, star=1, kind="focus", hand=0):
    """Draw in local coordinates with a 100 unit radius."""
    cr.save()
    cr.translate(x, y)
    cr.scale(r / 100, r / 100)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    if orbit:
        cr.save()
        cr.rotate(-0.29)
        cr.set_source_rgba(0.33, 0.58, 1, 0.7)
        cr.save()
        cr.scale(156, 45)
        cr.arc(0, 0, 1, 0, tau)
        cr.restore()
        cr.set_line_width(2.4)
        cr.stroke()
        oval(cr, 156 * cos(turn), 45 * sin(turn), 11, 11, LIME)
        cr.restore()
        sparkle(cr, 110, -101, star * 22)
        cr.set_source_rgb(0.23, 0.53, 1)
        cr.set_line_width(8)
        cr.move_to(-90, -70)
        cr.line_to(-108, -83)
        cr.move_to(-70, -88)
        cr.line_to(-78, -108)
        cr.stroke()
    cr.rotate(tilt)
    cr.scale(1 / stretch, stretch)
    _face(cr, kind, blink, hand)
    cr.restore()


def banner(cr, w, h, dark):
    """A static illustration for the Target page. No frame callbacks at rest."""
    cr.set_source_rgb(*((0.1, 0.19, 0.36) if dark else (0.87, 0.92, 1)))
    cr.paint()
    radius = min(h * 0.29, w * 0.105)
    x = w - radius * 2.1
    for i, color in enumerate(((0.27, 0.54, 1, 0.18), (0.29, 0.59, 1, 0.24), (*MINT, 0.32))):
        oval(cr, w - h * (1.2 - i * 0.8), h * (1.6 - i * 0.11), h * 1.85, h, color)
    oval(cr, x, h * 0.87, radius * 0.77, radius * 0.095, (0.04, 0.2, 0.65, 0.17))
    pio(cr, x, h * 0.46, radius)


def _lettering(cr, text, size, y, color, bold=False, x=None):
    cr.select_font_face(
        "Adwaita Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL
    )
    cr.set_font_size(size)
    width = cr.text_extents(text).x_advance
    cr.move_to(-width / 2 if x is None else x, y)
    cr.set_source_rgba(*color)
    cr.show_text(text)
    return width


def wordmark(cr, dark, progress=1.0, alpha=1.0):
    """Centre the name on the origin, including the changing width of the penultimate letter."""
    ink = (0.95, 0.97, 1) if dark else NAVY
    blue = (0.59, 0.75, 1) if dark else (0.14, 0.38, 0.93)
    swap = ease((progress - 0.40) / 0.20)
    fade = ease((progress - 0.60) / 0.20)
    accent = tuple(a + (b - a) * fade for a, b in zip(ink, blue, strict=True))
    cr.select_font_face("Adwaita Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(49)
    stem, ti, v, m, end = (cr.text_extents(t).x_advance for t in ("Produc", "ti", "v", "m", "e"))
    changing = v + (m - v) * swap
    left = -(stem + ti + changing + end) / 2
    cr.move_to(left, 0)
    cr.set_source_rgba(*ink, alpha)
    cr.show_text("Produc")
    cr.set_source_rgba(*accent, alpha)
    cr.show_text("ti")
    x = left + stem + ti
    if swap < 1:
        _lettering(cr, "v", 49, -7 * swap, (*ink, alpha * (1 - swap)), True, x)
    if swap > 0:
        _lettering(cr, "m", 49, 7 * (1 - swap), (*accent, alpha * swap), True, x)
    _lettering(cr, "e", 49, 0, (*accent, alpha), True, x + changing)


def logo(cr, dark):
    cr.save()
    cr.translate(452, 107)
    cr.scale(1.45, 1.45)
    pio(cr, -213, 2, 46, orbit=False)
    wordmark(cr, dark)
    _lettering(cr, TAGLINE, 19, 34, (0.78, 0.84, 0.94) if dark else (0.25, 0.33, 0.45))
    cr.restore()


def scene(cr, w, h, variant, t, dark=False, closing=False, message=None):
    """t runs from zero to one over two seconds on entry, 350 ms on exit."""
    cr.save()
    cr.set_source_rgb(*((0.051, 0.079, 0.141) if dark else (0.953, 0.969, 1)))
    cr.paint()
    blue = (0.49, 0.69, 1) if dark else BLUE
    reveal = 1 - ease(t) if closing else ease(t * 3)
    size = min(w, h)
    oval(cr, 0, h + 0.15 * size, 0.40 * size * reveal, 0.42 * size * reveal, (*BLUE, 0.85))
    oval(cr, w, 0.0, 0.34 * size * reveal, 0.26 * size * reveal, (*blue, 0.13))
    cr.save()
    cr.translate(w - size * 0.11, size * 0.08)
    cr.rotate(0.66)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_width(0.022 * size)
    for i, c in enumerate((MINT, blue, LIME)):
        cr.set_source_rgba(*c, reveal)
        cr.move_to(i * size * 0.034, 0)
        cr.rel_line_to(0, size * (0.065 - i * 0.013))
        cr.stroke()
    cr.restore()
    cr.translate(w / 2, h / 2)
    scale = min(w / 595, h / 620)
    cr.scale(scale, scale)
    progress = 1 if closing else t
    entry = ease(progress / 0.48)
    x, y, stretch, tilt = 0, 0, 1, -0.11
    if closing:
        stretch = 1 + 0.09 * sin(t * tau)
        if variant == 0:
            y = 148 * ease(t) - 28 * sin(pi * t)
            tilt += 0.32 * t
        elif variant == 1:
            tilt -= 1.25 * ease(t)
            entry += ease(t)
            for i, color in enumerate((blue, MINT, LIME, GOLD)):
                angle = i * pi / 2 + pi * t
                radius = 110 * (1 - ease(t))
                oval(cr, radius * cos(angle), -50 + radius * sin(angle), 8, 8, (*color, sin(pi * t)))
        else:
            x = 135 * ease(t)
            y = -130 * ease(t) - 38 * sin(pi * t)
            sparkle(cr, -44, -85, 24 * sin(pi * t))
            sparkle(cr, 11, -20, 13 * sin(pi * t))
    elif variant == 0:
        y = -155 * (1 - entry) + 36 * sin(3 * pi * entry) * (1 - entry)
        stretch += 0.1 * sin(4 * pi * entry)
        for i, c in enumerate((MINT, blue, GOLD)):
            a = i * tau / 3 + entry
            oval(cr, cos(a) * 206 * (1 - entry), -49 + sin(a) * 162 * (1 - entry), 15, 15, (*c, 1 - entry))
    elif variant == 1:
        tilt += 0.7 * (entry - 1)
        for i, c in enumerate((blue, MINT, LIME, GOLD)):
            a = i * pi / 2 + tau * entry
            cr.arc(0, -50, 210 - 130 * entry, a, a + 0.85)
            cr.set_source_rgba(*c, 1 - entry)
            cr.set_line_width(12)
            cr.stroke()
    else:
        x = -175 * (1 - entry)
        y = 94 * (1 - entry) - 42 * abs(sin(entry * 2 * pi))
        stretch += 0.06 * sin(4 * pi * entry)
        for i in range(3):
            cr.set_source_rgba(*blue, 0.5 * (1 - entry))
            cr.rectangle(i * 86 - 214, 120 - i * 45, 79, 13)
            cr.fill()
    blink = max(0, 1 - abs(progress - 0.69) / 0.041) if not closing else ease(t * 3)
    oval(cr, x, 52, 53 * reveal, 6, (0.08, 0.27, 0.7, 0.14 * reveal))
    pop = 1 + 0.2 * sin(progress * 4 * pi) * (1 - progress)
    radius = 79 * pop * (1 - ease(t)) if closing else 79 * pop * ease(progress / 0.23)
    if radius > 0.1:
        pio(
            cr,
            x,
            -50 + y,
            radius,
            blink=blink,
            tilt=tilt,
            stretch=stretch,
            turn=tau * entry,
            star=1 + 0.55 * sin(pi * ease((progress - 0.45) / 0.37)),
        )
    alpha = reveal if closing else ease((t - 0.16) / 0.14)
    cr.translate(0, 110 + 12 * (1 - alpha))
    wordmark(cr, dark, progress, alpha)
    alpha = reveal if closing else ease(t / 0.12)
    subtitle = (0.78, 0.84, 0.94) if dark else (0.25, 0.33, 0.45)
    _lettering(cr, message or MESSAGES[variant], 20, 46, (*subtitle, alpha))
    cr.restore()
