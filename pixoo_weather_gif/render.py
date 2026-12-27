"""Render the 64x64 Pixoo weather GIF from weather data and baked sprites.

Usage: python render.py weather.json [out.gif] [aviation]
Runtime dependency: Pillow only.
"""
import json, pathlib, sys
from datetime import date, datetime
from PIL import Image

import icons

ROOT = pathlib.Path(__file__).parent
FRAMES, FRAME_MS, MAIN = 20, 200, icons.S  # 22 px main icon
BLACK = (0, 0, 0)

# ---- Condition -> (day icon, night icon), from icons.py ----
ICON_MAP = icons.CONDITIONS

# ---- 3x5 pixel font ----
FONT = {
    "0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
    "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
    "8": "111101111101111", "9": "111101111001111", "A": "010101111101101", "B": "110101110101110",
    "C": "011100100100011", "D": "110101101101110", "E": "111100110100111", "F": "111100110100100",
    "G": "011100101101011", "H": "101101111101101", "I": "111010010010111", "J": "001001001101010",
    "K": "101101110101101", "L": "100100100100111", "M": "101111111101101", "N": "110101101101101",
    "O": "010101101101010", "P": "110101110100100", "Q": "010101101110011", "R": "110101110101101",
    "S": "011100010001110", "T": "111010010010010", "U": "101101101101111", "V": "101101101101010",
    "W": "101101111111101", "X": "101101010101101", "Y": "101101010010010", "Z": "111001010100111",
    "-": "000000111000000", ":": "000010000010000", "%": "101001010100101", "!": "010010010000010",
}

NARROW = {".": "00001", "°": "10000"}  # one-pixel-wide glyphs, one row per character: a decimal point or degree costs 2 px, not 4

def advance(ch):
    return 2 if ch in NARROW else 4

def text_width(s, scale=1):
    return (sum(advance(ch) for ch in s) - 1) * scale if s else 0

def draw_text(px, x, y, s, color, scale=1):
    for ch in s.upper():
        if ch in NARROW:
            for r, bit in enumerate(NARROW[ch]):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            put(px, x + dx, y + r * scale + dy, color)
            x += advance(ch) * scale
            continue
        bits = FONT.get(ch)
        if bits:
            for r in range(5):
                for c in range(3):
                    if bits[r * 3 + c] == "1":
                        for dy in range(scale):
                            for dx in range(scale):
                                put(px, x + c * scale + dx, y + r * scale + dy, color)
        x += 4 * scale

def put(px, x, y, color):
    if 0 <= x < 64 and 0 <= y < 64:
        px[x, y] = color

# ---- Hand-drawn 12px forecast icons, in the card icons' colors ----
PAL = {"O": (255, 165, 0), "W": (255, 255, 255), "B": (87, 160, 238), "L": (145, 192, 248), "Y": (255, 232, 150),
       "R": (255, 60, 45), "K": BLACK, "S": (255, 165, 0), "G": (40, 210, 80),
       "M": (250, 232, 150), "F": (150, 156, 172), "I": (205, 232, 255), "A": (255, 190, 0)}  # A: amber alert  # moon (as the big moon), fog/wind grey, ice
CLOUD = ["....WWWW....",
         "...WBBBBWWW.",
         "..WBBBBBBBBW",
         ".WWBBBBBBBBW",
         "WBBBBBBBBBBW",
         "WBBBBBBBBBBW",
         ".WWWWWWWWWW."]
SUN = [[".....OO.....", ".....OO.....", "..O......O..", "....OOOO....", "...OOOOOO...", "OO.OOOOOO.OO",
        "OO.OOOOOO.OO", "...OOOOOO...", "....OOOO....", "..O......O..", ".....OO.....", ".....OO....."],
       ["............", ".....OO.....", ".O........O.", "..O.OOOO.O..", "...OOOOOO...", ".O.OOOOOO.O.",
        ".O.OOOOOO.O.", "...OOOOOO...", "..O.OOOO.O..", ".O........O.", ".....OO.....", "............"]]
MOON = ["....OOOO....", "..OOOOO.....", ".OOOOO......", ".OOOO.......", "OOOOO.......", "OOOOO.......",
        "OOOOO.......", ".OOOOO.....O", ".OOOOOO...OO", "..OOOOOOOOO.", "....OOOOOO..", "............"]
