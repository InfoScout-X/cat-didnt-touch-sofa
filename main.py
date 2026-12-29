#!/usr/bin/env python3
"""The Cat Who Definitely Didn't Touch the Sofa.

One 1024x1024 picture, Python standard library only: an utterly innocent cat sits primly
beside a sofa covered in evidence. No text, no collage, no panels.
Deterministic; drawn at 2x and downscaled.
"""
import math
import os


S = 2
W = H = 1024
INK = (58, 42, 40)

# --- pure-stdlib rasterizer (grading image is stdlib-only) ---
import struct
import zlib


class Canvas:
    def __init__(self, w, h, color):
        self.w, self.h = w, h
        self.data = bytearray(bytes(color[:3]) * (w * h))

    def span(self, y, x0, x1, col):
        if col is None or y < 0 or y >= self.h:
            return
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(self.w, int(math.floor(x1)) + 1)
        if x1 <= x0:
            return
        a = col[3] if len(col) > 3 else 255
        base = (y * self.w + x0) * 3
        n = x1 - x0
        if a >= 255:
            self.data[base:base + n * 3] = bytes(col[:3]) * n
        elif a > 0:
            ia = 255 - a
            r, g, b = col[0] * a, col[1] * a, col[2] * a
            d = self.data
            for i in range(base, base + n * 3, 3):
                d[i] = (r + d[i] * ia) // 255
                d[i + 1] = (g + d[i + 1] * ia) // 255
                d[i + 2] = (b + d[i + 2] * ia) // 255


