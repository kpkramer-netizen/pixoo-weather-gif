"""Build the docs previews and check the GIF: size, frames, seamless loop, every condition."""
import json, pathlib, sys, tempfile, time
from PIL import Image, ImageChops
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pixoo_weather_gif"))
import render

w = json.loads((ROOT / "tests" / "sample_weather.json").read_text())

t = time.perf_counter()
GIF = pathlib.Path(tempfile.gettempdir()) / "pixoo_weather_check.gif"
render.render_gif(w, GIF)
print(f"render {time.perf_counter() - t:.3f}s, {GIF.stat().st_size} bytes")

g = Image.open(GIF)
frames, durations = [], []
for n in range(g.n_frames):
    g.seek(n)
    frames.append(g.convert("RGB").copy())
    durations.append(g.info.get("duration"))
print("size", g.size, "frames", g.n_frames, "durations", sorted(set(durations)), "loop", g.info.get("loop"))

def changed(a, b):
    d = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v else 0)
    return d.histogram()[255]
steps = [changed(frames[i], frames[(i + 1) % len(frames)]) for i in range(len(frames))]
print("pixels changed per step", steps)
print(f"loop seam {steps[-1]} vs typical {sorted(steps)[len(steps) // 2]}")

# 8x animated preview
big = [f.resize((512, 512), Image.NEAREST) for f in frames]
big[0].save(ROOT / "docs" / "preview.gif", save_all=True, append_images=big[1:], duration=200, loop=0, disposal=1)

