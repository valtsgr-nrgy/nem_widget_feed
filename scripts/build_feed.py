"""Build a small JSON feed of NEM 30-minute pre-dispatch forecasts from NEMWEB.

Reads the newest PUBLIC_PREDISPATCHIS zip, keeps the REGION_PRICES and
REGION_SOLUTION rows for each region, and writes site/<region>.json plus
site/nem.json (all regions). Standard library only.
"""
import csv
import io
import json
import re
import sys
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = "https://www.nemweb.com.au"
LISTING = BASE + "/Reports/Current/PredispatchIS_Reports/"
REGIONS = ["NSW1", "QLD1", "VIC1", "SA1", "TAS1"]
NEM_TZ = timezone(timedelta(hours=10))  # NEM time is AEST all year
# Rough grid intensity of what is not wind or solar, per region (t CO2 / MWh).
# Placeholder factors for an estimate only: VIC is brown-coal heavy, TAS is hydro.
OTHER_INTENSITY = {"VIC1": 1.10, "NSW1": 0.85, "QLD1": 0.85, "SA1": 0.45, "TAS1": 0.10}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "nem-feed (github actions)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def newest_zip() -> str:
    html = get(LISTING).decode("utf-8", "replace")
    links = re.findall(r'href="([^"]+PUBLIC_PREDISPATCHIS_[^"]+\.zip)"', html, re.I)
    if not links:
        raise SystemExit("No PREDISPATCHIS zips found in listing")
    last = sorted(links, key=lambda h: h.rsplit("/", 1)[-1])[-1]
    return last if last.startswith("http") else BASE + last


def tables(text: str) -> dict:
    """Parse an AEMO MMS CSV into {"REGION_PRICES": [dict, ...], ...}."""
    out, headers = {}, {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 4:
            continue
        kind, key = row[0], (row[1], row[2], row[3])
        if kind == "I":
            headers[key] = row[4:]
        elif kind == "D" and key in headers:
            out.setdefault(row[2], []).append(dict(zip(headers[key], row[4:])))
    return out


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def to_iso(s: str) -> str:
    dt = datetime.strptime(s.strip('"'), "%Y/%m/%d %H:%M:%S").replace(tzinfo=NEM_TZ)
    return dt.isoformat()


def build(text: str, source: str) -> dict:
    t = tables(text)
    prices = [r for r in t.get("REGION_PRICES", []) if r.get("INTERVENTION", "0") == "0"]
    sols = {(r["REGIONID"], r["DATETIME"]): r for r in t.get("REGION_SOLUTION", []) if r.get("INTERVENTION", "0") == "0"}
    regions = {}
    for p in prices:
        reg, when = p["REGIONID"], p["DATETIME"]
        s = sols.get((reg, when), {})
        demand = num(s.get("TOTALDEMAND"))
        solar = num(s.get("SS_SOLAR_CLEAREDMW")) or num(s.get("SS_SOLAR_UIGF"))
        wind = num(s.get("SS_WIND_CLEAREDMW")) or num(s.get("SS_WIND_UIGF"))
        share = ci = None
        if demand and demand > 0 and solar is not None and wind is not None:
            share = max(0.0, min(1.0, (solar + wind) / demand))
            ci = round(OTHER_INTENSITY.get(reg, 0.8) * (1 - share), 3)
        regions.setdefault(reg, []).append({
            "t": to_iso(when),                    # end of the 30-min period
            "p": num(p.get("RRP")),               # $/MWh
            "d": demand,                          # MW
            "solar": solar, "wind": wind,         # semi-scheduled MW (excl. rooftop)
            "res": None if share is None else round(share, 3),
            "ci": ci,                             # est. t CO2/MWh = kg/kWh
        })
    for rows in regions.values():
        rows.sort(key=lambda r: r["t"])
    run = (prices[0].get("LASTCHANGED") if prices else None)
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run": to_iso(run) if run else None,
        "source": source,
        "note": "ci is a rough estimate: (1 - wind+solar share of demand) x a fixed regional factor. Rooftop solar and imports are ignored.",
        "regions": regions,
    }


def main(out_dir="site", local_zip=None):
    if local_zip:
        data, source = Path(local_zip).read_bytes(), local_zip
    else:
        source = newest_zip()
        data = get(source)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = next(n for n in z.namelist() if n.upper().endswith(".CSV"))
        text = z.read(name).decode("utf-8", "replace")
    feed = build(text, source)
    if not feed["regions"].get("VIC1"):
        raise SystemExit("Parsed no VIC1 rows: file layout may have changed")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "nem.json").write_text(json.dumps(feed, separators=(",", ":")))
    for reg, rows in feed["regions"].items():
        one = {k: v for k, v in feed.items() if k != "regions"} | {"region": reg, "rows": rows}
        (out / f"{reg.lower()}.json").write_text(json.dumps(one, separators=(",", ":")))
    (out / "index.html").write_text("<p>NEM pre-dispatch feed: " + ", ".join(f'<a href="{r.lower()}.json">{r}</a>' for r in sorted(feed["regions"])) + "</p>")
    print(f"{len(feed['regions'])} regions, VIC1 rows {len(feed['regions']['VIC1'])}, from {source}")


if __name__ == "__main__":
    main(*sys.argv[1:])
