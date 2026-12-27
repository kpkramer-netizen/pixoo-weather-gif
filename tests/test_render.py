"""Checks for the area beside the main icon: precipitation outlook, alert icon and humidity."""
import pathlib, sys
from datetime import datetime
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pixoo_weather_gif"))
import render

NOW = datetime(2026, 11, 6, 19, 22)
ALERT_BOX = (render.GAP_X, 9, render.GAP_X + 9, 17)
PERCENT_BOX = (render.GAP_X, 20, render.GAP_X + 15, 25)
LABEL_BOX = (render.GAP_X, 27, render.GAP_X + 15, 32)
DROP_BOX = (42, 20, 47, 25)
ok = True

def check(name, cond):
    global ok
    ok &= bool(cond)
    print("PASS" if cond else "FAIL", name)

def frame(condition="rainy", chance=37, i=0, alerts=0, humidity=76, temperature=44, smiley=False, **display):
    today = {"date": "2026-11-06", "condition": condition, "temperature": 49, "templow": 37,
             "precipitation_probability": chance}
    w = {"condition": "cloudy", "temperature": temperature, "humidity": humidity, "alerts": alerts,
         "show_smiley": smiley, **display,
         "forecast": [today] + [dict(today, date=f"2026-11-{d:02d}") for d in range(7, 11)]}
    return render.render_frame(w, NOW, i)

def header_is(img, text, x, color):
    expected = Image.new("RGB", (64, 64), render.BLACK)
    render.draw_text(expected.load(), x, 0, text, color)
    box = (x, 0, x + render.text_width(text), 5)
    return list(img.crop(box).getdata()) == list(expected.crop(box).getdata())

def blank(img, box):
    return img.crop(box).getbbox() is None

def text_is(img, box, text):
    expected = Image.new("RGB", (64, 64), render.BLACK)
    render.draw_text(expected.load(), box[0], box[1], text, render.COL["precip"])
    return list(img.crop(box).getdata()) == list(expected.crop(box).getdata())

for chance in (None, 0, 9):
    f = frame(chance=chance)
    check(f"{chance} chance shows nothing", blank(f, PERCENT_BOX) and blank(f, LABEL_BOX))
f = frame(chance=9.5)
check("9.5 rounds up to 10%", text_is(f, PERCENT_BOX, "10%"))
f = frame(chance=10)
check("10% rain shown", text_is(f, PERCENT_BOX, "10%") and text_is(f, LABEL_BOX, "RAIN"))
f = frame(chance=100)
check("100% rain shown", text_is(f, PERCENT_BOX, "100%"))
for condition in ("snowy", "snowy-rainy"):
    f = frame(condition, 60)
    check(f"{condition} labelled SNOW", text_is(f, PERCENT_BOX, "60%") and text_is(f, LABEL_BOX, "SNOW"))
for condition in ("hail", "lightning-rainy", "pouring"):
    check(f"{condition} labelled RAIN", text_is(frame(condition, 60), LABEL_BOX, "RAIN"))
for chance in (0, 29):
    f = frame("fog", chance)
    check(f"fog at {chance} shows FOG with no percentage", blank(f, PERCENT_BOX) and text_is(f, LABEL_BOX, "FOG"))

check("no alert, no icon", blank(frame(alerts=0), ALERT_BOX))
check("alert icon on during first second", not blank(frame(alerts=1, i=0), ALERT_BOX))
check("alert icon off during next second", blank(frame(alerts=1, i=5), ALERT_BOX))
check("alert icon clear of 3-digit temperature", frame(alerts=1, temperature=104).getpixel((38, 16)) == render.BLACK)
check("humidity stays during an alert", not blank(frame(alerts=1), (52, 20, 64, 25)))
check("drop shown normally", not blank(frame(humidity=100, chance=99), DROP_BOX))
check("drop hidden at 100% rain and 100% humidity", blank(frame(humidity=100, chance=100), DROP_BOX))
check("drop shown at 100% rain and 76% humidity", not blank(frame(humidity=76, chance=100), (46, 20, 51, 25)))

SMILEY_BOX = (render.GAP_X + 3, 21, render.GAP_X + 12, 30)
check("no smiley unless switched on", blank(frame(chance=5), SMILEY_BOX))
f = frame(chance=5, smiley=True)
check("smiley under 10% when on", f.getpixel((render.GAP_X + 5, 21)) == render.PAL["S"])
check("smiley doesn't touch humidity drop", f.getpixel((render.GAP_X + 13, 23)) == render.BLACK)
check("no smiley at 10% (shows rain)", text_is(frame(chance=10, smiley=True), PERCENT_BOX, "10%"))
check("no smiley on fog (shows FOG)", text_is(frame("fog", 0, smiley=True), LABEL_BOX, "FOG"))
check("smiley and alert together", not blank(frame(chance=0, smiley=True, alerts=1), ALERT_BOX)
      and frame(chance=0, smiley=True, alerts=1).getpixel((render.GAP_X + 5, 21)) == render.PAL["S"])


