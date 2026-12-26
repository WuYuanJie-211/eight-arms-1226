#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot - procedural illustration, pure stdlib.

An octopus ramen chef juggling eight jobs at once. Every arm tip visibly
grips its tool. Renders at 2x, box-downsamples to 1024x1024 with a warm
vignette, and hand-encodes a PNG.
"""
import math
import os
import struct
import sys
import zlib

SS = 2                 # supersampling factor
W = 1024 * SS
H = 1024 * SS
px = bytearray(W * H * 3)

# palette (warm kitchen)
CREAM = (252, 231, 196)
WALL = (250, 214, 160)
GROUT = (244, 208, 158)     # lightened tile grout
RED = (176, 32, 40)
RED_D = (122, 20, 30)
INK = (74, 32, 28)          # warm dark outline
CORAL = (244, 96, 74)
CORAL_L = (252, 140, 108)
CORAL_D = (214, 66, 54)
RIM = (255, 186, 118)       # warm rim light
PINK = (252, 168, 150)
WHITE = (255, 252, 244)
WOOD = (166, 104, 58)
WOOD_D = (124, 72, 38)
WOOD_L = (198, 138, 82)
GOLD = (246, 186, 64)
BROTH = (248, 176, 72)
NOODLE = (252, 220, 140)
NOODLE_D = (232, 180, 92)
GREEN = (74, 168, 84)
GREEN_D = (40, 124, 62)
TEAL = (36, 128, 132)
NAVY = (38, 54, 96)
IRON = (58, 52, 58)
STEAM = (255, 250, 240)
STEAM_SH = (219, 198, 182)  # warm light-grey underside shadow on steam
METAL = (176, 182, 190)


def _span(y, x0, x1, col):
    if y < 0 or y >= H:
        return
    if x0 < 0:
        x0 = 0
    if x1 > W:
        x1 = W
    if x1 <= x0:
        return
    i = (y * W + x0) * 3
    px[i:i + (x1 - x0) * 3] = bytes(col) * (x1 - x0)


def _span_alpha(y, x0, x1, col, a):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    ia = 1.0 - a
    base = y * W * 3
    for x in range(x0, x1):
        i = base + x * 3
        px[i] = int(px[i] * ia + col[0] * a)
        px[i + 1] = int(px[i + 1] * ia + col[1] * a)
        px[i + 2] = int(px[i + 2] * ia + col[2] * a)


def rect(x, y, w, h, col):
    x0, y0 = int(x * SS), int(y * SS)
    x1, y1 = int((x + w) * SS), int((y + h) * SS)
    for yy in range(y0, y1):
        _span(yy, x0, x1, col)


def rrect(x, y, w, h, r, col):
    x0, y0 = int(x * SS), int(y * SS)
    x1, y1 = int((x + w) * SS), int((y + h) * SS)
    rr = r * SS
    for yy in range(y0, y1):
        dy = 0.0
        if yy < y0 + rr:
            dy = (y0 + rr) - yy
        elif yy > y1 - rr:
            dy = yy - (y1 - rr)
        inset = 0
        if dy > 0:
            inset = int(rr - math.sqrt(max(0.0, rr * rr - dy * dy)))
        _span(yy, x0 + inset, x1 - inset, col)


def ellipse(cx, cy, rx, ry, col, alpha=None):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry) + 1
    for yy in range(y0, y1):
        t = (yy - cy) / ry
        if t < -1 or t > 1:
            continue
        half = rx * math.sqrt(1 - t * t)
        if alpha is None:
            _span(yy, int(cx - half), int(cx + half), col)
        else:
            _span_alpha(yy, int(cx - half), int(cx + half), col, alpha)


def circle(cx, cy, r, col, alpha=None):
    ellipse(cx, cy, r, r, col, alpha)


def half_ellipse_down(cx, cy, rx, ry, col):
    """Lower half of an ellipse: flat top edge at cy, dome below."""
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for yy in range(int(cy), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if t > 1:
            continue
        half = rx * math.sqrt(1 - t * t)
        _span(yy, int(cx - half), int(cx + half), col)


def poly(pts, col):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys)) + 1
    n = len(pts)
    for yy in range(y0, y1):
        nodes = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yy < y2p) or (y2p <= yy < y1p):
                nodes.append(x1 + (yy - y1p) / (y2p - y1p) * (x2 - x1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(yy, int(nodes[i]), int(nodes[i + 1]), col)


def stamp(cx, cy, r, col, alpha=None):
    ellipse(cx, cy, r, r, col, alpha)


def line(x1, y1, x2, y2, w, col, alpha=None):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / max(1.5, w * 0.32)))
    for i in range(steps + 1):
        t = i / steps
        stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col, alpha)


def bez(p0, p1, p2, p3, t):
    u = 1 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1])


def stroke_bez(p0, p1, p2, p3, w0, w1, col, alpha=None):
    approx = (math.hypot(p1[0] - p0[0], p1[1] - p0[1]) +
              math.hypot(p2[0] - p1[0], p2[1] - p1[1]) +
              math.hypot(p3[0] - p2[0], p3[1] - p2[1]))
    steps = max(8, int(approx / max(2.0, min(w0, w1) * 0.30)))
    for i in range(steps + 1):
        t = i / steps
        x, y = bez(p0, p1, p2, p3, t)
        stamp(x, y, (w0 + (w1 - w0) * t) / 2, col, alpha)


def arc(cx, cy, rx, ry, a0, a1, w, col, alpha=None):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / max(2.0, w * 0.32)))
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        stamp(cx + rx * math.cos(t), cy + ry * math.sin(t), w / 2, col, alpha)


def arm(p0, p1, p2, p3, w0=64, w1=34):
    """One octopus arm: dark outline pass, coral pass, warm rim, suction cups."""
    stroke_bez(p0, p1, p2, p3, w0 + 13, w1 + 13, INK)
    stroke_bez(p0, p1, p2, p3, w0, w1, CORAL)
    for i in range(21):                      # warm rim light along the top
        t = 0.08 + 0.84 * i / 20
        x, y = bez(p0, p1, p2, p3, t)
        r = (w0 + (w1 - w0) * t) / 2
        stamp(x, y - r * 0.52, r * 0.44, RIM, alpha=0.96)
    for i in range(7):                       # suction cups on the underside
        t = 0.30 + 0.64 * i / 6
        x, y = bez(p0, p1, p2, p3, t)
        x2, y2 = bez(p0, p1, p2, p3, min(1.0, t + 0.02))
        dx, dy = x2 - x, y2 - y
        m = math.hypot(dx, dy) or 1
        nx, ny = -dy / m, dx / m
        if ny < 0:
            nx, ny = -nx, -ny
        r = (w0 + (w1 - w0) * t) / 2
        cx, cy = x + nx * r * 0.45, y + ny * r * 0.45
        circle(cx, cy, r * 0.30, PINK)
        circle(cx, cy, r * 0.15, CORAL_D)


def grip(cx, cy, r, a0, a1, w=30):
    """A curled arm tip visibly wrapped around whatever passes through
    (cx, cy): thick coral arc with outline, rounded tip, suction dots.
    Drawn AFTER the prop so the wrap reads on top of the handle."""
    arc(cx, cy, r, r, a0, a1, w, INK)
    arc(cx, cy, r, r, a0, a1, w - 10, CORAL)
    arc(cx, cy, r, r, a0, a0 + (a1 - a0) * 0.55, 11, RIM, alpha=0.96)
    ex, ey = cx + r * math.cos(a1), cy + r * math.sin(a1)
    circle(ex, ey, w * 0.44, INK)
    circle(ex, ey, w * 0.30, CORAL)
    for f in (0.25, 0.55, 0.85):
        a = a0 + (a1 - a0) * f
        circle(cx + (r - 3) * math.cos(a), cy + (r - 3) * math.sin(a), 4.5, PINK)


def cup_tip(cx, cy, r):
    """Arm tip cupping under a bowl: a coral crescent hugging the bowl's
    underside plus a lobe wrapping up one side."""
    arc(cx, cy, r, r * 0.62, math.pi * 0.08, math.pi * 0.92, 34, INK)
    arc(cx, cy, r, r * 0.62, math.pi * 0.08, math.pi * 0.92, 24, CORAL)
    for f in (0.2, 0.4, 0.6, 0.8):
        a = math.pi * (0.08 + 0.84 * f)
        circle(cx + r * math.cos(a), cy + r * 0.62 * math.sin(a) + 4, 6, PINK)
        circle(cx + r * math.cos(a), cy + r * 0.62 * math.sin(a) + 4, 3, CORAL_D)


def noodle_strands(x_top, y_top, x_bot, y_bot, spread_top, spread_bot, n=7):
    """Wavy noodle strands hanging from a pinch/basket into broth."""
    for i in range(n):
        f = i / (n - 1) - 0.5
        xt = x_top + f * spread_top
        xb = x_bot + f * spread_bot
        sway = 16 if i % 2 else -14
        col = NOODLE if i % 2 else NOODLE_D
        stroke_bez((xt, y_top), (xt + sway, y_top + (y_bot - y_top) * 0.35),
                   (xb - sway, y_top + (y_bot - y_top) * 0.72), (xb, y_bot),
                   10, 8, col)


def splash(cx, cy, r):
    """Splash ring + varied droplets where something lands in broth."""
    arc(cx, cy, r, r * 0.36, 0.15, math.pi - 0.15, 6, (254, 224, 150))
    arc(cx, cy, r * 0.62, r * 0.22, math.pi + 0.2, 2 * math.pi - 0.2, 5, (254, 224, 150))
    for dx, dy, dr in ((-r * 0.9, -12, 6), (r * 0.75, -20, 8), (r * 0.25, -30, 5),
                       (-r * 0.4, -26, 4)):
        circle(cx + dx, cy + dy, dr, BROTH)
        circle(cx + dx - dr * 0.3, cy + dy - dr * 0.3, dr * 0.35, WHITE)


def tilted_pts(cx, cy, rx, ry, ang, n=36):
    """Polygon points of an ellipse rotated by ang radians (screen coords)."""
    ca, sa = math.cos(ang), math.sin(ang)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
    return pts


# ---- bold rounded hand-lettered sign font (thick strokes, round caps) ----
def glyph(ch, x, y, w, h, col):
    sw = w * 0.30                      # stroke width

    def P(u, v):
        return (x + u * w, y + v * h)

    def seg(pts):
        for i in range(len(pts) - 1):
            line(*P(*pts[i]), *P(*pts[i + 1]), sw, col)

    if ch == '8':
        arc(x + w * 0.5, y + h * 0.27, w * 0.30, h * 0.24, 0, 2 * math.pi, sw, col)
        arc(x + w * 0.5, y + h * 0.73, w * 0.36, h * 0.26, 0, 2 * math.pi, sw, col)
    elif ch == 'A':
        seg([(0.02, 1), (0.5, 0), (0.98, 1)])
        seg([(0.24, 0.64), (0.76, 0.64)])
    elif ch == 'R':
        seg([(0.08, 1), (0.08, 0), (0.58, 0)])
        arc(x + w * 0.58, y + h * 0.26, w * 0.32, h * 0.26,
            -math.pi / 2, math.pi / 2, sw, col)
        seg([(0.08, 0.52), (0.58, 0.52)])
        seg([(0.52, 0.52), (0.98, 1)])
    elif ch == 'M':
        seg([(0.02, 1), (0.02, 0), (0.5, 0.58), (0.98, 0), (0.98, 1)])
    elif ch == 'S':
        seg([(0.84, 0.10), (0.62, 0.0), (0.32, 0.03), (0.15, 0.20),
             (0.20, 0.38), (0.46, 0.50), (0.72, 0.60), (0.86, 0.78),
             (0.72, 0.96), (0.40, 1.0), (0.16, 0.90)])
    elif ch == 'E':
        seg([(0.92, 0), (0.08, 0), (0.08, 1), (0.92, 1)])
        seg([(0.08, 0.5), (0.78, 0.5)])
    elif ch == 'N':
        seg([(0.05, 1), (0.05, 0), (0.95, 1), (0.95, 0)])


def sign_text(cx, cy, s, col):
    gw, gh, gap = 31, 54, 7
    total = len(s) * (gw + gap) - gap
    x = cx - total / 2
    for i, ch in enumerate(s):
        if ch != ' ':
            glyph(ch, x, cy - gh / 2 + (2.5 if i % 2 else -1.5), gw, gh, col)
        x += gw + gap


def bowl(cx, cy, w, body=NAVY, trim=WHITE, shadow=True, shadow_dx=0):
    """A ramen bowl seen slightly from above, with toppings. cy = rim centre."""
    h = w * 0.46
    if shadow:      # soft contact shadow wider than the base, deeper toward
        ellipse(cx + shadow_dx, cy + h * 1.10, w * 0.64, 26, INK, alpha=0.34)
        ellipse(cx + shadow_dx * 1.8, cy + h * 1.10, w * 0.49, 20, INK,
                alpha=0.32)   # the pot (shadow_dx points at the pot)
    half_ellipse_down(cx, cy, w / 2 + 5, h * 1.02 + 5, INK)
    half_ellipse_down(cx, cy, w / 2, h * 1.02, body)
    rrect(cx - w * 0.20, cy + h * 0.88, w * 0.40, h * 0.20, 6, INK)
    rrect(cx - w * 0.17, cy + h * 0.88, w * 0.34, h * 0.16, 5, body)
    ellipse(cx, cy, w / 2 + 5, w * 0.185 + 5, INK)
    ellipse(cx, cy, w / 2, w * 0.185, trim)
    ellipse(cx, cy, w * 0.44, w * 0.155, BROTH)
    for dx, dy, r in ((-0.20, 0.0, 0.13), (0.02, 0.045, 0.15), (0.22, -0.01, 0.12)):
        arc(cx + dx * w, cy + dy * w, r * w, r * w * 0.42, 0.2, 5.6, w * 0.045, NOODLE)
    ellipse(cx - w * 0.27, cy - w * 0.045, w * 0.115, w * 0.075, (238, 190, 160))
    arc(cx - w * 0.27, cy - w * 0.045, w * 0.07, w * 0.045, 0, 5.8, w * 0.035, (198, 120, 92))
    ellipse(cx + w * 0.26, cy + w * 0.05, w * 0.105, w * 0.075, WHITE)
    circle(cx + w * 0.26, cy + w * 0.05, w * 0.052, (250, 164, 40))
    poly([(cx + w * 0.10, cy - w * 0.16), (cx + w * 0.30, cy - w * 0.20),
          (cx + w * 0.33, cy - w * 0.02), (cx + w * 0.13, cy + w * 0.01)], (30, 64, 48))
    for dx, dy in ((-0.08, -0.05), (0.06, -0.07), (-0.02, 0.08), (0.14, 0.09), (-0.16, 0.07)):
        circle(cx + dx * w, cy + dy * w, w * 0.032, GREEN)
        circle(cx + dx * w, cy + dy * w, w * 0.015, (196, 232, 170))
    arc(cx, cy + h * 0.10, w * 0.44, h * 0.72, 0.35, math.pi - 0.35, w * 0.05, trim)
    arc(cx, cy - 2, w * 0.46, w * 0.17, math.pi * 1.15, math.pi * 1.7, 10, RIM, alpha=0.92)


def steam(x, y, s, flip=1):
    """Smooth soft-edged steam wisp: many heavily-overlapping low-alpha
    stamps (no segmented stripes), tapered at both ends, warm light-grey
    underside shadow offset down-right."""
    steps = 34
    for layer, (dx, dy, col, a, grow) in enumerate((
            (6, 7, STEAM_SH, 0.10, 1.06),     # underside shadow
            (0, 0, STEAM, 0.07, 1.30),        # soft outer halo
            (0, 0, STEAM, 0.16, 1.0))):       # core
        for i in range(steps + 1):
            t = i / steps
            cx = x + flip * 34 * s * math.sin(t * 2.4) + dx * s
            cy = y - 168 * s * t + dy * s
            r = (7 + 20 * math.sin(math.pi * (0.10 + 0.78 * t))) * s * grow
            circle(cx, cy, r, col, alpha=a)


def jar(x, y, w, h, col, lid=WOOD_D):
    rrect(x - 3, y - 3, w + 6, h + 6, 10, INK)
    rrect(x, y, w, h, 9, col)
    rrect(x + w * 0.18, y + h * 0.30, w * 0.64, h * 0.42, 5, CREAM)
    rrect(x - 2, y - 12, w + 4, 15, 6, lid)


def lantern(cx, cy, s=1.0):
    for k in range(16, 0, -1):                         # radial-falloff halo:
        rr = (52 + k * 7) * s                          # bright centre fading
        circle(cx, cy, rr, GOLD, alpha=0.055)          # to zero, no hard disc
    ellipse(cx, cy, 62 * s, 74 * s, INK)
    ellipse(cx, cy, 57 * s, 69 * s, (250, 120, 52))
    ellipse(cx, cy, 40 * s, 69 * s, (252, 156, 70))
    ellipse(cx, cy, 20 * s, 69 * s, (254, 196, 104))
    for dy in (-46, -23, 0, 23, 46):
        arc(cx, cy + dy * s, 57 * s * math.cos(dy / 74 * 1.25), 10 * s,
            0.15, math.pi - 0.15, 4, RED_D)
    rrect(cx - 22 * s, cy - 84 * s, 44 * s, 16 * s, 5, INK)
    rrect(cx - 22 * s, cy + 68 * s, 44 * s, 16 * s, 5, INK)
    line(cx, cy + 84 * s, cx, cy + 108 * s, 5, RED)
    poly([(cx - 12 * s, cy + 108 * s), (cx + 12 * s, cy + 108 * s),
          (cx + 6 * s, cy + 146 * s), (cx - 6 * s, cy + 146 * s)], RED)


def draw():
    # ---- background wall: warm gradient + light grout ----
    for y in range(0, 1024, 4):
        t = y / 1024
        col = tuple(int(CREAM[i] * (1 - t) + WALL[i] * t) for i in range(3))
        rect(0, y, 1024, 4, col)
    for x in range(64, 1024, 128):
        rect(x, 150, 2, 606, GROUT)
    for y in range(214, 780, 128):
        rect(0, y, 1024, 2, GROUT)

    # (shelves, stacked plates and shelf jars removed: they read as clutter
    # behind the lanterns at thumbnail size)
    # wooden order rail with three big clipped tickets, right of the sign
    rrect(680, 172, 204, 13, 6, INK)
    rrect(683, 175, 198, 7, 3, WOOD_L)
    for tx, ty in ((714, 186), (780, 192), (846, 186)):
        rrect(tx - 31, ty, 62, 80, 5, INK)
        rrect(tx - 27, ty + 4, 54, 72, 4, WHITE)
        rrect(tx - 10, ty - 8, 20, 15, 4, METAL)       # clip on the rail
        rect(tx - 17, ty + 18, 34, 9, RED)             # two thick lines only,
        rect(tx - 17, ty + 40, 34, 8, INK)             # readable at 256

    # ---- noren curtain + sign board ----
    rect(0, 0, 1024, 148, RED)
    rect(0, 132, 1024, 16, RED_D)
    for x in range(0, 1025, 170):
        rect(x - 3, 0, 6, 148, RED_D)
    rrect(232, 12, 560, 126, 14, INK)
    rrect(238, 18, 548, 114, 11, WOOD)
    rrect(248, 28, 528, 94, 8, (244, 222, 182))
    sign_text(512, 75, "8 ARMS RAMEN", RED_D)

    lantern(102, 228, 1.0)                             # uneven heights/sizes
    lantern(928, 262, 0.86)

    # ---- the eight arms (roots tuck under the body, tips at their jobs) ----
    arm((362, 442), (262, 400), (212, 368), (206, 334), 58, 30)   # 1 ticket
    arm((340, 532), (238, 522), (186, 516), (160, 518), 62, 34)   # 2 left bowl
    arm((354, 626), (272, 598), (242, 600), (250, 630), 60, 32)   # 3 sprinkle
    # 4 strainer + 5 egg arms are drawn later, in front of the body and
    # beside the pot, so neither is cut into stubs by body or pot rim.
    arm((680, 600), (792, 582), (850, 632), (812, 700), 60, 32)   # 6 ladle
    arm((680, 466), (788, 424), (836, 404), (854, 394), 62, 32)   # 7 chopsticks
    arm((688, 540), (798, 546), (848, 578), (864, 624), 60, 34)   # 8 right bowl

    # ---- octopus body, leaning slightly toward the strainer ----
    ellipse(508, 512, 238, 268, INK)
    ellipse(508, 512, 226, 256, CORAL)
    arc(508, 468, 196, 214, math.pi * 1.08, math.pi * 1.92, 26, CORAL_L)
    for sx, sy, sr in ((392, 380, 17), (636, 356, 14), (668, 452, 11), (356, 478, 12)):
        circle(sx, sy, sr, CORAL_D)
        circle(sx, sy, sr * 0.55, PINK)

    # ---- chef apron: bib + shoulder straps + waist strap + pocket ----
    poly([(424, 600), (600, 600), (646, 802), (378, 802)], INK)
    poly([(432, 608), (592, 608), (636, 796), (388, 796)], WHITE)
    line(432, 608, 592, 608, 7, (214, 206, 196))       # bib top stitching
    rect(398, 706, 228, 26, INK)                       # waist strap
    rect(402, 710, 220, 18, RED)
    rrect(468, 746, 88, 52, 8, INK)                    # pocket
    rrect(473, 751, 78, 42, 6, (246, 238, 224))
    line(473, 766, 551, 766, 5, (214, 206, 196))
    # apron chest stays plain: breathing room between strainer and egg

    # ---- face (shifted +14: the lean) ----
    arc(522, 452, 222, 238, math.pi * 1.12, math.pi * 1.88, 56, INK)
    arc(522, 452, 222, 238, math.pi * 1.12, math.pi * 1.88, 44, WHITE)
    arc(522, 444, 222, 238, math.pi * 1.22, math.pi * 1.78, 14, RIM, alpha=0.92)
    # small cloth bow loops where the tails start (no ball on top)
    poly([(734, 330), (694, 306), (696, 346)], INK)
    poly([(732, 330), (702, 314), (704, 340)], WHITE)
    poly([(736, 326), (764, 298), (782, 330)], INK)
    poly([(738, 326), (760, 306), (772, 328)], WHITE)
    # knot + short wavy tails
    circle(734, 332, 24, INK)
    circle(734, 332, 19, WHITE)
    stroke_bez((734, 326), (782, 300), (796, 330), (826, 312), 36, 26, INK)
    stroke_bez((734, 326), (782, 300), (796, 330), (826, 312), 26, 17, WHITE)
    stroke_bez((738, 346), (782, 352), (788, 382), (818, 380), 34, 24, INK)
    stroke_bez((738, 346), (782, 352), (788, 382), (818, 380), 24, 16, WHITE)
    # asymmetric brows: left steep with effort, right raised
    line(398, 440, 476, 474, 18, INK)
    line(642, 428, 562, 452, 16, INK)
    for ex in (440, 604):
        ellipse(ex, 506, 42, 48, INK)
        ellipse(ex, 506, 37, 43, WHITE)
        circle(ex - 13, 522, 19, INK)
        circle(ex - 19, 514, 6, WHITE)
    ellipse(382, 566, 34, 22, PINK)
    ellipse(662, 566, 34, 22, PINK)
    # mouth raised for breathing room, tongue poking out in concentration
    ellipse(518, 562, 27, 31, INK)
    ellipse(518, 562, 21, 25, (120, 34, 40))
    ellipse(548, 584, 22, 14, INK)
    ellipse(548, 584, 17, 10, (244, 120, 128))
    line(538, 582, 560, 586, 4, (214, 84, 96))
    # one oversized sweat drop flying off (the half-hidden one is gone)
    for ex, ey, s in ((792, 436, 1.35),):
        poly([(ex, ey - 30 * s), (ex + 17 * s, ey + 12 * s),
              (ex - 17 * s, ey + 12 * s)], TEAL)
        circle(ex, ey + 12 * s, 17 * s, TEAL)
        circle(ex - 6 * s, ey + 6 * s, 5.5 * s, WHITE)
    # warm rim light on the head sides facing the lanterns
    arc(508, 512, 219, 249, math.pi * 0.92, math.pi * 1.28, 21, RIM, alpha=0.88)
    arc(508, 512, 219, 249, math.pi * -0.30, math.pi * 0.06, 21, RIM, alpha=0.88)
    # golden broth underglow on lower cheeks, apron and lower arms
    ellipse(512, 664, 200, 104, GOLD, alpha=0.18)
    ellipse(512, 742, 272, 92, GOLD, alpha=0.14)
    ellipse(420, 612, 74, 40, GOLD, alpha=0.16)
    ellipse(612, 612, 74, 40, GOLD, alpha=0.16)

    # ---- counter ----
    rect(0, 756, 1024, 268, WOOD)
    rect(0, 756, 1024, 26, WOOD_L)
    rect(0, 782, 1024, 8, WOOD_D)
    for x in range(0, 1025, 170):
        rect(x - 3, 790, 6, 234, WOOD_D)
    rect(0, 1006, 1024, 18, WOOD_D)

    # ---- the ONE big central pot ----
    ellipse(512, 962, 206, 28, INK, alpha=0.28)        # contact shadow
    half_ellipse_down(512, 770, 196, 206, INK)
    half_ellipse_down(512, 770, 186, 196, IRON)
    arc(326, 806, 34, 30, math.pi * 0.5, math.pi * 1.5, 15, INK)
    arc(698, 806, 34, 30, -math.pi * 0.5, math.pi * 0.5, 15, INK)
    ellipse(512, 770, 196, 62, INK)
    ellipse(512, 770, 186, 55, (92, 84, 92))
    ellipse(512, 770, 168, 46, BROTH)
    ellipse(512, 764, 140, 34, (252, 198, 96))
    arc(512, 762, 188, 56, math.pi * 1.12, math.pi * 1.62, 14, RIM, alpha=0.96)
    arc(512, 770, 183, 190, math.pi * 0.72, math.pi * 1.02, 15, RIM, alpha=0.72)
    arc(512, 770, 183, 190, math.pi * -0.02, math.pi * 0.28, 15, RIM, alpha=0.72)
    for bx, by, br in ((430, 762, 15), (512, 782, 18), (592, 758, 13), (472, 788, 11)):
        circle(bx, by, br, (254, 224, 150))
        circle(bx - br * 0.3, by - br * 0.3, br * 0.32, WHITE)
    arc(512, 770, 96, 26, 0.2, 5.9, 10, NOODLE)
    arc(512, 770, 58, 16, 0.4, 6.0, 9, NOODLE)
    arc(512, 836, 182, 96, 0.25, math.pi - 0.25, 12, (92, 84, 92))
    for rx in (392, 452, 512, 572, 632):
        circle(rx, 906, 8, GOLD)

    # ---- foreground arms 4 (strainer) + 5 (egg): drawn AFTER the pot so
    # each limb runs continuous in front of the pot rim, shoulder on the
    # body to tip, never slipping behind the rim. Egg shoulder is thick
    # so its C-arch reads as one limb. ----
    arm((345, 695), (272, 718), (282, 782), (348, 646), 62, 32)   # 4 strainer
    arm((630, 720), (730, 748), (790, 735), (709, 691), 74, 36)   # 5 egg

    # ---- counter bowls, uneven heights/sizes, inside the margins ----
    bowl(262, 844, 202, body=NAVY, shadow_dx=20)
    bowl(766, 830, 222, body=(122, 44, 66), shadow_dx=-20)

    # ---- fluffy steam routed around the face (behind props and grips) ----
    steam(332, 752, 0.78, flip=-1)
    steam(756, 798, 0.92, flip=1)                      # from the purple bowl
    # rim, 32px right of before, curling right away from the falling yolk
    steam(112, 404, 0.5, flip=-1)
    steam(906, 516, 0.46, flip=1)
    steam(262, 812, 0.44, flip=1)
    steam(806, 812, 0.40, flip=1)                      # purple bowl, right side

    # ---- held bowls (uneven heights, no contact shadow in mid-air) ----
    bowl(156, 436, 206, body=RED, shadow=False)        # 2 left, higher
    bowl(866, 548, 204, body=TEAL, shadow=False)       # 8 right, lower

    # ---- 1 order ticket, tip curling over its lower edge ----
    poly([(168, 268), (264, 236), (290, 322), (194, 356)], INK)
    poly([(176, 270), (258, 244), (280, 316), (200, 344)], WHITE)
    circle(228, 282, 15, RED)
    for i in range(2):                                 # two thick lines only
        line(204 + i * 5, 308 + i * 16, 254 + i * 5, 294 + i * 16, 9, INK)

    # ---- 4 strainer: basket truly tilted ~19 deg (rim 392,652 -> 528,608),
    # a clear handle run from the grip fist into the basket wall, noodle
    # mound and hanging strands all following the tilt into the pot ----
    line(345, 644, 434, 680, 20, INK)                                 # handle: a
    line(345, 644, 434, 680, 13, WOOD_D)                              # clear run
    line(364, 652, 420, 674, 4, RIM, alpha=0.7)                       # grip->basket
    poly([(408, 660), (544, 616), (532, 708), (424, 736)], INK)      # basket
    poly([(417, 662), (535, 623), (524, 700), (431, 727)], METAL)
    for i in range(4):                                                # mesh lines
        line(448 + i * 24, 724 - i * 7, 456 + i * 24, 654 - i * 8, 5,
             (116, 122, 130))
    line(408, 660, 544, 616, 10, INK)                                 # tilted rim
    line(412, 658, 540, 615, 5, (210, 216, 224))
    poly(tilted_pts(480, 627, 74, 34, -0.32), INK)                    # noodle mound
    poly(tilted_pts(480, 624, 68, 30, -0.32), NOODLE)                 # on the tilt
    poly(tilted_pts(482, 610, 47, 20, -0.32), NOODLE)
    stroke_bez((426, 646), (464, 624), (502, 612), (530, 606), 9, 9, NOODLE_D)
    stroke_bez((440, 658), (472, 640), (504, 630), (524, 624), 8, 8,
               (252, 232, 170))
    stroke_bez((452, 634), (478, 620), (500, 614), (516, 612), 7, 7, NOODLE_D)
    for sx, sy in ((446, 652), (486, 640), (522, 628)):               # spill over
        stroke_bez((sx, sy), (sx - 6, sy + 26), (sx + 4, sy + 44),
                   (sx - 2, sy + 62), 8, 7, NOODLE)                   # the front rim
    for i in range(8):                                                # strands hang
        f = i / 7                                                     # along the
        xt, yt = 444 + f * 72, 728 - f * 26                           # tilted base
        xb, yb = 454 + f * 66, 786
        sway = 15 if i % 2 else -13
        stroke_bez((xt, yt), (xt + sway, yt + 24), (xb - sway, yb - 24),
                   (xb, yb), 10, 8, NOODLE if i % 2 else NOODLE_D)
    for dx, dy, dr in ((-40, 752, 7), (-10, 762, 5), (24, 754, 8), (52, 740, 5)):
        circle(476 + dx, dy, dr, BROTH)                               # varied drips
        circle(476 + dx - 2, dy - 2, dr * 0.35, WHITE)
    splash(488, 788, 52)

    # ---- 5 egg: ONE arm tip, ONE big curl pinching BOTH shell halves
    # side-by-side inside it; yolk drops cleanly through the curl opening ----
    for sx, sy in ((654, 620), (710, 620)):
        half_ellipse_down(sx, sy, 33, 39, INK)
        half_ellipse_down(sx, sy, 28, 34, (246, 222, 188))
        half_ellipse_down(sx, sy + 7, 18, 20, WHITE)
        poly([(sx - 28, sy + 2), (sx - 14, sy - 11), (sx, sy + 2),
              (sx + 14, sy - 10), (sx + 28, sy + 2), (sx + 28, sy + 8),
              (sx - 28, sy + 8)], (246, 222, 188))                    # jagged rim
        for ax, ay, bx, by in ((-28, 2, -14, -11), (-14, -11, 0, 2),
                               (0, 2, 14, -10), (14, -10, 28, 2)):
            line(sx + ax, sy + ay, sx + bx, sy + by, 5, INK)          # crack outline
        arc(sx, sy + 4, 22, 26, 0.3, math.pi - 0.3, 5, (214, 178, 140))
    stroke_bez((682, 648), (674, 678), (690, 706), (682, 748), 20, 10,
               (252, 226, 160), alpha=0.9)                            # egg white trail
    ellipse(682, 692, 29, 25, (252, 240, 200))                        # white around yolk
    circle(682, 698, 22, (250, 164, 40))                              # yolk
    circle(674, 690, 7, (254, 214, 130))
    splash(682, 782, 40)

    # ---- 6 ladle tilted ~45 deg, pouring a clear broth stream with a
    # splash curl into the right counter bowl; handle clears the teal arm ----
    line(812, 700, 862, 726, 17, INK)
    line(812, 700, 862, 726, 11, WOOD_D)
    poly(tilted_pts(836, 746, 52, 34, -0.78), INK)                    # tilted cup
    poly(tilted_pts(836, 746, 46, 29, -0.78), METAL)
    poly(tilted_pts(828, 752, 34, 19, -0.78), BROTH)                  # broth at lip
    arc(852, 724, 26, 15, math.pi * 1.05, math.pi * 1.65, 6, RIM, alpha=0.8)
    stroke_bez((800, 776), (792, 800), (806, 814), (800, 828), 19, 10, BROTH)
    arc(800, 826, 30, 12, math.pi * 1.05, math.pi * 1.95, 7, (254, 224, 150))
    for dx, dy, dr in ((26, 34, 7), (-24, 44, 5)):
        circle(800 + dx, 782 + dy, dr, BROTH)
        circle(800 + dx - 2, 782 + dy - 2, dr * 0.35, WHITE)
    splash(800, 834, 36)

    # ---- 7 chopsticks pinching a noodle lift into the teal bowl ----
    noodle_strands(874, 486, 866, 556, 30, 92, n=8)
    ellipse(874, 484, 30, 16, NOODLE)                                 # pinched bundle
    arc(874, 482, 19, 10, 0.2, 5.9, 7, NOODLE_D)
    line(836, 384, 868, 482, 15, INK)                                 # two clear sticks
    line(836, 384, 868, 482, 9, WOOD_D)
    line(874, 376, 884, 480, 15, INK)
    line(874, 376, 884, 480, 9, (150, 92, 50))
    line(842, 392, 870, 474, 3, RIM, alpha=0.8)

    # ---- 3 green-onion sprinkle falling to the left counter bowl ----
    for dx, dy in ((-14, 42), (20, 58), (-26, 88), (10, 112), (-8, 142), (18, 168)):
        circle(250 + dx, 648 + dy, 10, GREEN)
        circle(250 + dx, 648 + dy, 4.5, (196, 232, 170))
    circle(250, 630, 17, GREEN_D)                                     # pinch in the tip
    circle(236, 622, 12, GREEN)
    circle(264, 622, 12, GREEN)
    circle(250, 616, 11, (140, 206, 120))

    # ---- arm-tip grips ON TOP of every prop: no floating tools ----
    grip(206, 336, 23, math.pi * 0.55, math.pi * 2.0)     # 1 around ticket edge
    cup_tip(156, 512, 62)                                 # 2 cupping red bowl
    grip(250, 650, 19, math.pi * 0.05, math.pi * 1.15)    # 3 under the onion pinch
    grip(350, 648, 23, math.pi * 0.75, math.pi * 2.2, w=27)  # 4 strainer handle
    grip(682, 638, 60, math.pi * 0.35, math.pi * -1.15, w=34)  # 5 ONE curl, both halves
    grip(814, 702, 24, math.pi * 0.7, math.pi * 2.15)     # 6 ladle handle
    grip(856, 398, 26, math.pi * 0.85, math.pi * 2.3)     # 7 both chopsticks
    cup_tip(866, 622, 62)                                 # 8 cupping teal bowl

    for sx, sy, sr in ((300, 250, 15), (630, 200, 12)):
        poly([(sx, sy - sr), (sx + sr * 0.32, sy - sr * 0.32), (sx + sr, sy),
              (sx + sr * 0.32, sy + sr * 0.32), (sx, sy + sr),
              (sx - sr * 0.32, sy + sr * 0.32), (sx - sr, sy),
              (sx - sr * 0.32, sy - sr * 0.32)], GOLD)

    # ---- customers, raised and uneven: big cat left, smaller rabbit right ----
    # cat: face up, paw raised toward its bowl
    poly([(18, 1024), (36, 852), (108, 918), (150, 1024)], INK)
    poly([(34, 1024), (50, 878), (106, 926), (136, 1024)], (244, 168, 84))
    poly([(212, 1024), (196, 852), (126, 918), (84, 1024)], INK)
    poly([(196, 1024), (182, 878), (128, 926), (98, 1024)], (244, 168, 84))
    poly([(56, 916), (52, 886), (84, 912)], PINK)
    poly([(178, 916), (182, 886), (150, 912)], PINK)
    ellipse(116, 962, 104, 92, INK)
    ellipse(116, 964, 96, 85, (244, 168, 84))
    arc(116, 920, 54, 36, math.pi * 1.15, math.pi * 1.85, 11, (214, 124, 52))
    for ex in (78, 154):                                  # happy closed eyes
        arc(ex, 958, 17, 13, math.pi * 1.08, math.pi * 1.92, 8, INK)
    poly([(108, 976), (124, 976), (116, 986)], (214, 84, 96))
    arc(104, 986, 12, 9, 0.15, math.pi * 0.9, 5, INK)
    arc(128, 986, 12, 9, math.pi * 0.1, math.pi * 0.85, 5, INK)
    ellipse(56, 988, 20, 13, PINK)
    ellipse(176, 988, 20, 13, PINK)
    for wy, tilt in ((972, -6), (986, 4)):
        line(20, wy, 62, wy + tilt, 4, INK)
        line(212, wy, 170, wy + tilt, 4, INK)
    ellipse(222, 938, 28, 42, INK)                        # raised paw by the cheek
    ellipse(222, 938, 22, 36, (244, 168, 84))
    ellipse(222, 928, 11, 14, PINK)
    for dx in (-14, 0, 14):
        circle(222 + dx, 906, 6, PINK)
    # rabbit: ears up past the counter line, paw on the counter edge
    ellipse(884, 838, 26, 96, INK)
    ellipse(884, 838, 20, 90, (240, 238, 244))
    ellipse(884, 852, 10, 62, PINK)
    ellipse(956, 830, 26, 100, INK)
    ellipse(956, 830, 20, 94, (240, 238, 244))
    ellipse(956, 844, 10, 66, PINK)
    ellipse(920, 972, 92, 82, INK)
    ellipse(920, 974, 84, 75, (240, 238, 244))
    for ex in (888, 952):
        circle(ex, 962, 10, INK)
        circle(ex - 3, 958, 3.5, WHITE)
    ellipse(920, 982, 11, 8, (214, 84, 96))
    rrect(908, 992, 24, 20, 4, INK)                       # buck teeth
    rrect(911, 994, 18, 16, 3, WHITE)
    line(920, 994, 920, 1010, 3, INK)
    ellipse(862, 992, 18, 12, PINK)
    ellipse(978, 992, 18, 12, PINK)
    ellipse(842, 956, 32, 23, INK)                        # paw by the cheek
    ellipse(842, 956, 26, 17, (240, 238, 244))
    for dx in (-13, 0, 13):
        circle(842 + dx, 948, 5.5, PINK)


def encode_png(rgb, size):
    raw = bytearray()
    stride = size * 3
    for y in range(size):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def downsample():
    """2x box downsample + warm ochre/burgundy vignette darkening corners."""
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        dy = (y - 500) / 640.0
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            dx = (x - 512) / 640.0
            d = dx * dx + dy * dy
            v = 0.0
            if d > 0.45:
                v = min(1.0, (d - 0.45) / 1.0)
                v = v * v * (3 - 2 * v) * 0.56
            keep = 1.0 - v
            out[j] = int(((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3] + 2) >> 2) * keep
                         + 96 * v)
            out[j + 1] = int(((px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4] + 2) >> 2)
                             * keep + 38 * v)
            out[j + 2] = int(((px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5] + 2) >> 2)
                             * keep + 30 * v)
    return out


def main():
    draw()
    png = encode_png(downsample(), 1024)
    if len(sys.argv) > 1:
        dest = sys.argv[1]
    elif os.path.isdir("/output") and os.access("/output", os.W_OK):
        dest = "/output/entry.png"
    else:
        dest = "/output/entry.png"
    with open(dest, "wb") as f:
        f.write(png)
    os.chmod(dest, 0o644)


if __name__ == "__main__":
    main()
