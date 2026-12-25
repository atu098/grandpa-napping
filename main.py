#!/usr/bin/env python3
"""Draw one image: grandpa fast asleep through his birthday surprise.

Pure standard library: a tiny span-based raster canvas plus a hand-rolled
PNG encoder (zlib + crc32). No PIL, no image model, no assets.
Writes /output/entry.png when /output exists, else ./entry.png.
"""

# Draft notes
# 1. The joke must read in one glance: calm sleeper dead centre, party frozen around him.
# 2. So grandpa gets the biggest shape on the canvas: a fat armchair, head high, belly out.
# 3. Sleep cues stacked, not subtle: closed arc eyes, open snoring mouth, three rising Z's.
# 4. A crooked party hat already on his head says the family has been busy while he slept.
# 5. Everyone else is mid-shout but stopped: O mouths, raised hands, wide eyes on grandpa.
# 6. The woman on the left carries the cake in; its candle flames lean away from his snore.
# 7. The man on the right has a party blower unrolled toward grandpa, frozen before the toot.
# 8. Grandma behind the chair does the shushing, finger to lips, so the whisper half is shown.
# 9. A kid tiptoes in front with a gift, one foot still off the ground.
# 10. Second-look detail: the cat curled on the armrest is asleep too, tiny Z of its own.
# 11. Another small tell: his newspaper has slipped off his lap and one slipper dangles.
# 12. A SURPRISE! ribbon across the top names the event without needing a caption.
# 13. Balloons in both top corners and bunting frame the scene; confetti hangs mid-air.
# 14. Warm palette on purpose: cream wall, terracotta chair, teal sweater, wooden floor.
# 15. Flat shapes with dark outlines keep every figure readable at thumbnail size.
# 16. Five family members max; more bodies would turn warm into busy, which the brief punishes.
# 17. Faces stay simple: dot eyes, O mouths, hair silhouettes do the character work.
# 18. Everything is drawn with spans (rect/ellipse/polygon) so pure Python stays fast.

import math
import os
import struct
import zlib

W = H = 1024

# Palette: warm living-room party.
CREAM = (250, 238, 214)
WALL = (246, 226, 188)
WALL_LOW = (238, 205, 158)
FLOOR = (176, 118, 74)
FLOOR_DARK = (150, 96, 58)
RUG = (178, 74, 74)
RUG_IN = (196, 96, 88)
INK = (58, 40, 34)
CHAIR = (188, 92, 62)
CHAIR_DARK = (158, 72, 48)
CHAIR_LIGHT = (205, 112, 78)
SKIN = (246, 196, 154)
SKIN2 = (232, 168, 124)
SKIN3 = (198, 132, 92)
WHITE_HAIR = (242, 240, 235)
TEAL = (46, 128, 128)
TEAL_DARK = (36, 104, 106)
NAVY = (52, 64, 104)
RED = (214, 64, 64)
PINK = (240, 130, 160)
YELLOW = (248, 196, 64)
GREEN = (92, 172, 96)
PURPLE = (138, 102, 196)
BLUE = (84, 144, 220)
ORANGE = (244, 140, 60)
CAKE_PINK = (248, 172, 196)
CAKE_CREAM = (255, 244, 222)
CHOCO = (110, 66, 44)


class Canvas:
    """RGB raster with span fills; every primitive ends in slice writes."""

    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.buf = bytearray(bytes(bg) * (w * h))

    def span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        for yy in range(int(y), int(y + h)):
            self.span(yy, x, x + w - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        if rx <= 0 or ry <= 0:
            return
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, cx - dx, cx + dx, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i], xs[i + 1], color)

    def line(self, x1, y1, x2, y2, width, color):
        dist = max(abs(x2 - x1), abs(y2 - y1), 1)
        steps = int(dist * 1.5) + 1
        r = width / 2
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)

    def polyline(self, pts, width, color):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = max(12, int(abs(a1 - a0) * max(rx, ry) / 6))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color)

    def rrect(self, x, y, w, h, r, color):
        """Rounded rectangle via per-row corner inset."""
        for yy in range(int(y), int(y + h)):
            inset = 0
            for cy in (y + r, y + h - r - 1):
                dy = abs(yy - cy)
                if dy < r and (yy < y + r or yy > y + h - r - 1):
                    inset = max(inset, r - math.sqrt(max(0, r * r - dy * dy)))
            self.span(yy, x + inset, x + w - 1 - inset, color)

    def outline_ellipse(self, cx, cy, rx, ry, width, color):
        self.arc(cx, cy, rx, ry, 0, 2 * math.pi, width, color)