class _Draw:
    """Minimal draw-shaped API on a Canvas (scaled coords in)."""

    def __init__(self, canvas):
        self.c = canvas

    def _circle(self, cx, cy, r, col):
        if r <= 0:
            r = 0.5
        for y in range(int(cy - r), int(cy + r) + 1):
            dy = y - cy
            if abs(dy) > r:
                continue
            dx = math.sqrt(r * r - dy * dy)
            self.c.span(y, cx - dx, cx + dx, col)

    def ellipse(self, box, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(0.5, (x1 - x0) / 2), max(0.5, (y1 - y0) / 2)
        if fill is not None:
            for y in range(int(y0), int(y1) + 1):
                dy = (y - cy) / ry
                if abs(dy) > 1:
                    continue
                dx = rx * math.sqrt(1 - dy * dy)
                self.c.span(y, cx - dx, cx + dx, fill)
        if outline is not None:
            irx, iry = max(0.0, rx - width), max(0.0, ry - width)
            for y in range(int(y0), int(y1) + 1):
                dy = (y - cy) / ry
                if abs(dy) > 1:
                    continue
                dx = rx * math.sqrt(1 - dy * dy)
                idy = (y - cy) / iry if iry else 9
                if abs(idy) < 1:
                    idx = irx * math.sqrt(1 - idy * idy)
                    self.c.span(y, cx - dx, cx - idx, outline)
                    self.c.span(y, cx + idx, cx + dx, outline)
                else:
                    self.c.span(y, cx - dx, cx + dx, outline)

    def rectangle(self, box, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = [int(round(v)) for v in box]
        if fill is not None:
            for y in range(y0, y1 + 1):
                self.c.span(y, x0, x1, fill)
        if outline is not None:
            w = int(width)
            for y in range(y0, y0 + w):
                self.c.span(y, x0, x1, outline)
            for y in range(y1 - w + 1, y1 + 1):
                self.c.span(y, x0, x1, outline)
            for y in range(y0, y1 + 1):
                self.c.span(y, x0, x0 + w - 1, outline)
                self.c.span(y, x1 - w + 1, x1, outline)

    def _rrect_span(self, box, r, y):
        x0, y0, x1, y1 = box
        if y < y0 or y > y1:
            return None
        r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
        if y0 + r <= y <= y1 - r:
            return x0, x1
        cy = y0 + r if y < y0 + r else y1 - r
        dy = y - cy
        if abs(dy) > r:
            return None
        dx = math.sqrt(r * r - dy * dy)
        return x0 + r - dx, x1 - r + dx

    def rounded_rectangle(self, box, radius=0, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = box
        if fill is not None:
            for y in range(int(y0), int(y1) + 1):
                s = self._rrect_span(box, radius, y)
                if s:
                    self.c.span(y, s[0], s[1], fill)
        if outline is not None:
            w = width
            inner = [x0 + w, y0 + w, x1 - w, y1 - w]
            ir = max(0, radius - w)
            for y in range(int(y0), int(y1) + 1):
                s = self._rrect_span(box, radius, y)
                if not s:
                    continue
                si = self._rrect_span(inner, ir, y)
                if si:
                    self.c.span(y, s[0], si[0], outline)
                    self.c.span(y, si[1], s[1], outline)
                else:
                    self.c.span(y, s[0], s[1], outline)

    def polygon(self, pts, fill=None):
        if fill is None or len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % len(pts)]
                if (y_a <= y < y_b) or (y_b <= y < y_a):
                    nodes.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.c.span(y, nodes[i], nodes[i + 1], fill)

    def line(self, pts, fill=None, width=1, joint=None):
        if fill is None or len(pts) < 2:
            return
        r = max(0.6, width / 2)
        step = max(1.2, r * 0.55)
        for i in range(len(pts) - 1):
            x_a, y_a = pts[i]
            x_b, y_b = pts[i + 1]
            dist = math.hypot(x_b - x_a, y_b - y_a)
            n = max(1, int(dist / step))
            for j in range(n + 1):
                t = j / n
                self._circle(x_a + (x_b - x_a) * t, y_a + (y_b - y_a) * t, r, fill)

    def arc(self, box, start, end, fill=None, width=1):
        if fill is None:
            return
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
        if end < start:
            end += 360
        sweep = math.radians(end - start)
        n = max(8, int(sweep * max(rx, ry) / max(1.2, width * 0.28)))
        r = max(0.6, width / 2)
        for j in range(n + 1):
            a = math.radians(start) + sweep * j / n
            self._circle(cx + rx * math.cos(a), cy + ry * math.sin(a), r, fill)


def write_png(path, canvas):
    """Downscale 2x by box average and write a deterministic PNG."""
    w, h = canvas.w // 2, canvas.h // 2
    src = canvas.data
    sw = canvas.w
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        r0 = (2 * y) * sw * 3
        r1 = r0 + sw * 3
        row = bytearray(w * 3)
        for x in range(w):
            i = r0 + x * 6
            j = r1 + x * 6
            o = x * 3
            row[o] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
            row[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4]) >> 2
            row[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5]) >> 2
        raw += row

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)