# Display settings
check("threshold 25 hides 20%", blank(frame(chance=20, precip_threshold=25), PERCENT_BOX))
check("threshold 25 shows 25%", text_is(frame(chance=25, precip_threshold=25), PERCENT_BOX, "25%"))
check("threshold 5 shows 5%", text_is(frame(chance=5, precip_threshold=5), PERCENT_BOX, "5%"))
f = frame(chance=20, precip_threshold=25, smiley=True)
check("smiley follows the threshold", f.getpixel((render.GAP_X + 5, 21)) == render.PAL["S"])
check("12-hour clock by default", render.clock(NOW) == "7:22P" and render.clock(NOW.replace(hour=0)) == "12:22A")
check("24-hour clock", render.clock(NOW, "24h") == "19:22" and render.clock(NOW.replace(hour=0), "24h") == "0:22")
check("month-day date by default", render.date_text(NOW) == "11-06")
check("day-month date", render.date_text(NOW, "day_month") == "6-11")
check("day-month drawn in the header", header_is(frame(date_format="day_month"), "6-11", 0, render.COL["date"]))
check("solid alert stays on", not blank(frame(alerts=1, i=5, alert_style="solid"), ALERT_BOX))
check("blinking alert by default", blank(frame(alerts=1, i=5), ALERT_BOX))
HUM_BOX = (52, 20, 64, 25)
f = frame(reading="feels_like", apparent_temperature=38)
expected = Image.new("RGB", (64, 64), render.BLACK)
render.draw_text(expected.load(), 61 - render.text_width("38"), 20, "38", render.COL["hum"])
check("feels like shows the apparent temperature", list(f.crop((54, 20, 61, 25)).getdata())
      == list(expected.crop((54, 20, 61, 25)).getdata()) and f.getpixel((63, 20)) == render.COL["hum"])
check("feels like has a thermometer", f.getpixel((51, 23)) == render.PAL["R"])
check("falls back to humidity without apparent temperature",
      list(frame(reading="feels_like").crop(HUM_BOX).getdata()) == list(frame().crop(HUM_BOX).getdata()))
f = frame(reading="feels_like", apparent_temperature=-12, chance=100, temperature=104)
check("negative feels like fits", f.getpixel((63, 20)) == render.COL["hum"])
check("thermometer still fits beside 100% with a 3-character reading", f.getpixel((47, 23)) == render.PAL["R"]
      and f.getpixel((render.GAP_X + 15, 23)) == render.BLACK)


# Humidity or pressure in the alert spot (only when switched on and there's no alert)
def spot_is(img, text, arrow, x=None):
    box = (render.MAIN, 11, 47, 16)
    if x is None:  # 2-digit temperature at x=47: the spot ends two pixels before it
        x = min(render.GAP_X, 45 - 4 - render.text_width(text))
    expected = Image.new("RGB", (64, 64), render.BLACK)
    if arrow:
        render.blit(expected.load(), x, 11, arrow)
    render.draw_text(expected.load(), x + 4, 11, text, render.COL["temp"])
    return list(img.crop(box).getdata()) == list(expected.crop(box).getdata())
SPOT = (render.MAIN, 11, 47, 16)
check("nothing in the spot by default", blank(frame(trend_change=1), SPOT))
check("humidity rising", spot_is(frame(trend_reading="humidity", trend_change=1), "76%", render.ARROW_UP))
check("humidity falling", spot_is(frame(trend_reading="humidity", trend_change=-1), "76%", render.ARROW_DOWN))
check("rising arrow is green", frame(trend_reading="humidity", trend_change=1).getpixel((render.GAP_X + 1, 11)) == render.PAL["G"])
check("falling arrow is red", frame(trend_reading="humidity", trend_change=-1).getpixel((render.GAP_X + 1, 15)) == render.PAL["R"])
check("steady shows the reading, no arrow", spot_is(frame(trend_reading="humidity", trend_change=0), "76%", None))
check("100% fits beside a 2-digit temperature", spot_is(frame(trend_reading="humidity", humidity=100, trend_change=1), "100%", render.ARROW_UP))
P = dict(trend_reading="pressure", pressure=29.68, pressure_unit="inHg")
check("decimal point is one pixel wide", render.text_width("29.68") == 17)
check("inHg pressure shifts left to fit", spot_is(frame(trend_change=-1, **P), "29.68", render.ARROW_DOWN, render.MAIN + 2))
f = frame(trend_change=1, **P)
check("inHg keeps a 2 px gap before the temperature", all(f.getpixel((x, y)) == render.BLACK for x in (45, 46) for y in range(11, 16)))
check("inHg keeps a 2 px gap after the main icon", all(f.getpixel((x, y)) == render.BLACK for x in (render.MAIN, render.MAIN + 1) for y in range(11, 16)))
check("inHg rounds to two decimals", spot_is(frame(trend_change=0, **dict(P, pressure=30.1)), "30.10", None, render.MAIN + 2))
check("hPa shows whole numbers", spot_is(frame(trend_change=1, trend_reading="pressure", pressure=1005.4, pressure_unit="hPa"),
                                         "1005", render.ARROW_UP))
