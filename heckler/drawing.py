"""Draws Brian as a list of simple shapes.

Nothing here knows about the Mac. draw(brian) returns shapes, window.py paints
them on screen, and the tests paint the same shapes into a picture. So what the
tests look at is what you see.

A shape is (commands, fill, stroke, width). Commands are
("M", x, y), ("L", x, y), ("C", x1, y1, x2, y2, x, y) and ("Z",).
Colours are (r, g, b, a), 0 to 1. y goes down the screen.
"""
import math
import random

WIDTH, HEIGHT = 880, 790
FEET = (620, 750)            # where the bottom middle of the jar sits

INK = (0.17, 0.13, 0.19, 1)
HALO = (1, 1, 1, 0.85)       # pale edge so he shows up on dark screens
PINK, RED = (0.96, 0.66, 0.73), (0.89, 0.29, 0.25)
FOLD, FOLD_RED = (0.80, 0.42, 0.52), (0.60, 0.12, 0.12)
JUICE, JUICE_RED = (0.72, 0.91, 0.86), (0.98, 0.76, 0.62)
WHITE = (1, 1, 1, 1)
LEATHER = (0.42, 0.25, 0.14, 1)

LASH_SECONDS = 1.8           # one whip crack. Slow on purpose.
BANG_SECONDS = 0.9


def mix(a, b, t, alpha=1.0):
    return tuple(x + (y - x) * t for x, y in zip(a, b)) + (alpha,)


def smooth(points, closed=False):
    """A soft curve through every point."""
    n = len(points)
    get = (lambda i: points[i % n]) if closed else (lambda i: points[max(0, min(n - 1, i))])
    out = [("M", *points[0])]
    for i in range(n if closed else n - 1):
        p0, p1, p2, p3 = get(i - 1), get(i), get(i + 1), get(i + 2)
        out.append(("C", p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
                    p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1]))
    if closed:
        out.append(("Z",))
    return out


def oval(cx, cy, rx, ry, start=0.0, end=2 * math.pi, steps=12):
    full = end - start >= 2 * math.pi - 1e-6
    count = steps if full else steps + 1
    return [(cx + rx * math.cos(start + (end - start) * i / steps),
             cy + ry * math.sin(start + (end - start) * i / steps)) for i in range(count)]


class Pen:
    """Collects shapes, with a slightly shaky hand."""

    def __init__(self, seed, x=0, y=0, size=1.0, tilt=0.0):
        self.shapes = []
        self.seed, self.x, self.y, self.size = seed, x, y, size
        self.cos, self.sin = math.cos(tilt), math.sin(tilt)

    def _place(self, x, y):
        return (self.x + self.size * (x * self.cos - y * self.sin),
                self.y + self.size * (x * self.sin + y * self.cos))

    def shape(self, points, fill=None, stroke=INK, width=4.0, closed=True, wobble=0.9, curved=True):
        if wobble:
            # Each line keeps its own wobble, so it looks drawn, not noisy.
            rng = random.Random(self.seed * 1009 + len(self.shapes))
            points = [(x + rng.uniform(-wobble, wobble), y + rng.uniform(-wobble, wobble)) for x, y in points]
        placed = [self._place(x, y) for x, y in points]
        if curved:
            cmds = smooth(placed, closed)
        else:
            cmds = [("M", *placed[0])] + [("L", *p) for p in placed[1:]] + ([("Z",)] if closed else [])
        self.shapes.append((cmds, fill, stroke, width * self.size))

    def line(self, points, stroke=INK, width=4.0, wobble=0.9, halo=False):
        if halo:
            self.shape(points, None, HALO, width + 5, closed=False, wobble=0)
        self.shape(points, None, stroke, width, closed=False, wobble=wobble)


JAR = [(-60, -212), (-66, -204), (-84, -192), (-94, -172), (-95, -120), (-95, -60), (-93, -20), (-80, -4),
       (-40, 0), (0, 1), (40, 0), (80, -4), (93, -20), (95, -60), (95, -120), (94, -172), (84, -192),
       (66, -204), (60, -212)]
