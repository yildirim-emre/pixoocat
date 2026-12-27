"""Compose the 64x64 frames: the everyday watchface and the sale celebration."""

from __future__ import annotations

import colorsys
import time
from dataclasses import dataclass, field

from .art import CAT_PALETTE, COIN_PALETTE, COINS, cat_rows
from .flags import draw_flag
from .gfx import FONT3, FONT5, Canvas, text_width

WHITE = (255, 255, 255)
DIM = (110, 130, 170)
GREEN = (90, 240, 120)
CYAN = (90, 210, 255)
GOLD = (255, 205, 60)
PINK = (255, 130, 190)
RED = (255, 50, 50)

SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "TRY": "₺", "AUD": "$", "CAD": "$", "NZD": "$",
           "MXN": "$", "SGD": "$", "HKD": "$"}

SALE_FRAME_MS = 150


@dataclass
class Stats:
    today: float | None = None      # revenue today (UTC day)
    mrr: float | None = None
    rev28: float | None = None      # revenue, last 28 days
    subs: float | None = None       # active subscriptions
    trials: float | None = None     # active trials
    users: float | None = None      # active users
    currency: str = "USD"
    stale: bool = False             # last refresh failed or is old

    def key(self):
        return (self.today, self.mrr, self.rev28, self.subs, self.trials, self.users, self.currency, self.stale)


@dataclass
class Sale:
    amount: float | None = None     # None for a free trial start
    title: str = "NEW SALE!"
    product: str = ""
    country: str = ""               # ISO code, known only for webhook sales
    app: str = ""                   # which app sold, set only when several RevenueCat projects are shown
    currency: str = "USD"
    at: float = field(default_factory=time.time)


# ---- themes -------------------------------------------------------------------------------

# name: (top colour, bottom colour, label colour). Text gets a drop shadow on coloured themes.
THEMES = {
    "dark":   ((0, 0, 0), (0, 0, 0), DIM),
    "ocean":  ((0, 20, 70), (0, 70, 90), (160, 215, 235)),
    "sunset": ((60, 10, 80), (150, 55, 20), (255, 200, 170)),
    # On the LED panel blue outshines red: with less red than this, grape reads as dark blue.
    "grape":  ((105, 0, 105), (40, 0, 45), (225, 175, 255)),
    "forest": ((0, 45, 35), (10, 80, 30), (180, 235, 170)),
}
_SKY = [      # (from hour, top, bottom, label, stars)
    (0,  (2, 4, 30), (12, 12, 62), (150, 165, 220), True),
    (5,  (35, 20, 85), (150, 75, 60), (255, 210, 190), False),
    (8,  (10, 55, 135), (35, 105, 165), (200, 230, 255), False),
    (17, (45, 15, 95), (160, 60, 25), (255, 205, 175), False),
    (21, (2, 4, 30), (12, 12, 62), (150, 165, 220), True),
]
_STARS = [(2, 3), (60, 2), (3, 13), (61, 11), (1, 20), (62, 20), (30, 21), (44, 5), (27, 30)]   # clear of the clock digits


def theme_names():
    return sorted(THEMES) + ["night", "sky"]


class Theme:
    def __init__(self, name, hour=12):
        stars = False
        if name == "night":                         # the sky theme's starry night, at any hour
            _, top, bottom, label, stars = _SKY[0]
        elif name == "sky":
            _, top, bottom, label, stars = [row for row in _SKY if row[0] <= hour][-1]
        else:
            top, bottom, label = THEMES.get(name, THEMES["dark"])
        self.top, self.bottom, self.label, self.stars = top, bottom, label, stars
        self.flat = top == bottom == (0, 0, 0)

    def background(self):
        c = Canvas()
        if self.flat:
            return c
        for y in range(64):
            color = tuple(round(a + (b - a) * y / 63) for a, b in zip(self.top, self.bottom))
            c.rect(0, y, 64, 1, color)
        if self.stars:
            for n, (x, y) in enumerate(_STARS):
                c.set(x, y, (255, 255, 230) if n % 3 else (150, 160, 200))
        return c

    def shadow_at(self, y):
        """A darker shade of the background at row y, for text drop shadows."""
        return tuple(round((a + (b - a) * y / 63) * 0.35) for a, b in zip(self.top, self.bottom))