SMALL_SUN = ["....O.....", ".O.....O..", "...OOO....", "..OOOOO...", "O.OOOOO.O.", "..OOOOO...", ".O.OOO.O..", "....O....."]
SMALL_MOON = ["..OOO...", ".OOO....", "OOO.....", "OOO.....", "OOOO...O", ".OOOOOOO", "..OOOOO.", "........"]
BOLT = ["..OO", ".OO.", "OOOO", ".OO.", ".O.."]
REAR_CLOUD = ["..LLL...", ".LLLLLL.", "LLLLLLLL", "LLLLLLLL", "LLLLLLLL"]

def blit(px, x, y, rows, swap=None):
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch != ".":
                put(px, x + c, y + r, PAL[(swap or {}).get(ch, ch)])

def flake(px, x, y, color):
    """A 3x3 plus-shaped snowflake centred on (x, y)."""
    for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
        put(px, x + dx, y + dy, color)

def icon12(px, x, y, cond, i):
    """Draw a 12x12 icon. i is the frame (0-19); every cycle divides 20 so it loops cleanly."""
    if cond == "sunny":
        blit(px, x, y, SUN[(i // 5) % 2])
    elif cond == "clear-night":
        blit(px, x, y, MOON, {"O": "M"})
        if (i // 5) % 2:
            put(px, x + 8, y + 2, PAL["W"])
        else:
            put(px, x + 10, y + 5, PAL["W"])
    elif cond in ("partlycloudy", "windy-variant"):
        blit(px, x, y, SMALL_SUN)
        if (i // 5) % 2:  # rays twinkle: the diagonal rays rest every other second
            for dx, dy in ((1, 1), (7, 1), (1, 6), (7, 6)):
                put(px, x + dx, y + dy, BLACK)
        blit(px, x, y + 5, CLOUD)
    elif cond == "fog":
        blit(px, x, y + 1, CLOUD)
        for n, row in enumerate((9, 11)):  # grey fog bands drift a pixel each second
            off = ((i // 5) + n) % 2
            for dx in range(12):
                if (dx + off) % 4 != 3:
                    put(px, x + dx, y + row, PAL["F"])
    elif cond == "windy":
        blit(px, x, y, CLOUD)
        for n, (row, start, length) in enumerate(((8, 0, 9), (10, 3, 9))):  # wind streaks slide right and back
            off = ((i // 5) + n) % 2
            for dx in range(length):
                put(px, x + start + off + dx - n, y + row, PAL["F"])
    elif cond in ("cloudy", "exceptional"):
        back = (i // 5) % 2  # pale rear cloud drifts one pixel
        blit(px, x + back, y + 1, REAR_CLOUD)
        blit(px, x, y + 4, CLOUD)
    elif cond in ("rainy", "pouring"):
        blit(px, x, y, CLOUD)
        cols = (2, 5, 8) if cond == "rainy" else (1, 4, 7, 10)
        for n, cx in enumerate(cols):
            p = ((i // 2) + n * 2) % 5
            for d in (0, 1):
                if 8 <= 7 + p + d <= 11:
                    put(px, x + cx, y + 7 + p + d, PAL["L"])
    elif cond == "snowy":  # white flakes, drifting down a pixel at a time
        blit(px, x, y, CLOUD)
        for n, cx in enumerate((2, 8)):
            cy = y + 9 + ((i // 5) + n) % 2  # a row clear of the cloud's white edge
            flake(px, x + cx, cy, PAL["W"])
    elif cond == "snowy-rainy":  # sleet: one flake and falling drops
        blit(px, x, y, CLOUD)
        flake(px, x + 2, y + 9 + (i // 5) % 2, PAL["W"])
        for n, cx in enumerate((7, 10)):
            p = ((i // 2) + n * 2) % 5
            for d in (0, 1):
                if 8 <= 7 + p + d <= 11:
                    put(px, x + cx, y + 7 + p + d, PAL["L"])
    elif cond == "hail":  # 2x2 ice pellets bouncing
        blit(px, x, y, CLOUD)
        for n, cx in enumerate((1, 5, 9)):
            cy = y + 8 + (0, 1, 2, 1, 0)[((i // 2) + n * 2) % 5]  # 10-frame bounce, so the loop stays seamless
            for dx in (0, 1):
                for dy in (0, 1):
                    put(px, x + cx + dx, cy + dy, PAL["I"])
    elif cond in ("lightning", "lightning-rainy"):
        blit(px, x, y, CLOUD)
        flash = i in (0, 1, 10, 11)
        blit(px, x + 4, y + 7, BOLT, {"O": "Y"} if flash else None)
    else:
        blit(px, x, y + 3, CLOUD)

# ---- Main icon: original face icons drawn in icons.py ----
_cache = {}
def main_icon(cond, night):
    name = ICON_MAP.get(cond, ("cloudy", "cloudy"))[1 if night else 0]
    if name not in _cache:
        _cache[name] = icons.sheet(name, FRAMES)
    return _cache[name]

# ---- Layout ----
COL = dict(date=(150, 190, 255), time=(255, 255, 255), day=(255, 165, 0), rule=(55, 55, 70),
           temp=(255, 255, 255), hum=(120, 200, 255), hi=(255, 165, 0), lo=(90, 160, 255),
           fc_day=(235, 235, 235), fc_hi=(230, 230, 230), rain=(70, 150, 255),
           rain_track=(30, 40, 65), precip=(70, 170, 255))
DROP = ["..L..", "..L..", ".LLL.", "LLLLL", ".LLL."]
ALERT_ICON = ["....R....", "...RRR...", "...RKR...", "..RRKRR..", "..RRKRR..", ".RRRRRRR.", ".RRRKRRR.", "RRRRRRRRR"]
SMILEY = ["..SSSSS..", ".SSSSSSS.", "SSKSSSKSS", "SSKSSSKSS", "SSSSSSSSS",
          "SKSSSSSKS", "SSKKKKKSS", ".SSSSSSS.", "..SSSSS.."]
THERMO = [".W.", ".W.", ".W.", "RRR", ".R."]
ARROW_UP = [".G.", "GGG", "G.G", ".G.", ".G."]  # trend rising (green), 3x5 like the font
ARROW_DOWN = [r.replace("G", "R") for r in ARROW_UP[::-1]]  # trend falling (red)
# Aviation half: flight category colours as on aviation weather charts; grey labels, white values
CAT_COL = {"VFR": (40, 200, 80), "MVFR": (70, 140, 255), "IFR": (255, 60, 45), "LIFR": (230, 70, 230)}
LABEL, VALUE = (120, 130, 150), (235, 235, 235)
STALE = (100, 104, 118)  # values that have stopped updating are drawn in this grey
WEATHER_STALE_S, METAR_STALE_S = 3600, 5400  # weather entity silent 1 h, METAR older than 90 min
GAP_X = 27  # left edge of the alert icon and precipitation text, between the main icon and the readings
MIN_CHANCE = 10

def clock(now, fmt="12h"):
    if fmt == "24h":
        return f"{now.hour}:{now.minute:02d}"
    h = now.hour % 12 or 12
    return f"{h}:{now.minute:02d}{'A' if now.hour < 12 else 'P'}"

def date_text(now, fmt="month_day"):
    if fmt == "day_month":
        return f"{now.day}-{now.month:02d}"
    return f"{now.month}-{now.day:02d}"

def trend_text(w):
    """The reading for the alert spot, or None when it's switched off or missing."""
    reading = w.get("trend_reading")
    if reading == "humidity" and w.get("humidity") is not None:
        return f"{round(w['humidity'])}%"
    if reading == "pressure" and w.get("pressure") is not None:
        return pressure_text(w["pressure"], w.get("pressure_unit"))
    if reading == "feels_like" and w.get("apparent_temperature") is not None:
        return f"{round(w['apparent_temperature'])}°"
    return None

def outlook(day, threshold=MIN_CHANCE):
    """Return (percent text, label) for a forecast day; either can be None.

    Fog has no percentage because the forecast only gives a chance of precipitation.
    """
    condition = day.get("condition")
    if condition == "fog":
        return None, "FOG"
    chance = round(day.get("precipitation_probability") or 0)
    if chance < threshold:
        return None, None
    return f"{chance}%", "SNOW" if condition in ("snowy", "snowy-rainy") else "RAIN"

def is_stale(stamp, now, limit):
    """True when stamp (Unix time) is more than limit seconds before now; unknown times are not stale."""
    return stamp is not None and now.timestamp() - stamp > limit

def render_frame(w, now, i, bottom="forecast"):
    img = Image.new("RGB", (64, 64), BLACK)
    px = img.load()

    # Header: date, time, weekday
    ds = date_text(now, w.get("date_format", "month_day"))
    draw_text(px, 0, 0, ds, COL["date"])
    t = clock(now, w.get("clock_format", "12h"))
    wd = now.strftime("%a").upper()[:3]
    draw_text(px, 64 - text_width(wd), 0, wd, COL["day"])
    d_end = text_width(ds)  # centre the time in the gap
    draw_text(px, d_end + (64 - text_width(wd) - d_end - text_width(t)) // 2, 0, t, COL["time"])
    for x in range(64):
        px[x, 6] = COL["rule"]

    # Current: animated 22px icon, alert icon (or humidity trend), precipitation outlook, temperature, humidity, today's high/low
    sheet = main_icon(w["condition"], w.get("is_night", False))
    frame = sheet.crop((i * MAIN, 0, (i + 1) * MAIN, MAIN))
    img.paste(frame, (0, 9), frame)  # centred in rows 8-31

    temp = str(round(w["temperature"]))
    tw = text_width(temp, 2)
    tx = 61 - tw  # leaves a one-pixel gap before the degree mark
    weather_old = is_stale(w.get("updated"), now, WEATHER_STALE_S)
    temp_col = STALE if weather_old else COL["temp"]
    draw_text(px, tx, 8, temp, temp_col, 2)
    for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):  # degree mark
        put(px, 62 + dx, 8 + dy, temp_col)

    if w.get("alerts"):
        colour = "R" if w["alerts"] >= 2 else "A"  # warning red, watch or advisory amber
        if w.get("alert_style") == "solid" or (i // 5) % 2 == 0:  # blink: 1s on, 1s off
            blit(px, GAP_X, 9, ALERT_ICON, {"R": colour})
        code = w.get("alert_code")
        if code and GAP_X + 10 + text_width(code) <= tx - 2:  # the code stays steady while the triangle blinks
            draw_text(px, GAP_X + 10, 12, code, PAL[colour])
    else:
        # No alert: humidity or pressure, with an arrow when it rose or fell over the last hour
        text = trend_text(w)
        if text:
            width = 4 + text_width(text)  # arrow, gap, reading
            x = min(GAP_X, tx - 2 - width)  # shift left when needed, keeping a two-pixel gap before the temperature
            if x >= MAIN + 2:  # and a two-pixel gap after the main icon
                arrow = {1: ARROW_UP, -1: ARROW_DOWN}.get(w.get("trend_change"))
                if arrow:
                    blit(px, x, 11, arrow)
                draw_text(px, x + 4, 11, text, COL["temp"])  # same white as the temperature

    today = w["forecast"][0]
    percent, label = outlook(today, w.get("precip_threshold", MIN_CHANCE))
    if percent:
        draw_text(px, GAP_X, 20, percent, COL["precip"])
    if label:
        draw_text(px, GAP_X, 27, label, COL["precip"])
    elif w.get("show_smiley"):  # optional: below the threshold, and not foggy
        blit(px, GAP_X + 3, 21, SMILEY)

    # Reading under the temperature: humidity, or "feels like" when the entity provides it
    feels = w.get("apparent_temperature")
    if w.get("reading") == "feels_like" and feels is not None:
        text = str(round(feels))
        rx = 61 - text_width(text)  # leaves a one-pixel gap before the degree mark
        put(px, 63, 20, COL["hum"])
        icon, icon_x = THERMO, rx - 4
    else:
        text = f"{round(w['humidity'])}%"
        rx = 63 - text_width(text)
        icon, icon_x = DROP, rx - 6
    if GAP_X + text_width(percent or "") < icon_x:  # leave out the icon if it would touch the percentage
        blit(px, icon_x, 20, icon)
    draw_text(px, rx, 20, text, COL["hum"])

    hi, lo = str(round(today["temperature"])), str(round(today["templow"]))
    draw_text(px, 63 - text_width(lo), 27, lo, COL["lo"])
    draw_text(px, 63 - text_width(lo) - 2 - text_width(hi), 27, hi, COL["hi"])
    for x in range(64):
        px[x, 32] = COL["rule"]

    if bottom == "aviation" and w.get("aviation"):
        draw_aviation(px, w, now, i)
        return img

    # Next four days, 16px columns: label, icon + rain bar, high, low
    for n, day in enumerate(w["forecast"][1:5]):
        cx = n * 16
        label = date.fromisoformat(day["date"]).strftime("%a").upper()[:2]
        draw_text(px, cx + (16 - text_width(label)) // 2 + 1, 34, label, COL["fc_day"])
        icon12(px, cx + 3, 40, day["condition"], i)
        fill = round((day.get("precipitation_probability") or 0) / 100 * 12)
        for k in range(12):  # rain-chance gauge
            put(px, cx + 1, 51 - k, COL["rain"] if k < fill else COL["rain_track"])
        h, l = str(round(day["temperature"])), str(round(day["templow"]))
        draw_text(px, cx + (16 - text_width(h)) // 2 + 1, 53, h, COL["fc_hi"])
        draw_text(px, cx + (16 - text_width(l)) // 2 + 1, 59, l, COL["lo"])
    return img

def pressure_text(value, unit):
    unit = (unit or "").lower()
    if unit == "inhg":
        return f"{value:.2f}"
    if unit == "kpa":
        return f"{value:.1f}"
    return str(round(value))  # hPa, mbar, mmHg

def draw_aviation(px, w, now, i=0):
    """Bottom half: the METAR station's flight category, wind, visibility and ceiling, then home pressure and dew point.
    The wind shows the METAR form (KT), the compass point with MPH, or both, swapping every half loop."""
    a = w["aviation"]
    units = w.get("wind_units", "both")
    mph = units == "mph" or (units == "both" and i >= FRAMES // 2)
    wind = (a.get("wind_mph") if mph else None) or a.get("wind") or "--"
    for unit in ("MPH", "KT"):  # a storm-force wind can run past the edge: drop the unit, never the number
        if text_width("WND " + wind) > 64 and wind.endswith(unit):
            wind = wind[:-len(unit)]
    metar_old = is_stale(a.get("observed"), now, METAR_STALE_S)
    home_old = is_stale(w.get("updated"), now, WEATHER_STALE_S)
    val = STALE if metar_old else VALUE
    home = STALE if home_old else VALUE
    draw_text(px, 0, 35, a["station"], val)
    cat = a.get("category") or ""
    draw_text(px, 63 - text_width(cat), 35, cat, STALE if metar_old else CAT_COL.get(cat, VALUE))
    baro = pressure_text(w["pressure"], w.get("pressure_unit")) if w.get("pressure") is not None else "--"
    dew = w.get("dew_point")
    rows = [[("WND ", LABEL), (wind, val)],
            [("VIS ", LABEL), (a.get("visibility") or "--", val), (" CIG ", LABEL), (a.get("ceiling") or "--", val)],
            [("BARO ", LABEL), (baro, home)],
            [("DEW ", LABEL), (str(round(dew)) if dew is not None else "--", home)]]
    if dew is not None and w.get("temperature") is not None:
        rows[3] += [("  SPR ", LABEL), (str(round(w["temperature"] - dew)), home)]
    for n, parts in enumerate(rows):
        x, y = 0, 41 + n * 6
        for text, col in parts:
            draw_text(px, x, y, text, col)
            x += sum(advance(ch) for ch in text)
        if n == 2 and w.get("pressure_change") in (1, -1):
            blit(px, x + 1, y, ARROW_UP if w["pressure_change"] > 0 else ARROW_DOWN)

def render_gif(w, out, now=None, bottom="forecast"):
    """Write the GIF to a path or binary stream. now defaults to w["captured"], then the clock."""
    if now is None:
        now = datetime.fromisoformat(w["captured"]) if w.get("captured") else datetime.now()
    frames = [render_frame(w, now, i, bottom) for i in range(FRAMES)]
    # One shared palette across all frames, so colors can't flicker between frames.
    strip = Image.new("RGB", (64, 64 * FRAMES))
    for i, f in enumerate(frames):
        strip.paste(f, (0, 64 * i))
    pal = strip.quantize(colors=128, method=Image.MEDIANCUT, dither=Image.NONE)
    pframes = [f.quantize(palette=pal, dither=Image.NONE) for f in frames]
    pframes[0].save(out, format="GIF", save_all=True, append_images=pframes[1:], duration=FRAME_MS,
                    loop=0, disposal=1, optimize=False)
    return frames

if __name__ == "__main__":
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "weather.gif")
    render_gif(json.loads(pathlib.Path(src).read_text()), out, bottom=sys.argv[3] if len(sys.argv) > 3 else "forecast")
    print("wrote", out)