# Every condition, day and night, plus edge-case values
conds = list(render.ICON_MAP)
Z = 3
sheet = Image.new("RGB", (5 * (64 * Z + 8), 4 * (64 * Z + 8)), (40, 40, 48))
cases = [(c, False) for c in conds[:15]] + [("partlycloudy", True), ("sunny", True), ("windy-variant", True)]
fc = ["sunny", "clear-night", "partlycloudy", "cloudy", "rainy", "pouring", "snowy", "lightning", "hail", "fog"]
for n, (c, night) in enumerate(cases[:20]):
    d = dict(w, condition=c, is_night=night)
    d["forecast"] = [dict(x) for x in w["forecast"]]
    for k in range(1, 5):
        d["forecast"][k]["condition"] = fc[(n + k * 2) % len(fc)]
        d["forecast"][k]["precipitation_probability"] = (n * 17 + k * 25) % 101
    d["forecast"][0]["condition"] = c
    d["forecast"][0]["precipitation_probability"] = (n * 23) % 101
    if n == 1:
        d.update(temperature=104, humidity=100)
        d["forecast"][0].update(temperature=108, templow=99)
    if n == 2:
        d.update(temperature=-12, alerts=1)
        d["forecast"][1].update(temperature=-10, templow=-22)
    f = render.render_frame(d, render.datetime(2026, 12, 28, 12, 45), 0)
    sheet.paste(f.resize((64 * Z, 64 * Z), Image.NEAREST), ((n % 5) * (64 * Z + 8) + 4, (n // 5) * (64 * Z + 8) + 4))
sheet.save(ROOT / "docs" / "conditions.png")
print("cases", len(cases[:20]))

# Labeled diagram of the screen for the README's "Reading the screen" section
from PIL import ImageDraw, ImageFont
S, M = 6, 70  # scale, margin
now = render.datetime(2026, 11, 6, 14, 30)
d = dict(w, alerts=1)
f = render.render_frame(d, now, 0).resize((64 * S, 64 * S), Image.NEAREST)
canvas = Image.new("RGB", (64 * S + 2 * M, 64 * S + M + 20), (24, 24, 30))
canvas.paste(f, (M, M))
draw = ImageDraw.Draw(canvas)
font = ImageFont.load_default(15)
ds = render.date_text(now)
tx0 = render.text_width(ds) + (64 - render.text_width("FRI") - render.text_width(ds) - render.text_width(render.clock(now))) // 2
# number: (box in screen pixels x0, y0, x1, y1), side of the badge, position along that side in screen pixels
labels = {
    1: ((0, 0, render.text_width(ds), 5), "left", 2.5),
    2: ((tx0, 0, tx0 + render.text_width(render.clock(now)), 5), "top", tx0 + 1),
    3: ((64 - render.text_width("FRI"), 0, 64, 5), "right", 2.5),
    4: ((0, 9, 22, 31), "left", 18),
    5: ((render.GAP_X, 9, render.GAP_X + 9, 17), "top", render.GAP_X + 6),
    6: ((render.GAP_X, 20, render.GAP_X + 15, 32), "left", 26),
    7: ((47, 8, 64, 18), "right", 13),
    8: ((45, 20, 64, 25), "right", 22.5),
    9: ((47, 27, 64, 32), "right", 29.5),
    10: ((3, 34, 12, 39), "left", 36.5),
    11: ((3, 40, 15, 52), "left", 43),
    12: ((1, 40, 2, 52), "left", 49),
    13: ((3, 53, 12, 58), "left", 55.5),
    14: ((3, 59, 12, 64), "left", 61.5),
}
for n, ((x0, y0, x1, y1), side, at) in labels.items():
    box =(M + x0 * S, M + y0 * S, M + x1 * S - 1, M + y1 * S - 1)
    if side == "left":
        cx, cy, ex, ey = M // 2, M + at * S, box[0], M + at * S
    elif side == "right":
        cx, cy, ex, ey = M + 64 * S + M // 2, M + at * S, box[2], M + at * S
    else:
        cx, cy, ex, ey = M + at * S, M // 2, M + at * S, box[1]
    draw.line((cx, cy, ex, ey), fill=(255, 214, 10), width=2)
    draw.rectangle(box, outline=(255, 214, 10), width=2)
    draw.ellipse((cx - 13, cy - 13, cx + 13, cy + 13), fill=(255, 214, 10))
    draw.text((cx, cy), str(n), fill=(20, 20, 20), font=font, anchor="mm")
canvas.save(ROOT / "docs" / "layout.png")
print("layout", canvas.size)

# The alert spot's states, for the README: pressure rising and falling, humidity steady, feels like falling, and an active alert
states = [("Pressure rising", dict(trend_reading="pressure", trend_change=1)),
          ("Pressure falling", dict(trend_reading="pressure", trend_change=-1)),
          ("Humidity steady", dict(trend_reading="humidity", trend_change=0)),
          ("Feels like falling", dict(trend_reading="feels_like", apparent_temperature=41, trend_change=-1)),
          ("Thunderstorm watch", dict(alerts=1, alert_code="TS")), ("Tornado warning", dict(alerts=2, alert_code="TO"))]
Z, crop = 6, (render.MAIN - 2, 7, 64, 19)  # the alert spot and the temperature
cw, ch = (crop[2] - crop[0]) * Z, (crop[3] - crop[1]) * Z
strip = Image.new("RGB", (len(states) * (cw + 16) + 16, ch + 48), (24, 24, 30))
draw = ImageDraw.Draw(strip)
for n, (name, extra) in enumerate(states):
    f = render.render_frame(dict(w, pressure=29.68, pressure_unit="inHg", **extra), now, 0).crop(crop)
    x = 16 + n * (cw + 16)
    strip.paste(f.resize((cw, ch), Image.NEAREST), (x, 12))
    draw.text((x + cw // 2, ch + 30), name, fill=(220, 220, 220), font=font, anchor="mm")
strip.save(ROOT / "docs" / "alert_spot.png")
print("alert spot", strip.size)

# The main icons, frame 0, enlarged
import icons
Z, cols = 8, 6
kinds = icons.KINDS
rows = (len(kinds) + cols - 1) // cols
sheet = Image.new("RGB", (cols * (22 * Z + 20) + 20, rows * (22 * Z + 50) + 20), (24, 24, 30))
draw = ImageDraw.Draw(sheet)
for n, kind in enumerate(kinds):
    x, y = 20 + (n % cols) * (22 * Z + 20), 20 + (n // cols) * (22 * Z + 50)
    tile = Image.new("RGB", (22, 22), (0, 0, 0))
    ic = icons.draw(kind, 0)
    tile.paste(ic, (0, 0), ic)
    sheet.paste(tile.resize((22 * Z, 22 * Z), Image.NEAREST), (x, y))
    draw.text((x + 11 * Z, y + 22 * Z + 18), kind.replace("-", " "), fill=(220, 220, 220), font=font, anchor="mm")
sheet.save(ROOT / "docs" / "icons.png")
print("icons", sheet.size)

# The aviation screen for each flight category
a = dict(w, condition="partlycloudy", temperature=38, pressure=29.72, pressure_unit="inHg", dew_point=28)
# The MVFR wind is shown both ways: the screen swaps between them every 2 seconds.
cases = [("VFR", "25009KT", "10", "6000", 1, 24), ("MVFR", "22018G32KT", "10", "2300", -1, 28),
         ("MVFR", "SW 21G37MPH", "10", "2300", -1, 28), ("IFR", "CALM", "2", "800", -1, 35), ("LIFR", "04006KT", "0.5", "200", 0, 36)]
Z = 5
sheet = Image.new("RGB", (len(cases) * (64 * Z + 16) + 16, 64 * Z + 32), (24, 24, 30))
for n, (cat, wind, vis, cig, change, dew) in enumerate(cases):
    d = dict(a, dew_point=dew, pressure_change=change,
             aviation={"station": "KMFD", "category": cat, "wind": wind, "visibility": vis, "ceiling": cig})
    f = render.render_frame(d, render.datetime(2026, 12, 24, 12, 30), 0, "aviation")
    sheet.paste(f.resize((64 * Z, 64 * Z), Image.NEAREST), (16 + n * (64 * Z + 16), 16))
sheet.save(ROOT / "docs" / "aviation.png")
print("aviation", sheet.size)

# DOCS.md: the README's user-facing sections, for the app's Documentation tab in Home Assistant.
# Only the app folder is installed, so the pictures are linked from GitHub.
RAW = "https://raw.githubusercontent.com/kpkramer-netizen/pixoo-weather-gif/main/"
KEEP = ("Reading the screen", "Aviation screen", "Settings", "Show it on the Pixoo")
readme = (ROOT / "README.md").read_text(encoding="utf-8")
head, *sections = readme.split("\n## ")
# Without the logo and the title: Home Assistant shows the app's own icon and name
intro = head.split("</p>", 1)[-1].strip().split("\n", 1)[1].splitlines()
kept = ["## " + s.rstrip() + "\n" for s in sections if s.split("\n", 1)[0].strip() in KEEP]
assert len(kept) == len(KEEP), "a README section named in KEEP is missing"
docs = "\n".join(intro).strip() + "\n\n" + "\n".join(kept)
docs = docs.replace("](docs/", "](" + RAW + "docs/")
docs += "\nThe full README, with install and development notes, is at https://github.com/kpkramer-netizen/pixoo-weather-gif.\n"
(ROOT / "pixoo_weather_gif" / "DOCS.md").write_text(docs, encoding="utf-8")
print("DOCS.md", len(docs.splitlines()), "lines")
