#!/usr/bin/env python3
"""Caption-free cartoon: a giant orange cat sleeps through its alarm clock.

Pure-stdlib renderer. Draws at 2x and box-downsamples to a 1024x1024 PNG.
Writes /output/entry.png when that directory exists, else ./entry.png.
"""
import math
import os
import struct
import zlib

SS = 2
W = H = 1024
CW = CH = W * SS

INK = (91, 52, 39)
ORANGE = (245, 154, 35)
ORANGE_D = (214, 110, 20)
CREAM = (255, 243, 214)
PINK = (255, 150, 168)
RED = (232, 57, 70)
RED_D = (178, 34, 52)
TEAL = (46, 196, 182)
BLUE = (84, 172, 235)
YELLOW = (255, 209, 63)
WHITE = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.buf = bytearray(CW * CH * 3)

    def hspan(self, y, x0, x1, color):
        if y < 0 or y >= CH:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(CW - 1, int(round(x1)))
        if x1 < x0:
            return
        row = y * CW * 3
        seg = bytes(color) * (x1 - x0 + 1)
        self.buf[row + x0 * 3: row + (x1 + 1) * 3] = seg

    def vgrad(self, top, bottom, y0=0, y1=H):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.hspan(yy, 0, CW - 1, c)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2)
        eyt = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
        # (u/rx)^2 + (v/ry)^2 <= 1, u = ca*dx + sa*dy, v = -sa*dx + ca*dy
        A = (ca / rx) ** 2 + (sa / ry) ** 2
        for y in range(int(cy - eyt), int(cy + eyt) + 1):
            dy = y - cy
            B = 2 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
            C = (sa * dy / rx) ** 2 + (ca * dy / ry) ** 2 - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            self.hspan(y, cx + (-B - sq) / (2 * A), cx + (-B + sq) / (2 * A), color)

    def ellipse_o(self, cx, cy, rx, ry, color, rot=0.0, ow=7):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
        self.ellipse(cx, cy, rx, ry, color, rot)

    def poly(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.hspan(y, xs[i], xs[i + 1], color)

    def poly_o(self, pts, color, ow=7):
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        big = []
        for x, y in pts:
            dx, dy = x - cx, y - cy
            d = math.hypot(dx, dy) or 1
            big.append((x + dx / d * ow, y + dy / d * ow))
        self.poly(big, INK)
        self.poly(pts, color)

    def stamp(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def line(self, x0, y0, x1, y1, w, color):
        d = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(d / max(1.0, w * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2, color)

    def line_o(self, x0, y0, x1, y1, w, color, ow=6):
        self.line(x0, y0, x1, y1, w + ow * 2, INK)
        self.line(x0, y0, x1, y1, w, color)

    def curve(self, pts, w, color):
        # Catmull-Rom through pts, stamped as a thick stroke.
        p = [pts[0]] + list(pts) + [pts[-1]]
        for i in range(len(p) - 3):
            p0, p1, p2, p3 = p[i], p[i + 1], p[i + 2], p[i + 3]
            steps = 26
            prev = None
            for s in range(steps + 1):
                t = s / steps
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                           (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                           (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                           (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                           (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                if prev is not None:
                    self.line(prev[0], prev[1], x, y, w, color)
                prev = (x, y)

    def curve_o(self, pts, w, color, ow=6):
        self.curve(pts, w + ow * 2, INK)
        self.curve(pts, w, color)

    def arc(self, cx, cy, r, a0, a1, w, color, ry=None):
        ry = r if ry is None else ry
        steps = max(8, int(abs(a1 - a0) * r / 6))
        prev = None
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            x, y = cx + r * math.cos(a), cy + ry * math.sin(a)
            if prev is not None:
                self.line(prev[0], prev[1], x, y, w, color)
            prev = (x, y)

    def rrect(self, x, y, w, h, r, color):
        self.poly([(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
                   (x + w - r, y + h), (x + r, y + h), (x, y + h - r), (x, y + r)], color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + w - r, y + h - r), (x + r, y + h - r)):
            self.stamp(cx, cy, r, color)

    def rrect_o(self, x, y, w, h, r, color, ow=7):
        self.rrect(x - ow, y - ow, w + ow * 2, h + ow * 2, r + ow, INK)
        self.rrect(x, y, w, h, r, color)

    def star(self, cx, cy, r, color, rot=-90):
        pts = []
        for i in range(10):
            a = math.radians(rot + i * 36)
            rad = r if i % 2 == 0 else r * 0.45
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.poly_o(pts, color, 4)

    def drop(self, cx, cy, r, color, ang=-90):
        pts = []
        for i in range(28):
            t = i / 28 * 2 * math.pi
            # teardrop: narrow at the top
            rr = r * (0.72 + 0.28 * math.sin(t))
            x = rr * math.cos(t)
            y = rr * math.sin(t) - (r * 0.9 if math.sin(t) < -0.7 else 0)
            a = math.radians(ang + 90)
            pts.append((cx + x * math.cos(a) - y * math.sin(a),
                        cy + x * math.sin(a) + y * math.cos(a)))
        self.poly_o(pts, color, 4)
        self.stamp(cx - r * 0.3, cy + r * 0.25, r * 0.22, WHITE)


def room(c):
    c.vgrad((255, 240, 205), (255, 214, 160), 0, 780)
    # sunbeams from the window
    for pts in ([(300, 90), (760, 780), (560, 780), (300, 300)],
                [(90, 330), (430, 780), (250, 780), (90, 470)]):
        c.poly(pts, (255, 226, 150))
    # window with morning sun
    c.rrect_o(56, 48, 288, 300, 26, (168, 224, 255), 9)
    c.stamp(150, 140, 52, YELLOW)
    c.stamp(150, 140, 40, (255, 226, 110))
    for ang in range(0, 360, 45):
        a = math.radians(ang)
        c.line(150 + 62 * math.cos(a), 140 + 62 * math.sin(a),
               150 + 84 * math.cos(a), 140 + 84 * math.sin(a), 11, (255, 183, 49))
    for cx, cy, r in ((252, 128, 30), (286, 140, 24), (222, 142, 22),
                      (128, 268, 26), (162, 280, 20)):
        c.stamp(cx, cy, r, WHITE)
    for bx, by in ((258, 226), (300, 258)):
        c.arc(bx - 13, by, 13, 200, 340, 6, INK, ry=10)
        c.arc(bx + 13, by, 13, 200, 340, 6, INK, ry=10)
    c.line(200, 52, 200, 344, 12, WHITE)
    c.line(60, 198, 340, 198, 12, WHITE)
    c.rrect_o(40, 340, 320, 26, 10, (255, 170, 120), 6)
    # bunting, top right
    c.curve([(560, 34), (740, 92), (930, 40), (1024, 66)], 6, INK)
    cols = [RED, TEAL, YELLOW, PINK, BLUE, (150, 220, 120)]
    for i in range(9):
        t = i / 8
        x = 575 + t * 430
        y = 44 + math.sin(t * math.pi) * 44 - t * 6
        c.poly_o([(x, y), (x + 42, y + 4), (x + 20, y + 52)], cols[i % len(cols)], 4)
    # floor
    c.poly([(0, 780), (1024, 780), (1024, 1024), (0, 1024)], (232, 168, 107))
    c.line(0, 780, 1024, 780, 8, INK)
    for i, y in enumerate((838, 902, 968)):
        c.line(0, y, 1024, y, 5, (205, 138, 82))
    for x, y in ((180, 838), (560, 838), (880, 902), (330, 902), (700, 968), (120, 968)):
        c.line(x, y, x, y + 60, 5, (205, 138, 82))
    # rug
    c.ellipse_o(575, 852, 472, 148, TEAL, ow=8)
    c.ellipse(575, 852, 408, 116, (94, 219, 205))
    c.ellipse(575, 852, 330, 86, TEAL)
    for i in range(14):
        a = math.radians(i * 360 / 14)
        c.stamp(575 + 440 * math.cos(a), 852 + 132 * math.sin(a), 11, YELLOW)


def cushion(c):
    c.ellipse_o(625, 742, 432, 168, (255, 143, 171), ow=9)
    c.ellipse(625, 726, 392, 140, (255, 170, 196))
    for i in range(12):
        a = math.radians(15 + i * 30)
        x, y = 625 + 398 * math.cos(a), 738 + 146 * math.sin(a)
        if y > 700:
            c.stamp(x, y, 13, (255, 205, 222))
    c.arc(625, 742, 432, 18, 162, 10, (232, 105, 143), ry=168)


def cat_tail(c):
    pts = [(900, 700), (986, 606), (984, 462), (912, 352), (820, 340)]
    c.curve_o(pts, 74, ORANGE, 8)
    for x, y, a in ((980, 540, 78), (962, 420, 55), (892, 358, 18)):
        c.line(x - 30 * math.cos(math.radians(a)), y - 30 * math.sin(math.radians(a)),
               x + 30 * math.cos(math.radians(a)), y + 30 * math.sin(math.radians(a)),
               17, ORANGE_D)
    c.stamp(820, 340, 38, CREAM)
    c.arc(820, 340, 38, 120, 300, 7, INK)


def cat_body(c):
    c.ellipse_o(648, 606, 362, 214, ORANGE, rot=-7, ow=9)
    # back stripes
    for x, y, ln, a in ((560, 438, 62, 78), (660, 420, 70, 84), (762, 436, 66, 96),
                        (852, 486, 58, 112), (472, 472, 52, 62)):
        c.line(x, y, x + ln * math.cos(math.radians(a)),
               y + ln * math.sin(math.radians(a)), 20, ORANGE_D)
    c.ellipse(672, 664, 238, 128, CREAM, rot=-7)
    c.arc(672, 664, 238, 8, 172, 7, (238, 205, 160), ry=128)
    # hind leg + paw, right
    c.ellipse_o(884, 726, 138, 82, ORANGE, rot=18, ow=8)
    c.ellipse_o(950, 772, 76, 52, ORANGE, rot=18, ow=7)
    for dx in (-38, 0, 38):
        c.line(950 + dx, 788, 954 + dx, 816, 7, INK)
    # tucked front paw under the chin
    c.ellipse_o(540, 606, 98, 56, ORANGE, rot=24, ow=8)
    c.ellipse(584, 632, 52, 34, CREAM, rot=24)
    for dx in (-24, 4, 32):
        c.line(584 + dx, 608, 590 + dx, 636, 6, INK)


def cat_head(c):
    # ears
    c.poly_o([(300, 356), (272, 196), (420, 262)], ORANGE, 8)
    c.poly_o([(566, 356), (600, 196), (452, 262)], ORANGE, 8)
    c.poly([(312, 322), (298, 238), (382, 276)], PINK)
    c.poly([(552, 322), (566, 238), (484, 276)], PINK)
    c.ellipse_o(434, 438, 192, 172, ORANGE, ow=9)
    # forehead stripes
    for x in (384, 434, 484):
        c.line(x, 282, x + (x - 434) // 6, 332, 17, ORANGE_D)
    for x, y in ((272, 470), (596, 470)):
        c.line(x, y, x + (34 if x < 434 else -34), y + 26, 15, ORANGE_D)
    # muzzle + chin
    c.ellipse(434, 514, 118, 76, CREAM)
    c.ellipse(366, 548, 34, 20, (255, 183, 197))
    c.ellipse(502, 548, 34, 20, (255, 183, 197))
    # blissfully closed eyes
    c.arc(358, 438, 44, 18, 162, 13, INK, ry=34)
    c.arc(510, 438, 44, 18, 162, 13, INK, ry=34)
    for x, s in ((316, -1), (552, 1)):
        c.line(x, 452, x + 20 * s, 466, 8, INK)
    # nose + tiny mouth
    c.poly_o([(412, 486), (456, 486), (434, 512)], (240, 96, 128), 5)
    c.arc(414, 516, 21, 8, 168, 8, INK, ry=17)
    c.arc(454, 516, 21, 8, 168, 8, INK, ry=17)
    # whiskers
    for s in (-1, 1):
        for dy, tilt in ((-16, -14), (4, 2), (24, 18)):
            x0 = 434 + s * 92
            c.line(x0, 500 + dy, x0 + s * 108, 500 + dy + tilt, 6, (150, 96, 70))
    # sleep bubbles drifting up from the nose
    for x, y, r in ((644, 352, 16), (688, 284, 26), (752, 200, 40), (834, 122, 29)):
        c.ellipse_o(x, y, r, r, (196, 232, 255), ow=5)
        c.stamp(x - r * 0.34, y - r * 0.34, r * 0.24, WHITE)


def clock(c):
    cx, cy, r = 208, 884, 108
    # kicking legs + shoes
    c.line_o(166, 970, 130, 1000, 20, INK, 0)
    c.line_o(256, 970, 296, 996, 20, INK, 0)
    c.ellipse_o(120, 1002, 40, 19, RED_D, rot=-14, ow=6)
    c.ellipse_o(308, 998, 40, 19, RED_D, rot=16, ow=6)
    # arms: megaphone left, cymbal right
    c.line_o(118, 866, 66, 806, 22, RED, 6)
    c.line_o(300, 872, 372, 842, 22, RED, 6)
    c.stamp(66, 806, 17, CREAM)
    c.arc(66, 806, 17, 0, 360, 6, INK)
    # megaphone cone aimed up at the cat's ear
    c.poly_o([(76, 820), (22, 700), (126, 660), (102, 792)], BLUE, 7)
    c.ellipse_o(72, 682, 58, 32, (140, 205, 255), rot=-36, ow=7)
    c.ellipse(72, 682, 35, 18, (38, 84, 140), rot=-36)
    c.line(50, 736, 112, 706, 10, WHITE)
    # cymbal, clear of the cat's leg
    c.ellipse_o(406, 828, 54, 20, YELLOW, rot=-24, ow=6)
    c.stamp(406, 820, 13, (255, 183, 49))
    c.arc(406, 820, 13, 180, 360, 5, INK)
    for rr in (68, 90):
        c.arc(406, 828, rr, -70, 30, 8, (255, 183, 49), ry=rr * 0.62)
    # bells flanking the paw that pins the clock's top
    c.line_o(152, 806, 122, 766, 16, INK, 0)
    c.line_o(266, 806, 298, 766, 16, INK, 0)
    c.ellipse_o(110, 756, 58, 39, RED, rot=-34, ow=7)
    c.ellipse(92, 742, 26, 13, (255, 140, 140), rot=-34)
    c.ellipse_o(310, 756, 58, 39, RED, rot=34, ow=7)
    c.ellipse(292, 742, 26, 13, (255, 140, 140), rot=34)
    c.stamp(210, 752, 15, RED)
    c.arc(210, 752, 15, 0, 360, 6, INK)
    # body + face
    c.ellipse_o(cx, cy, r, r, RED, ow=9)
    c.ellipse(cx, cy, r - 20, r - 20, CREAM)
    for i in range(12):
        a = math.radians(i * 30)
        c.stamp(cx + 72 * math.cos(a), cy + 72 * math.sin(a),
                7 if i % 3 == 0 else 4.5, INK)
    # bulging eyes staring up at the cat
    for ex in (168, 248):
        c.ellipse_o(ex, 856, 29, 33, WHITE, ow=6)
        c.stamp(ex + 10, 842, 11, INK)
        c.stamp(ex + 14, 838, 4, WHITE)
    c.line(138, 812, 190, 828, 11, INK)
    c.line(278, 812, 226, 828, 11, INK)
    # clock hands between eyes and mouth
    c.line(cx, 898, cx - 30, 872, 9, INK)
    c.line(cx, 898, cx + 36, 880, 9, INK)
    c.stamp(cx, 898, 9, RED_D)
    # wide-open shouting mouth
    c.ellipse_o(cx, 944, 36, 38, (122, 26, 40), ow=6)
    c.ellipse(cx, 966, 24, 14, (240, 96, 128))
    c.ellipse(cx, 918, 30, 12, WHITE)
    c.line(cx, 908, cx, 928, 5, (200, 200, 200))
    # ringing motion + sweat + stars
    for rr in (88, 118):
        c.arc(110, 756, rr, 150, 265, 10, RED, ry=rr * 0.8)
        c.arc(310, 756, rr, -85, 30, 10, RED, ry=rr * 0.8)
    for x, y, r, a in ((52, 880, 17, -50), (368, 716, 15, 40), (128, 612, 14, -30)):
        c.drop(x, y, r, (120, 205, 255), a)
    c.star(52, 560, 26, YELLOW)
    c.star(420, 660, 20, YELLOW)
    # sound waves rolling toward the cat's ear
    for rr in (56, 94, 132):
        c.arc(98, 668, rr, -58, 8, 11, (255, 120, 60), ry=rr * 0.8)


def snooze_paw(c):
    # the cat's front leg drapes down and pins the clock by its top
    c.curve_o([(452, 628), (384, 678), (316, 712), (262, 732)], 78, ORANGE, 8)
    c.ellipse_o(244, 740, 100, 58, ORANGE, rot=-10, ow=8)
    for x, y in ((182, 768), (240, 780), (298, 770)):
        c.arc(x, y, 24, 15, 165, 7, INK, ry=18)
    c.line(424, 614, 386, 656, 16, ORANGE_D)
    c.line(360, 660, 326, 698, 16, ORANGE_D)


def props(c):
    # tipped water bucket + puddle (already tried that)
    c.ellipse(468, 966, 104, 26, (150, 216, 255))
    c.ellipse(468, 962, 76, 18, (196, 236, 255))
    c.poly_o([(408, 884), (516, 884), (500, 962), (424, 962)], BLUE, 7)
    c.ellipse_o(462, 884, 54, 17, (196, 236, 255), ow=6)
    c.arc(462, 884, 58, 180, 360, 8, INK, ry=52)
    c.line(424, 922, 502, 922, 10, WHITE)
    for x, y in ((388, 946), (548, 950), (520, 918)):
        c.drop(x, y, 12, (120, 205, 255), 160)
    # drum with snapped sticks
    c.poly_o([(584, 896), (712, 896), (712, 962), (584, 962)], RED, 7)
    c.ellipse_o(648, 896, 64, 20, CREAM, ow=6)
    for i in range(4):
        x = 596 + i * 34
        c.poly([(x, 918), (x + 17, 946), (x + 34, 918)], YELLOW)
    c.line_o(560, 972, 622, 930, 11, (210, 160, 100), 4)
    c.line_o(646, 918, 700, 884, 11, (210, 160, 100), 4)
    c.stamp(706, 880, 13, (230, 190, 130))
    c.arc(706, 880, 13, 0, 360, 5, INK)
    c.line_o(736, 968, 700, 928, 11, (210, 160, 100), 4)
    # spilled coffee
    c.ellipse(806, 968, 84, 22, (146, 92, 54))
    c.ellipse(806, 964, 56, 14, (176, 116, 72))
    c.poly_o([(758, 916), (812, 928), (800, 968), (752, 954)], WHITE, 6)
    c.line(758, 936, 806, 946, 9, RED)
    c.arc(816, 944, 17, -70, 110, 8, INK)
    # tickle feather, dropped
    c.ellipse_o(386, 896, 62, 24, (255, 205, 222), rot=-38, ow=6)
    c.line(340, 930, 432, 862, 7, (220, 130, 160))
    for t in (0.25, 0.45, 0.65, 0.85):
        x, y = 340 + 92 * t, 930 - 68 * t
        c.line(x, y, x - 6, y - 26, 5, (240, 160, 190))
        c.line(x, y, x + 22, y + 12, 5, (240, 160, 190))
    # rubber chicken, upside down, legs in the air
    c.line_o(918, 884, 896, 824, 13, (255, 183, 49), 4)
    c.line_o(952, 888, 968, 826, 13, (255, 183, 49), 4)
    for x, y in ((896, 820), (968, 822)):
        for dx in (-14, 0, 14):
            c.line(x, y, x + dx, y - 18, 7, (255, 183, 49))
    c.ellipse_o(934, 922, 66, 50, YELLOW, rot=24, ow=7)
    c.arc(934, 922, 40, 20, 200, 7, (230, 170, 40), ry=30)
    c.ellipse_o(872, 950, 34, 30, YELLOW, ow=6)
    for dx in (-16, 0, 16):
        c.stamp(872 + dx, 920, 12, RED)
    c.poly_o([(842, 946), (812, 958), (844, 968)], (255, 140, 40), 5)
    c.arc(876, 946, 11, 15, 165, 6, INK, ry=9)
    # a sprung coil bouncing away from the clock
    for i in range(4):
        c.arc(352 + i * 4, 972 - i * 17, 20 - i * 2, 0, 300, 7, (140, 150, 165), ry=13)


def render():
    c = Canvas()
    room(c)
    cushion(c)
    cat_tail(c)
    cat_body(c)
    cat_head(c)
    clock(c)
    snooze_paw(c)
    props(c)
    # box downsample 2x -> 1024x1024
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            o = (y * W + x) * 3
            for ch in range(3):
                s = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * CW + x * SS) * 3 + ch
                    for dx in range(SS):
                        s += c.buf[base + dx * 3]
                out[o + ch] = s // (SS * SS)
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += rgb[y * W * 3:(y + 1) * W * 3]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    rgb = render()
    target = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    size = write_png(target, rgb)
    print(f"wrote {target} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
