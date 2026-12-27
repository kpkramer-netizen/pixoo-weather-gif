"""Serve a live 64x64 weather GIF for the Pixoo, plus a settings page inside Home Assistant."""
import html, io, json, logging, os, threading, time, urllib.parse, urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

import render

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("pixoo_weather_gif")

HA_URL = os.environ.get("HA_URL", "http://supervisor/core/api")
TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
OPTIONS = os.environ.get("OPTIONS_FILE", "/data/options.json")
SETTINGS = os.environ.get("SETTINGS_FILE", "/data/settings.json")
PORT = int(os.environ.get("PORT", "6943"))
INGRESS_PORT = int(os.environ.get("INGRESS_PORT", "8099"))
# Home Assistant's ingress proxy is the only client allowed to reach the settings page.
INGRESS_ALLOW = set(os.environ.get("INGRESS_ALLOW", "172.30.32.2").split(","))
REFRESH_S = 30  # the Pixoo asks about once a minute; weather never needs fetching more often
DEFAULTS = {"forecast_entity": "", "alerts_entity": "", "show_smiley": False, "precip_threshold": 10,
            "reading": "humidity", "clock_format": "12h", "date_format": "month_day", "alert_style": "blink",
            "trend_reading": "none", "aviation": False, "metar_entity": "", "station": "", "wind_units": "both"}
CHOICES = {  # setting: [(value, label)]; the first is the default
    "reading": [("humidity", "Humidity"), ("feels_like", "Feels like temperature")],
    "clock_format": [("12h", "12-hour (7:22P)"), ("24h", "24-hour (19:22)")],
    "date_format": [("month_day", "Month-day (11-07)"), ("day_month", "Day-month (7-11)")],
    "alert_style": [("blink", "Blinking"), ("solid", "Solid")],
    "trend_reading": [("none", "Nothing"), ("humidity", "Humidity"), ("pressure", "Barometric pressure"),
                      ("feels_like", "Feels like temperature")],
    "wind_units": [("both", "Both, swapping every 2 seconds"), ("kt", "Knots, as the METAR writes it (22018G32KT)"),
                   ("mph", "Compass point and MPH (SW 21G37MPH)")],
}
DISPLAY = ("show_smiley", "precip_threshold", "reading", "clock_format", "date_format", "alert_style",
           "trend_reading", "wind_units")
TREND_WINDOW_MIN = 60  # the trend compares the reading with its value this many minutes ago
# The change that counts as rising or falling, by reading and unit
TREND_STEP = {"humidity": 3, "inhg": 0.02, "hpa": 0.7, "mbar": 0.7, "mmhg": 0.5, "kpa": 0.07, "°f": 2, "°c": 1}
TREND_ATTR = {"humidity": "humidity", "pressure": "pressure", "feels_like": "apparent_temperature"}  # setting -> weather attribute