check("degree mark is one pixel wide", render.text_width("27°") == 9)
check("feels like with degree mark", spot_is(frame(trend_reading="feels_like", apparent_temperature=27.4, trend_change=-1), "27°", render.ARROW_DOWN))
check("negative feels like", spot_is(frame(trend_reading="feels_like", apparent_temperature=-12, trend_change=1), "-12°", render.ARROW_UP))
check("no feels like, nothing shown", blank(frame(trend_reading="feels_like", trend_change=1), SPOT))
check("no pressure, nothing shown", blank(frame(trend_reading="pressure", trend_change=1), SPOT))
check("left out beside a 3-digit temperature", blank(frame(temperature=104, trend_change=1, **P), (render.MAIN, 11, 33, 16)))
check("left out beside a negative 2-digit temperature", blank(frame(temperature=-12, trend_change=1, **P), (render.MAIN, 11, 33, 16)))
f = frame(trend_change=1, alerts=1, i=5, **P)
check("alert takes the spot, even while blinking off", blank(f, SPOT))

# Aviation half
AV = dict(aviation={"station": "KMFD", "category": "MVFR", "wind": "22018G32KT", "wind_mph": "SW 21G37MPH", "visibility": "10", "ceiling": "2300"},
          pressure=29.72, pressure_unit="inHg", dew_point=28, pressure_change=-1)
def avi(**kw):
    today = {"date": "2026-11-06", "condition": "rainy", "temperature": 49, "templow": 37, "precipitation_probability": 37}
    w = {"condition": "cloudy", "temperature": 38, "humidity": 66, "alerts": 0,
         "forecast": [today] + [dict(today, date=f"2026-11-{d:02d}") for d in range(7, 11)], **AV, **kw}
    return render.render_frame(w, NOW, 0, "aviation"), render.render_frame(w, NOW, 0)
a, fc = avi()
check("top half identical on both screens", list(a.crop((0, 0, 64, 33)).getdata()) == list(fc.crop((0, 0, 64, 33)).getdata()))
check("bottom halves differ", list(a.crop((0, 33, 64, 64)).getdata()) != list(fc.crop((0, 33, 64, 64)).getdata()))
check("MVFR drawn in blue", render.CAT_COL["MVFR"] in a.crop((44, 35, 64, 40)).getdata())
check("pressure falling arrow on the BARO row", render.PAL["R"] in a.crop((40, 53, 64, 58)).getdata())
def wind_row(img): return list(img.crop((16, 41, 64, 46)).getdata())
def avf(i, **kw):
    t = {"date": "2026-11-06", "condition": "rainy", "temperature": 49, "templow": 37, "precipitation_probability": 37}
    w = {"condition": "cloudy", "temperature": 38, "humidity": 66, "alerts": 0, "forecast": [t] * 5, **AV, **kw}
    return render.render_frame(w, NOW, i, "aviation")
check("wind swaps from KT to MPH halfway through the loop", wind_row(avf(0)) == wind_row(avf(9)) != wind_row(avf(10)) == wind_row(avf(19)))
check("no MPH form, KT the whole loop", wind_row(avf(0, aviation=dict(AV["aviation"], wind_mph=None))) == wind_row(avf(15, aviation=dict(AV["aviation"], wind_mph=None))))
big = avf(10, aviation=dict(AV["aviation"], wind_mph="NNE 115G140MPH"))
check("knots only, the whole loop", wind_row(avf(0, wind_units="kt")) == wind_row(avf(15, wind_units="kt")) == wind_row(avf(0)))
check("MPH only, the whole loop", wind_row(avf(0, wind_units="mph")) == wind_row(avf(15, wind_units="mph")) == wind_row(avf(15)))
check("storm wind drops the unit and stays on screen", render.text_width("WND NNE 115G140") <= 64 and wind_row(big) != wind_row(avf(10)))
for cat in ("VFR", "IFR", "LIFR"):
    img, _ = avi(aviation=dict(AV["aviation"], category=cat))
    check(f"{cat} colour", render.CAT_COL[cat] in img.crop((44, 35, 64, 40)).getdata())
