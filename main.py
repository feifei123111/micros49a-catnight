"""Night shift, second sitting: one cat, one till, 3:07 a.m.

Pure stdlib, no Pillow. A small Canvas class paints the scene at
double size and box-downsamples to 1024x1024, so every edge lands
anti-aliased and the PNG bytes are identical on every run.

What changed in this sitting: Miso now wears a staff visor, yawns
mid-scan, and floats a trail of Zzz toward the neon sign; the till
rings up $3.07 because the clock and the total agree; string
lights and a wet-floor sheen sell the hour better than a wall.
"""
import math
import struct
import zlib
from os import environ, makedirs
from os.path import join

EDGE = 1024
SCALE = 2
SPAN = EDGE * SCALE

INK = (30, 28, 44)
CREAM = (252, 240, 216)
FUR = (244, 152, 64)
FUR_DEEP = (198, 104, 36)
FUR_SOFT = (253, 216, 164)
PINK = (246, 142, 152)
TEAL = (16, 130, 130)
TEAL_DEEP = (10, 92, 100)
GOLD = (253, 198, 86)
RED = (234, 74, 74)
MINT = (152, 242, 172)
PAPER = (255, 253, 242)

# 5x7 glyphs packed as slash-joined rows; only letters the shop signs.
GLYPHS = {
    "O": "01110/10001/10001/10001/10001/10001/01110",
    "P": "11110/10001/10001/11110/10000/10000/10000",
    "E": "11111/10000/10000/11110/10000/10000/11111",
    "N": "10001/11001/10101/10011/10001/10001/10001",
    "H": "10001/10001/10001/11111/10001/10001/10001",
    "M": "10001/11011/10101/10101/10001/10001/10001",
    "I": "01110/00100/00100/00100/00100/00100/01110",
    "S": "01111/10000/10000/01110/00001/00001/11110",
    "T": "11111/00100/00100/00100/00100/00100/00100",
    "U": "10001/10001/10001/10001/10001/10001/01110",
    "A": "01110/10001/10001/11111/10001/10001/10001",
    "R": "11110/10001/10001/11110/10100/10010/10001",
    "Z": "11111/00001/00010/00100/01000/10000/11111",
    "2": "01110/10001/00001/00110/01000/10000/11111",
    "4": "00010/00110/01010/10010/11111/00010/00010",
    "3": "11110/00001/00001/01110/00001/00001/11110",
    "0": "01110/10001/10011/10101/11001/10001/01110",
    "7": "11111/00001/00010/00100/01000/01000/01000",
    "$": "00100/01111/10100/01110/00101/11110/00100",
    ".": "00000/00000/00000/00000/00000/00110/00110",
    " ": "00000/00000/00000/00000/00000/00000/00000",
}


