"""One image: a cat working the night shift at a convenience store.

Pure stdlib. A tiny scanline rasteriser draws the scene at twice the
final size, box-downsamples to 1024x1024 (which anti-aliases every
edge), and writes a PNG with zlib. No Pillow, no assets, no network:
the same bytes come out on every run.

Composition, one joke at a glance: an orange tabby in a teal uniform
vest and a MISO name tag sits behind the counter at 3:07 a.m., eyes
half shut, one paw pinning a tuna can to the scanner while the till
waits. Shelves of snacks, a moonlit window and an OPEN 24H sign set
the store; a coffee going cold sells the shift.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersample factor
SIZE = 1024                 # final edge, per the contest gate
W = SIZE * SS
px = bytearray(W * W * 3)   # RGB framebuffer at supersampled size


def _put(x, y, color):
    if 0 <= x < W and 0 <= y < W:
        i = (y * W + x) * 3
        px[i:i + 3] = bytes(color)


def _span(y, x0, x1, color):
    """Fill one horizontal run; the workhorse under every shape."""
    if y < 0 or y >= W:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    px[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def rect(x, y, w, h, color):
    for yy in range(int(y * SS), int((y + h) * SS)):
        _span(yy, x * SS, (x + w) * SS - 1, color)


def ellipse(cx, cy, rx, ry, color):
    for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
        t = ((yy / SS) - cy) / ry
        if abs(t) > 1:
            continue
        half = rx * math.sqrt(1 - t * t)
        _span(yy, (cx - half) * SS, (cx + half) * SS, color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def rrect(x, y, w, h, r, color):
    rect(x + r, y, w - 2 * r, h, color)
    rect(x, y + r, w, h - 2 * r, color)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, color)


def poly(points, color):
    ys = [p[1] for p in points]
    for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
        y = yy / SS
        nodes = []
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for a, b in zip(nodes[::2], nodes[1::2]):
            _span(yy, a * SS, b * SS, color)


def line(x1, y1, x2, y2, width, color):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, color)


def arc(cx, cy, r, a0, a1, width, color):
    steps = max(4, int(abs(a1 - a0) * r / 4))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        pt = (cx + r * math.cos(a), cy + r * math.sin(a))
        if prev:
            line(prev[0], prev[1], pt[0], pt[1], width, color)
        prev = pt


def glow(cx, cy, rx, ry, color, alpha):
    """Alpha-blended ellipse: lamplight pools and soft shadows."""
    for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
        t = ((yy / SS) - cy) / ry
        if abs(t) > 1:
            continue
        half = rx * math.sqrt(1 - t * t)
        for xx in range(max(0, int((cx - half) * SS)),
                        min(W, int((cx + half) * SS))):
            i = (yy * W + xx) * 3
            for c in range(3):
                px[i + c] = int(px[i + c] * (1 - alpha)
                                + color[c] * alpha)


# 5x7 bitmap glyphs, only the letters the scene actually signs.
GLYPHS = {
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    "$": ["00100", "01111", "10100", "01110", "00101", "11110", "00100"],
    ".": ["00000", "00000", "00000", "00000", "00000", "00110", "00110"],
    " ": ["00000"] * 7,
}


def text(x, y, s, scale, color):
    for ch in s:
        glyph = GLYPHS[ch]
        for row, bits in enumerate(glyph):
            for col, bit in enumerate(bits):
                if bit == "1":
                    rect(x + col * scale, y + row * scale,
                         scale, scale, color)
        x += 6 * scale
    return x


# Palette: deep-night teal walls against warm lamplight and tabby fur.
WALL_TOP, WALL_BOT = (24, 44, 66), (16, 32, 52)
FLOOR = (38, 30, 54)
CREAM = (250, 238, 214)
FUR = (242, 150, 62)
FUR_DARK = (196, 102, 34)
FUR_PALE = (252, 214, 160)
PINK = (244, 140, 150)
TEAL = (18, 128, 128)
TEAL_DARK = (12, 92, 98)
INK = (28, 26, 40)
GOLD = (252, 196, 84)
RED = (232, 72, 72)
GREEN_GLOW = (150, 240, 170)


def backdrop():
    for yy in range(W):
        t = yy / W
        row = tuple(int(WALL_TOP[c] + (WALL_BOT[c] - WALL_TOP[c]) * t)
                    for c in range(3))
        _span(yy, 0, W - 1, row)
    rect(0, 768, 1024, 256, FLOOR)
    for gx in range(0, 1025, 128):          # floor tile seams
        line(gx, 768, gx - 60, 1024, 3, (52, 42, 72))
    line(0, 768, 1024, 768, 5, (70, 56, 92))


def window():
    rrect(36, 84, 272, 356, 18, (14, 22, 44))
    rrect(48, 96, 248, 332, 12, (20, 34, 72))
    circle(232, 172, 40, (246, 238, 196))   # moon
    circle(214, 160, 34, (20, 34, 72))      # crescent bite
    stars = [(84, 140), (130, 210), (92, 300), (160, 130), (262, 268),
             (120, 368), (206, 336), (70, 240), (272, 120)]
    for sx, sy in stars:
        circle(sx, sy, 3, (230, 238, 255))
    rect(48, 392, 248, 10, (90, 110, 150))  # distant rooftops
    poly([(48, 428), (110, 392), (168, 428)], (30, 44, 80))
    poly([(150, 428), (224, 388), (296, 428)], (26, 40, 74))
    line(172, 96, 172, 428, 8, (14, 22, 44))
    rect(28, 436, 288, 16, (58, 74, 104))   # sill


def shelves():
    snacks = [(232, 92, 92), (252, 196, 84), (92, 200, 160),
              (120, 160, 240), (244, 140, 190), (250, 240, 200)]
    for row, sy in enumerate((292, 424, 556)):
        rect(648, sy, 348, 14, (96, 70, 52))
        rect(648, sy + 14, 348, 6, (70, 50, 38))
        x = 660
        i = row * 3
        while x < 940:
            w = 40 + (i * 17) % 26
            h = 64 + (i * 23) % 34
            color = snacks[i % len(snacks)]
            rrect(x, sy - h, w, h, 5, color)
            rect(x + 6, sy - h + 12, w - 12, 16, (255, 252, 240))
            circle(x + w / 2, sy - 22, 9, (255, 252, 240))
            x += w + 12
            i += 1


def sign_and_clock():
    glow(512, 118, 300, 110, GOLD, 0.08)
    rrect(348, 66, 328, 104, 20, (52, 38, 30))
    rrect(358, 76, 308, 84, 14, (255, 214, 110))
    text(372, 94, "OPEN 24H", 6, (120, 52, 28))
    circle(600, 252, 44, INK)               # wall clock, 3:07
    circle(600, 252, 37, CREAM)
    for ang in range(0, 360, 30):
        a = math.radians(ang)
        circle(600 + 30 * math.sin(a), 252 - 30 * math.cos(a), 3, INK)
    line(600, 252, 624, 252, 6, INK)        # hour hand near 3
    line(600, 252, 610, 226, 5, INK)        # minute hand just past 1
    circle(600, 252, 5, RED)


def cat():
    # Tail first, curling up the left side with dark rings.
    arc(268, 640, 120, math.pi * 0.55, math.pi * 1.45, 44, FUR)
    for a in (0.75, 1.0, 1.25):
        x = 268 + 120 * math.cos(math.pi * a)
        y = 640 + 120 * math.sin(math.pi * a)
        line(x - 14, y - 18, x + 14, y + 18, 12, FUR_DARK)
    ellipse(448, 716, 196, 216, FUR)        # body behind the counter
    poly([(352, 566), (448, 700), (544, 566), (544, 800),
          (352, 800)], TEAL)                # uniform vest
    poly([(400, 560), (448, 648), (496, 560), (496, 800),
          (400, 800)], CREAM)               # shirt front
    line(448, 648, 448, 800, 6, TEAL_DARK)
    rrect(500, 604, 92, 40, 8, (255, 252, 240))   # name tag
    text(512, 614, "MISO", 3, TEAL_DARK)
    # Ears, then the big round head.
    poly([(312, 356), (330, 208), (438, 292)], FUR)
    poly([(584, 356), (566, 208), (458, 292)], FUR)
    poly([(336, 330), (344, 244), (408, 296)], PINK)
    poly([(560, 330), (552, 244), (488, 296)], PINK)
    ellipse(448, 424, 178, 158, FUR)
    for dx in (-52, 0, 52):                 # forehead stripes
        line(448 + dx, 282, 448 + dx * 0.8, 330, 13, FUR_DARK)
    for sx, sy, ex, ey in ((292, 452, 338, 462), (604, 452, 558, 462),
                           (300, 500, 344, 500), (596, 500, 552, 500)):
        line(sx, sy, ex, ey, 11, FUR_DARK)  # cheek stripes
    ellipse(448, 508, 104, 72, FUR_PALE)    # muzzle
    # Half-shut eyes: the whole shift in one expression.
    for ex in (376, 520):
        ellipse(ex, 424, 34, 30, (255, 252, 244))
        ellipse(ex, 430, 17, 20, (46, 120, 84))
        ellipse(ex, 430, 7, 15, INK)
        circle(ex + 6, 420, 5, (255, 255, 255))
        ellipse(ex, 402, 38, 24, FUR)       # heavy lid
        arc(ex, 416, 34, math.pi * 1.08, math.pi * 1.92, 6, FUR_DARK)
    poly([(430, 486), (466, 486), (448, 506)], PINK)   # nose
    arc(430, 502, 20, math.pi * 0.15, math.pi * 0.85, 5, INK)
    arc(466, 502, 20, math.pi * 0.15, math.pi * 0.85, 5, INK)
    for wy, tilt in ((486, -14), (504, 0), (522, 14)):
        line(352, wy, 252, wy + tilt, 4, (255, 248, 230))
        line(544, wy, 644, wy + tilt, 4, (255, 248, 230))


def counter_and_till():
    poly([(0, 700), (1024, 700), (1024, 744), (0, 744)], (214, 178, 138))
    rect(0, 744, 1024, 280, TEAL_DARK)
    for gx in range(64, 1024, 128):
        rect(gx, 764, 8, 240, TEAL)
    rect(0, 744, 1024, 10, (10, 70, 76))
    glow(448, 760, 420, 90, GOLD, 0.06)     # lamplight on the counter
    # Shopfront panel on the counter face, so the foreground is not
    # a blank slab: a fish, the shop name, and nothing else to read.
    rrect(312, 812, 400, 132, 18, (255, 214, 110))
    rrect(324, 824, 376, 108, 12, (255, 232, 168))
    ellipse(424, 878, 52, 28, TEAL)
    poly([(468, 878), (512, 848), (512, 908)], TEAL)
    circle(398, 870, 6, (255, 252, 240))
    text(540, 856, "MISO", 6, (120, 52, 28))
    # Till: body, glowing screen, keypad.
    rrect(716, 560, 220, 150, 16, (44, 48, 66))
    rrect(742, 452, 168, 128, 14, (44, 48, 66))
    rrect(756, 466, 140, 86, 8, (24, 60, 44))
    text(778, 494, "$4.20", 4, GREEN_GLOW)
    rect(806, 576, 40, 14, (70, 76, 98))
    for r in range(3):
        for c in range(5):
            rrect(738 + c * 38, 606 + r * 32, 28, 22, 5,
                  (96, 104, 130) if (r + c) % 3 else GOLD)
    # Scanner plate with its red beam on the tuna can.
    rrect(176, 700, 210, 30, 10, (36, 38, 54))
    rrect(192, 708, 178, 14, 6, (90, 30, 40))
    for bx in (216, 248, 280, 312):
        line(bx, 716, 262, 682, 4, RED)
    # The can itself, label out, lid half peeled.
    rect(204, 626, 84, 62, (196, 210, 222))
    ellipse(246, 626, 42, 13, (226, 236, 244))
    ellipse(246, 688, 42, 11, (160, 176, 192))
    rect(204, 642, 84, 30, (64, 140, 200))
    text(216, 650, "TUNA", 3, (255, 252, 240))
    poly([(246, 614), (288, 598), (292, 622)], (226, 236, 244))
    # Paw pinning the can's edge: employee of the month, barely awake.
    line(384, 636, 316, 630, 52, FUR)
    ellipse(302, 628, 38, 26, FUR)
    for tx in (282, 302, 322):
        line(tx, 610, tx, 628, 5, FUR_DARK)
    ellipse(560, 712, 52, 24, FUR)          # other paw, flat on counter
    for tx in (536, 560, 584):
        line(tx, 696, tx, 712, 5, FUR_DARK)
    # Coffee going cold at the far end.
    poly([(96, 648), (156, 648), (148, 706), (104, 706)], (250, 246, 238))
    rect(96, 648, 60, 14, RED)
    arc(162, 676, 16, -math.pi / 2, math.pi / 2, 7, (250, 246, 238))
    arc(116, 622, 14, math.pi * 1.1, math.pi * 1.9, 5, (200, 214, 230))
    arc(140, 612, 12, math.pi * 1.1, math.pi * 1.9, 5, (200, 214, 230))


def render():
    backdrop()
    window()
    shelves()
    sign_and_clock()
    cat()
    counter_and_till()
    glow(448, 430, 520, 430, GOLD, 0.04)    # warm centre, cool edges


def downsample():
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        for x in range(SIZE):
            acc = [0, 0, 0]
            for dy in (0, 1):
                base = ((2 * y + dy) * W + 2 * x) * 3
                for dx in (0, 1):
                    i = base + dx * 3
                    acc[0] += px[i]
                    acc[1] += px[i + 1]
                    acc[2] += px[i + 2]
            j = (y * SIZE + x) * 3
            out[j] = acc[0] // 4
            out[j + 1] = acc[1] // 4
            out[j + 2] = acc[2] // 4
    return out


def write_png(path, rgb):
    raw = b"".join(b"\x00" + bytes(rgb[y * SIZE * 3:(y + 1) * SIZE * 3])
                   for y in range(SIZE))

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE,
                                        8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    render()
    folder = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "entry.png")
    size = write_png(path, downsample())
    assert size <= 1024 * 1024, f"PNG is {size} bytes, over 1 MiB"
    print(f"{path}: {SIZE}x{SIZE}, {size} bytes")


if __name__ == "__main__":
    main()
