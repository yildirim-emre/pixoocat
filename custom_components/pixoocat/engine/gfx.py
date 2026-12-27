"""Tiny pixel canvas, bitmap fonts and PNG/APNG writers. Standard library only."""

from __future__ import annotations

import base64
import struct
import zlib

BLACK = (0, 0, 0)


def _glyphs(spec):
    """Parse 'A: row row row' lines into {char: [rows]}."""
    out = {}
    for line in spec.strip().splitlines():
        ch, rows = line.strip().split(" ", 1)
        out[ch] = rows.split()
    return out


# 5x7 font. Narrow glyphs ('.', ',', ':', '!') keep money strings compact.
FONT5 = _glyphs("""
0 .###. #...# #...# #...# #...# #...# .###.
1 ..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.
2 .###. #...# ....# ...#. ..#.. .#... #####
3 ####. ....# ....# .###. ....# ....# ####.
4 ...#. ..##. .#.#. #..#. ##### ...#. ...#.
5 ##### #.... ####. ....# ....# #...# .###.
6 ..##. .#... #.... ####. #...# #...# .###.
7 ##### ....# ...#. ..#.. .#... .#... .#...
8 .###. #...# #...# .###. #...# #...# .###.
9 .###. #...# #...# .#### ....# ...#. .##..
A .###. #...# #...# ##### #...# #...# #...#
B ####. #...# #...# ####. #...# #...# ####.
C .###. #...# #.... #.... #.... #...# .###.
D ####. #...# #...# #...# #...# #...# ####.
E ##### #.... #.... ####. #.... #.... #####
F ##### #.... #.... ####. #.... #.... #....
G .###. #...# #.... #.### #...# #...# .###.
H #...# #...# #...# ##### #...# #...# #...#
I ### .#. .#. .#. .#. .#. ###
J ..### ...#. ...#. ...#. ...#. #..#. .##..
K #...# #..#. #.#.. ##... #.#.. #..#. #...#
L #.... #.... #.... #.... #.... #.... #####
M #...# ##.## #.#.# #.#.# #...# #...# #...#
N #...# ##..# #.#.# #..## #...# #...# #...#
O .###. #...# #...# #...# #...# #...# .###.
P ####. #...# #...# ####. #.... #.... #....
Q .###. #...# #...# #...# #.#.# #..#. .##.#
R ####. #...# #...# ####. #.#.. #..#. #...#
S .#### #.... #.... .###. ....# ....# ####.
T ##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..
U #...# #...# #...# #...# #...# #...# .###.
V #...# #...# #...# #...# #...# .#.#. ..#..
W #...# #...# #...# #.#.# #.#.# ##.## #...#
X #...# #...# .#.#. ..#.. .#.#. #...# #...#
Y #...# #...# .#.#. ..#.. ..#.. ..#.. ..#..
Z ##### ....# ...#. ..#.. .#... #.... #####
$ ..#.. .#### #.#.. .###. ..#.# ####. ..#..
€ ..##. .#..# ###.. .#... ###.. .#..# ..##.
£ ..##. .#..# .#... ###.. .#... .#... #####
₺ .#... .#.#. .##.. .#.#. .##.# .#..# .###.
+ ..... ..#.. ..#.. ##### ..#.. ..#.. .....
- .... .... .... #### .... .... ....
. . . . . . . #
, .. .. .. .. .. .# #.
: . . # . # . .
! # # # # # . #
% ##..# ##.#. ...#. ..#.. .#... .#.## #..##
/ ....# ...#. ...#. ..#.. .#... .#... #....
""")
FONT5[" "] = ["..."] * 7

# 3x5 font for labels.
FONT3 = _glyphs("""
0 ### #.# #.# #.# ###
1 .#. ##. .#. .#. ###
2 ### ..# ### #.. ###
3 ### ..# .## ..# ###
4 #.# #.# ### ..# ..#
5 ### #.. ### ..# ###
6 ### #.. ### #.# ###
7 ### ..# ..# .#. .#.
8 ### #.# ### #.# ###
9 ### #.# ### ..# ###
A .#. #.# ### #.# #.#
B ##. #.# ##. #.# ##.
C .## #.. #.. #.. .##
D ##. #.# #.# #.# ##.
E ### #.. ##. #.. ###
F ### #.. ##. #.. #..
G .## #.. #.# #.# .##
H #.# #.# ### #.# #.#
I ### .#. .#. .#. ###
J ..# ..# ..# #.# .#.
K #.# #.# ##. #.# #.#
L #.. #.. #.. #.. ###
M #.# ### ### #.# #.#
N ##. #.# #.# #.# #.#
O .#. #.# #.# #.# .#.
P ##. #.# ##. #.. #..
Q .#. #.# #.# ### .##
R ##. #.# ##. #.# #.#
S .## #.. .#. ..# ##.
T ### .#. .#. .#. .#.
U #.# #.# #.# #.# ###
V #.# #.# #.# #.# .#.
W #.# #.# ### ### #.#
X #.# #.# .#. #.# #.#
Y #.# #.# .#. .#. .#.
Z ### ..# .#. #.. ###
. . . . . #
: . # . # .
- ... ... ### ... ...
+ ... .#. ### .#. ...
/ ..# ..# .#. #.. #..
! # # # . #
_ ... ... ... ... ###
""")
FONT3[" "] = [".."] * 5