BRAIN = [(0, -150), (18, -160), (38, -156), (50, -144), (64, -136), (70, -118), (76, -100), (70, -82),
         (62, -66), (44, -58), (26, -52), (0, -48), (-26, -52), (-44, -58), (-62, -66), (-70, -82),
         (-76, -100), (-70, -118), (-64, -136), (-50, -144), (-38, -156), (-18, -160)]
FOLDS = [
    [(0, -149), (3, -140), (-2, -131), (1, -122)],
    [(-14, -146), (-26, -142), (-24, -132), (-36, -130), (-46, -136)],
    [(14, -146), (26, -142), (24, -132), (36, -130), (46, -136)],
    [(-66, -110), (-56, -112), (-54, -121)],
    [(66, -110), (56, -112), (54, -121)],
    [(-64, -80), (-54, -78), (-50, -68)],
    [(64, -80), (54, -78), (50, -68)],
]


def draw(brian):
    n, t = brian.now, brian.time
    motion = 0.25 if brian.calm else 1.0
    red, whip = n["red"], n["whip"]

    bob = 5 * motion * math.sin(t * 1.5)
    shake = 2.2 * motion * n["bang"] * math.sin(t * 2 * math.pi / BANG_SECONDS * 2)
    tilt = 0.05 * motion * math.sin(t * 1.1) * (1 + n["smug"]) + 0.004 * shake
    pen = Pen(int(t * 2 * motion) % 3, FEET[0] + shake, FEET[1] - 14 + bob, n["size"], tilt)

    skin = mix(PINK, RED, red)
    fold = mix(FOLD, FOLD_RED, red)
    juice = mix(JUICE, JUICE_RED, red, 0.88)

    _jar_back(pen, juice, t, n, motion)
    _bubbles(pen, t, n["bubbles"], motion)
    _brain(pen, brian, n, t, skin, fold, motion)
    if n["bang"] > 0.05:
        _fists(pen, t, n["bang"], skin, motion)
    _jar_front(pen)
    if whip > 0.05:
        _arm_and_whip(pen, t, whip, skin, motion)
    _lid(pen, whip, n["bang"], t, motion)
    if n["zzz"] > 0.05:
        _zzz(pen, t, n["zzz"], motion)
    if n["smug"] > 0.05:
        _sparkles(pen, t, n["smug"])
    return pen.shapes


def _jar_back(pen, juice, t, n, motion):
    pen.shape(JAR, (1, 1, 1, 0.55), HALO, 11, wobble=0)
    slosh = (2 + 4 * n["bubbles"]) * motion
    top = [(x, -182 + slosh * math.sin(t * 2.2 + x / 28)) for x in (-86, -58, -29, 0, 29, 58, 86)]
    pen.shape(top + [(90, -168), (91, -110), (90, -30), (78, -8), (0, -4), (-78, -8), (-90, -30), (-91, -110), (-90, -168)],
              juice, None, wobble=0)
    pen.line(top, mix((1, 1, 1), (1, 1, 1), 0, 0.9), 3)


def _bubbles(pen, t, amount, motion):
    for i in range(20):
        if i >= 1 + amount * 19:
            break
        x = -76 + (i * 53) % 152
        journey = (t * (0.16 + 0.24 * amount) * (0.5 + 0.5 * motion) + i * 0.37) % 1
        y = -14 - journey * 158
        r = (3 + (i * 5) % 7 * (0.3 + 1.2 * amount)) * min(1, journey * 6, (1 - journey) * 8)
        if r > 0.6:
            pen.shape(oval(x + 4 * math.sin(t * 2 + i), y, r, r, steps=8), (1, 1, 1, 0.65), INK, 1.6, wobble=0)


def _brain(pen, brian, n, t, skin, fold, motion):
    pen.shape([(-10, -54), (-12, -40), (-7, -28), (3, -26), (11, -36), (10, -54)], skin, INK, 3.5)
    breathe = 1 + 0.015 * math.sin(t * 1.6)
    pen.shape([(x * breathe, -104 + (y + 104) * breathe) for x, y in BRAIN], skin, INK, 4.5)
    for f in FOLDS:
        pen.line(f, fold, 3.5)
    _eye(pen, -25, -98, n["eye_l"], skin, n, t)
    _eye(pen, 25, -98, n["eye_r"], skin, n, t)
    _brows(pen, n)
    _mouth(pen, brian, n, t, motion)


