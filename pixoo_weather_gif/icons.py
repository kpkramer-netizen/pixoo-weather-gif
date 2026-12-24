"""Weather icons with faces: original 22x22 pixel art, drawn in code.

draw(kind, i) returns frame i (0-19) of a 4-second, 20-frame loop. Every motion's period divides 20,
so the last frame flows back into the first.
"""
import math
from PIL import Image

S = 22
BLINK = (17, 18)  # eyes close for 0.4 s at the end of each loop
C = dict(
    sun=(255, 205, 40), sun_sh=(255, 150, 20), ray=(255, 160, 30),
    moon=(250, 232, 150), moon_sh=(225, 195, 100),
    cloud=(236, 242, 252), cloud_sh=(176, 198, 228),
    rain=(150, 166, 196), rain_sh=(112, 128, 160),
    storm=(104, 110, 132), storm_sh=(78, 82, 102),
    face=(52, 34, 26), cheek=(255, 120, 110), drop=(70, 150, 255), flake=(255, 255, 255),
    bolt=(255, 220, 40), star=(255, 255, 210), fog=(170, 176, 190),
)

def new():
    return Image.new("RGBA", (S, S), (0, 0, 0, 0))

def disc(cx, cy, r):
    return {(x, y) for x in range(S) for y in range(S) if (x + .5 - cx) ** 2 + (y + .5 - cy) ** 2 <= r * r}

def paint(img, pts, col):
    px = img.load()
    for x, y in pts:
        if 0 <= x < S and 0 <= y < S:
            px[x, y] = col + (255,)

