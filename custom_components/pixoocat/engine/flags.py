"""Tiny 12x8 pixel flags for the countries most sales come from. Unknown codes return None."""

from __future__ import annotations

W, H = 12, 8

K, WH = (0, 0, 0), (255, 255, 255)
R, B, G, Y = (215, 30, 40), (0, 60, 165), (0, 140, 70), (255, 205, 0)
O, LB, NAVY = (255, 140, 40), (110, 175, 230), (0, 30, 110)

# Horizontal stripes, top to bottom: (colour, weight).
_H = {
    "DE": [(K, 1), (R, 1), (Y, 1)], "NL": [(R, 1), (WH, 1), (B, 1)], "RU": [(WH, 1), (B, 1), (R, 1)],
    "AT": [(R, 1), (WH, 1), (R, 1)], "HU": [(R, 1), (WH, 1), (G, 1)], "BG": [(WH, 1), (G, 1), (R, 1)],
    "LT": [(Y, 1), (G, 1), (R, 1)], "EE": [(LB, 1), (K, 1), (WH, 1)], "LU": [(R, 1), (WH, 1), (LB, 1)],
    "ES": [(R, 1), (Y, 2), (R, 1)], "CO": [(Y, 2), (B, 1), (R, 1)], "AR": [(LB, 1), (WH, 1), (LB, 1)],
    "IN": [(O, 1), (WH, 1), (G, 1)], "EG": [(R, 1), (WH, 1), (K, 1)], "PL": [(WH, 1), (R, 1)],
    "UA": [(B, 1), (Y, 1)], "ID": [(R, 1), (WH, 1)], "MC": [(R, 1), (WH, 1)],
    "TH": [(R, 1), (WH, 1), (NAVY, 2), (WH, 1), (R, 1)], "LV": [(R, 3), (WH, 2), (R, 3)],
    "HR": [(R, 1), (WH, 1), (B, 1)], "RS": [(R, 1), (B, 1), (WH, 1)], "SK": [(WH, 1), (B, 1), (R, 1)],
    "SI": [(WH, 1), (B, 1), (R, 1)],
}
# Vertical stripes, left to right.
_V = {
    "FR": [(B, 1), (WH, 1), (R, 1)], "IT": [(G, 1), (WH, 1), (R, 1)], "BE": [(K, 1), (Y, 1), (R, 1)],
    "IE": [(G, 1), (WH, 1), (O, 1)], "RO": [(B, 1), (Y, 1), (R, 1)], "MX": [(G, 1), (WH, 1), (R, 1)],
    "NG": [(G, 1), (WH, 1), (G, 1)], "PE": [(R, 1), (WH, 1), (R, 1)], "CA": [(R, 1), (WH, 2), (R, 1)],
    "PT": [(G, 5), (R, 7)],
}
# Nordic crosses: (field, cross, inner cross or None).
_CROSS = {
    "SE": ((0, 106, 167), Y, None), "DK": (R, WH, None), "FI": (WH, B, None),
    "NO": (R, WH, NAVY), "IS": (B, WH, R),
}
# Hand-drawn flags: one character per pixel, see _CHARS.
_CHARS = {"R": R, "W": WH, "B": B, "N": NAVY, "G": G, "Y": Y, "K": K, "O": O, "L": LB}
_DRAWN = {
    "US": ["NWNWNRRRRRRR", "NNNNNWWWWWWW", "NWNWNRRRRRRR", "NNNNNWWWWWWW",
           "RRRRRRRRRRRR", "WWWWWWWWWWWW", "RRRRRRRRRRRR", "WWWWWWWWWWWW"],
    "GB": ["WNNNWRRWNNNW", "NWNNWRRWNNWN", "WWWWWRRWWWWW", "RRRRRRRRRRRR",
           "RRRRRRRRRRRR", "WWWWWRRWWWWW", "NWNNWRRWNNWN", "WNNNWRRWNNNW"],
    "JP": ["WWWWWWWWWWWW", "WWWWWWWWWWWW", "WWWWWRRWWWWW", "WWWWRRRRWWWW",
           "WWWWRRRRWWWW", "WWWWWRRWWWWW", "WWWWWWWWWWWW", "WWWWWWWWWWWW"],
    "TR": ["RRRRRRRRRRRR", "RRRWWWRRRRRR", "RRWWRRRRRRRR", "RWWRRRRWRRRR",
           "RWWRRRRWRRRR", "RRWWRRRRRRRR", "RRRWWWRRRRRR", "RRRRRRRRRRRR"],
    "CH": ["RRRRRRRRRRRR", "RRRRRWWRRRRR", "RRRRRWWRRRRR", "RRRWWWWWWRRR",
           "RRRWWWWWWRRR", "RRRRRWWRRRRR", "RRRRRWWRRRRR", "RRRRRRRRRRRR"],
    "BR": ["GGGGGGGGGGGG", "GGGGGYYGGGGG", "GGGYYYYYYGGG", "GYYYYBBYYYYG",
           "GYYYYBBYYYYG", "GGGYYYYYYGGG", "GGGGGYYGGGGG", "GGGGGGGGGGGG"],
    "CN": ["RRRRRRRRRRRR", "RYYRYRRRRRRR", "RYYRRYRRRRRR", "RRRRRYRRRRRR",
           "RRRRYRRRRRRR", "RRRRRRRRRRRR", "RRRRRRRRRRRR", "RRRRRRRRRRRR"],
    "KR": ["WWWWWWWWWWWW", "WKWWWWWWWWKW", "WWWWWRRWWWWW", "WWWWRRRRWWWW",
           "WWWWBBBBWWWW", "WWWWWBBWWWWW", "WKWWWWWWWWKW", "WWWWWWWWWWWW"],
    "AU": ["WNRRNWNNNNNN", "RRRRRRNNNWNN", "RRRRRRNNNNNW", "WNRRNWNNNNNN",
           "NNNNNNNNWNNN", "NNWWNNNNNNWN", "NNWWNNNNNNNN", "NNNNNNNNNWNN"],
    "NZ": ["WNRRNWNNNNNN", "RRRRRRNNNRNN", "RRRRRRNNNNNR", "WNRRNWNNNNNN",
           "NNNNNNNNRNNN", "NNNNNNNNNNNN", "NNNNNNNNNNRN", "NNNNNNNNNNNN"],
    "VN": ["RRRRRRRRRRRR", "RRRRRRRRRRRR", "RRRRRYYRRRRR", "RRRRYYYYRRRR",
           "RRRRRYYRRRRR", "RRRRYRRYRRRR", "RRRRRRRRRRRR", "RRRRRRRRRRRR"],
    "IL": ["WWWWWWWWWWWW", "BBBBBBBBBBBB", "WWWWWWWWWWWW", "WWWWWBBWWWWW",
           "WWWWWBBWWWWW", "WWWWWWWWWWWW", "BBBBBBBBBBBB", "WWWWWWWWWWWW"],
    "SA": ["GGGGGGGGGGGG", "GGGGGGGGGGGG", "GGGWWGWWGGGG", "GGGWGWGWWGGG",
           "GGGGGGGGGGGG", "GGGWWWWWWGGG", "GGGGGGGGGGGG", "GGGGGGGGGGGG"],
    "AE": ["RRRGGGGGGGGG", "RRRGGGGGGGGG", "RRRGGGGGGGGG", "RRRWWWWWWWWW",
           "RRRWWWWWWWWW", "RRRKKKKKKKKK", "RRRKKKKKKKKK", "RRRKKKKKKKKK"],
    "CL": ["BBBBWWWWWWWW", "BWWBWWWWWWWW", "BWWBWWWWWWWW", "BBBBWWWWWWWW",
           "RRRRRRRRRRRR", "RRRRRRRRRRRR", "RRRRRRRRRRRR", "RRRRRRRRRRRR"],
    "SG": ["RRRRRRRRRRRR", "RWWRWRRRRRRR", "RWRRRWRRRRRR", "RWWRWRRRRRRR",
           "WWWWWWWWWWWW", "WWWWWWWWWWWW", "WWWWWWWWWWWW", "WWWWWWWWWWWW"],
    "GR": ["BBWBBWWWWWWW", "BBWBBBBBBBBB", "WWWWWWWWWWWW", "BBWBBBBBBBBB",
           "BBWBBWWWWWWW", "BBBBBBBBBBBB", "WWWWWWWWWWWW", "BBBBBBBBBBBB"],
    "CZ": ["BWWWWWWWWWWW", "BBWWWWWWWWWW", "BBBWWWWWWWWW", "BBBBWWWWWWWW",
           "BBBBRRRRRRRR", "BBBRRRRRRRRR", "BBRRRRRRRRRR", "BRRRRRRRRRRR"],
}
# Small emblems added on top of striped flags: (x, y, colour).
_DOTS = {
    "IN": [(5, 3, B), (6, 4, B), (6, 3, B), (5, 4, B)],
    "MX": [(5, 3, (140, 90, 40)), (6, 4, (140, 90, 40))],
    "CA": [(5, 2, R), (6, 2, R), (4, 3, R), (5, 3, R), (6, 3, R), (7, 3, R), (5, 4, R), (6, 4, R), (5, 5, R), (6, 5, R)],
    "PT": [(4, 3, Y), (5, 3, Y), (4, 4, Y), (5, 4, Y)],
    "AR": [(5, 3, Y), (6, 4, Y)],
    "ES": [(3, 3, R), (3, 4, R)],
}