class P:
    def __init__(self, img):
        self.d = _Draw(img)

    def b(self, box):
        return [c * S for c in box]

    def ellipse(self, box, fill, outline=None, w=1):
        self.d.ellipse(self.b(box), fill=fill, outline=outline, width=w * S)

    def circle(self, cx, cy, r, fill, outline=None, w=1):
        self.ellipse([cx - r, cy - r, cx + r, cy + r], fill, outline, w)

    def rect(self, box, fill, outline=None, w=1):
        self.d.rectangle(self.b(box), fill=fill, outline=outline, width=w * S)

    def rrect(self, box, r, fill, outline=None, w=1):
        self.d.rounded_rectangle(self.b(box), radius=r * S, fill=fill,
                                 outline=outline, width=w * S)

    def line(self, pts, fill, w=1):
        self.d.line([(x * S, y * S) for x, y in pts], fill=fill,
                    width=max(1, int(w * S)), joint="curve")

    def poly(self, pts, fill, outline=None, w=1):
        pp = [(x * S, y * S) for x, y in pts]
        self.d.polygon(pp, fill=fill)
        if outline:
            self.d.line(pp + [pp[0]], fill=outline, width=w * S, joint="curve")

    def arc(self, box, a0, a1, fill, w=1):
        self.d.arc(self.b(box), a0, a1, fill=fill, width=w * S)

    def curve(self, pts, fill, w):
        pts = [pts[0]] + list(pts) + [pts[-1]]
        out = []
        for i in range(1, len(pts) - 2):
            p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
            for j in range(16):
                t = j / 16
                t2, t3 = t * t, t * t * t
                out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t +
                                        (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                                        (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                                 for k in (0, 1)))
        out.append(pts[-1])
        self.line(out, fill, w)
        for x, y in (out[0], out[-1]):
            self.circle(x, y, w / 2, fill)

    def fur(self, cx, cy, r, fill=(247, 158, 74)):
        """A little tuft of shed fur: a few wispy strokes."""
        for i, ang in enumerate((-0.9, -0.45, 0.0, 0.45, 0.9)):
            x2 = cx + r * math.sin(ang) * 1.4
            y2 = cy - r * math.cos(ang)
            self.curve([(cx, cy), ((cx + x2) / 2, (cy + y2) / 2 - 4), (x2, y2)],
                       fill, 5)

    def scratches(self, x, y, length=90, ang=0.5, col=(255, 244, 220)):
        """Three parallel claw slashes."""
        for i in range(3):
            ox = i * 22 * math.cos(ang)
            oy = -i * 22 * math.sin(ang)
            x2 = x + ox + length * math.sin(ang)
            y2 = y + oy + length * math.cos(ang)
            self.line([(x + ox, y + oy), (x2, y2)], col, 7)
            self.line([(x + ox, y + oy), (x2, y2)], (140, 90, 60), 2)