img, _ = avi(aviation=dict(AV["aviation"], ceiling="12000"))
check("widest VIS/CIG row stays on screen", img.getpixel((63, 47)) == render.BLACK)
img, fc2 = avi(aviation=None)
check("no aviation data: forecast instead", list(img.getdata()) == list(fc2.getdata()))
img, _ = avi(dew_point=None, pressure=None, pressure_change=0)
check("missing pressure and dew point show dashes", render.VALUE in img.crop((20, 53, 40, 64)).getdata())

# Alert colour and code
f = frame(alerts=2, alert_code="TO")
check("warning triangle is red", f.getpixel((render.GAP_X + 4, 16)) == render.PAL["R"])
check("warning code drawn in red", render.PAL["R"] in f.crop((render.GAP_X + 10, 12, render.GAP_X + 17, 17)).getdata())
f = frame(alerts=1, alert_code="TS")
check("watch/advisory triangle is amber", f.getpixel((render.GAP_X + 4, 16)) == render.PAL["A"])
f = frame(alerts=1, alert_code="TS", i=5)
check("code stays while the triangle blinks off", blank(f, ALERT_BOX) and not blank(f, (render.GAP_X + 10, 12, render.GAP_X + 17, 17)))
check("code left out beside a 3-digit temperature",
      render.PAL["R"] not in frame(alerts=2, alert_code="TO", temperature=104, i=5).crop((render.GAP_X + 10, 12, 45, 17)).getdata())
check("code clear of a 2-digit temperature", all(frame(alerts=2, alert_code="WS").getpixel((x, 13)) == render.BLACK for x in (45, 46)))

# Stale data greys out
from datetime import timezone
now = datetime(2026, 12, 26, 21, 0, tzinfo=timezone.utc)
def tframe(**kw):
    today = {"date": "2026-12-26", "condition": "cloudy", "temperature": 40, "templow": 30, "precipitation_probability": 0}
    w = {"condition": "cloudy", "temperature": 38, "humidity": 66, "alerts": 0,
         "forecast": [today] + [dict(today, date=f"2026-12-{d}") for d in range(27, 31)], **kw}
    return render.render_frame(w, now, 0, kw.pop("bottom", "forecast") if "bottom" in kw else "forecast")
fresh = tframe(updated=now.timestamp() - 600)
old = tframe(updated=now.timestamp() - 7200)
check("fresh temperature is white", render.COL["temp"] in fresh.crop((40, 8, 62, 18)).getdata())
check("stale temperature is grey", render.STALE in old.crop((40, 8, 62, 18)).getdata()
      and render.COL["temp"] not in old.crop((40, 8, 62, 18)).getdata())
check("unknown update time is not stale", render.COL["temp"] in tframe().crop((40, 8, 62, 18)).getdata())
avi = {"station": "KMFD", "category": "MVFR", "wind": "22018G32KT", "wind_mph": "SW 21G37MPH", "visibility": "10", "ceiling": "2300"}
def aframe(obs, upd):
    today = {"date": "2026-12-26", "condition": "cloudy", "temperature": 40, "templow": 30, "precipitation_probability": 0}
    w = {"condition": "cloudy", "temperature": 38, "humidity": 66, "alerts": 0, "pressure": 29.7, "pressure_unit": "inHg",
         "dew_point": 28, "updated": upd, "aviation": dict(avi, observed=obs),
         "forecast": [today] + [dict(today, date=f"2026-12-{d}") for d in range(27, 31)]}
    return render.render_frame(w, now, 0, "aviation")
t = now.timestamp()
a = aframe(t - 1800, t - 60)
check("fresh METAR in colour", render.CAT_COL["MVFR"] in a.crop((44, 35, 64, 40)).getdata())
a = aframe(t - 6000, t - 60)
check("old METAR: category and station rows grey", render.CAT_COL["MVFR"] not in a.crop((44, 35, 64, 40)).getdata()
      and render.STALE in a.crop((16, 41, 64, 52)).getdata() and render.VALUE not in a.crop((16, 41, 64, 52)).getdata())
check("old METAR: home pressure still white", render.VALUE in a.crop((20, 53, 44, 58)).getdata())

print("ALL PASS" if ok else "FAILURES")
sys.exit(0 if ok else 1)
