"""Pixel art: an original orange tabby and a coin."""

from __future__ import annotations

CAT_PALETTE = {
    "O": (255, 150, 40),    # fur
    "S": (200, 95, 15),     # stripes
    "W": (255, 236, 205),   # cream muzzle, belly, paws
    "P": (255, 120, 150),   # ears and nose
    "G": (120, 230, 90),    # eyes
    "K": (10, 20, 10),      # pupils
}

CAT_W, CAT_H = 18, 17

# Head 13 wide, body below; the tail is drawn separately so it can swish.
_HEAD = [
    ".O.........O.",
    "OOO.......OOO",
    "OPOO.....OOPO",
    "OOOOSOSOSOOOO",
    "OOOOSOSOSOOOO",
    "OOOOOOOOOOOOO",
    "{eyes1}",
    "{eyes2}",
    "OOOOOWPWOOOOO",
    ".OOOO{mouth}OOOO.",
]
_BODY = [
    "..OOOOOOOOO..",
    ".OOSOWWWOSOO.",
    ".OOOWWWWWOOO.",
    ".OSOWWWWWOSO.",
    ".OOOWWWWWOOO.",
    ".OOOOWWWOOOO.",
    ".WWWOOOOOWWW.",
]

_EYES = {
    "open":  ("OOGKOOOOOGKOO", "OOGKOOOOOGKOO"),
    "left":  ("OOKGOOOOOKGOO", "OOKGOOOOOKGOO"),
    "blink": ("OOOOOOOOOOOOO", "OSSSOOOOOSSSO"),
    "happy": ("OOKKOOOOOKKOO", "OKOOKOOOKOOKO"),   # ^ ^
}

# Tail pixels relative to the cat origin, from the base to the tip (last one is darker).
_TAILS = [
    [(12, 15), (13, 15), (14, 16), (15, 16), (16, 16), (17, 15)],
    [(12, 15), (13, 15), (14, 15), (15, 14), (16, 13), (16, 12)],
    [(12, 15), (13, 15), (14, 14), (15, 13), (15, 12), (15, 11)],
    [(12, 15), (13, 14), (14, 13), (14, 12), (14, 11), (13, 10)],
]


def cat_rows(eyes="open", tail=0):
    """Return the cat as CAT_H rows of CAT_W palette characters."""
    e1, e2 = _EYES[eyes]
    mouth = "WPW" if eyes == "happy" else "WWW"      # tongue out when happy
    rows = [r.format(eyes1=e1, eyes2=e2, mouth=mouth) for r in _HEAD] + _BODY
    grid = [list(r.ljust(CAT_W, ".")) for r in rows]
    pts = _TAILS[tail]
    for n, (x, y) in enumerate(pts):
        grid[y][x] = "S" if n >= len(pts) - 2 else "O"
        if y + 1 < CAT_H and grid[y + 1][x] == "." and n < len(pts) - 1:
            grid[y + 1][x] = "O"            # thicken the tail
    return ["".join(r) for r in grid]


COIN_PALETTE = {
    "Y": (255, 205, 40),
    "L": (255, 245, 170),
    "D": (190, 130, 10),
}

# Four phases of a spinning coin.
COINS = [
    [".YYY.", "YLYYD", "YLYYD", "YYYYD", ".YDD."],
    ["..Y..", ".YLD.", ".YLD.", ".YYD.", "..D.."],
    ["..Y..", "..Y..", "..L..", "..D..", "..D.."],
    ["..Y..", ".YLD.", ".YLD.", ".YYD.", "..D.."],
]
