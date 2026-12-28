# Changelog

## 2.3.1
- Documentation tab in Home Assistant, from the README.
- App icon.
- This changelog, shown in Home Assistant's update dialog.

## 2.3.0
- Aviation wind shown both ways: as the METAR writes it in knots (`22018G32KT`) and as a compass point in MPH (`SW 21G37MPH`), swapping every 2 seconds.
- New Wind setting: both, knots only, or MPH only.

## 2.2.0
- Alerts coloured by severity: red for a warning, amber for a watch or advisory, with a two-letter hazard code (`TO`, `TS`, `FF` and others). Statements, winter weather and heat alerts are left out.
- Values that stop updating turn grey: home readings after an hour without a weather update, station rows when the METAR is over 90 minutes old.

## 2.1.0
- The feels-like temperature as a third alert-spot reading, with a 2 °F (1 °C) hourly trend.

## 2.0.2
- Small forecast icons: fog bands, wind streaks, distinct snow, sleet and hail, a pale moon to match the big one, and rays on both sides of the partly-cloudy sun.

## 2.0.1
- Faces lifted clear of the rain and storm clouds' bases; smiling eyes raised a pixel above the smile.

## 2.0.0
- Original face icons for every condition.
- Optional aviation screen at `/aviation.gif`: flight category, wind, visibility, ceiling, home pressure and dew point for a METAR station.

## 1.5.1
- Main weather icon shrunk to 22 px, leaving two-pixel gaps around the alert spot.

## 1.5.0
- Alert spot reading: humidity or barometric pressure, each with its hourly trend.

## 1.4.0
- Humidity and its trend in the alert spot when there's no alert.
