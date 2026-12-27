"""End-to-end test of the app against a mock Home Assistant API."""
import io, json, os, pathlib, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime, timedelta, timezone
from PIL import Image

APP = pathlib.Path(__file__).resolve().parent.parent / "pixoo_weather_gif"
SAMPLE = json.loads((pathlib.Path(__file__).resolve().parent / "sample_weather.json").read_text())
MODE = {"state": "partlycloudy", "fail": False, "alerts": "0", "calls": 0, "past_humidity": 50, "past_pressure": 29.90}

METARS = {"KMFD": {"rawOb": "METAR KMFD 241652Z 22018G32KT 10SM SCT016 BKN023 OVC029 M01/M06 A2972", "fltCat": "MVFR",
                   "wdir": 220, "wspd": 18, "wgst": 32, "visib": "10+"}}

class HA(BaseHTTPRequestHandler):
    def reply(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        MODE["calls"] += 1
        if MODE["fail"]: return self.reply({}, 500)
        if self.path.endswith("/config"): return self.reply({"time_zone": "America/New_York"})
        if self.path.endswith("/states"): return self.reply([
            {"entity_id": "weather.test", "state": MODE["state"], "attributes": {"friendly_name": "Test <Weather>"}},
            {"entity_id": "weather.other", "state": "sunny", "attributes": {"friendly_name": "Other"}},
            {"entity_id": "weather.noforecast", "state": "sunny", "attributes": {"friendly_name": "No forecast"}},
            {"entity_id": "sensor.alerts", "state": MODE["alerts"], "attributes": {"friendly_name": "Weather Alerts"}},
            {"entity_id": "sensor.power", "state": "5", "attributes": {"friendly_name": "Power"}},
            {"entity_id": "sensor.metars", "state": "1", "attributes": {"friendly_name": "METARs", "stations": METARS}}])
        if "/history/period/" in self.path:  # the state an hour ago
            past = MODE["past_humidity"]
            return self.reply([[{"state": MODE["state"], "attributes": {"humidity": past, "pressure": MODE["past_pressure"], "apparent_temperature": MODE.get("past_feels", 40)}}]]
                              if past is not None else [])
        if "weather." in self.path: return self.reply({"state": MODE["state"], "attributes": {"temperature": 47.4, "humidity": 60, "apparent_temperature": 41.6, "pressure": 29.87, "pressure_unit": "inHg", "temperature_unit": "°F"}})
        if "sensor.metars" in self.path: return self.reply({"state": "1", "attributes": {"stations": METARS}})
        if "alerts" in self.path: return self.reply({"state": MODE["alerts"]})
        if "sun.sun" in self.path: return self.reply({"state": "above_horizon"})
        self.reply({}, 404)
    def do_POST(self):
        entity = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["entity_id"]
        if MODE["fail"] or entity == "weather.noforecast": return self.reply({}, 500)
        # Forecast dates in UTC, like Pirate Weather: local midnight, 05:00Z. The first is yesterday.
        fc = [{"datetime": "2020-01-01T05:00:00+00:00", "condition": "fog", "temperature": 1, "templow": 1}]
        start = datetime.now(timezone.utc).date()  # the sample's days, moved to start today
        for n, d in enumerate(SAMPLE["forecast"]):
            fc.append(dict(d, datetime=(start + timedelta(days=n)).isoformat() + "T05:00:00+00:00"))
        self.reply({"service_response": {entity: {"forecast": fc}}})
    def log_message(self, *a): pass

srv = HTTPServer(("127.0.0.1", 18123), HA)
threading.Thread(target=srv.serve_forever, daemon=True).start()
opts = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
json.dump({"forecast_entity": "weather.test", "alerts_entity": "sensor.alerts"}, opts); opts.close()
SETTINGS_FILE = os.path.join(tempfile.mkdtemp(), "settings.json")
env = dict(os.environ, HA_URL="http://127.0.0.1:18123", SUPERVISOR_TOKEN="x", OPTIONS_FILE=opts.name, PORT="16943",
           SETTINGS_FILE=SETTINGS_FILE, INGRESS_PORT="18099", INGRESS_ALLOW="127.0.0.1")
p = subprocess.Popen([sys.executable, "-u", "server.py"], cwd=APP, env=env)

def get(path="/", port=16943):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
        return r.status, r.headers["Content-Type"], r.read()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None

def post(form, path="/save"):
    data = urllib.parse.urlencode({"precip_threshold": "10", **form}).encode()
    try:
        r = urllib.request.build_opener(NoRedirect).open(f"http://127.0.0.1:18099{path}", data, timeout=5)
        return r.status, r.headers.get("Location"), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), e.read().decode()

def saved():
    try:
        return json.load(open(SETTINGS_FILE))
    except FileNotFoundError:
        return None