# 5x7 bitmap glyphs for the few words the picture needs.
GLYPHS = {
    "S": ("01110", "10001", "10000", "01110", "00001", "10001", "01110"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    " ": ("00000",) * 7,
}


def text(c, s, x, y, scale, color):
    """Draw bitmap text; returns the width used."""
    cx = x
    for ch in s:
        glyph = GLYPHS[ch]
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == "1":
                    c.rect(cx + col_i * scale, y + row_i * scale, scale, scale, color)
        cx += 6 * scale
    return cx - x - scale


def text_centered(c, s, cx, y, scale, color):
    width = len(s) * 6 * scale - scale
    text(c, s, cx - width / 2, y, scale, color)


def balloon(c, cx, cy, rx, ry, color, string_to=None):
    if string_to:
        # Wavy string down to the hand that holds it.
        pts = []
        for i in range(21):
            t = i / 20
            pts.append((cx + (string_to[0] - cx) * t + 14 * math.sin(t * 9),
                        cy + ry + (string_to[1] - cy - ry) * t))
        c.polyline(pts, 3, INK)
    c.ellipse(cx, cy, rx, ry, color)
    c.polygon([(cx - 9, cy + ry - 2), (cx + 9, cy + ry - 2), (cx, cy + ry + 14)], color)
    c.ellipse(cx - rx * 0.35, cy - ry * 0.4, rx * 0.28, ry * 0.38,
              tuple(min(255, v + 70) for v in color))


def party_hat(c, cx, cy, w, h, color, stripe, tilt=0):
    """Cone hat; tilt shifts the tip sideways for the crooked look."""
    tip = (cx + tilt, cy - h)
    c.polygon([(cx - w / 2, cy), (cx + w / 2, cy), tip], color)
    for t in (0.32, 0.58, 0.82):
        y = cy - h * t
        half = w / 2 * (1 - t)
        mid = cx + tilt * t
        c.line(mid - half, y, mid + half, y, 9, stripe)
    c.circle(tip[0], tip[1], 13, stripe)


def bunting(c, x0, x1, y_top, sag, colors):
    """One swag of triangle flags on a sagging string."""
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((x0 + (x1 - x0) * t, y_top + sag * 4 * t * (1 - t)))
    flags = 9
    for i in range(flags):
        t0, t1 = i / flags, (i + 1) / flags
        ax, ay = x0 + (x1 - x0) * t0, y_top + sag * 4 * t0 * (1 - t0)
        bx, by = x0 + (x1 - x0) * t1, y_top + sag * 4 * t1 * (1 - t1)
        c.polygon([(ax + 3, ay), (bx - 3, by), ((ax + bx) / 2, max(ay, by) + 52)],
                  colors[i % len(colors)])
    c.polyline(pts, 4, INK)


def confetti(c, spots):
    """Frozen mid-air paper bits: small rotated quads and dots."""
    colors = [RED, YELLOW, BLUE, GREEN, PINK, PURPLE, ORANGE]
    for i, (x, y, ang) in enumerate(spots):
        col = colors[i % len(colors)]
        if i % 3 == 2:
            c.circle(x, y, 6, col)
        else:
            dx, dy = 13 * math.cos(ang), 13 * math.sin(ang)
            px, py = -5 * math.sin(ang), 5 * math.cos(ang)
            c.polygon([(x - dx - px, y - dy - py), (x + dx - px, y + dy - py),
                       (x + dx + px, y + dy + py), (x - dx + px, y - dy + py)], col)


def cake(c, cx, base_y, scale=1.0):
    """Two-tier birthday cake on a plate; flames lean left, away from the snore."""
    s = scale
    c.ellipse(cx, base_y, 118 * s, 20 * s, (210, 216, 224))
    c.ellipse(cx, base_y - 6 * s, 104 * s, 16 * s, (236, 240, 246))
    # Bottom tier, then top tier, frosting drips along each top edge.
    c.rrect(cx - 92 * s, base_y - 78 * s, 184 * s, 74 * s, 14 * s, CAKE_PINK)
    c.rrect(cx - 92 * s, base_y - 92 * s, 184 * s, 30 * s, 14 * s, CAKE_CREAM)
    for i in range(7):
        c.circle(cx - 78 * s + i * 26 * s, base_y - 62 * s, 11 * s, CAKE_CREAM)
    c.rrect(cx - 64 * s, base_y - 140 * s, 128 * s, 58 * s, 12 * s, CHOCO)
    c.rrect(cx - 64 * s, base_y - 152 * s, 128 * s, 26 * s, 12 * s, CAKE_CREAM)
    for i in range(5):
        c.circle(cx - 50 * s + i * 25 * s, base_y - 126 * s, 10 * s, CAKE_CREAM)
    # Cherries and five candles.
    for i in range(4):
        c.circle(cx - 66 * s + i * 44 * s, base_y - 96 * s, 9 * s, RED)
    for i, off in enumerate((-48, -24, 0, 24, 48)):
        x = cx + off * s
        top = base_y - 196 * s
        c.rect(x - 5 * s, top, 10 * s, 46 * s, [BLUE, YELLOW, RED, GREEN, PURPLE][i])
        # Flame bent sideways by the snore coming from the chair.
        c.ellipse(x - 9 * s, top - 16 * s, 9 * s, 16 * s, ORANGE)
        c.ellipse(x - 11 * s, top - 13 * s, 5 * s, 10 * s, YELLOW)


def wide_eyes(c, cx, cy, gap, look_dx=0):
    for sgn in (-1, 1):
        c.ellipse(cx + sgn * gap, cy, 13, 16, (255, 255, 255))
        c.circle(cx + sgn * gap + look_dx, cy + 2, 6, INK)


def o_mouth(c, cx, cy, rx=13, ry=17):
    c.ellipse(cx, cy, rx, ry, (122, 44, 44))
    c.ellipse(cx, cy + ry * 0.45, rx * 0.6, ry * 0.4, PINK)


def room(c):
    c.rect(0, 0, W, H, WALL)
    c.rect(0, 690, W, 116, WALL_LOW)
    c.rect(0, 798, W, 14, CREAM)
    c.rect(0, 812, W, H - 812, FLOOR)
    for y in (856, 902, 950, 996):
        c.line(0, y, W, y, 4, FLOOR_DARK)
    for x in range(60, W, 170):
        c.line(x, 812, x - 26, H, 4, FLOOR_DARK)
    c.ellipse(512, 928, 446, 92, RUG)
    c.ellipse(512, 928, 398, 74, RUG_IN)
    c.outline_ellipse(512, 928, 422, 83, 5, CREAM)


def decorations(c):
    bunting(c, 6, 512, 10, 46, [RED, YELLOW, BLUE, GREEN, PINK])
    bunting(c, 512, 1018, 10, 46, [PURPLE, ORANGE, TEAL, RED, YELLOW])
    # Ribbon banner naming the event.
    c.polygon([(252, 132), (196, 116), (214, 160), (196, 204), (252, 188)], RED)
    c.polygon([(772, 132), (828, 116), (810, 160), (828, 204), (772, 188)], RED)
    c.rrect(244, 120, 536, 82, 18, CREAM)
    c.rrect(256, 130, 512, 62, 14, (255, 248, 230))
    text_centered(c, "SURPRISE!", 512, 134, 8, RED)
    balloon(c, 92, 252, 56, 68, RED, string_to=(104, 428))
    balloon(c, 182, 212, 44, 54, BLUE, string_to=(150, 392))
    balloon(c, 932, 252, 56, 68, PURPLE, string_to=(920, 428))
    balloon(c, 842, 212, 44, 54, YELLOW, string_to=(874, 392))


def grandma(c):
    """Peeking from behind the chair, doing the shushing for everyone."""
    c.polygon([(262, 470), (372, 470), (392, 700), (242, 700)], PURPLE)
    c.circle(318, 330, 56, SKIN)
    c.ellipse(318, 292, 58, 34, WHITE_HAIR)
    c.circle(318, 262, 26, WHITE_HAIR)
    c.ellipse(266, 332, 18, 34, WHITE_HAIR)
    c.ellipse(370, 332, 18, 34, WHITE_HAIR)
    wide_eyes(c, 318, 332, 21, look_dx=6)
    c.arc(297, 312, 15, 9, math.pi * 1.1, math.pi * 1.9, 5, INK)
    c.arc(339, 312, 15, 9, math.pi * 1.1, math.pi * 1.9, 5, INK)
    o_mouth(c, 318, 368, 10, 13)
    text(c, "SHH!", 246, 222, 4, RED)


def grandma_arm(c):
    """Drawn after the chair so her shushing finger stays visible."""
    c.line(372, 486, 398, 404, 34, PURPLE)
    c.line(398, 404, 340, 376, 26, SKIN)
    c.circle(336, 374, 15, SKIN)
    c.line(328, 386, 324, 342, 11, SKIN)


def chair(c):
    c.rrect(330, 352, 364, 438, 92, CHAIR)
    c.rrect(368, 390, 288, 340, 72, CHAIR_LIGHT)
    for i in range(3):
        for j in range(3):
            c.circle(438 + i * 74, 462 + j * 92, 7, CHAIR_DARK)
    c.rrect(350, 752, 324, 78, 26, CHAIR_DARK)
    c.rect(384, 824, 30, 44, CHOCO)
    c.rect(610, 824, 30, 44, CHOCO)
    c.rrect(284, 586, 108, 206, 48, CHAIR_DARK)
    c.rrect(632, 586, 108, 206, 48, CHAIR_DARK)
    c.ellipse(338, 600, 54, 30, CHAIR)
    c.ellipse(686, 600, 54, 30, CHAIR)
    c.ellipse(512, 748, 178, 50, CHAIR_LIGHT)


def grandpa(c):
    # Legs first, one slipper dangling off his toes.
    c.line(452, 776, 438, 890, 66, NAVY)
    c.line(574, 776, 590, 890, 66, NAVY)
    c.ellipse(430, 912, 52, 23, (146, 84, 52))
    c.ellipse(430, 904, 40, 17, (170, 104, 66))
    c.ellipse(596, 898, 30, 20, CREAM)
    c.polygon([(582, 900), (642, 912), (638, 944), (584, 934)], (146, 84, 52))
    c.ellipse(612, 920, 27, 13, (170, 104, 66))
    # Sweater torso and belly.
    c.ellipse(512, 692, 152, 132, TEAL)
    c.ellipse(512, 722, 112, 92, TEAL_DARK)
    c.ellipse(512, 712, 96, 78, TEAL)
    c.polygon([(478, 588), (546, 588), (512, 648)], CREAM)
    for y in (668, 706, 744):
        c.circle(512, y, 7, INK)
    # Right arm resting on the armrest; left hand on his belly.
    c.line(616, 654, 674, 634, 56, TEAL_DARK)
    c.ellipse(682, 630, 32, 23, SKIN)
    c.line(404, 640, 452, 724, 56, TEAL_DARK)
    c.ellipse(462, 732, 32, 23, SKIN)
    # Newspaper slipping off his lap.
    c.polygon([(352, 742), (462, 716), (492, 812), (382, 842)], (238, 236, 228))
    c.polygon([(352, 742), (462, 716), (470, 744), (360, 770)], (214, 212, 202))
    for i in range(4):
        c.line(378 + i * 4, 782 + i * 15, 452 + i * 4, 758 + i * 15, 5, (150, 150, 146))
    c.ellipse(462, 732, 30, 21, SKIN)
    # Head: bald, white side puffs, tilted glasses, open snoring mouth.
    c.circle(424, 478, 22, SKIN)
    c.circle(600, 478, 22, SKIN)
    c.circle(512, 470, 90, SKIN)
    c.ellipse(512, 408, 52, 30, (250, 212, 176))
    c.ellipse(432, 458, 30, 50, WHITE_HAIR)
    c.ellipse(592, 458, 30, 50, WHITE_HAIR)
    c.ellipse(448, 522, 26, 15, (246, 168, 150))
    c.ellipse(576, 522, 26, 15, (246, 168, 150))
    party_hat(c, 552, 404, 108, 132, BLUE, YELLOW, tilt=44)
    c.line(442, 448, 496, 442, 13, WHITE_HAIR)
    c.line(528, 452, 582, 458, 13, WHITE_HAIR)
    c.arc(470, 472, 25, 15, math.pi * 0.12, math.pi * 0.88, 7, INK)
    c.arc(554, 482, 25, 15, math.pi * 0.12, math.pi * 0.88, 7, INK)
    c.outline_ellipse(470, 472, 36, 36, 6, INK)
    c.outline_ellipse(554, 482, 36, 36, 6, INK)
    c.line(506, 474, 518, 478, 6, INK)
    c.line(434, 466, 420, 472, 6, INK)
    c.line(590, 488, 604, 484, 6, INK)
    c.ellipse(512, 514, 21, 27, SKIN2)
    c.circle(503, 530, 4, INK)
    c.circle(521, 530, 4, INK)
    c.ellipse(512, 584, 60, 40, WHITE_HAIR)
    o_mouth(c, 512, 558, 25, 31)
    c.ellipse(478, 542, 36, 16, WHITE_HAIR)
    c.ellipse(546, 542, 36, 16, WHITE_HAIR)
    # Rising Z's, growing as they drift away.
    text(c, "Z", 626, 380, 5, NAVY)
    text(c, "Z", 674, 318, 7, PURPLE)
    text(c, "Z", 732, 240, 9, NAVY)


def woman_with_cake(c):
    # Legs and shoes under the dress.
    c.line(152, 752, 146, 884, 32, SKIN2)
    c.line(208, 752, 216, 884, 32, SKIN2)
    c.ellipse(140, 896, 34, 15, INK)
    c.ellipse(224, 896, 34, 15, INK)
    # Far arm reaching under the cake plate.
    c.line(150, 522, 322, 624, 30, SKIN2)
    # Dress.
    c.polygon([(126, 486), (234, 486), (258, 766), (102, 766)], (216, 84, 96))
    c.polygon([(126, 486), (234, 486), (244, 600), (116, 600)], (228, 104, 114))
    c.ellipse(180, 492, 34, 18, CREAM)
    # Head, bun, party hat, frozen mid-shout.
    c.circle(180, 410, 57, SKIN2)
    c.ellipse(180, 372, 60, 36, (84, 50, 36))
    c.circle(128, 356, 26, (84, 50, 36))
    c.ellipse(128, 424, 16, 36, (84, 50, 36))
    party_hat(c, 196, 362, 78, 96, PINK, CREAM, tilt=18)
    wide_eyes(c, 186, 414, 21, look_dx=6)
    c.arc(165, 392, 15, 9, math.pi * 1.1, math.pi * 1.9, 5, INK)
    c.arc(207, 392, 15, 9, math.pi * 1.1, math.pi * 1.9, 5, INK)
    o_mouth(c, 190, 452, 13, 17)
    c.ellipse(148, 446, 15, 10, (240, 150, 140))
    # Near arm to the plate.
    c.line(226, 516, 286, 610, 34, (216, 84, 96))
    c.line(286, 610, 330, 624, 28, SKIN2)
    cake(c, 322, 618, 0.94)
    c.ellipse(272, 626, 24, 15, SKIN2)
    c.ellipse(372, 626, 24, 15, SKIN2)


def man_with_blower(c):
    c.line(826, 726, 820, 884, 40, (70, 76, 92))
    c.line(884, 726, 892, 884, 40, (70, 76, 92))
    c.ellipse(812, 898, 38, 16, INK)
    c.ellipse(902, 898, 38, 16, INK)
    # Raised frozen wave.
    c.line(902, 512, 950, 404, 36, BLUE)
    c.circle(954, 392, 22, SKIN3)
    for dx in (-16, 0, 16):
        c.line(954 + dx, 382, 954 + dx * 1.5, 344, 10, SKIN3)
    # Shirt torso.
    c.rrect(788, 478, 132, 262, 44, BLUE)
    c.polygon([(788, 478), (920, 478), (920, 560), (788, 560)], (104, 164, 232))
    # Head and hat.
    c.circle(852, 404, 59, SKIN3)
    c.ellipse(852, 368, 60, 34, (40, 34, 34))
    party_hat(c, 838, 356, 80, 98, GREEN, YELLOW, tilt=-16)
    wide_eyes(c, 846, 408, 21, look_dx=-6)
    c.arc(825, 386, 15, 9, math.pi * 1.1, math.pi * 1.9, 5, INK)
    c.arc(867, 386, 15, 9, math.pi * 1.1, math.pi * 1.9, 5, INK)
    # Arm up to the blower, blower unrolled toward grandpa, untooted.
    c.line(806, 528, 798, 456, 34, BLUE)
    c.circle(798, 448, 19, SKIN3)
    c.line(806, 440, 706, 484, 20, YELLOW)
    for t in (0.25, 0.5, 0.75):
        x, y = 806 - 100 * t, 440 + 44 * t
        c.line(x - 4, y - 11, x + 4, y + 11, 9, RED)
    c.ellipse(696, 488, 17, 24, RED)
    c.circle(810, 438, 13, RED)


def kid_with_gift(c):
    """Tiptoeing in from the front right, one foot still in the air."""
    c.line(726, 846, 716, 940, 30, NAVY)
    c.line(772, 846, 806, 908, 30, NAVY)
    c.ellipse(710, 954, 34, 14, RED)
    c.ellipse(818, 916, 34, 14, RED)
    c.rrect(692, 756, 112, 108, 36, GREEN)
    c.circle(748, 700, 48, SKIN)
    c.ellipse(748, 668, 50, 28, (150, 92, 48))
    party_hat(c, 762, 656, 66, 80, YELLOW, RED, tilt=14)
    wide_eyes(c, 740, 702, 18, look_dx=-5)
    o_mouth(c, 736, 736, 10, 13)
    c.ellipse(706, 730, 13, 9, (246, 168, 150))
    # Gift held out with both hands.
    c.line(706, 786, 682, 828, 28, GREEN)
    c.line(792, 786, 800, 828, 28, GREEN)
    c.rrect(668, 820, 104, 82, 10, PURPLE)
    c.rect(712, 820, 16, 82, YELLOW)
    c.rect(668, 852, 104, 14, YELLOW)
    c.ellipse(700, 812, 22, 13, YELLOW)
    c.ellipse(740, 812, 22, 13, YELLOW)
    c.circle(676, 840, 16, SKIN)
    c.circle(786, 840, 16, SKIN)


def sleeping_cat(c):
    """Curled on the rug, asleep through it all, just like grandpa."""
    c.arc(412, 958, 58, 30, math.pi * 0.9, math.pi * 2.05, 16, (120, 120, 128))
    c.ellipse(358, 956, 72, 38, (150, 150, 158))
    c.circle(300, 940, 34, (150, 150, 158))
    c.polygon([(276, 920), (286, 892), (302, 916)], (150, 150, 158))
    c.polygon([(304, 914), (322, 892), (326, 920)], (150, 150, 158))
    c.polygon([(282, 916), (288, 900), (298, 914)], PINK)
    c.arc(292, 942, 13, 8, math.pi * 0.12, math.pi * 0.88, 5, INK)
    c.circle(282, 956, 5, PINK)
    for x in (352, 384, 412):
        c.arc(x, 944, 16, 26, math.pi * 1.15, math.pi * 1.85, 6, (120, 120, 128))
    text(c, "Z", 252, 862, 4, NAVY)


def scene():
    c = Canvas(W, H, WALL)
    room(c)
    decorations(c)
    grandma(c)
    chair(c)
    grandma_arm(c)
    woman_with_cake(c)
    man_with_blower(c)
    grandpa(c)
    kid_with_gift(c)
    sleeping_cat(c)
    confetti(c, [
        (286, 250, 0.4), (420, 238, 1.1), (612, 252, 0.2), (724, 300, 1.4),
        (250, 420, 0.9), (776, 396, 0.5), (300, 540, 1.2), (742, 560, 0.3),
        (368, 318, 0.7), (664, 420, 1.0), (214, 640, 0.2), (822, 640, 1.3),
        (470, 300, 0.6), (560, 268, 1.5), (160, 540, 0.8), (884, 520, 0.4),
        (404, 872, 0.9), (640, 866, 0.1), (520, 906, 1.2), (262, 820, 0.5),
        (852, 790, 1.0), (118, 700, 1.4), (930, 700, 0.7), (486, 640, 0.3),
    ])
    return c


def write_png(c, path):
    raw = bytearray()
    stride = c.w * 3
    for y in range(c.h):
        raw.append(0)
        raw += c.buf[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", c.w, c.h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    size = write_png(scene(), out)
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