class Canvas:
    """RGB framebuffer at supersampled size, painted by scanlines."""

    def __init__(self):
        self.px = bytearray(SPAN * SPAN * 3)

    def run(self, y, x0, x1, colour):
        if 0 <= y < SPAN:
            lo, hi = max(0, int(x0)), min(SPAN - 1, int(x1))
            if hi >= lo:
                start = (y * SPAN + lo) * 3
                self.px[start:start + (hi - lo + 1) * 3] = \
                    bytes(colour) * (hi - lo + 1)

    def box(self, x, y, w, h, colour):
        for yy in range(int(y * SCALE), int((y + h) * SCALE)):
            self.run(yy, x * SCALE, (x + w) * SCALE - 1, colour)

    def ellipse(self, cx, cy, rx, ry, colour):
        for yy in range(int((cy - ry) * SCALE),
                        int((cy + ry) * SCALE) + 1):
            t = (yy / SCALE - cy) / ry
            if abs(t) <= 1:
                half = rx * math.sqrt(1 - t * t)
                self.run(yy, (cx - half) * SCALE,
                         (cx + half) * SCALE, colour)

    def disc(self, cx, cy, r, colour):
        self.ellipse(cx, cy, r, r, colour)

    def roundbox(self, x, y, w, h, r, colour):
        self.box(x + r, y, w - 2 * r, h, colour)
        self.box(x, y + r, w, h - 2 * r, colour)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.disc(cx, cy, r, colour)

    def poly(self, points, colour):
        ys = [p[1] for p in points]
        edges = list(zip(points, points[1:] + points[:1]))
        for yy in range(int(min(ys) * SCALE),
                        int(max(ys) * SCALE) + 1):
            y = yy / SCALE
            hits = sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                          for (x1, y1), (x2, y2) in edges
                          if (y1 <= y < y2) or (y2 <= y < y1))
            for a, b in zip(hits[::2], hits[1::2]):
                self.run(yy, a * SCALE, b * SCALE, colour)

    def stroke(self, x1, y1, x2, y2, width, colour):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SCALE))
        for i in range(steps + 1):
            t = i / steps
            self.disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                      width / 2, colour)

    def arc(self, cx, cy, r, start, stop, width, colour):
        steps = max(4, int(abs(stop - start) * r / 4))
        prev = None
        for i in range(steps + 1):
            a = start + (stop - start) * i / steps
            here = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev:
                self.stroke(prev[0], prev[1], here[0], here[1],
                            width, colour)
            prev = here

    def wash(self, cx, cy, rx, ry, colour, alpha):
        """Translucent ellipse: neon spill, lamplight, floor sheen."""
        for yy in range(int((cy - ry) * SCALE),
                        int((cy + ry) * SCALE) + 1):
            t = (yy / SCALE - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            lo = max(0, int((cx - half) * SCALE))
            hi = min(SPAN, int((cx + half) * SCALE))
            for xx in range(lo, hi):
                i = (yy * SPAN + xx) * 3
                for c in range(3):
                    self.px[i + c] = int(self.px[i + c] * (1 - alpha)
                                         + colour[c] * alpha)

    def label(self, x, y, text, scale, colour):
        for ch in text:
            for row, bits in enumerate(GLYPHS[ch].split("/")):
                for col, bit in enumerate(bits):
                    if bit == "1":
                        self.box(x + col * scale, y + row * scale,
                                 scale, scale, colour)
            x += 6 * scale
        return x

    def shrink(self):
        out = bytearray(EDGE * EDGE * 3)
        for y in range(EDGE):
            for x in range(EDGE):
                totals = [0, 0, 0]
                for dy in (0, 1):
                    base = ((2 * y + dy) * SPAN + 2 * x) * 3
                    for dx in (0, 1):
                        i = base + dx * 3
                        totals[0] += self.px[i]
                        totals[1] += self.px[i + 1]
                        totals[2] += self.px[i + 2]
                j = (y * EDGE + x) * 3
                out[j:j + 3] = bytes(v // 4 for v in totals)
        return out


def room(cv):
    top, bottom = (26, 46, 68), (15, 30, 50)
    for yy in range(SPAN):
        t = yy / SPAN
        cv.run(yy, 0, SPAN - 1,
               tuple(int(top[c] + (bottom[c] - top[c]) * t)
                     for c in range(3)))
    cv.box(0, 786, EDGE, EDGE - 786, (40, 32, 56))
    for gx in range(0, EDGE + 1, 128):
        cv.stroke(gx, 786, gx - 64, EDGE, 3, (56, 45, 76))
    cv.stroke(0, 786, EDGE, 786, 5, (74, 60, 96))
    cv.wash(470, 900, 430, 90, GOLD, 0.07)      # sheen on the tiles
    # String lights sagging across the top of the shop.
    for i in range(13):
        x = 40 + i * 79
        y = 34 + 26 * math.sin(i / 12 * math.pi)
        if i:
            cv.stroke(x - 79, 34 + 26 * math.sin((i - 1) / 12
                                                 * math.pi),
                      x, y, 3, INK)
        cv.disc(x, y + 12, 9, GOLD if i % 2 else MINT)
        cv.disc(x - 3, y + 9, 3, PAPER)


def window_and_sign(cv):
    cv.roundbox(36, 96, 258, 344, 18, (13, 21, 42))
    cv.roundbox(48, 108, 234, 320, 12, (19, 33, 70))
    cv.disc(226, 182, 38, (247, 239, 198))       # moon, bitten
    cv.disc(208, 170, 32, (19, 33, 70))
    for sx, sy in ((82, 150), (128, 222), (90, 308), (158, 140),
                   (256, 276), (118, 374), (200, 342), (68, 248)):
        cv.disc(sx, sy, 3, (232, 240, 255))
    cv.poly([(48, 428), (112, 390), (170, 428)], (30, 44, 80))
    cv.poly([(148, 428), (222, 386), (282, 428)], (25, 39, 72))
    cv.stroke(165, 108, 165, 428, 8, (13, 21, 42))
    cv.box(28, 436, 274, 16, (58, 74, 104))
    # Neon sign: the only employee still wide awake.
    cv.wash(512, 128, 310, 116, GOLD, 0.10)
    cv.roundbox(340, 72, 344, 106, 22, (54, 40, 30))
    cv.roundbox(352, 84, 320, 82, 16, (255, 216, 112))
    cv.label(376, 104, "OPEN 24H", 6, (122, 52, 28))
    # Wall clock agreeing with the till: 3:07.
    cv.disc(612, 258, 44, INK)
    cv.disc(612, 258, 37, CREAM)
    for ang in range(0, 360, 30):
        a = math.radians(ang)
        cv.disc(612 + 30 * math.sin(a), 258 - 30 * math.cos(a), 3, INK)
    cv.stroke(612, 258, 636, 258, 6, INK)
    cv.stroke(612, 258, 622, 232, 5, INK)
    cv.disc(612, 258, 5, RED)


def shelves(cv):
    jars = [(232, 92, 92), (252, 196, 84), (92, 200, 160),
            (120, 160, 240), (244, 140, 190), (250, 240, 200)]
    for row, shelf_y in enumerate((300, 432)):
        cv.box(700, shelf_y, 296, 14, (98, 72, 52))
        cv.box(700, shelf_y + 14, 296, 6, (72, 52, 38))
        x, i = 712, row * 3
        while x < 930:
            w = 38 + (i * 17) % 24
            h = 62 + (i * 23) % 32
            cv.roundbox(x, shelf_y - h, w, h, 5, jars[i % len(jars)])
            cv.box(x + 6, shelf_y - h + 12, w - 12, 15, PAPER)
            cv.disc(x + w / 2, shelf_y - 20, 8, PAPER)
            cv.box(x + 4, shelf_y + 22, 22, 12, GOLD)   # price tag
            x += w + 12
            i += 1


def cat(cv):
    # Tail curling up the left, rings and a pale tip.
    cv.arc(258, 648, 122, math.pi * 0.52, math.pi * 1.48, 46, FUR)
    for a in (0.78, 1.04, 1.3):
        x = 258 + 122 * math.cos(math.pi * a)
        y = 648 + 122 * math.sin(math.pi * a)
        cv.stroke(x - 14, y - 18, x + 14, y + 18, 12, FUR_DEEP)
    tip_x = 258 + 122 * math.cos(math.pi * 1.48)
    tip_y = 648 + 122 * math.sin(math.pi * 1.48)
    cv.disc(tip_x, tip_y, 24, FUR_SOFT)
    # Body: teal vest over a cream shirt, name tag on straight.
    cv.ellipse(452, 722, 198, 218, FUR)
    cv.poly([(354, 568), (452, 704), (550, 568), (550, 806),
             (354, 806)], TEAL)
    cv.poly([(402, 562), (452, 652), (502, 562), (502, 806),
             (402, 806)], CREAM)
    cv.stroke(452, 652, 452, 806, 6, TEAL_DEEP)
    cv.roundbox(506, 608, 92, 40, 8, PAPER)
    cv.label(518, 618, "MISO", 3, TEAL_DEEP)
    # Ears, then the head they are barely holding up.
    cv.poly([(314, 360), (332, 206), (442, 294)], FUR)
    cv.poly([(590, 360), (572, 206), (462, 294)], FUR)
    cv.poly([(338, 334), (346, 244), (410, 298)], PINK)
    cv.poly([(566, 334), (558, 244), (494, 298)], PINK)
    cv.ellipse(452, 428, 180, 160, FUR)
    for dx in (-54, 0, 54):
        cv.stroke(452 + dx, 286, 452 + dx * 0.8, 334, 13, FUR_DEEP)
    for sx, sy, ex, ey in ((294, 456, 340, 466), (610, 456, 564, 466),
                           (302, 504, 346, 504), (602, 504, 558, 504)):
        cv.stroke(sx, sy, ex, ey, 11, FUR_DEEP)
    # Staff visor, worn at a heroic angle between the ears.
    cv.ellipse(452, 300, 128, 34, TEAL_DEEP)
    cv.ellipse(452, 316, 152, 26, TEAL)
    cv.label(416, 286, "MISO", 3, PAPER)
    cv.ellipse(452, 514, 106, 74, FUR_SOFT)      # muzzle
    # Eyes at half mast, lids doing the talking.
    for ex in (378, 526):
        cv.ellipse(ex, 428, 35, 31, PAPER)
        cv.ellipse(ex, 435, 17, 20, (46, 122, 86))
        cv.ellipse(ex, 435, 7, 15, INK)
        cv.disc(ex + 6, 425, 5, (255, 255, 255))
        cv.ellipse(ex, 405, 39, 25, FUR)
        cv.arc(ex, 420, 35, math.pi * 1.08, math.pi * 1.92, 6,
               FUR_DEEP)
    cv.poly([(434, 488), (470, 488), (452, 508)], PINK)   # nose
    # The yawn: small, round, entirely unprofessional.
    cv.ellipse(452, 540, 30, 24, (122, 52, 62))
    cv.ellipse(452, 550, 18, 11, PINK)
    for wy, tilt in ((490, -14), (508, 0), (526, 14)):
        cv.stroke(354, wy, 250, wy + tilt, 4, (255, 248, 230))
        cv.stroke(550, wy, 654, wy + tilt, 4, (255, 248, 230))
    # Zzz drifting up toward the sign.
    cv.label(622, 352, "Z", 3, (190, 220, 255))
    cv.label(650, 312, "Z", 4, (190, 220, 255))
    cv.label(680, 260, "Z", 5, (190, 220, 255))


def counter(cv):
    cv.poly([(0, 702), (EDGE, 702), (EDGE, 746), (0, 746)],
            (216, 180, 140))
    cv.box(0, 746, EDGE, EDGE - 746, TEAL_DEEP)
    for gx in range(64, EDGE, 128):
        cv.box(gx, 766, 8, 242, TEAL)
    cv.box(0, 746, EDGE, 10, (10, 70, 76))
    cv.wash(452, 762, 430, 92, GOLD, 0.06)
    # Shopfront panel: a fish and the name, nothing else to read.
    cv.roundbox(270, 814, 484, 134, 18, (255, 216, 112))
    cv.roundbox(282, 826, 460, 110, 12, (255, 234, 170))
    cv.ellipse(392, 881, 54, 29, TEAL)
    cv.poly([(438, 881), (484, 850), (484, 912)], TEAL)
    cv.disc(366, 873, 6, PAPER)
    cv.label(512, 868, "MISO MART", 4, (122, 52, 28))
    # Till ringing up the time itself.
    cv.roundbox(724, 566, 222, 148, 16, (44, 48, 66))
    cv.roundbox(750, 458, 170, 128, 14, (44, 48, 66))
    cv.roundbox(764, 472, 142, 86, 8, (24, 60, 44))
    cv.label(786, 500, "$3.07", 4, MINT)
    cv.box(814, 580, 42, 14, (70, 76, 98))
    for r in range(3):
        for c in range(5):
            cv.roundbox(746 + c * 38, 610 + r * 32, 28, 22, 5,
                        GOLD if (r + c) % 3 == 0 else (98, 106, 132))
    # Scanner plate, red beams, and the tuna can under arrest.
    cv.roundbox(172, 702, 214, 30, 10, (36, 38, 54))
    cv.roundbox(188, 710, 182, 14, 6, (92, 30, 40))
    for bx in (214, 246, 278, 310):
        cv.stroke(bx, 718, 262, 684, 4, RED)
    cv.box(202, 628, 86, 62, (198, 212, 224))
    cv.ellipse(245, 628, 43, 13, (228, 238, 246))
    cv.ellipse(245, 690, 43, 11, (162, 178, 194))
    cv.box(202, 644, 86, 30, (64, 140, 200))
    cv.label(214, 652, "TUNA", 3, PAPER)
    cv.poly([(245, 616), (288, 600), (292, 624)], (228, 238, 246))
    # Paw pinning the can; the other paw clocked out on the counter.
    cv.stroke(388, 638, 316, 632, 54, FUR)
    cv.ellipse(300, 630, 39, 27, FUR)
    for tx in (280, 300, 320):
        cv.stroke(tx, 612, tx, 630, 5, FUR_DEEP)
    cv.ellipse(566, 714, 54, 24, FUR)
    for tx in (540, 566, 592):
        cv.stroke(tx, 698, tx, 714, 5, FUR_DEEP)
    # Service bell, un-rung for hours, and coffee going cold.
    cv.ellipse(656, 700, 34, 20, GOLD)
    cv.disc(656, 678, 8, GOLD)
    cv.box(620, 700, 72, 8, INK)
    cv.poly([(92, 650), (154, 650), (146, 708), (100, 708)],
            (250, 246, 238))
    cv.box(92, 650, 62, 14, RED)
    cv.arc(160, 678, 16, -math.pi / 2, math.pi / 2, 7,
           (250, 246, 238))
    cv.arc(112, 624, 14, math.pi * 1.1, math.pi * 1.9, 5,
           (202, 216, 232))
    cv.arc(138, 614, 12, math.pi * 1.1, math.pi * 1.9, 5,
           (202, 216, 232))


def paint():
    cv = Canvas()
    room(cv)
    window_and_sign(cv)
    shelves(cv)
    cat(cv)
    counter(cv)
    cv.wash(452, 434, 530, 440, GOLD, 0.04)
    return cv


def png_bytes(rgb):
    raw = b"".join(b"\x00" + bytes(rgb[y * EDGE * 3:(y + 1) * EDGE * 3])
                   for y in range(EDGE))

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", EDGE, EDGE,
                                         8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def main():
    folder = environ.get("OUTPUT_DIR", "/output")
    makedirs(folder, exist_ok=True)
    path = join(folder, "entry.png")
    blob = png_bytes(paint().shrink())
    assert len(blob) <= 1024 * 1024, f"PNG is {len(blob)} bytes"
    with open(path, "wb") as fh:
        fh.write(blob)
    print(f"{path}: {EDGE}x{EDGE}, {len(blob)} bytes")


if __name__ == "__main__":
    main()