ok = True
def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print("PASS" if cond else "FAIL", name, extra)
try:
    for _ in range(30):
        try: status, ctype, body = get(); break
        except OSError: time.sleep(0.2)
    im = Image.open(io.BytesIO(body))
    check("serves a GIF", status == 200 and ctype == "image/gif" and im.format == "GIF")
    total = 0
    for k in range(im.n_frames):
        im.seek(k); total += im.info.get("duration", 0)
    check("64x64, 4 s loop", im.size == (64, 64) and total == 4000, f"{im.size} {im.n_frames} frames {total} ms {len(body)} bytes")
    check("alias path", get("/weather.gif")[0] == 200)
    try: get("/nope"); check("404 on other paths", False)
    except urllib.error.HTTPError as e: check("404 on other paths", e.code == 404)
    n = MODE["calls"]; get(); get()
    check("caches weather between requests", MODE["calls"] == n)

    # Settings page
    status, ctype, page = get("/", 18099); page = page.decode()
    check("settings page served", status == 200 and ctype.startswith("text/html"))
    check("lists weather entities, current one selected", 'value="weather.test" selected' in page and 'value="weather.other"' in page)
    check("lists alert-like sensors only", 'value="sensor.alerts" selected' in page and "sensor.power" not in page)
    check("escapes entity names", "Test &lt;Weather&gt;" in page and "Test <Weather>" not in page)
    check("smiley starts off", 'name="show_smiley" value="on">' in page)
    check("preview GIF on the settings port", get("/preview.gif", 18099)[1] == "image/gif")
    status, loc, _ = post({"forecast_entity": "weather.nope", "alerts_entity": ""})
    check("rejects an unknown weather entity", status == 400 and saved() is None)
    status, loc, _ = post({"forecast_entity": "weather.test", "alerts_entity": "sensor.missing"})
    check("rejects a missing alerts sensor", status == 400 and saved() is None)
    status, loc, body = post({"forecast_entity": "weather.noforecast", "alerts_entity": ""})
    check("rejects a weather entity with no daily forecast", status == 400 and saved() is None and "not saved" in body)
    check("screen unaffected by a rejected save", get()[0] == 200)
    check("display settings on the page", 'name="precip_threshold"' in page and 'value="12h" selected' in page
          and 'value="month_day" selected' in page and 'value="blink" selected' in page and 'value="humidity" selected' in page)
    for bad in ("0", "101", "abc", ""):
        status, _, body = post({"forecast_entity": "weather.test", "precip_threshold": bad})
        check(f"rejects threshold {bad!r}", status == 400 and saved() is None and "1 to 100" in body)
    status, _, _ = post({"forecast_entity": "weather.test", "clock_format": "13h"})
    check("rejects an unknown choice", status == 400 and saved() is None)
    status, _, _ = post({"forecast_entity": "weather.test", "wind_units": "knots"})
    check("rejects an unknown wind setting", status == 400 and saved() is None)
    status, loc, _ = post({"forecast_entity": "weather.other", "alerts_entity": "", "show_smiley": "on",
                           "precip_threshold": "25", "reading": "feels_like", "clock_format": "24h",
                           "date_format": "day_month", "alert_style": "solid", "trend_reading": "pressure", "wind_units": "mph"})
    check("saves and redirects relative to ingress", status == 303 and loc == "./?saved=1")
    check("settings written", saved() == {"forecast_entity": "weather.other", "alerts_entity": "", "show_smiley": True,
                                          "precip_threshold": 25, "reading": "feels_like", "clock_format": "24h",
                                          "date_format": "day_month", "alert_style": "solid",
                                          "trend_reading": "pressure", "aviation": False, "metar_entity": "", "station": "", "wind_units": "mph"},
          str(saved()))
    page = get("/?saved=1", 18099)[2].decode()
    check("page reflects saved settings", "Saved." in page and 'value="weather.other" selected' in page
          and 'name="show_smiley" value="on" checked' in page and 'value="25"' in page
          and 'value="24h" selected' in page and 'value="day_month" selected' in page
          and 'value="solid" selected' in page and 'value="feels_like" selected' in page
          and 'value="pressure" selected' in page and 'value="mph" selected' in page)
    check("GIF still served after a change", get()[0] == 200)
    check("aviation GIF served while the page is off", get("/aviation.gif")[1] == "image/gif")
    status, _, body = post({"forecast_entity": "weather.test", "aviation": "on", "metar_entity": "sensor.metars", "station": "KXYZ"})
    check("rejects a station the sensor doesn't have", status == 400 and "KXYZ" in body)
    status, _, body = post({"forecast_entity": "weather.test", "aviation": "on"})
    check("aviation needs a sensor and station", status == 400)
    status, _, _ = post({"forecast_entity": "weather.test", "aviation": "on", "metar_entity": "sensor.metars", "station": "kmfd"})
    check("aviation saved, station upper-cased", status == 303 and saved()["aviation"] and saved()["station"] == "KMFD")
    page = get("/", 18099)[2].decode()
    check("lists METAR sensors", 'value="sensor.metars" selected' in page and 'name="aviation" value="on" checked' in page)
    check("aviation preview served", get("/preview-aviation.gif", 18099)[1] == "image/gif")
    MODE["fail"] = True
    check("keeps serving through HA failure (cached)", get()[0] == 200)
