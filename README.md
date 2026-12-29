# nem_widget_feed

A tiny, always-on JSON feed of NEM 30-minute pre-dispatch forecasts, built from AEMO's NEMWEB every 30 minutes by GitHub Actions and served by GitHub Pages. No server, no laptop.

## Endpoints

- `https://valtsgr-nrgy.github.io/nem_widget_feed/vic1.json` (also `nsw1`, `qld1`, `sa1`, `tas1`)
- `https://valtsgr-nrgy.github.io/nem_widget_feed/nem.json` (all regions)

Each row is one 30-minute period:

| field | meaning |
|---|---|
| `t` | end of the period, NEM time (UTC+10) |
| `p` | forecast regional price, $/MWh |
| `d` | operational demand, MW |
| `solar`, `wind` | semi-scheduled solar and wind farm output, MW (cleared dispatch). 0 means none is forecast to run, including when it is fully curtailed; the available MW (UIGF) is used only if the cleared value is missing |
| `hydro` | `tas1` only: local generation that serves Tasmanian demand, less wind and solar, MW. Nearly all of it is hydro. Null elsewhere |
| `roof` | rooftop PV forecast, MW (`ROOFTOP_PV/FORECAST`, POWERMEAN); null if that file failed |
| `res` | renewable share = (solar + wind + hydro + roof) / (demand + roof), capped at 1. AEMO's regional totals do not split out hydro, so outside Tasmania it is not counted and the share reads a little low |
| `ci` | **rough** carbon intensity estimate, kg CO2/kWh = (1 − res) × a fixed regional factor |

Sources: `PUBLIC_PREDISPATCHIS` in `/Reports/Current/PredispatchIS_Reports/`, plus the newest `PUBLIC_ROOFTOP_PV_FORECAST` in `/Reports/Current/ROOFTOP_PV/FORECAST/`. It runs to the end of the next trading day (04:00 AEST), so the horizon is about 17 to 40 hours depending on the time of day.

Regions: `nsw1` includes the ACT. Western Australia and the Northern Territory are not in the NEM, so they are not in these files.

## Setup

1. Push this repo to GitHub (public, so Pages is free).
2. Settings → Pages → Source: **GitHub Actions**.
3. Actions → *Update NEM feed* → **Run workflow** once.

## Gotchas

- GitHub can delay scheduled runs by 5 to 15 minutes at busy times.
- GitHub pauses scheduled workflows in a repo with no commits for 60 days. Push any small commit (or re-enable it under Actions) to wake it.
- `ci` ignores imports and the real plant mix (coal vs gas vs hydro). Swap in OpenElectricity emissions data for something defensible.

## Local run

```
python scripts/build_feed.py site            # fetch the newest file from NEMWEB
python scripts/build_feed.py site file.zip   # or parse a downloaded zip
```