def sun(img, cx, cy, r, frame, face=True, rays=True):
    body = disc(cx, cy, r)
    paint(img, body, C["sun"])
    paint(img, {(x, y) for x, y in body if (x + .5 - cx) + (y + .5 - cy) > r * 0.9}, C["sun_sh"])
    if rays:
        for k in range(8):
            a = k * math.pi / 4
            start = r + (1.6 if (frame // 5) % 2 == 0 else 2.4)  # rays pulse in and out, 1 s each
            for d in (0, 1):
                rr = start + d
                paint(img, {(math.floor(cx + rr * math.cos(a)), math.floor(cy + rr * math.sin(a)))}, C["ray"])
    if face:
        ex, ey = round(cx - .5), round(cy - .5)
        blink = frame in BLINK
        for dx in (-2, 2):
            paint(img, {(ex + dx, ey - 1)} if blink else {(ex + dx, ey - 2), (ex + dx, ey - 1)}, C["face"])
        paint(img, {(ex - 2, ey + 2), (ex - 1, ey + 3), (ex, ey + 3), (ex + 1, ey + 3), (ex + 2, ey + 2)}, C["face"])
        paint(img, {(ex - 4, ey + 1), (ex + 4, ey + 1)}, C["cheek"])

def moon(img, cx, cy, r, frame, face=True, stars=True):
    body = disc(cx, cy, r) - disc(cx + r * .6, cy - r * .3, r * .78)
    paint(img, body, C["moon"])
    paint(img, {(x, y) for x, y in body if (x + .5 - cx) + (y + .5 - cy) > r * .75}, C["moon_sh"])
    if face:
        ex, ey = round(cx - r * .5), round(cy)
        paint(img, {(ex - 1, ey - 1), (ex, ey - 1), (ex + 1, ey - 1)}, C["face"])  # closed, sleepy eye
        paint(img, {(ex, ey + 2), (ex + 1, ey + 3), (ex + 2, ey + 3)}, C["face"])  # small smile
        paint(img, {(ex - 2, ey + 1)}, C["cheek"])
    if stars:
        for i, (sx, sy) in enumerate(((17, 3), (19, 9), (14, 1))):
            on = (frame // 5 + i) % 4 != 0  # each star rests one second in four
            paint(img, {(sx, sy)}, C["star"])
            if on:
                paint(img, {(sx - 1, sy), (sx + 1, sy), (sx, sy - 1), (sx, sy + 1)}, tuple(v * 2 // 3 for v in C["star"]))

def cloud(img, ox, oy, scale, col, shade, face=None, frame=0):
    pts = (disc(ox + 5 * scale, oy + 7 * scale, 3.6 * scale) | disc(ox + 10 * scale, oy + 5 * scale, 4.8 * scale)
           | disc(ox + 15 * scale, oy + 7.5 * scale, 3.4 * scale)
           | {(x, y) for x in range(round(ox + 3 * scale), round(ox + 17.5 * scale)) for y in range(round(oy + 7 * scale), round(oy + 11 * scale))})
    bottom = max(y for _, y in pts)
    paint(img, pts, col)
    paint(img, {(x, y) for x, y in pts if y >= bottom - 1}, shade)
    if face:
        # The frown and the storm's mouth sit lower, so lift those faces clear of the shaded base
        ex, ey = round(ox + 10 * scale), round(oy + 7 * scale) - {"sad": 2, "grumpy": 1}.get(face, 0)
        blink = frame in BLINK or face == "sleepy"
        top = ey - 1 if face == "happy" else ey  # a smile's corners rise, so its eyes sit a pixel higher
        for dx in (-3, 3):
            paint(img, {(ex + dx, top)} if blink else {(ex + dx, top - 1), (ex + dx, top)}, C["face"])
        if face == "happy":
            paint(img, {(ex - 1, ey + 2), (ex, ey + 2), (ex + 1, ey + 2), (ex - 2, ey + 1), (ex + 2, ey + 1)}, C["face"])
        elif face == "sad":
            paint(img, {(ex - 1, ey + 2), (ex, ey + 2), (ex + 1, ey + 2), (ex - 2, ey + 3), (ex + 2, ey + 3)}, C["face"])
        elif face == "grumpy":
            paint(img, {(ex - 4, ey - 3), (ex - 3, ey - 2), (ex + 4, ey - 3), (ex + 3, ey - 2)}, C["face"])
            paint(img, {(ex - 1, ey + 2), (ex, ey + 2), (ex + 1, ey + 2)}, C["face"])
        elif face == "sleepy":
            paint(img, {(ex - 1, ey + 2), (ex, ey + 2), (ex + 1, ey + 2)}, C["face"])
        if face in ("happy", "sleepy"):
            paint(img, {(ex - 5, ey + 1), (ex + 5, ey + 1)}, C["cheek"])
    return pts

def draw(kind, frame=0):
    img = new()
    if kind == "sunny":
        sun(img, 11, 11, 6.5, frame)
    elif kind == "clear-night":
        moon(img, 10, 12, 8.5, frame)
    elif kind in ("partlycloudy", "partlycloudy-night"):
        if kind == "partlycloudy":
            sun(img, 8, 8, 5, frame, face=True)
        else:
            moon(img, 8, 8, 6.5, frame, face=False, stars=True)
        cloud(img, 3, 8, 1.0, C["cloud"], C["cloud_sh"], face="happy" if kind == "partlycloudy" else "sleepy", frame=frame)
    elif kind == "cloudy":
        cloud(img, 0.5, 3, 1.05, C["cloud"], C["cloud_sh"], face="happy", frame=frame)
    elif kind == "fog":
        cloud(img, 1, 1.2, 0.95, C["cloud"], C["cloud_sh"], face="sleepy", frame=frame)
        for i, y in enumerate((15, 18, 21)):
            off = (frame // 5 + i) % 2 * 2  # fog drifts once a second
            paint(img, {(x, y - 1) for x in range(2 + off, 18 + off) if x % 6 != 5}, C["fog"])
    elif kind in ("rainy", "pouring"):
        cloud(img, 1, 1.2, 0.95, C["rain"], C["rain_sh"], face="sad", frame=frame)
        cols = (5, 9, 13, 17) if kind == "rainy" else (4, 7, 10, 13, 16, 19)
        for i, x in enumerate(cols):
            y0 = 13 + ((frame + i * 2) % 5) * 2  # falls 2 px a frame, 5-frame cycle
            paint(img, {(x, y0), (x, y0 + 1)}, C["drop"])
    elif kind == "snowy":
        cloud(img, 1, 1.2, 0.95, C["cloud"], C["cloud_sh"], face="happy", frame=frame)
        for i, x in enumerate((5, 10, 15)):
            y = 15 + ((frame // 2 + i * 2) % 5)  # drifts 1 px every 2 frames
            paint(img, {(x, y), (x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)}, C["flake"])
    elif kind == "lightning":
        cloud(img, 1, 1.2, 0.95, C["storm"], C["storm_sh"], face="grumpy", frame=frame)
        if frame % 10 in (0, 1, 3):  # double flash, twice a loop
            paint(img, {(11, 13), (10, 14), (10, 15), (9, 16), (10, 16), (11, 16), (11, 17), (10, 18), (10, 19), (9, 20)}, C["bolt"])
        for i, x in enumerate((5, 16)):
            y0 = 13 + ((frame + i * 2) % 5) * 2
            paint(img, {(x, y0), (x, y0 + 1)}, C["drop"])
    elif kind == "windy":
        cloud(img, 3, 1.2, 0.85, C["cloud"], C["cloud_sh"], face="happy", frame=frame)
        for i, (y, w) in enumerate(((14, 14), (17, 18), (20, 11))):
            off = (frame // 5 + i) % 2
            paint(img, {(x, y) for x in range(1 + off, 1 + off + w)}, C["fog"])
    return img

KINDS = ["sunny", "clear-night", "partlycloudy", "partlycloudy-night", "cloudy", "fog", "rainy", "pouring", "snowy", "lightning", "windy"]

# Home Assistant condition -> (day icon, night icon)
CONDITIONS = {
    "clear-night": ("clear-night", "clear-night"), "sunny": ("sunny", "clear-night"),
    "partlycloudy": ("partlycloudy", "partlycloudy-night"), "cloudy": ("cloudy", "cloudy"),
    "fog": ("fog", "fog"), "windy": ("windy", "windy"), "windy-variant": ("windy", "windy"),
    "rainy": ("rainy", "rainy"), "pouring": ("pouring", "pouring"), "lightning": ("lightning", "lightning"),
    "lightning-rainy": ("lightning", "lightning"), "snowy": ("snowy", "snowy"), "snowy-rainy": ("snowy", "snowy"),
    "hail": ("pouring", "pouring"), "exceptional": ("cloudy", "cloudy"),
}

def sheet(kind, frames=20):
    """All frames of one icon side by side, for render.py."""
    out = Image.new("RGBA", (S * frames, S), (0, 0, 0, 0))
    for i in range(frames):
        ic = draw(kind, i)
        out.paste(ic, (i * S, 0), ic)
    return out
