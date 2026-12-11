#!/usr/bin/env python3
"""The Fridge at 3 A.M.

A deterministic program that draws one image: a dark kitchen at night,
a fridge door standing open, warm light spilling across the floor, and
a person in pajamas caught in the glow. Pure Python standard library:
the PNG is encoded by hand (zlib + struct) and every pixel is computed
from fixed constants, so two runs produce byte-identical output.

Run:  python3 main.py          (no arguments)
Out:  $MAKEFUN_OUTPUT_DIR/image.png  (default ./output/image.png)
"""

import math
import os
import struct
import zlib

W, H = 1024, 768
OUT_NAME = "image.png"

# ---------------------------------------------------------------- canvas


class Canvas:
    """A tiny RGB raster with the few primitives the scene needs."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.buf = bytearray(w * h * 3)

    def px(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i], self.buf[i + 1], self.buf[i + 2] = rgb

    def blend(self, x, y, rgb, a):
        """Blend rgb over the pixel at (x, y); a in 0..1."""
        if 0 <= x < self.w and 0 <= y < self.h and a > 0:
            i = (y * self.w + x) * 3
            if a >= 1:
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = rgb
            else:
                b = self.buf
                b[i] = int(b[i] + (rgb[0] - b[i]) * a)
                b[i + 1] = int(b[i + 1] + (rgb[1] - b[i + 1]) * a)
                b[i + 2] = int(b[i + 2] + (rgb[2] - b[i + 2]) * a)

    def rect(self, x0, y0, x1, y1, rgb, a=1.0):
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.w, x1)
        y1 = min(self.h, y1)
        for y in range(y0, y1):
            for x in range(x0, x1):
                self.blend(x, y, rgb, a)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        """Vertical gradient rectangle."""
        h = max(1, y1 - y0)
        for y in range(y0, y1):
            t = (y - y0) / h
            c = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
            self.rect(x0, y, x1, y + 1, c)

    def hgrad_rect(self, x0, y0, x1, y1, left, right):
        w = max(1, x1 - x0)
        for x in range(x0, x1):
            t = (x - x0) / w
            c = tuple(int(left[k] + (right[k] - left[k]) * t) for k in range(3))
            self.rect(x, y0, x + 1, y1, c)

    def ellipse(self, cx, cy, rx, ry, rgb, a=1.0):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            dy = (y - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * (1 - dy * dy) ** 0.5
            for x in range(int(cx - dx), int(cx + dx) + 1):
                self.blend(x, y, rgb, a)

    def circle(self, cx, cy, r, rgb, a=1.0):
        self.ellipse(cx, cy, r, r, rgb, a)

    def poly(self, pts, rgb, a=1.0):
        """Fill a polygon by scanlines (pts: list of (x, y))."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    t = (y - y0) / (y1 - y0)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for x in range(int(xs[k]), int(xs[k + 1]) + 1):
                    self.blend(x, y, rgb, a)

    def line(self, x0, y0, x1, y1, rgb, width=1, a=1.0):
        """Thick line with round caps, drawn as circles along its path."""
        dx = x1 - x0
        dy = y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        r = max(1, width // 2)
        for s in range(steps + 1):
            t = s / steps
            self.circle(int(x0 + dx * t), int(y0 + dy * t), r, rgb, a)

    def glow(self, cx, cy, radius, rgb, peak=0.85):
        """Soft radial glow, strongest at the centre, fading to zero."""
        r2 = radius * radius
        for y in range(max(0, int(cy - radius)), min(self.h, int(cy + radius) + 1)):
            for x in range(max(0, int(cx - radius)), min(self.w, int(cx + radius) + 1)):
                d2 = (x - cx) ** 2 + (y - cy) ** 2
                if d2 < r2:
                    d = (d2 / r2) ** 0.5
                    self.blend(x, y, rgb, peak * (1 - d) * (1 - d))


# ---------------------------------------------------------------- palette

WALL_TOP = (16, 22, 44)
WALL_BOT = (28, 34, 62)
FLOOR_TOP = (44, 34, 28)
FLOOR_BOT = (24, 18, 15)
MOON = (226, 232, 245)
MOON_HALO = (150, 175, 220)
FRIDGE = (168, 176, 188)       # brushed steel, dimmed by night
FRIDGE_DK = (96, 104, 116)
WARM = (255, 196, 110)         # fridge interior light
WARM_HI = (255, 224, 160)
WARM_FLOOR = (214, 150, 74)
SILH = (13, 16, 28)            # the person, almost black
RIM = (255, 205, 130)          # warm rim light on the silhouette
CLOCK_FACE = (232, 234, 238)


# ---------------------------------------------------------------- scene

def draw_wall_and_floor(c):
    c.vgrad(0, 0, W, 560, WALL_TOP, WALL_BOT)
    c.vgrad(0, 560, W, H, FLOOR_TOP, FLOOR_BOT)
    for bx in range(0, W, 128):                       # floor boards
        c.line(bx, 560, bx - 40, H, (20, 15, 12), 2, 0.55)
    c.line(0, 560, W, 560, (12, 10, 9), 3, 0.8)
    c.rect(0, 540, W, 560, (22, 26, 46))             # skirting board


def draw_window(c):
    """Left wall: a window with the moon and cold blue light."""
    c.rect(52, 96, 268, 372, (8, 12, 30))
    c.vgrad(60, 104, 260, 364, (74, 102, 148), (38, 54, 88))
    for (sx, sy) in [(96, 140), (228, 130), (210, 330), (84, 320)]:
        c.circle(sx, sy, 2, MOON, 0.8)               # stars
    c.glow(160, 168, 90, MOON_HALO, 0.5)
    c.circle(160, 168, 34, MOON)
    c.circle(150, 160, 7, (200, 208, 226))           # craters
    c.circle(172, 178, 5, (205, 212, 230))
    c.circle(166, 154, 4, (210, 216, 232))
    c.rect(156, 104, 164, 364, (8, 12, 30))          # crossbars
    c.rect(60, 230, 260, 238, (8, 12, 30))
    c.rect(52, 96, 268, 104, (30, 34, 52))           # frame
    c.rect(52, 364, 268, 372, (30, 34, 52))
    # moonlight shaft across the floor
    c.poly([(70, 372), (250, 372), (430, 768), (150, 768)],
           (96, 128, 178), 0.10)
    c.poly([(120, 372), (220, 372), (330, 768), (210, 768)],
           (120, 155, 205), 0.08)


def draw_clock(c):
    """Wall clock showing 3:00, clear of the fridge and the open door."""
    cx, cy = 430, 135
    c.circle(cx, cy, 58, (6, 8, 18))
    c.circle(cx, cy, 52, CLOCK_FACE)
    for k in range(12):
        ang = k * math.pi / 6
        x0 = cx + int(44 * math.sin(ang))
        y0 = cy - int(44 * math.cos(ang))
        x1 = cx + int(48 * math.sin(ang))
        y1 = cy - int(48 * math.cos(ang))
        c.line(x0, y0, x1, y1, (40, 44, 58), 3)
    c.line(cx, cy, cx + 26, cy, (24, 26, 36), 5)     # hour hand -> 3
    c.line(cx, cy, cx, cy - 36, (24, 26, 36), 4)     # minute hand -> 12
    c.circle(cx, cy, 5, (24, 26, 36))


def draw_counter(c):
    """Counter left of the fridge, with a kettle, a tipped mug, a cat."""
    c.rect(300, 470, 620, 492, (58, 44, 34))
    c.rect(300, 492, 620, 560, (34, 28, 44))
    c.rect(300, 492, 620, 500, (20, 16, 26))
    # kettle
    c.ellipse(360, 452, 26, 18, (70, 74, 84))
    c.rect(352, 424, 366, 440, (70, 74, 84))
    c.line(386, 440, 402, 428, (70, 74, 84), 5)
    # tipped mug and a spoon
    c.rect(470, 452, 492, 470, (150, 90, 80))
    c.ellipse(494, 461, 6, 9, (150, 90, 80))
    c.line(520, 468, 556, 462, (150, 152, 160), 3)
    # cat sitting on the counter, watching the fridge
    c.ellipse(430, 458, 22, 12, SILH)
    c.circle(452, 442, 10, SILH)
    c.poly([(446, 434), (450, 424), (456, 434)], SILH)   # ears
    c.poly([(456, 434), (460, 424), (464, 434)], SILH)
    c.line(410, 452, 398, 440, SILH, 5)                  # tail


def draw_fridge(c):
    """Fridge body, glowing interior, and the door swung open."""
    fx0, fy0, fx1, fy1 = 640, 120, 940, 640
    c.rect(fx0, fy0, fx1, fy1, FRIDGE_DK)
    c.hgrad_rect(fx0 + 4, fy0 + 4, fx1 - 4, fy1 - 4,
                 (150, 158, 172), (186, 194, 204))
    c.line(fx0, 250, fx1, 250, (120, 128, 140), 3)    # freezer seam
    c.rect(906, 140, 916, 236, (120, 128, 140))       # handles
    c.rect(906, 268, 916, 380, (120, 128, 140))

    # interior cavity, lit warm
    ix0, iy0, ix1, iy1 = 660, 140, 830, 620
    c.rect(ix0, iy0, ix1, iy1, (60, 40, 18))
    c.glow(745, 380, 260, WARM, 0.9)
    c.rect(ix0, iy0, ix1, iy1, WARM_HI, 0.28)
    for sy in (250, 370, 490):                        # shelves
        c.rect(ix0, sy, ix1, sy + 8, (210, 170, 110))
    # top shelf: jars and a bottle
    c.rect(686, 206, 714, 236, (200, 130, 74))
    c.ellipse(700, 232, 16, 12, (190, 120, 70))
    c.rect(690, 198, 710, 208, (120, 70, 40))
    c.rect(738, 210, 758, 238, (168, 70, 66))
    c.ellipse(748, 234, 12, 10, (150, 60, 60))
    c.rect(742, 200, 754, 212, (90, 40, 40))
    c.rect(782, 196, 806, 250, (90, 130, 70))        # green bottle
    c.rect(790, 186, 798, 198, (60, 90, 50))
    # middle shelf: the half-empty milk carton and eggs
    c.poly([(700, 370), (724, 370), (720, 318), (704, 318)], (245, 244, 238))
    c.poly([(704, 318), (720, 318), (716, 306), (708, 306)], (220, 220, 216))
    c.rect(702, 344, 722, 370, (90, 140, 210))       # blue label
    c.line(700, 330, 724, 330, (200, 200, 196), 2)   # milk level
    c.rect(748, 350, 772, 364, (225, 215, 200))       # egg carton
    c.ellipse(760, 362, 12, 8, (240, 235, 220))
    c.circle(754, 356, 3, (250, 245, 235))
    c.circle(766, 356, 3, (250, 245, 235))
    # bottom shelf: leftovers, a bowl, a jar of pickles
    c.rect(678, 462, 722, 480, (225, 225, 220))
    c.ellipse(700, 478, 22, 10, (210, 210, 205))
    c.rect(750, 452, 774, 482, (140, 175, 105))
    c.ellipse(762, 480, 14, 10, (120, 160, 90))
    c.rect(754, 444, 770, 454, (90, 110, 70))
    c.rect(798, 458, 814, 480, (210, 160, 95))
    c.ellipse(806, 478, 10, 8, (200, 150, 90))

    # door, swung open toward the viewer (left), same height as the body
    door = [(660, 112), (660, 648), (505, 660), (505, 100)]
    c.poly(door, (128, 136, 148))
    c.line(660, 112, 660, 648, (200, 208, 218), 3)   # hinge edge highlight
    c.line(505, 100, 505, 660, (90, 96, 106), 3)     # outer edge
    c.line(518, 118, 518, 642, (150, 158, 170), 2)   # inner panel line
    # sticky note on the door
    c.poly([(528, 300), (576, 300), (576, 348), (528, 348)], (255, 236, 130))
    c.line(536, 314, 568, 314, (60, 60, 50), 2)
    c.line(536, 326, 560, 326, (60, 60, 50), 2)
    c.line(536, 338, 566, 338, (60, 60, 50), 2)
    # bottles on the door shelf, edge-on
    c.rect(522, 420, 540, 470, (180, 120, 60))
    c.rect(546, 430, 562, 470, (120, 140, 90))

    # warm light spilling onto the floor
    c.poly([(660, 620), (830, 620), (980, 768), (560, 768)],
           WARM_FLOOR, 0.30)
    c.poly([(700, 620), (800, 620), (900, 768), (640, 768)],
           WARM, 0.22)
    c.glow(745, 640, 200, WARM, 0.35)


def draw_person(c):
    """The person in pajamas, silhouetted in the fridge glow."""
    # legs, slightly apart
    c.poly([(594, 768), (618, 768), (612, 640), (598, 640)], SILH)
    c.poly([(622, 768), (646, 768), (630, 640), (616, 640)], SILH)
    c.ellipse(606, 764, 14, 6, (30, 22, 26))         # slippers
    c.ellipse(636, 764, 14, 6, (30, 22, 26))
    # loose pajama top
    c.poly([(584, 640), (654, 640), (648, 518), (590, 518)], SILH)
    c.line(596, 560, 642, 560, (70, 60, 90), 2, 0.5)  # pajama stripes
    c.line(594, 600, 644, 600, (70, 60, 90), 2, 0.5)
    # head in profile toward the fridge, messy hair
    c.circle(620, 486, 26, SILH)
    c.ellipse(612, 464, 24, 12, SILH)
    c.circle(604, 458, 8, SILH)                       # hair tuft
    c.poly([(634, 472), (650, 480), (636, 488)], SILH)  # nose hint
    # one arm reaching into the fridge, one hanging
    c.line(642, 536, 700, 505, SILH, 16)
    c.circle(700, 505, 9, SILH)
    c.line(592, 536, 580, 620, SILH, 14)
    # warm rim light on the fridge-facing edge only
    c.line(650, 524, 646, 636, RIM, 2, 0.55)
    c.line(644, 472, 648, 498, RIM, 2, 0.5)


def draw_floor_details(c):
    """Crumbs on the floor near the fridge."""
    for (x, y, r) in [(560, 700, 2), (580, 716, 3), (600, 690, 2),
                      (700, 730, 3), (730, 712, 2), (760, 742, 2),
                      (540, 730, 2), (860, 720, 3), (880, 742, 2)]:
        c.circle(x, y, r, (120, 96, 64))


def draw_vignette(c):
    """Darken the corners so the glow reads as the centre of the night."""
    for y in range(H):
        for x in range(W):
            dx = (x - 512) / 512.0
            dy = (y - 384) / 384.0
            d = dx * dx + dy * dy
            if d > 1.0:
                c.blend(x, y, (0, 0, 0), min(0.45, (d - 1.0) * 0.5))


def draw(c: Canvas):
    draw_wall_and_floor(c)
    draw_window(c)
    draw_clock(c)
    draw_counter(c)
    draw_fridge(c)
    draw_person(c)
    draw_floor_details(c)
    draw_vignette(c)


# ---------------------------------------------------------------- PNG

def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(
        ">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def encode_png(c: Canvas):
    raw = bytearray()
    stride = c.w * 3
    for y in range(c.h):
        raw.append(0)  # filter: none
        raw += c.buf[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", c.w, c.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "./output"
    os.makedirs(out_dir, exist_ok=True)
    c = Canvas(W, H)
    draw(c)
    path = os.path.join(out_dir, OUT_NAME)
    with open(path, "wb") as f:
        f.write(encode_png(c))
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