def _split(stripes, length):
    """Sizes for weighted stripes that add up to exactly `length`."""
    total, sizes, used, acc = sum(w for _, w in stripes), [], 0, 0
    for _, weight in stripes:
        acc += weight
        edge = round(acc * length / total)
        sizes.append(edge - used)
        used = edge
    return sizes


def flag(code):
    """Return H rows of W colour tuples for an ISO country code, or None if there is no drawing."""
    code = (code or "").upper()
    if code in _DRAWN:
        grid = [[_CHARS[ch] for ch in row] for row in _DRAWN[code]]
    elif code in _H:
        grid = []
        for (color, _), size in zip(_H[code], _split(_H[code], H)):
            grid += [[color] * W for _ in range(size)]
    elif code in _V:
        row = []
        for (color, _), size in zip(_V[code], _split(_V[code], W)):
            row += [color] * size
        grid = [list(row) for _ in range(H)]
    elif code in _CROSS:
        field, cross, inner = _CROSS[code]
        grid = [[field] * W for _ in range(H)]
        # Plain cross: 3 px upright, 2 px bar. With an inner colour: 4 px bars around a 2 px core.
        outer_x, outer_y = ((3, 4, 5, 6), (2, 3, 4, 5)) if inner else ((3, 4, 5), (3, 4))
        for y in range(H):
            for x in range(W):
                if x in outer_x or y in outer_y:
                    grid[y][x] = cross
                if inner and (x in (4, 5) or y in (3, 4)):
                    grid[y][x] = inner
    else:
        return None
    for x, y, color in _DOTS.get(code, []):
        grid[y][x] = color
    return grid


def draw_flag(canvas, code, x, y, scale=1, border=(70, 70, 80)):
    """Draw the flag with a 1 px border; returns False (and draws nothing) for unknown codes."""
    grid = flag(code)
    if grid is None:
        return False
    canvas.rect(x - 1, y - 1, W * scale + 2, H * scale + 2, border)
    for gy, row in enumerate(grid):
        for gx, color in enumerate(row):
            canvas.rect(x + gx * scale, y + gy * scale, scale, scale, color)
    return True


def known():
    return sorted(set(_DRAWN) | set(_H) | set(_V) | set(_CROSS))