def ha(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{HA_URL}/{path}", data=data, headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def load_settings():
    """Defaults, then the app's Configuration tab, then anything saved from the settings page."""
    settings = dict(DEFAULTS)
    for path in (OPTIONS, SETTINGS):
        try:
            with open(path) as f:
                saved = json.load(f)
                if saved.get("humidity_trend") and "trend_reading" not in saved:  # 1.4.x checkbox
                    saved["trend_reading"] = "humidity"
                settings.update({k: v for k, v in saved.items() if k in DEFAULTS})
        except FileNotFoundError:
            pass
    return settings


def save_settings(settings):
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(settings, f, indent=2)
    os.replace(tmp, SETTINGS)


def trend_change(entity, attribute, now_value, step):
    """+1 if the attribute rose by step or more over the last TREND_WINDOW_MIN, -1 if it fell that much, else 0."""
    start = datetime.now().astimezone() - timedelta(minutes=TREND_WINDOW_MIN)
    end = start + timedelta(minutes=1)
    query = urllib.parse.urlencode({"filter_entity_id": entity, "end_time": end.isoformat()})
    history = ha(f"history/period/{urllib.parse.quote(start.isoformat())}?{query}")
    if not history or not history[0]:
        return 0
    then = history[0][0].get("attributes", {}).get(attribute)
    if then is None:
        return 0
    delta = now_value - then
    return 1 if delta >= step - 1e-9 else -1 if delta <= -step + 1e-9 else 0


# Weather alerts: the two-letter code shown beside the triangle, from the alert's title (most serious first).
# The colour tells a watch (amber) from a warning (red), so one code covers both.
ALERT_CODES = [("tornado", "TO"), ("thunderstorm", "TS"), ("flash flood", "FF"), ("hurricane", "HU"),
               ("tropical storm", "TR"), ("blizzard", "BZ"), ("ice storm", "IS"), ("winter storm", "WS"),
               ("high wind", "HW"), ("wind advisory", "WI"), ("extreme cold", "WC"), ("cold weather", "WC"),
               ("wind chill", "WC"), ("freeze", "FZ"), ("frost", "FZ"), ("dense fog", "FG"), ("flood", "FL")]
ALERT_SKIP = ("winter weather", "heat")  # long-running seasonal alerts the screen already shows in the temperature


def classify_alert(title):
    """(level, code, rank) for one alert title: level 2 warning (red), 1 watch or advisory (amber), 0 not shown;
    rank orders alerts of the same level, most serious first."""
    t = (title or "").lower()
    if any(k in t for k in ALERT_SKIP):
        return 0, None, 99
    level = 2 if ("warning" in t or "emergency" in t) else 1 if ("watch" in t or "advisory" in t) else 0
    if not level:
        return 0, None, 99  # statements, outlooks and the like
    for rank, (key, code) in enumerate(ALERT_CODES):
        if key in t:
            return level, code, rank
    return level, None, len(ALERT_CODES)


def alert_summary(state):
    """The most serious alert as (level, code), from an alerts sensor's attributes (title, or title_0, title_1, ...).
    A sensor with a count but no titles shows a plain red triangle."""
    attrs = state.get("attributes", {})
    titles = [v for k, v in attrs.items() if k == "title" or (k.startswith("title_") and k[6:].isdigit())]
    if not titles:
        try:
            return (2, None) if int(float(state["state"])) > 0 else (0, None)
        except (ValueError, TypeError):
            return 0, None
    found = [f for f in map(classify_alert, titles) if f[0]]
    if not found:
        return 0, None
    level, code, _ = min(found, key=lambda f: (-f[0], f[2]))
    return level, code


def ceiling(raw):
    """Lowest broken, overcast or obscured layer in a raw METAR, in feet; 'NONE' when there is none."""
    for token in (raw or "").split():
        if token[:3] in ("BKN", "OVC") and token[3:6].isdigit():
            return str(int(token[3:6]) * 100)
        if token[:2] == "VV" and token[2:5].isdigit():
            return str(int(token[2:5]) * 100)
    return "NONE"


COMPASS = "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split()
KT_TO_MPH = 1.15078


def wind_text(wdir, wspd, wgst):
    """The wind two ways: as the METAR writes it (27012G20KT), and for everyone else (W 14G23MPH)."""
    if not wspd:
        return "CALM", "CALM"
    spd, gst = int(round(wspd)), int(round(wgst)) if wgst else None
    if isinstance(wdir, (int, float)):
        metar, point = f"{int(wdir):03d}", COMPASS[int((wdir % 360 + 11.25) // 22.5) % 16]
    else:
        metar = point = "VRB"
    metar += f"{spd:02d}" + (f"G{gst:02d}" if gst else "") + "KT"
    mph = lambda kt: round(kt * KT_TO_MPH)
    return metar, f"{point} {mph(spd)}" + (f"G{mph(gst)}" if gst else "") + "MPH"


def aviation(opts):
    """The chosen station's METAR from the METAR sensor's 'stations' attribute, as display strings."""
    stations = ha(f"states/{opts['metar_entity']}")["attributes"].get("stations") or {}
    m = stations.get(opts["station"].upper())
    if not m:
        raise ValueError(f"{opts['station']} not in {opts['metar_entity']}")
    wdir, wspd, wgst = m.get("wdir"), m.get("wspd") or 0, m.get("wgst")
    wind, wind_mph = wind_text(wdir, wspd, wgst)
    vis = str(m.get("visib", "")).rstrip("+")
    try:
        vis = f"{float(vis):g}"
    except ValueError:
        pass
    return {"station": opts["station"].upper(), "category": m.get("fltCat") or "", "wind": wind, "wind_mph": wind_mph,
            "visibility": vis or "--", "ceiling": ceiling(m.get("rawOb")), "observed": m.get("obsTime")}


def updated(state):
    """When the weather entity last reported, as a Unix time (None if Home Assistant didn't say)."""
    times = [state.get(k) for k in ("last_reported", "last_updated")]
    stamps = [datetime.fromisoformat(t).timestamp() for t in times if t]
    return max(stamps) if stamps else None


def fetch_weather(opts, tz):
    """Read Home Assistant into the shape render.py expects. Raises if the data is unusable."""
    entity = opts["forecast_entity"]
    if not entity:
        raise ValueError("no weather entity chosen yet")
    state = ha(f"states/{entity}")
    if state["state"] in ("unavailable", "unknown"):
        raise ValueError(f"{entity} is {state['state']}")
    attrs = state["attributes"]
    response = ha("services/weather/get_forecasts?return_response",
                  {"entity_id": entity, "type": "daily"})
    days = response["service_response"][entity]["forecast"]

    today = datetime.now(tz).date()
    forecast = []
    for d in days:
        local = datetime.fromisoformat(d["datetime"].replace("Z", "+00:00")).astimezone(tz).date()
        if local >= today:
            forecast.append({"date": local.isoformat(), "condition": d.get("condition", "cloudy"),
                             "temperature": d.get("temperature") or 0, "templow": d.get("templow") or 0,
                             "precipitation_probability": d.get("precipitation_probability") or 0})
    if not forecast:
        raise ValueError("no forecast for today onward")

    alerts, alert_code = 0, None
    if opts.get("alerts_entity"):
        try:
            alerts, alert_code = alert_summary(ha(f"states/{opts['alerts_entity']}"))
        except (ValueError, OSError, KeyError) as err:
            log.warning("alerts unavailable: %s", err)
    is_night = False
    try:
        is_night = ha("states/sun.sun")["state"] == "below_horizon"
    except OSError as err:
        log.warning("sun.sun unavailable: %s", err)
    change, reading = 0, opts.get("trend_reading", "none")
    attr = TREND_ATTR.get(reading)
    if attr and attrs.get(attr) is not None:
        unit = {"humidity": "humidity", "pressure": attrs.get("pressure_unit", ""),
                "feels_like": attrs.get("temperature_unit", "")}[reading]
        step = TREND_STEP.get(str(unit).lower())
        if step:
            try:
                change = trend_change(entity, attr, attrs[attr], step)
            except Exception as err:  # history is optional: show the reading without an arrow
                log.warning("%s history unavailable: %s", reading, err)
    avi, pressure_change = None, 0
    if opts.get("aviation") and opts.get("metar_entity") and opts.get("station"):
        try:
            avi = aviation(opts)
        except Exception as err:  # the aviation half then shows the forecast instead
            log.warning("aviation data unavailable: %s", err)
        step = TREND_STEP.get(str(attrs.get("pressure_unit", "")).lower())
        if avi and step and attrs.get("pressure") is not None:
            try:
                pressure_change = trend_change(entity, "pressure", attrs["pressure"], step)
            except Exception as err:
                log.warning("pressure history unavailable: %s", err)
    return {"condition": state["state"], "temperature": attrs.get("temperature") or 0,
            "humidity": attrs.get("humidity") or 0, "apparent_temperature": attrs.get("apparent_temperature"),
            "pressure": attrs.get("pressure"), "pressure_unit": attrs.get("pressure_unit"),
            "is_night": is_night, "alerts": alerts, "forecast": forecast, "trend_change": change,
            "dew_point": attrs.get("dew_point"), "aviation": avi, "pressure_change": pressure_change,
            "alert_code": alert_code, "updated": updated(state)}


class Weather:
    """Caches weather data. On failure it keeps serving the last good data."""

    def __init__(self, opts, tz):
        self.opts, self.tz = opts, tz
        self.data, self.fetched, self.lock = None, 0.0, threading.Lock()

    def update(self, opts, data=None):
        """Apply new settings now. data, if given, is already fetched for the new settings."""
        with self.lock:
            if data is not None:
                self.data, self.fetched = data, time.monotonic()
            else:
                if opts.get("forecast_entity") != self.opts.get("forecast_entity"):
                    self.data = None
                self.fetched = 0.0
            self.opts = dict(opts)

    def gif(self, bottom="forecast"):
        with self.lock:
            if time.monotonic() - self.fetched >= REFRESH_S or self.data is None:
                try:
                    self.data = fetch_weather(self.opts, self.tz)
                    self.fetched = time.monotonic()
                except Exception as err:  # keep the display alive through any HA hiccup
                    log.warning("weather refresh failed: %s", err)
            if self.data is None:
                return None
            out = io.BytesIO()
            display = {k: self.opts.get(k, DEFAULTS[k]) for k in DISPLAY}
            render.render_gif(dict(self.data, **display), out, now=datetime.now(self.tz), bottom=bottom)
            return out.getvalue()


def send_gif(handler, weather, bottom="forecast"):
    body = weather.gif(bottom)
    if body is None:
        handler.send_error(503, "Weather data not available yet")
        return
    handler.send_response(200)
    handler.send_header("Content-Type", "image/gif")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def make_handler(weather):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?")[0]
            if path in ("/", "/weather.gif"):
                send_gif(self, weather)
            elif path == "/aviation.gif":  # the forecast screen when the aviation page is off
                send_gif(self, weather, "aviation")
            else:
                self.send_error(404)

        def log_message(self, fmt, *args):
            log.debug(fmt, *args)
    return Handler


# ---- Settings page (served only through Home Assistant ingress) ----

def entity_choices():
    """Weather entities, and sensors that look like alert counts, as (entity_id, name, state)."""
    states = ha("states")
    weather = sorted((s["entity_id"], s["attributes"].get("friendly_name", ""), s["state"])
                     for s in states if s["entity_id"].startswith("weather."))
    alerts = sorted((s["entity_id"], s["attributes"].get("friendly_name", ""), s["state"])
                    for s in states if s["entity_id"].startswith("sensor.")
                    and "alert" in (s["entity_id"] + s["attributes"].get("friendly_name", "")).lower())
    metars = sorted((s["entity_id"], s["attributes"].get("friendly_name", ""), s["state"])
                    for s in states if s["entity_id"].startswith("sensor.") and isinstance(s["attributes"].get("stations"), dict))
    return weather, alerts, {s["entity_id"] for s in states}, metars


def options_html(choices, selected, none_label=None):
    items = [f'<option value=""{" selected" if not selected else ""}>{html.escape(none_label)}</option>'] if none_label else []
    ids = [c[0] for c in choices]
    if selected and selected not in ids:  # keep a saved choice visible even if it no longer matches
        choices = [(selected, "", "not found")] + list(choices)
    for entity_id, name, state in choices:
        label = f"{name} ({entity_id}): {state}" if name else f"{entity_id}: {state}"
        sel = " selected" if entity_id == selected else ""
        items.append(f'<option value="{html.escape(entity_id)}"{sel}>{html.escape(label)}</option>')
    return "\n".join(items)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pixoo Weather GIF</title>
<style>
:root {{ color-scheme: light dark; --bg: #fafafa; --fg: #1c1c1c; --muted: #666; --card: #fff; --line: #ddd; --accent: #03a9f4; --bad: #c62828; --good: #2e7d32; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg: #111; --fg: #e8e8e8; --muted: #9a9a9a; --card: #1c1c1c; --line: #333; --bad: #ef5350; --good: #66bb6a; }} }}
body {{ margin: 0; background: var(--bg); color: var(--fg); font: 15px/1.5 system-ui, sans-serif; }}
main {{ max-width: 640px; margin: 0 auto; padding: 24px 16px; }}
h1 {{ font-size: 22px; margin: 0 0 4px; }}
p.sub {{ color: var(--muted); margin: 0 0 20px; }}
.card {{ background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px; margin-bottom: 16px; }}
label {{ display: block; font-weight: 600; margin: 14px 0 4px; }}
label:first-child {{ margin-top: 0; }}
.hint {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
h2 {{ font-size: 16px; margin: 22px 0 0; padding-top: 14px; border-top: 1px solid var(--line); }}
input[type=number] {{ width: 90px; font: inherit; padding: 8px; border-radius: 8px; border: 1px solid var(--line); background: var(--bg); color: var(--fg); }}
select {{ width: 100%; font: inherit; padding: 8px; border-radius: 8px; border: 1px solid var(--line); background: var(--bg); color: var(--fg); }}
.check {{ display: flex; gap: 10px; align-items: flex-start; font-weight: 600; margin-top: 16px; }}
.check input {{ width: 18px; height: 18px; margin-top: 2px; }}
button {{ font: inherit; font-weight: 600; background: var(--accent); color: #fff; border: 0; border-radius: 8px; padding: 10px 18px; margin-top: 18px; cursor: pointer; }}
.msg {{ border-radius: 8px; padding: 10px 12px; margin-bottom: 16px; border: 1px solid; }}
.msg.ok {{ color: var(--good); }} .msg.err {{ color: var(--bad); }}
.preview {{ display: flex; gap: 16px; align-items: center; flex-wrap: wrap; }}
.preview img {{ width: 256px; max-width: 100%; image-rendering: pixelated; border-radius: 6px; background: #000; }}
code {{ font-size: 13px; }}
</style></head><body><main>
<h1>Pixoo Weather GIF</h1>
<p class="sub">Settings for the weather screen. Changes apply on the Pixoo's next refresh.</p>
{message}
<form class="card" method="post" action="save">
<label for="forecast_entity">Weather entity</label>
<select id="forecast_entity" name="forecast_entity" required>
{weather_options}
</select>
<div class="hint">Provides current conditions and the daily forecast.</div>
<label for="alerts_entity">Weather alerts sensor</label>
<select id="alerts_entity" name="alerts_entity">
{alert_options}
</select>
<div class="hint">A sensor whose state is the number of active alerts. With alert titles (as Pirate Weather's has), warnings show red and watches or advisories amber, with a two-letter hazard code; statements, winter weather and heat alerts are left out.</div>
<h2>Display</h2>
<label for="precip_threshold">Rain and snow threshold (%)</label>
<input type="number" id="precip_threshold" name="precip_threshold" min="1" max="100" step="1" value="{precip_threshold}" required>
<div class="hint">Today's chance of rain or snow is shown at or above this. Foggy days always show FOG.</div>
<div class="check"><input type="checkbox" id="show_smiley" name="show_smiley" value="on"{smiley_checked}>
<label for="show_smiley" style="margin:0">Show a smiley when today's chance is below the threshold</label></div>
<label for="trend_reading">Alert spot when there's no alert</label>
<select id="trend_reading" name="trend_reading">
{trend_reading_options}
</select>
<div class="hint">Shows the reading with a green or red arrow when it rose or fell over the last hour: 3 points of humidity, 0.02 inHg (0.7 hPa) of pressure, or 2 °F (1 °C) of feels-like temperature.</div>
<label for="reading">Reading under the temperature</label>
<select id="reading" name="reading">
{reading_options}
</select>
<div class="hint">Feels like uses the weather entity's apparent temperature. Without it, humidity is shown.</div>
<label for="clock_format">Clock</label>
<select id="clock_format" name="clock_format">
{clock_format_options}
</select>
<label for="date_format">Date</label>
<select id="date_format" name="date_format">
{date_format_options}
</select>
<label for="alert_style">Alert icon</label>
<select id="alert_style" name="alert_style">
{alert_style_options}
</select>
<h2>Aviation page</h2>
<div class="check"><input type="checkbox" id="aviation" name="aviation" value="on"{aviation_checked}>
<label for="aviation" style="margin:0">Serve an aviation screen at /aviation.gif</label></div>
<div class="hint">Same top half; the bottom shows the station's flight category, wind, visibility and ceiling, with home pressure and dew point. Add it as a second GIF page in the Divoom integration. When it's off, /aviation.gif shows the forecast screen.</div>
<label for="metar_entity">METAR sensor</label>
<select id="metar_entity" name="metar_entity">
{metar_options}
</select>
<div class="hint">A sensor with a <code>stations</code> attribute holding decoded METARs by station.</div>
<label for="station">Station</label>
<input type="text" id="station" name="station" value="{station}" maxlength="4" style="width:90px;font:inherit;padding:8px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--fg);text-transform:uppercase">
<label for="wind_units">Wind</label>
<select id="wind_units" name="wind_units">
{wind_units_options}
</select>
<button type="submit">Save</button>
</form>
<div class="card preview">
<img src="preview.gif?t={stamp}" alt="Current weather screen">
<img src="preview-aviation.gif?t={stamp}" alt="Current aviation screen">
<div><strong>Current screen</strong><div class="hint">The GIF is served at <code>http://&lt;home-assistant-ip&gt;:{port}/</code></div></div>
</div>
</main></body></html>"""


def render_page(settings, message="", error=False):
    try:
        weather, alerts, _, metars = entity_choices()
    except Exception as err:
        weather, alerts, metars = [], [], []
        message, error = f"Couldn't read entities from Home Assistant: {err}", True
    box = f'<div class="msg {"err" if error else "ok"}">{html.escape(message)}</div>' if message else ""
    return PAGE.format(
        message=box, port=PORT, stamp=int(time.time()),
        weather_options=options_html(weather, settings["forecast_entity"],
                                     None if settings["forecast_entity"] else "Choose a weather entity"),
        alert_options=options_html(alerts, settings["alerts_entity"], "None (no alert icon)"),
        metar_options=options_html(metars, settings.get("metar_entity", ""), "None"),
        aviation_checked=" checked" if settings.get("aviation") else "",
        station=html.escape(settings.get("station", "")),
        smiley_checked=" checked" if settings["show_smiley"] else "",
        precip_threshold=int(settings["precip_threshold"]),
        **{f"{name}_options": choice_html(name, settings[name]) for name in CHOICES})


def choice_html(name, selected):
    return "\n".join(f'<option value="{v}"{" selected" if v == selected else ""}>{html.escape(label)}</option>'
                     for v, label in CHOICES[name])


def validate(form, tz):
    """Turn a submitted form into (settings, weather data), or raise ValueError with a message for the page.

    The chosen entity's forecast is fetched here, so a setting that can't produce a screen is never saved.
    """
    weather, _, known, metars = entity_choices()
    forecast = form.get("forecast_entity", [""])[0]
    alerts = form.get("alerts_entity", [""])[0]
    if forecast not in {w[0] for w in weather}:
        raise ValueError("Choose a weather entity from the list.")
    if alerts and alerts not in known:
        raise ValueError(f"{alerts} doesn't exist in Home Assistant.")
    try:
        threshold = int(form.get("precip_threshold", [""])[0])
    except ValueError:
        threshold = 0
    if not 1 <= threshold <= 100:
        raise ValueError("The rain and snow threshold must be a whole number from 1 to 100.")
    metar = form.get("metar_entity", [""])[0]
    station = form.get("station", [""])[0].strip().upper()
    want_aviation = form.get("aviation", [""])[0] == "on"
    if metar and metar not in {m[0] for m in metars}:
        raise ValueError(f"{metar} isn't a METAR sensor with a stations attribute.")
    if want_aviation:
        if not metar or not station:
            raise ValueError("Choose a METAR sensor and a station for the aviation page, or switch it off.")
        if station not in (ha(f"states/{metar}")["attributes"].get("stations") or {}):
            raise ValueError(f"{station} isn't one of the stations in {metar}.")
    settings = {"forecast_entity": forecast, "alerts_entity": alerts,
                "aviation": want_aviation, "metar_entity": metar, "station": station,
                "show_smiley": form.get("show_smiley", [""])[0] == "on", "precip_threshold": threshold}
    for name, options in CHOICES.items():
        value = form.get(name, [options[0][0]])[0]
        if value not in {v for v, _ in options}:
            raise ValueError(f"Unknown value for {name}: {value}")
        settings[name] = value
    try:
        data = fetch_weather(settings, tz)
    except Exception as err:
        raise ValueError(f"{forecast} didn't return a usable daily forecast ({err}). Settings not saved.")
    return settings, data


def make_settings_handler(weather):
    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            if self.client_address[0] in INGRESS_ALLOW:
                return True
            log.warning("settings page refused a request from %s", self.client_address[0])
            self.send_error(403)
            return False

        def send_page(self, body, code=200):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.allowed():
                return
            path, _, query = self.path.partition("?")
            if path == "/preview.gif":
                send_gif(self, weather)
            elif path == "/preview-aviation.gif":
                send_gif(self, weather, "aviation")
            elif path == "/":
                saved = "saved=1" in query
                self.send_page(render_page(weather.opts, "Saved." if saved else ""))
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.allowed():
                return
            if self.path.split("?")[0] != "/save":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length") or 0)
            form = urllib.parse.parse_qs(self.rfile.read(min(length, 10000)).decode(), keep_blank_values=True)
            try:
                settings, data = validate(form, weather.tz)
            except ValueError as err:
                self.send_page(render_page(weather.opts, str(err), error=True), 400)
                return
            except Exception as err:
                self.send_page(render_page(weather.opts, f"Couldn't check the entities: {err}", error=True), 502)
                return
            try:
                save_settings(settings)
            except OSError as err:
                self.send_page(render_page(weather.opts, f"Couldn't save settings: {err}", error=True), 500)
                return
            weather.update(settings, data)
            log.info("settings saved: %s", settings)
            self.send_response(303)
            self.send_header("Location", "./?saved=1")  # relative, so it stays under the ingress path
            self.end_headers()

        def log_message(self, fmt, *args):
            log.debug(fmt, *args)
    return Handler


def main():
    settings = load_settings()
    while True:  # Home Assistant may still be starting when the app boots
        try:
            tz = ZoneInfo(ha("config")["time_zone"])
            break
        except Exception as err:
            log.info("waiting for Home Assistant: %s", err)
            time.sleep(10)
    weather = Weather(settings, tz)
    log.info("serving %s on port %d, settings page on %d, time zone %s",
             settings["forecast_entity"] or "(no weather entity yet)", PORT, INGRESS_PORT, tz.key)
    settings_server = ThreadingHTTPServer(("", INGRESS_PORT), make_settings_handler(weather))
    threading.Thread(target=settings_server.serve_forever, daemon=True).start()
    ThreadingHTTPServer(("", PORT), make_handler(weather)).serve_forever()


if __name__ == "__main__":
    main()