finally:
    p.terminate(); p.wait()

# Failure paths and today-filtering, directly
sys.path.insert(0, str(APP))
import server
from zoneinfo import ZoneInfo
from datetime import datetime
server.HA_URL = "http://127.0.0.1:18123"
MODE["fail"] = False
w = server.Weather({"forecast_entity": "weather.test", "alerts_entity": "sensor.alerts"}, ZoneInfo("America/New_York"))
d = server.fetch_weather(w.opts, w.tz)
today = datetime.now(w.tz).date().isoformat()
check("skips past days, converts UTC to local date", d["forecast"][0]["date"] >= today and "2020-01-01" not in [x["date"] for x in d["forecast"]],
      d["forecast"][0]["date"])
MODE["state"] = "unavailable"
check("no data + entity unavailable gives no GIF", w.gif() is None)
MODE["state"] = "rainy"; w.fetched = 0
check("recovers when entity returns", w.gif() is not None)
MODE["fail"] = True; w.fetched = 0
check("refresh failure keeps last data", w.gif() is not None and w.data["condition"] == "rainy")
MODE["fail"] = False; MODE["alerts"] = "2"; w.fetched = 0; w.gif()
check("alert count read", w.data["alerts"] == 2)
check("apparent temperature read", w.data["apparent_temperature"] == 41.6)
MODE["alerts"] = "unknown"; w.fetched = 0; w.gif()
check("bad alert state doesn't break the screen", w.data["alerts"] == 0)
check("no trend when switched off", w.data["trend_change"] == 0 and w.data["pressure"] == 29.87)
w.update(dict(w.opts, trend_reading="humidity")); w.gif()
check("humidity rising (50 -> 60)", w.data["trend_change"] == 1)
MODE["past_humidity"] = 70; w.fetched = 0; w.gif()
check("humidity falling (70 -> 60)", w.data["trend_change"] == -1)
MODE["past_humidity"] = 58; w.fetched = 0; w.gif()
check("small humidity change shows no arrow (58 -> 60)", w.data["trend_change"] == 0)
w.update(dict(w.opts, trend_reading="pressure")); w.gif()
check("pressure falling (29.90 -> 29.87 inHg)", w.data["trend_change"] == -1)
MODE["past_pressure"] = 29.85; w.fetched = 0; w.gif()
check("pressure rising by exactly 0.02 inHg", w.data["trend_change"] == 1)
MODE["past_pressure"] = 29.86; w.fetched = 0; w.gif()
check("0.01 inHg is steady", w.data["trend_change"] == 0)
MODE["past_humidity"] = None; w.fetched = 0; w.gif()
check("no history shows no arrow", w.data["trend_change"] == 0 and w.data["pressure"] == 29.87)
MODE["past_humidity"] = 50; MODE["past_pressure"] = 29.90
w.update(dict(w.opts, trend_reading="feels_like")); w.gif()
check("feels like unchanged within 2 F (40 -> 41.6)", w.data["trend_change"] == 0)
MODE["past_feels"] = 44; w.fetched = 0; w.gif()
check("feels like falling (44 -> 41.6)", w.data["trend_change"] == -1)
MODE["past_feels"] = 39; w.fetched = 0; w.gif()
check("feels like rising (39 -> 41.6)", w.data["trend_change"] == 1)
w.update(dict(w.opts, trend_reading="none", aviation=True, metar_entity="sensor.metars", station="KMFD")); w.gif("aviation")
a = w.data["aviation"]
check("METAR decoded", a == {"station": "KMFD", "category": "MVFR", "wind": "22018G32KT", "wind_mph": "SW 21G37MPH", "visibility": "10", "ceiling": "2300", "observed": None}, str(a))
check("pressure trend for the aviation page", w.data["pressure_change"] == -1)
A = server.alert_summary
check("no alerts", A({"state": "0", "attributes": {}}) == (0, None))
check("count-only sensor: red, no code", A({"state": "2", "attributes": {}}) == (2, None))
check("tornado warning", A({"state": "1", "attributes": {"title": "Tornado Warning"}}) == (2, "TO"))
check("thunderstorm watch is TS, amber", A({"state": "1", "attributes": {"title": "Severe Thunderstorm Watch"}}) == (1, "TS"))
check("thunderstorm warning is TS, red", A({"state": "1", "attributes": {"title": "Severe Thunderstorm Warning"}}) == (2, "TS"))
check("winter weather advisory hidden", A({"state": "1", "attributes": {"title": "Winter Weather Advisory"}}) == (0, None))
check("heat advisory hidden", A({"state": "1", "attributes": {"title": "Heat Advisory"}}) == (0, None))
check("statements hidden", A({"state": "1", "attributes": {"title": "Special Weather Statement"}}) == (0, None))
check("wind advisory", A({"state": "1", "attributes": {"title": "Wind Advisory"}}) == (1, "WI"))
check("unknown warning: red, no code", A({"state": "1", "attributes": {"title": "Avalanche Warning"}}) == (2, None))
check("most serious of several", A({"state": "3", "attributes": {"title_0": "Winter Weather Advisory",
      "title_1": "Wind Chill Watch", "title_2": "Winter Storm Warning"}}) == (2, "WS"))