def glyph(font, ch):
    return font.get(ch) or font.get(ch.upper()) or font[" "]


def text_width(s, font=FONT5, scale=1, spacing=1):
    if not s:
        return 0
    return sum(len(glyph(font, c)[0]) * scale for c in s) + spacing * scale * (len(s) - 1)


class Canvas:
    def __init__(self, w=64, h=64, bg=BLACK):
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))

    def copy(self):
        c = Canvas.__new__(Canvas)
        c.w, c.h, c.px = self.w, self.h, bytearray(self.px)
        return c

    def set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(color)

    def rect(self, x, y, w, h, color):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, color)

    def sprite(self, rows, palette, x, y, scale=1):
        """Draw rows of palette characters; '.' and unknown characters are transparent."""
        for ry, row in enumerate(rows):
            for rx, ch in enumerate(row):
                color = palette.get(ch)
                if color is not None:
                    self.rect(x + rx * scale, y + ry * scale, scale, scale, color)

    def text(self, s, x, y, color, font=FONT5, scale=1, spacing=1):
        """Draw text with its top-left corner at (x, y); returns the x after the last glyph."""
        for ch in s:
            rows = glyph(font, ch)
            self.sprite(rows, {"#": color}, x, y, scale)
            x += (len(rows[0]) + spacing) * scale
        return x

    def text_right(self, s, right, y, color, font=FONT5, scale=1, spacing=1):
        self.text(s, right - text_width(s, font, scale, spacing) + 1, y, color, font, scale, spacing)

    def text_center(self, s, y, color, font=FONT5, scale=1, spacing=1):
        self.text(s, (self.w - text_width(s, font, scale, spacing)) // 2, y, color, font, scale, spacing)

    def b64(self):
        """Row-major RGB888 as base64: the format Draw/SendHttpGif expects."""
        return base64.b64encode(bytes(self.px)).decode("ascii")


# ---- PNG / APNG output, used for previews only -------------------------------------------

def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def _scaled_rows(canvas, scale):
    raw = bytearray()
    for y in range(canvas.h):
        row = bytearray()
        for x in range(canvas.w):
            i = (y * canvas.w + x) * 3
            row += canvas.px[i:i + 3] * scale
        raw += (b"\x00" + row) * scale
    return zlib.compress(bytes(raw), 9)


def write_png(path, canvas, scale=8):
    w, h = canvas.w * scale, canvas.h * scale
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(_chunk(b"IDAT", _scaled_rows(canvas, scale)))
        f.write(_chunk(b"IEND", b""))


def write_apng(path, frames, delay_ms, scale=8):
    """Animated PNG: plays in browsers and Quick Look."""
    w, h = frames[0].w * scale, frames[0].h * scale
    seq = 0
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(_chunk(b"acTL", struct.pack(">II", len(frames), 0)))
        for n, frame in enumerate(frames):
            f.write(_chunk(b"fcTL", struct.pack(">IIIIIHHBB", seq, w, h, 0, 0, delay_ms, 1000, 0, 0)))
            seq += 1
            data = _scaled_rows(frame, scale)
            if n == 0:
                f.write(_chunk(b"IDAT", data))
            else:
                f.write(_chunk(b"fdAT", struct.pack(">I", seq) + data))
                seq += 1
        f.write(_chunk(b"IEND", b""))


def contact_sheet(frames, cols=4, gap=2, bg=(40, 40, 40)):
    """Lay frames out on one canvas so a whole animation can be checked at a glance."""
    rows = (len(frames) + cols - 1) // cols
    fw, fh = frames[0].w, frames[0].h
    sheet = Canvas(cols * (fw + gap) + gap, rows * (fh + gap) + gap, bg)
    for n, frame in enumerate(frames):
        ox, oy = gap + (n % cols) * (fw + gap), gap + (n // cols) * (fh + gap)
        for y in range(fh):
            i = y * fw * 3
            j = ((oy + y) * sheet.w + ox) * 3
            sheet.px[j:j + fw * 3] = frame.px[i:i + fw * 3]
    return sheet