class Painter:
    """Draws text on a canvas, adding a drop shadow when the theme has a coloured background."""

    def __init__(self, canvas, theme):
        self.c, self.theme = canvas, theme

    def text(self, s, x, y, color, font=FONT5, scale=1, spacing=1):
        if not self.theme.flat:
            self.c.text(s, x + 1, y + 1, self.theme.shadow_at(y), font, scale, spacing)
        return self.c.text(s, x, y, color, font, scale, spacing)

    def right(self, s, right, y, color, font=FONT5, scale=1):
        return self.text(s, right - text_width(s, font, scale) + 1, y, color, font, scale)

    def center(self, s, y, color, font=FONT5, scale=1):
        return self.text(s, (64 - text_width(s, font, scale)) // 2, y, color, font, scale)

    def rect(self, x, y, w, h, color):
        if not self.theme.flat:
            self.c.rect(x + 1, y + 1, w, h, self.theme.shadow_at(y))
        self.c.rect(x, y, w, h, color)


# ---- number formatting --------------------------------------------------------------------

def _money_forms(value):
    """Ways to write a money value, most precise first."""
    if value < 1000:
        return [f"{value:,.2f}", f"{value:,.0f}"]
    if value < 1e6:
        return [f"{value:,.0f}", f"{value / 1e3:.1f}K", f"{value / 1e3:.0f}K"]
    return [f"{value:,.0f}", f"{value / 1e6:.2f}M", f"{value / 1e6:.1f}M", f"{value / 1e6:.0f}M"]


def _count_forms(value):
    return [f"{value:,.0f}", f"{value / 1e3:.1f}K", f"{value / 1e3:.0f}K"]


def money(value, currency, max_width, font=FONT5, scale=1, plus=False):
    """Format a money value in the most precise form that fits max_width pixels."""
    if value is None:
        return "--"
    sym = ("+" if plus else "") + SYMBOLS.get(currency, "")
    forms = _money_forms(value)
    for form in forms:
        if text_width(sym + form, font, scale) <= max_width:
            return sym + form
    return sym + forms[-1]


def count(value, max_width=26):
    if value is None:
        return "--"
    forms = _count_forms(value)
    for form in forms:
        if text_width(form) <= max_width:
            return form
    return forms[-1]


def pixoo_width(text):
    """Roughly how many pixels wide the Pixoo draws `text` in its font 2.

    Measured from a photo of hardware 96 on 2026-12-26: digits, letters and $ are 5 wide plus a
    1 px gap; comma, period and colon take about 3. Other fonts differ.
    """
    return sum(3 if ch in ",.:" else 6 for ch in text) - 1


def _fit_pixoo(forms, max_width, prefix=""):
    """The most precise form the Pixoo can draw within max_width pixels (wider text would scroll)."""
    for form in forms:
        if pixoo_width(prefix + form) <= max_width:
            return prefix + form
    return prefix + forms[-1]


def ago(seconds):
    if seconds < 3600:
        return f"{max(1, int(seconds // 60))}M AGO"
    if seconds < 86400:
        return f"{int(seconds // 3600)}H AGO"
    return f"{int(seconds // 86400)}D AGO"


# ---- the everyday face --------------------------------------------------------------------
#
#   y 0-4    date
#   y 6-19   clock
#   y 22-28  TODAY
#   y 30-63  2x cat on the left; on the right two slots (28 days, active users):
#            upper slot (x 29-62): label y 32, value y 39    lower slot (x 37-62): label y 49, value y 56

CAT_X, CAT_Y = 1, 30
UPPER_W, LOWER_W = 34, 26


def _pages(stats, last_sale, now_ts):
    """What goes next to the cat. Always 28-day revenue with active users (subscriptions when
    RevenueCat gives no user count); a second page with the last sale when one is passed in."""
    lower = ("USERS", count(stats.users), WHITE) if stats.users is not None else ("SUBS", count(stats.subs), WHITE)
    pages = [(("28 DAYS", money(stats.rev28, stats.currency, UPPER_W), GOLD), lower)]
    if last_sale and last_sale.amount is not None:
        amount = money(last_sale.amount, last_sale.currency, UPPER_W, plus=True)
        plain = money(last_sale.amount, last_sale.currency, UPPER_W)
        if len(plain) >= len(amount):               # the plus sign cost a digit: keep the precision
            amount = plain
        pages.append((("LAST SALE", amount, GREEN), ("flag", last_sale.country, ago(now_ts - last_sale.at))))
    return pages


def _draw_page(c, theme, page):
    p = Painter(c, theme)
    (label1, value1, color1), lower = page
    p.right(label1, 62, 32, theme.label, FONT3)
    p.right(value1, 62, 39, color1)
    if lower[0] == "flag":
        _, country, age = lower
        country = (country or "").upper()[:2]
        p.right(age, 62, 48, theme.label, FONT3)
        if country and draw_flag(c, country, 38, 55):
            p.right(country, 62, 56, WHITE)
        elif country:
            p.right(country, 62, 56, WHITE)
    else:
        label2, value2, color2 = lower
        p.right(label2, 62, 49, theme.label, FONT3)
        p.right(value2, 62, 56, color2)


# The cat's pose for each successive still picture: (tail position, eyes).
POSES = [(0, "open"), (1, "open"), (2, "open"), (3, "left"), (2, "open"), (1, "happy"),
         (0, "open"), (2, "left"), (3, "open"), (1, "open")]


def page_count(last_sale):
    return 2 if last_sale and last_sale.amount is not None else 1


def render_still(now, stats, hour24=True, theme="dark", last_sale=None, page=0, tail=0, eyes="open"):
    """One still picture of the everyday face: clock, numbers, one stats page, the cat in one pose."""
    th = Theme(theme, now.hour)
    c = th.background()
    p = Painter(c, th)
    p.center(now.strftime("%a %d %b").upper(), 0, th.label, FONT3)
    if stats.stale:
        c.rect(62, 0, 2, 2, RED)

    hhmm = now.strftime("%H%M") if hour24 else now.strftime("%I%M")
    x = 7                                       # 2x scaled 5x7 digits: 10 px wide, 14 px tall
    for n, digit in enumerate(hhmm):
        p.text(digit, x, 6, WHITE, FONT5, scale=2, spacing=0)
        x += 12 if n != 1 else 16
    p.rect(31, 10, 2, 2, WHITE)
    p.rect(31, 14, 2, 2, WHITE)

    end = p.text("TODAY", 1, 23, th.label, FONT3)
    p.right(money(stats.today, stats.currency, 62 - end - 1), 62, 22, GREEN)

    pages = _pages(stats, last_sale, now.timestamp())
    _draw_page(c, th, pages[page % len(pages)])
    c.sprite(cat_rows(eyes, tail), CAT_PALETTE, CAT_X, CAT_Y, scale=2)
    return c


def render_minute(now, stats, hour24=True, theme="dark", last_sale=None, asleep=False):
    """The still picture for this minute: the cat's pose and the stats page advance each minute."""
    step = int(now.timestamp() // 60)
    tail, eyes = (0, "blink") if asleep else POSES[step % len(POSES)]
    return render_still(now, stats, hour24, theme, last_sale, step % page_count(last_sale), tail, eyes)


def render_face(now, stats, hour24=True, theme="dark", last_sale=None, page=0):
    """Return (frames, frame_ms): a short looping tail swish for one stats page.

    Used by TRANSPORT=frames, where the Pixoo shows a loading screen while the frames upload.
    """
    return [render_still(now, stats, hour24, theme, last_sale, page, tail) for tail in (0, 1, 2, 1)], 300


# ---- the animated face: the cat loops, the Pixoo draws the clock and the numbers -----------
#
# TRANSPORT=animated. The picture holds everything that rarely changes (background, date, labels,
# the cat's loop) and is uploaded once. The clock and the three numbers are lines of text the
# Pixoo draws on top in its own fonts, so changing them needs no upload and shows no loading
# screen. Every picture here has at least two frames: see Pixoo.push for why.

@dataclass(frozen=True)
class TextLine:
    """One line of Pixoo-drawn text: a 16 px high area `width` wide at x, y."""
    slot: int
    text: str
    x: int
    y: int
    width: int
    font: int
    color: str          # "#RRGGBB"
    align: int = 1      # 1 left, 2 centre, 3 right


# Where the Pixoo draws each line: (x, y, width of the text area, widest text in pixels).
# In font 2 the glyphs are about 9 rows tall and start 4 rows below y (measured from a photo), so
# a line at y covers rows y+4 .. y+12. The areas are transparent and may overlap the picture.
#
#   rows 0-4    date (in the picture)
#   rows 7-15   clock
#   rows 19-27  TODAY value, its label in the picture at rows 21-25
#   rows 30-63  2x cat on the left; on the right:
#               28 DAYS label rows 30-34, value rows 37-45; USERS label rows 47-51, value rows 54-62
GLYPH_TOP = 4
CLOCK_AT = (0, 3, 64, 64)
TODAY_AT = (16, 15, 47, 40)
UPPER_AT = (16, 33, 47, 35)
LOWER_AT = (16, 50, 47, 26)
TODAY_LABEL_Y, UPPER_LABEL_Y, LOWER_LABEL_Y = 21, 30, 47

CAT_LOOP = [(0, "open"), (1, "open"), (2, "open"), (3, "blink"), (2, "open"), (1, "open")]
CAT_LOOP_MS = 400
SLEEP_MS = 1200


def _hex(color):
    return "#%02X%02X%02X" % tuple(color)


def _lower_label(stats):
    return "USERS" if stats.users is not None else "SUBS"


def background_key(now, stats, theme, asleep):
    """Changes whenever the uploaded picture has to change."""
    return (theme, now.hour if theme == "sky" else None, now.date(), asleep, _lower_label(stats), stats.stale)


def render_animated(now, stats, theme="dark", asleep=False):
    """Return (frames, frame_ms): the looping picture under the Pixoo-drawn text."""
    th = Theme(theme, now.hour)
    poses = [(0, "blink"), (0, "blink")] if asleep else CAT_LOOP
    frames = []
    for n, (tail, eyes) in enumerate(poses):
        c = th.background()
        p = Painter(c, th)
        p.center(now.strftime("%a %d %b").upper(), 0, th.label, FONT3)
        if stats.stale:
            c.rect(62, 0, 2, 2, RED)
        p.text("TODAY", 1, TODAY_LABEL_Y, th.label, FONT3)
        p.right("28 DAYS", 62, UPPER_LABEL_Y, th.label, FONT3)
        p.right(_lower_label(stats), 62, LOWER_LABEL_Y, th.label, FONT3)
        c.sprite(cat_rows(eyes, tail), CAT_PALETTE, CAT_X, CAT_Y, scale=2)
        if asleep:                                  # a Z drifting up between the sleeping cat's ears
            p.text("Z", 10 + 3 * n, 30 - n, th.label, FONT3)
        frames.append(c)
    return frames, SLEEP_MS if asleep else CAT_LOOP_MS


def face_texts(now, stats, hour24=True, clock_font=2, value_font=2):
    """The lines the Pixoo draws over render_animated's picture."""
    sym = SYMBOLS.get(stats.currency, "")

    def cash(value, max_width):
        return "--" if value is None else _fit_pixoo(_money_forms(value), max_width, sym)

    lower = stats.users if stats.users is not None else stats.subs
    clock = now.strftime("%H:%M") if hour24 else now.strftime("%I:%M").lstrip("0")
    lines = [
        (clock, CLOCK_AT, clock_font, WHITE, 2),
        (cash(stats.today, TODAY_AT[3]), TODAY_AT, value_font, GREEN, 3),
        (cash(stats.rev28, UPPER_AT[3]), UPPER_AT, value_font, GOLD, 3),
        ("--" if lower is None else _fit_pixoo(_count_forms(lower), LOWER_AT[3]), LOWER_AT, value_font, WHITE, 3),
    ]
    return [TextLine(slot, text, at[0], at[1], at[2], font, _hex(color), align)
            for slot, (text, at, font, color, align) in enumerate(lines, 1)]


def simulate_texts(frames, lines):
    """Preview only: draw the Pixoo's text with this project's 5x7 font as a rough stand-in."""
    out = []
    for frame in frames:
        c = Canvas()
        c.px[:] = frame.px
        for line in lines:
            width = text_width(line.text)
            x = {1: line.x, 2: line.x + (line.width - width) // 2, 3: line.x + line.width - width}[line.align]
            c.text(line.text, x, line.y + GLYPH_TOP + 1, tuple(int(line.color[i:i + 2], 16) for i in (1, 3, 5)))
        out.append(c)
    return out


# ---- the sale celebration -----------------------------------------------------------------

def _rainbow(t):
    r, g, b = colorsys.hsv_to_rgb(t % 1.0, 0.75, 1.0)
    return (int(r * 255), int(g * 255), int(b * 255))


# (x, start_y, pixels per frame, spin offset): speeds divide 64 so the 8-frame loop is seamless.
_COIN_TRACKS = [(1, 30, 8, 0), (9, 58, 8, 2), (30, 12, 8, 3), (50, 44, 8, 1), (58, 26, 8, 3),
                (4, 0, 16, 1), (55, 8, 16, 2)]


def render_sale(sale):
    """Return (frames, frame_ms): bouncing 2x cat, raining coins, the amount, and the buyer's flag."""
    bounce = [0, 3, 5, 6, 5, 3, 0, 0]
    country = (sale.country or "").upper()[:2]
    frames = []
    for n in range(8):
        c = Canvas()
        for x, y0, speed, spin in _COIN_TRACKS:
            y = (y0 + speed * n) % 64 + 22          # coins stay below the text
            if y < 64:
                c.sprite(COINS[(n + spin) % 4], COIN_PALETTE, x, y)
        hop = bounce[n]
        c.sprite(cat_rows("happy", 3 if hop else 2), CAT_PALETTE, 2 if country else 14, 30 - hop, scale=2)

        if country:                                 # right-hand panel: flag and country code
            c.rect(36, 27, 28, 37, (0, 0, 0))
            if draw_flag(c, country, 38, 30, scale=2):
                c.text(country, 50 - text_width(country) // 2, 51, WHITE)
            else:
                c.text(country, 50 - text_width(country, scale=2) // 2, 36, WHITE, scale=2)

        detail = sale.app or sale.product           # with several apps, which one matters more than what
        if detail and n >= 4:                       # second half of the loop: what was bought
            c.text_center(detail[:16], 2, _rainbow(n / 8), FONT3)
        else:
            c.text_center(sale.title[:10], 1, _rainbow(n / 8), FONT5)
        if sale.amount is not None:
            amount = money(sale.amount, sale.currency, 64, plus=True)
            if text_width(amount, FONT5, 2) > 64:                       # drop the plus to stay big
                amount = money(sale.amount, sale.currency, 64)
            scale = 2 if text_width(amount, FONT5, 2) <= 64 else 1
            c.text_center(amount, 10 if scale == 2 else 13, GREEN if n % 4 < 3 else WHITE, FONT5, scale)
        elif sale.product:
            c.text_center(sale.product[:16], 14, GREEN, FONT3)
        frames.append(c)
    return frames, SALE_FRAME_MS
