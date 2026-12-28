<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
  <img src="docs/logo-light.png" alt="Aardvark logo" width="120">
</picture>
</p>

# Pixoo Weather GIF

A Home Assistant app that serves a live, animated 64×64 weather screen for the Divoom Pixoo 64, with an optional aviation screen for a nearby airport.

![Animated weather screen, enlarged 8x](docs/preview.gif)

## Reading the screen

![The weather screen with each element numbered](docs/layout.png)

The top half is today; the bottom half is the next four days. Settings mentioned below are on the [settings page](#settings).

| # | Element | What it shows |
|---|---|---|
| 1 | Date | Today's date, month-day (`11-06`) or day-month (`6-11`) |
| 2 | Time | When the GIF was drawn, 12-hour (`2:30P`) or 24-hour (`14:30`). It only moves on when the display fetches the GIF again. |
| 3 | Weekday | Today's day of the week |
| 4 | Current conditions | Animated icon with a face for the weather right now, with moon versions after sunset |
| 5 | Alert | A warning triangle while an alert is active: red for a warning, amber for a watch or advisory, with a two-letter code for the hazard when it's known (`TO` tornado, `TS` thunderstorm, `FF` flash flood, `FL` flood, `WS` winter storm, `BZ` blizzard, `IS` ice storm, `HW` high wind, `WI` wind advisory, `WC` wind chill or extreme cold, `FZ` freeze or frost, `FG` dense fog, `HU` hurricane, `TR` tropical storm). Statements, winter weather and heat alerts aren't shown. The triangle blinks once a second, or stays solid; the code stays steady. With no alert, the spot is empty, or shows humidity, pressure or the feels-like temperature with its trend if that's switched on. |
| 6 | Today's outlook | Today's chance of rain or snow with `RAIN` or `SNOW`, when it's at or above the threshold (10% by default). Shows `FOG` on foggy days, and either nothing or an optional smiley when the chance is below the threshold. |
| 7 | Temperature | Current temperature, in the weather entity's units. Turns grey if the weather entity hasn't updated for an hour. |
| 8 | Reading | Current humidity (drop icon), or the "feels like" temperature (thermometer icon) |
| 9 | Today's range | Today's forecast high (orange, matching the sun) and low (blue) |
| 10 | Day | Day of the week for each forecast column |
| 11 | Forecast | Animated icon for that day's forecast conditions |
| 12 | Rain chance | That day's chance of precipitation. The brighter part fills from the bottom, about 8% per pixel; the dim part is the empty track. |
| 13 | High | That day's forecast high |
| 14 | Low | That day's forecast low |

Every weather condition has its own icon, with day and night versions where they apply. The icons are original pixel art drawn in code (`pixoo_weather_gif/icons.py`): the sun and clouds smile, the rain cloud frowns, the storm cloud is grumpy, and the moon is sleepy.

![The main weather icons](docs/icons.png)

![Screens for each weather condition](docs/conditions.png)

## Aviation screen

![The aviation screen](docs/aviation.png)

Switched on in the settings, the app also serves `http://<home-assistant-ip>:6943/aviation.gif`. Its top half is the same as the weather screen; the bottom half shows a METAR station instead of the forecast:

| Row | What it shows |
|---|---|
| Station and category | The station, and its flight category in the chart colours: VFR green, MVFR blue, IFR red, LIFR magenta |
| `WND` | The wind as the METAR writes it, direction, knots and gusts (`22018G32KT`), as a compass point in miles per hour (`SW 21G37MPH`), or both, swapping every 2 seconds (the Wind setting). `VRB` for a variable wind, `CALM` for none |
| `VIS`, `CIG` | Visibility in statute miles, and the ceiling: the lowest broken, overcast or obscured layer in feet, or `NONE` |
| `BARO` | Home barometric pressure from the weather entity, with a green or red arrow when it rose or fell 0.02 inHg (0.7 hPa) over the last hour |
| `DEW`, `SPR` | Home dew point, and the temperature/dew point spread |

The METAR comes from a Home Assistant sensor whose `stations` attribute holds decoded METARs keyed by station (fields `fltCat`, `wdir`, `wspd`, `wgst`, `visib` and `rawOb`, as the aviationweather.gov API returns them). When the page is off or the station has no data, `/aviation.gif` shows the forecast screen. Station values turn grey when the METAR is more than 90 minutes old, and the home pressure and dew point when the weather entity hasn't updated for an hour.

## How it works

The app reads a `weather.*` entity through the Home Assistant API and draws a new GIF each time one is requested. The GIF has 20 frames at 200 ms each, loops seamlessly, and is about 16 KB. Weather data is cached for 30 seconds. If Home Assistant has a problem, the app keeps serving the last good data.

The GIF is served at `http://<home-assistant-ip>:6943/`. The clock in each GIF is fixed at the moment it was drawn, so it only moves forward when the display fetches the GIF again.

## Install

1. In Home Assistant, go to **Settings → Apps → Install app**, open the **⋮** menu, choose **Repositories**, and add this repository's URL.
2. Install **Pixoo Weather GIF**.
3. Start the app, then open its settings page with **Open web UI** and choose your entities.
4. Open `http://<home-assistant-ip>:6943/` to check the GIF.

## Settings

The settings page runs inside Home Assistant and only answers requests that come through it. It lists your entities, shows the current screen, and applies changes on the Pixoo's next refresh.

| Setting | Description |
|---|---|
| Weather entity | A `weather.*` entity. It must provide a daily forecast; the page checks before saving. |
| Weather alerts sensor | Optional. A sensor whose state is the number of active alerts; with `title` (or `title_0`, `title_1`, ...) attributes, as Pirate Weather's alerts sensor has, the triangle gets its colour and code. The list shows sensors with "alert" in their name. |
| Rain and snow threshold | Default 10%. Today's chance of rain or snow is shown at or above this. Foggy days always show `FOG`. |
| Smiley for low chances | Off by default. Shows a smiley instead of nothing when today's chance is below the threshold. |
| Reading under the temperature | Humidity (default), or the "feels like" temperature with a thermometer icon. Falls back to humidity if the weather entity has no apparent temperature. |
| Clock | 12-hour (default) or 24-hour. |
| Date | Month-day (default) or day-month. |
| Alert icon | Blinking (default) or solid. |
| Alert spot | Nothing (default: alerts only), humidity, barometric pressure or the feels-like temperature, shown where the alert icon goes when there's no alert. The reading is white like the temperature, with a green up arrow or red down arrow when it rose or fell over the last hour by 3 points of humidity, 0.02 inHg (0.7 hPa) of pressure or 2 °F (1 °C) of feels-like temperature; no arrow when steady. Pressure shows in the weather entity's unit (`29.68` for inHg, `1005` for hPa). The change is read from the weather entity's history, so the recorder must keep it. Left out if a 3-digit or negative 2-digit temperature leaves no room. |
| Aviation page | Off by default. Serves the aviation screen at `/aviation.gif`, from the chosen METAR sensor and station (such as `KMFD`). |
| Wind | How the aviation page shows the wind: both (default), swapping every 2 seconds; knots only, as the METAR writes it (`22018G32KT`); or MPH only, with a compass point (`SW 21G37MPH`). |

The alert spot with pressure rising and falling, humidity steady, feels-like falling, a thunderstorm watch and a tornado warning:

![The alert spot: pressure rising, pressure falling, humidity steady, feels like falling, thunderstorm watch, tornado warning](docs/alert_spot.png)

The app's **Configuration** tab has the same settings. They're used as starting values; once you save on the settings page, its values take priority.

## Show it on the Pixoo

This app only serves the GIF, so something else has to tell the Pixoo to play it. The [Divoom Pixoo 64 integration](https://github.com/gickowtf/pixoo-homeassistant) works well. Add a `gif` page to its configuration:

```yaml
- page_type: gif
  gif_url: http://<home-assistant-ip>:6943/
  duration: 55
```

With a single page and no others, set the integration's scan interval to control how often the GIF reloads. The clock only updates on a reload.

To alternate with the aviation screen, add it as a second page and split the minute, for example 30 s each:

```yaml
- page_type: gif
  gif_url: http://<home-assistant-ip>:6943/
  duration: 30
- page_type: gif
  gif_url: http://<home-assistant-ip>:6943/aviation.gif
  duration: 30
```

## Development

This section is for working on the code. Installing the app in Home Assistant needs none of it.

Install the development requirements, then run the tests:

```bash
pip install -r requirements-dev.txt
```

```bash
python tests/test_server.py
```

```bash
python tests/test_render.py
```

```bash
python tools/check.py
```

`tests/test_server.py` runs the server against a mock Home Assistant API. `tests/test_render.py` checks the area beside the main icon and the display settings. `tools/check.py` validates the GIF and rebuilds the images in `docs/`, including the labeled layout diagram, the icon sheet and the aviation screen, and writes the app's Documentation tab (`pixoo_weather_gif/DOCS.md`) from this README. Edit the README, not DOCS.md.

## License

The code and the weather icons are under the [MIT License](LICENSE).

The aardvark logo (`pixoo_weather_gif/icon.png`, `docs/logo-dark.png` and `docs/logo-light.png`) is not covered by the MIT License. It belongs to the author, all rights reserved, and may not be reused without permission.

This project is not affiliated with Divoom or Home Assistant.