def _eye(pen, cx, cy, openness, skin, n, t):
    rx, ry = 17, 18
    if openness < 0.06:
        pen.line(oval(cx, cy - 2, rx - 2, 8, 0.15 * math.pi, 0.85 * math.pi, 6), INK, 4)
        return
    pen.shape(oval(cx, cy, rx, ry), WHITE, INK, 3.5, wobble=0.5)
    # He looks up and to the left, which is where your work is.
    look = 1 - n["smug"]
    px = cx - 5 * look + 1.2 * math.sin(t * 0.9)
    py = cy - 3 * look + 5 * (1 - openness)
    r = 6.5
    pen.shape(oval(px, py, r, r, steps=8), INK, None, wobble=0)
    pen.shape(oval(px + 2.2, py - 2.4, 1.9, 1.9, steps=6), WHITE, None, wobble=0)
    if openness < 0.92:                     # eyelid
        cut = -ry + 2 * ry * (1 - openness)
        a = math.asin(max(-1, min(1, cut / ry)))
        lid = oval(cx, cy, rx + 0.5, ry + 0.5, math.pi - a, 2 * math.pi + a, 12)
        pen.shape(lid, skin, INK, 3, wobble=0, curved=False)


def _brows(pen, n):
    b = n["brow"]
    if b > 0:                               # angry: inner ends dive down
        inner, outer = -121 + 11 * b, -121 - 7 * b
    else:                                   # smug: lifted
        inner, outer = -121 + 5 * b, -121 + 2 * b
    if n["zzz"] > 0.5:
        return
    width = 4 + 3 * max(0, b)
    pen.line([(-44, outer), (-28, (inner + outer) / 2 - 2), (-10, inner)], INK, width)
    if n["eye_r"] > 0.1:
        pen.line([(44, outer), (28, (inner + outer) / 2 - 2), (10, inner)], INK, width)


def _mouth(pen, brian, n, t, motion):
    mood = brian.mood
    if mood == "asleep":
        r = 4 + 1.5 * math.sin(t * 1.6)
        pen.shape(oval(2, -68, r + 1, r, steps=8), (0.45, 0.15, 0.22, 1), INK, 3, wobble=0.3)
    elif mood == "stare":
        pen.line([(-13, -67), (0, -68), (14, -66)], INK, 4)
    elif mood == "smug":
        pen.line([(-20, -71), (-6, -64), (10, -65), (24, -76)], INK, 4.5)
        pen.line([(20, -80), (26, -77), (28, -71)], INK, 3)
        for x in (-50, 50):
            pen.shape(oval(x, -80, 8, 5, steps=8), (0.95, 0.45, 0.55, 0.55 * n["smug"]), None, wobble=0)
    elif mood == "angry":                   # gritted teeth
        pen.shape([(-22, -72), (-10, -76), (10, -76), (22, -72), (22, -62), (10, -59), (-10, -59), (-22, -62)], WHITE, INK, 4)
        pen.line([(-22, -67), (0, -68), (22, -67)], INK, 2.5)
        for x in (-11, 0, 11):
            pen.line([(x, -75), (x, -60)], INK, 2.5)
    else:                                   # whip: shouting
        gape = 9 + 3 * motion * math.sin(t * 2 * math.pi / LASH_SECONDS * 2)
        pen.shape([(-22, -76), (0, -79), (22, -76), (16, -66 + gape * 0.6), (0, -66 + gape), (-16, -66 + gape * 0.6)],
                  (0.36, 0.08, 0.12, 1), INK, 4)
        pen.shape([(-17, -75), (0, -77), (17, -75), (14, -70), (-14, -70)], WHITE, None, wobble=0)