def draw():
    img = Canvas(W * S, H * S, (214, 232, 222))
    p = P(img)
    # wall + floor
    p.rect([0, 700, 1024, 1024], (196, 150, 108))
    for x in range(-200, 1100, 150):
        p.line([(x, 1024), (x + 90, 700)], (176, 130, 92), 4)
    p.rect([0, 688, 1024, 706], (240, 232, 214), INK, 3)
    # framed picture (abstract hills, no text) + clock
    p.rrect([64, 52, 324, 248], 10, (255, 250, 238), INK, 7)
    p.rrect([86, 74, 302, 226], 6, (178, 220, 238))
    p.circle(248, 116, 26, (255, 205, 92), INK, 4)
    p.poly([(86, 226), (176, 140), (254, 226)], (110, 180, 120), INK, 4)
    p.poly([(176, 226), (252, 164), (302, 226)], (86, 156, 104), INK, 4)
    p.circle(856, 168, 74, (255, 250, 238), INK, 7)
    for i in range(12):
        a = i * math.pi / 6
        p.line([(856 + 58 * math.sin(a), 168 - 58 * math.cos(a)),
                (856 + 66 * math.sin(a), 168 - 66 * math.cos(a))], INK, 5)
    p.line([(856, 168), (856, 122)], INK, 8)
    p.line([(856, 168), (892, 184)], INK, 8)
    p.circle(856, 168, 9, (214, 96, 72), INK, 3)
    # rug
    p.ellipse([40, 796, 1000, 1006], (214, 110, 96), INK, 5)
    p.ellipse([110, 826, 930, 976], (232, 150, 124))
    p.ellipse([200, 852, 840, 950], (214, 110, 96))

    # ================= THE SOFA (the evidence) =================
    sofa = (44, 150, 152)          # teal
    sofa_d = (32, 116, 120)
    sofa_l = (74, 178, 178)
    # legs
    for x in (430, 918):
        p.poly([(x, 800), (x + 34, 800), (x + 28, 862), (x + 6, 862)],
               (110, 76, 52), INK, 4)
    # backrest
    p.rrect([396, 330, 976, 640], 64, sofa, INK, 7)
    # back cushions
    p.rrect([430, 366, 664, 600], 44, sofa_l, INK, 5)
    p.rrect([686, 366, 920, 600], 44, sofa_l, INK, 5)
    # seat base
    p.rrect([396, 600, 976, 812], 48, sofa, INK, 7)
    # seat cushions
    p.rrect([428, 596, 672, 716], 36, sofa_l, INK, 5)
    p.rrect([684, 596, 924, 716], 36, sofa_l, INK, 5)
    # armrests
    p.rrect([368, 500, 478, 800], 52, sofa_d, INK, 7)
    p.rrect([892, 500, 992, 800], 52, sofa_d, INK, 7)

    # --- evidence 1: cat-shaped dent pressed into left seat cushion ---
    dent = (30, 112, 118)
    p.ellipse([502, 618, 656, 708], dent)                    # curled body dent
    p.circle(540, 634, 36, dent)                             # head dent
    p.poly([(514, 612), (518, 582), (542, 606)], dent)       # ear dents
    p.poly([(550, 604), (570, 582), (576, 612)], dent)
    p.arc([566, 642, 660, 714], 300, 130, dent, 20)          # tail groove
    p.arc([502, 618, 656, 708], 180, 330, (120, 210, 205), 5)  # rim light
    p.arc([504, 598, 576, 670], 180, 330, (120, 210, 205), 5)

    # --- evidence 2: claw scratches everywhere ---
    p.scratches(452, 540, 96, 0.42)                          # left armrest front
    p.scratches(700, 420, 110, -0.35)                        # right back cushion
    p.scratches(918, 560, 84, 0.5)                           # right armrest
    p.scratches(760, 628, 70, 0.9)                           # right seat cushion
    # torn slash with stuffing bursting out of right back cushion
    p.poly([(806, 500), (872, 478), (884, 522), (820, 544)], (24, 96, 100), INK, 4)
    for (x, y, r) in [(826, 496, 24), (856, 488, 28), (868, 516, 22), (838, 524, 20)]:
        p.circle(x, y, r, (255, 252, 246), INK, 3)
    # stuffing puffs escaping the left armrest top
    for (x, y, r) in [(404, 512, 20), (432, 496, 24), (458, 514, 18)]:
        p.circle(x, y, r, (255, 252, 246), INK, 3)

    # --- evidence 3: toppled cushion on the floor, clawed ---
    p.poly([(640, 806), (830, 776), (886, 856), (700, 896)], (240, 170, 70), INK, 6)
    p.poly([(664, 812), (820, 788), (858, 844), (706, 876)], (248, 190, 96))
    p.poly([(640, 806), (700, 896), (700, 922), (640, 832)], (214, 140, 52), INK, 4)
    p.poly([(700, 896), (886, 856), (886, 882), (700, 922)], (196, 122, 44), INK, 4)
    p.circle(762, 838, 10, (196, 122, 44), INK, 3)
    p.scratches(712, 806, 64, 0.8, (255, 250, 238))
    p.fur(800, 838, 26)
    p.fur(726, 858, 22)

    # --- evidence 4: orange fur tufts all over sofa + rug ---
    for (x, y, r) in [(520, 560, 26), (620, 440, 24), (760, 560, 28),
                      (880, 640, 24), (470, 680, 22), (940, 470, 22),
                      (560, 880, 26), (880, 900, 24), (420, 920, 22)]:
        p.fur(x, y, r)
    # loose feathers drifting (from the cushion, obviously)
    for (x, y, a) in [(640, 330, 0.6), (760, 300, -0.4), (520, 286, 0.2),
                      (900, 360, 0.9)]:
        p.ellipse([x - 28, y - 11, x + 28, y + 11], (255, 252, 246), INK, 3)
        p.line([(x - 26, y + 6), (x + 32, y - 8)], (200, 190, 178), 3)
        for dx in (-14, 0, 14):
            p.line([(x + dx, y + 2), (x + dx + 8, y - 8)], (216, 206, 192), 3)

    # unraveled yarn ball trailing from sofa to the cat's paw
    p.circle(486, 902, 44, (214, 84, 110), INK, 5)
    for a in (0.4, 1.1, 1.9, 2.6):
        p.arc([486 - 42, 902 - 42, 486 + 42, 902 + 42],
              math.degrees(a), math.degrees(a) + 150, (160, 52, 80), 5)
    p.curve([(448, 922), (380, 946), (318, 918), (272, 884)], (214, 84, 110), 7)

    # ================= THE CAT (completely innocent) =================
    fur_c = (247, 158, 74)
    fur_d = (222, 122, 52)
    cream = (255, 240, 220)
    # tail curled neatly around, tip twitching up
    p.curve([(150, 860), (66, 856), (44, 772), (78, 706)], fur_c, 46)
    p.curve([(150, 860), (66, 856), (44, 772), (78, 706)], INK, 3)
    for (x, y) in [(52, 800), (58, 748)]:
        p.line([(x - 16, y), (x + 20, y - 8)], fur_d, 10)
    p.circle(80, 700, 24, cream, INK, 4)
    # sitting body, prim and upright
    p.ellipse([96, 520, 352, 896], fur_c, INK, 7)
    p.ellipse([150, 610, 300, 890], cream)
    # haunches + neat front legs, paws together
    p.ellipse([92, 760, 196, 900], fur_c, INK, 6)
    p.ellipse([262, 760, 360, 900], fur_c, INK, 6)
    p.rrect([176, 700, 218, 886], 20, fur_c, INK, 5)
    p.rrect([232, 700, 274, 886], 20, fur_c, INK, 5)
    p.ellipse([162, 862, 232, 902], cream, INK, 5)
    p.ellipse([222, 862, 292, 902], cream, INK, 5)
    for x in (188, 206, 248, 266):
        p.line([(x, 876), (x, 894)], INK, 4)
    # one paw resting ON the yarn trail (pure coincidence)
    # body stripes
    for (x, y) in [(118, 620), (330, 620), (112, 690), (336, 690)]:
        p.line([(x - 18, y), (x + 18, y + 10)], fur_d, 11)
    # head, tilted slightly, looking up and away
    p.circle(224, 446, 122, fur_c, INK, 7)
    # ears
    p.poly([(128, 386), (112, 282), (206, 336)], fur_c, INK, 6)
    p.poly([(320, 386), (340, 282), (244, 336)], fur_c, INK, 6)
    p.poly([(138, 366), (130, 308), (186, 342)], (255, 178, 178))
    p.poly([(312, 366), (322, 308), (266, 342)], (255, 178, 178))
    # forehead stripes
    for dx in (-36, 0, 36):
        p.line([(224 + dx, 338), (224 + dx, 372)], fur_d, 10)
    # muzzle
    p.ellipse([162, 462, 290, 552], cream)
    # HUGE innocent eyes, gazing up-left at absolutely nothing
    for cx in (176, 272):
        p.circle(cx, 436, 34, (255, 255, 255), INK, 5)
        p.circle(cx - 10, 424, 17, (70, 150, 90), INK, 3)
        p.circle(cx - 10, 424, 8, INK)
        p.circle(cx - 16, 416, 5, (255, 255, 255))
        p.arc([cx - 36, 402, cx + 36, 462], 190, 340, INK, 6)   # raised brow lid
    # tiny pink nose + prim little mouth
    p.poly([(212, 486), (238, 486), (225, 502)], (240, 120, 140), INK, 3)
    p.arc([196, 492, 226, 522], 20, 140, INK, 5)
    p.arc([226, 492, 256, 522], 40, 160, INK, 5)
    # cheeks + whiskers
    p.circle(150, 500, 16, (255, 170, 150, 170))
    p.circle(302, 500, 16, (255, 170, 150, 170))
    for dy in (-14, 0, 14):
        p.line([(168, 500 + dy), (84, 492 + dy * 2)], INK, 4)
        p.line([(284, 500 + dy), (368, 492 + dy * 2)], INK, 4)
    # a single cushion feather stuck on top of the head (evidence!)
    p.ellipse([238, 292, 314, 324], (255, 252, 246), INK, 4)
    p.line([(242, 318), (320, 296)], (200, 190, 178), 4)
    # faint halo of innocence
    p.ellipse([150, 252, 302, 292], None, (255, 214, 110, 210), 9)

    return img


def main():
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    write_png(out, draw())
    print(out)


if __name__ == "__main__":
    main()