check("warning outranks a watch of a worse hazard", A({"state": "2", "attributes": {"title_0": "Tornado Watch",
      "title_1": "Dense Fog Advisory", "title_2": "Flood Warning"}}) == (2, "FL"))
check("tornado over flash flood at the same level", A({"state": "2", "attributes": {"title_0": "Flash Flood Warning",
      "title_1": "Tornado Warning"}}) == (2, "TO"))
check("ceiling: lowest broken or overcast layer", server.ceiling("SCT016 BKN023 OVC029") == "2300")
check("ceiling: vertical visibility", server.ceiling("1/4SM FG VV002") == "200")
check("ceiling: none", server.ceiling("10SM FEW050 SCT250") == "NONE")
METARS["KMFD"].update(wspd=0, wgst=None, visib=0.5)
w.fetched = 0; w.gif("aviation")
W = server.wind_text
check("wind both ways", W(270, 12, 20) == ("27012G20KT", "W 14G23MPH") and W(5, 7, None) == ("00507KT", "N 8MPH"))
check("compass points at the boundaries", [W(d, 10, None)[1].split()[0] for d in (348.75, 11.24, 11.25, 180, 359)] == ["N", "N", "NNE", "S", "N"])
check("calm both ways", W(0, 0, None) == ("CALM", "CALM"))
check("calm wind and fractional visibility", w.data["aviation"]["wind"] == "CALM" and w.data["aviation"]["visibility"] == "0.5")
METARS["KMFD"].update(wdir="VRB", wspd=4)
w.fetched = 0; w.gif("aviation")
check("variable wind", w.data["aviation"]["wind"] == "VRB04KT" and w.data["aviation"]["wind_mph"] == "VRB 5MPH")
w.update(dict(w.opts, station="KXYZ")); w.gif("aviation")
check("missing station: no aviation data, GIF still served", w.data["aviation"] is None and w.gif("aviation") is not None)

# Settings precedence and the ingress-only check
d = tempfile.mkdtemp()
server.OPTIONS, server.SETTINGS = os.path.join(d, "options.json"), os.path.join(d, "settings.json")
check("defaults with no files", server.load_settings() == server.DEFAULTS)
json.dump({"forecast_entity": "weather.a", "alerts_entity": "sensor.a", "junk": 1}, open(server.OPTIONS, "w"))
json.dump({"humidity_trend": True}, open(server.SETTINGS, "w"))
check("1.4.x humidity checkbox carries over", server.load_settings()["trend_reading"] == "humidity")
os.remove(server.SETTINGS)
check("Configuration tab values used first", server.load_settings() == dict(server.DEFAULTS, forecast_entity="weather.a", alerts_entity="sensor.a"))
server.save_settings({"forecast_entity": "weather.b", "alerts_entity": "", "show_smiley": True})
check("settings page values win, older files get new defaults",
      server.load_settings() == dict(server.DEFAULTS, forecast_entity="weather.b", show_smiley=True))
w.update({"forecast_entity": "weather.b", "alerts_entity": "", "show_smiley": True})
check("changing the entity drops cached data", w.data is None)
server.INGRESS_ALLOW = {"10.9.9.9"}
from http.server import ThreadingHTTPServer
blocked = ThreadingHTTPServer(("127.0.0.1", 18098), server.make_settings_handler(w))
threading.Thread(target=blocked.serve_forever, daemon=True).start()
try:
    get("/", 18098); check("refuses clients other than ingress", False)
except urllib.error.HTTPError as e:
    check("refuses clients other than ingress", e.code == 403)
before = server.load_settings()
try:
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:18098/save", b"forecast_entity=weather.test"), timeout=5)
    check("refuses saves from other clients", False)
except urllib.error.HTTPError as e:
    check("refuses saves from other clients", e.code == 403 and server.load_settings() == before)
blocked.shutdown()
print("ALL PASS" if ok else "FAILURES")
sys.exit(0 if ok else 1)