def _fists(pen, t, amount, skin, motion):
    for side in (-1, 1):
        beat = math.sin(t * 2 * math.pi / BANG_SECONDS + (0 if side < 0 else math.pi))
        hit = max(0.0, beat) * amount * motion
        x, y = side * (66 + 9 * hit), -76 - 26 * hit
        r = (12 + 3 * hit) * amount
        pen.line([(side * 56, -72), (side * 62, -62), (x, y + 6)], INK, 13 * amount, wobble=0)
        pen.line([(side * 56, -72), (side * 62, -62), (x, y + 6)], skin, 7 * amount, wobble=0)
        pen.shape(oval(x, y, r, r * 0.95, steps=9), skin, INK, 3.5, wobble=0.6)
        for k in (-4, 1, 6):
            pen.line([(x + k - 1, y - 8), (x + k - 1, y - 2)], INK, 2, wobble=0.3)
        if hit > 0.6:                       # thump marks outside the glass
            for a in (-0.7, 0.0, 0.7):
                cx, sy = math.cos(a) * side, math.sin(a)
                pen.line([(side * 103 + cx * 4, y + sy * 18), (side * 103 + cx * 17, y + sy * 34)], INK, 4, halo=True)


def _jar_front(pen):
    pen.line([(-80, -160), (-83, -120), (-81, -84)], (1, 1, 1, 0.95), 7)
    pen.line([(-80, -68), (-79, -56)], (1, 1, 1, 0.95), 7)
    pen.shape(JAR, None, INK, 5)


def _lid(pen, whip, bang, t, motion):
    # The lid rattles when he bangs, and tips open for the whip.
    rattle = 3 * bang * motion * abs(math.sin(t * 2 * math.pi / BANG_SECONDS))
    a = 0.55 * whip
    cx, cy = 34 * whip, -222 - rattle - 14 * whip

    def at(x, y):
        return (cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a))

    box = [(-70, -13), (0, -15), (70, -13), (75, -8), (75, 8), (70, 12), (0, 13), (-70, 12), (-75, 8), (-75, -8)]
    pen.shape([at(*p) for p in box], None, HALO, 11, wobble=0)
    pen.shape([at(*p) for p in box], (0.55, 0.60, 0.70, 1), INK, 5)
    for x in range(-56, 57, 16):
        pen.line([at(x, -8), at(x, 8)], (0.35, 0.39, 0.48, 1), 3)


def _arm_and_whip(pen, t, amount, skin, motion):
    cycle = (t % LASH_SECONDS) / LASH_SECONDS

    def swing(c):
        """0 is wound up behind him, 1 is fully lashed forward."""
        c %= 1.0
        if c < 0.55:                        # slow wind up
            return 0.5 + 0.5 * math.cos(math.pi * c / 0.55)
        if c < 0.75:                        # lash
            return 0.5 - 0.5 * math.cos(math.pi * (c - 0.55) / 0.20)
        return 1.0

    s = swing(cycle)
    if motion < 1:
        s = 0.55 + 0.45 * s
    hx, hy = -14 - 62 * s, -212 - 74 * amount + 24 * s
    arm = [(-22, -200), (-10 - 10 * s, -232), (hx + 16, hy + 14), (hx, hy)]

    # Each bit of the whip follows the bit before it a moment later.
    pts, x, y = [(hx, hy)], hx, hy
    links = 16
    for i in range(links):
        late = swing(cycle - 0.018 * i)
        if motion < 1:
            late = 0.55 + 0.45 * late
        angle = math.radians(-62 - 121 * late + (1 - late) * 5 * i - late * 1.5 * i)
        step = 15.5 * amount
        x, y = x + step * math.cos(angle), y + step * math.sin(angle)
        pts.append((x, y))
    pen.line(pts, HALO, 11, wobble=0)
    pen.line(pts[:7], LEATHER, 7, wobble=0)
    pen.line(pts[6:12], LEATHER, 5, wobble=0)
    pen.line(pts[11:], LEATHER, 3.2, wobble=0)

    pen.line(arm, HALO, 23, wobble=0)
    pen.line(arm, INK, 17, wobble=0)
    pen.line(arm, skin, 10, wobble=0)
    pen.shape(oval(hx, hy, 13, 12, steps=9), skin, INK, 4, wobble=0.6)

    crack = max(0.0, 1 - abs(cycle - 0.86) / 0.12) * amount
    if crack > 0.1 and motion == 1:         # one small burst at the tip
        for k in range(6):
            a = k * math.pi / 3 + 0.3
            pen.line([(x + 9 * math.cos(a), y + 9 * math.sin(a)),
                      (x + (9 + 15 * crack) * math.cos(a), y + (9 + 15 * crack) * math.sin(a))], INK, 3.5, halo=True)


def _zzz(pen, t, amount, motion):
    for i in range(3):
        p = (t * 0.16 + i / 3) % 1
        fade = amount * min(1, p * 5, (1 - p) * 4)
        x, y, s = 62 + 46 * p + 7 * math.sin(p * 7), -246 - 62 * p, 6 + 9 * p
        z = [(x - s, y - s), (x + s, y - s), (x - s, y + s), (x + s, y + s)]
        pen.shape(z, None, (1, 1, 1, 0.85 * fade), 10, closed=False, wobble=0, curved=False)
        pen.shape(z, None, INK[:3] + (fade,), 4.5, closed=False, wobble=0.5, curved=False)


def _sparkles(pen, t, amount):
    for i, (x, y) in enumerate([(-116, -196), (118, -176), (-108, -60)]):
        s = amount * (9 + 3 * math.sin(t * 1.7 + i * 2))
        star = []
        for k in range(8):
            r = s if k % 2 == 0 else s * 0.35
            star.append((x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4)))
        pen.shape(star, (1.0, 0.82, 0.30, 1), INK, 2.5, wobble=0, curved=False)


BUBBLE = (292, 184)          # the speech bubble's size on screen
BUBBLE_TIP = (288, 110)      # where its tail ends, next to the jar
QUESTION = ("WHICH IS IT?", 13, (56, 15, 140, 20))       # words, size, (left, top, width, height)
OR = ("OR", 11, (56, 77, 140, 16))
# words, size, (left, top, width, height), colour
ANSWERS = (("THIS IS WORK", 15, (30, 39, 192, 37), (0.72, 0.91, 0.86)),
           ("I'M TAKING A BREAK\nFOR 10 MINS", 13, (30, 95, 192, 49), (1.00, 0.86, 0.45)))


def bubble():
    """The comic speech bubble beside him, in the same shape format as Brian."""
    cx, cy, rx, ry = 126, 88, 122, 84

    def edge(degrees):
        # A little squarer than an oval, so the buttons fit.
        a = math.radians(degrees)
        c, s = math.cos(a), math.sin(a)
        return (cx + rx * math.copysign(abs(c) ** 0.75, c), cy + ry * math.copysign(abs(s) ** 0.75, s))

    outline = smooth([edge(d) for d in range(27, 367, 13)])
    (ax, ay), (bx, by), (tx, ty) = edge(27), outline[-1][-2:], BUBBLE_TIP
    outline += [("C", bx + 8, by + 10, tx - 22, ty - 8, tx, ty),
                ("C", tx - 26, ty + 4, ax + 14, ay + 2, ax, ay), ("Z",)]
    return [(outline, WHITE, HALO, 7.5), (outline, WHITE, INK, 3.2)]


def answer_button(width, height, colour):
    """A chunky comic button: a coloured face on a dark edge, so it looks pressable."""
    def slab(top, bottom):
        l, r, q = 2, width - 2, 11
        k = q * 0.45
        return [("M", l + q, top), ("L", r - q, top), ("C", r - k, top, r, top + k, r, top + q),
                ("L", r, bottom - q), ("C", r, bottom - k, r - k, bottom, r - q, bottom),
                ("L", l + q, bottom), ("C", l + k, bottom, l, bottom - k, l, bottom - q),
                ("L", l, top + q), ("C", l, top + k, l + k, top, l + q, top), ("Z",)]
    return [(slab(5, height - 2), INK, INK, 2.4), (slab(2, height - 6), colour + (1,), INK, 2.4)]
