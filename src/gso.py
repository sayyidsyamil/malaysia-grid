"""Keep an hourly dataset of Peninsular Malaysia's grid, built from Grid System Operator (GSO) data.

GSO publishes 10-minute data through two public chart endpoints, each POSTed with
{"Fromdate": "dd/mm/yyyy", "Todate": "dd/mm/yyyy"}:
  SystemDemand.aspx/GetChartDataSource   system demand (MW)
  CurrentGen.aspx/GetChartDataSource     generation by fuel (MW): Coal, Gas, CoGen, Oil, Hydro, Solar

Output: data/hourly/YYYY.csv, one row per hour (hour-beginning, Malaysia time), mean of the 10-minute
readings. A month is downloaded only when it is missing, incomplete, or one of the two latest months.
Raw responses are cached in data/raw/ (not committed).
"""
import calendar
import datetime as dt
import json
import pathlib
import time
import urllib.request

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOURLY = ROOT / "data" / "hourly"
RAW = ROOT / "data" / "raw"
START = (2016, 9)  # first month GSO serves
BASE = "https://www.gso.org.my/SystemData/"
ENDPOINTS = {
    "demand": BASE + "SystemDemand.aspx/GetChartDataSource",
    "generation": BASE + "CurrentGen.aspx/GetChartDataSource",
}
HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "User-Agent": "malaysia-grid (+https://github.com/sayyidsyamil/malaysia-grid)",
}
FUELS = ["coal", "gas", "cogen", "oil", "hydro", "solar"]
GSO_FUELS = {"Coal": "coal_mw", "Gas": "gas_mw", "CoGen": "cogen_mw", "Oil": "oil_mw",
             "Hydro": "hydro_mw", "Solar": "solar_mw"}
COLUMNS = ["demand_mw"] + [f + "_mw" for f in FUELS]
MIN_MW = 5000      # system totals below this are telemetry gaps, not real values
MIN_READINGS = 3   # of the six 10-minute readings needed for an hourly value


def months(start, end):
    y, m = start
    while (y, m) <= end:
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def fetch(kind, y, m, today):
    last = min(dt.date(y, m, calendar.monthrange(y, m)[1]), today)
    body = json.dumps({"Fromdate": dt.date(y, m, 1).strftime("%d/%m/%Y"),
                       "Todate": last.strftime("%d/%m/%Y")}).encode()
    for attempt in range(4):
        try:
            req = urllib.request.Request(ENDPOINTS[kind], data=body, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(json.loads(r.read().decode())["d"])
        except Exception as e:
            if attempt == 3:
                raise RuntimeError(f"GSO {kind} {y}-{m:02d} failed: {e!r}") from e
            time.sleep(10 * (attempt + 1))


def raw_month(kind, y, m, today, refresh):
    path = RAW / kind / f"{y:04d}-{m:02d}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    rows = fetch(kind, y, m, today)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows))
    time.sleep(1)
    return rows


def to_hourly(demand_rows, generation_rows):
    frames = []
    d = pd.DataFrame(demand_rows)
    if not d.empty:
        d = d.drop_duplicates("DT")
        d = d.set_index(pd.to_datetime(d["DT"]))
        mw = pd.to_numeric(d["MW"], errors="coerce").astype(float)
        frames.append(mw.where(mw > MIN_MW).rename("demand_mw"))
    g = pd.DataFrame(generation_rows)
    if not g.empty:
        g = g.drop_duplicates("DT")
        g = g.set_index(pd.to_datetime(g["DT"])).rename(columns=GSO_FUELS)
        g = g.reindex(columns=list(GSO_FUELS.values())).apply(pd.to_numeric, errors="coerce").astype(float)
        g = g.clip(lower=0)
        g.loc[~(g.sum(axis=1) > MIN_MW)] = np.nan
        frames.append(g)
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    x = pd.concat(frames, axis=1).sort_index()
    x.index.name = "datetime_myt"
    hourly = x.resample("h")
    out = hourly.mean().where(hourly.count() >= MIN_READINGS)
    return out.reindex(columns=COLUMNS).dropna(how="all").round(0)


def load_hourly():
    files = sorted(HOURLY.glob("*.csv"))
    if not files:
        return pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([], name="datetime_myt"), dtype=float)
    h = pd.concat([pd.read_csv(f, parse_dates=["datetime_myt"], index_col="datetime_myt") for f in files])
    return h.sort_index()


def save_hourly(h, years):
    HOURLY.mkdir(parents=True, exist_ok=True)
    for y in sorted(years):
        part = h[h.index.year == y].copy()
        if part.empty:
            continue
        part.index = part.index.strftime("%Y-%m-%d %H:%M")
        part.index.name = "datetime_myt"
        part.astype("Int64").to_csv(HOURLY / f"{y}.csv")


def incomplete(h, y, m):
    """True if the dataset has no demand reading on the last day of a past month."""
    last_day = pd.Timestamp(y, m, calendar.monthrange(y, m)[1])
    month = h.loc[str(pd.Period(year=y, month=m, freq="M"))]
    return month.empty or month["demand_mw"].dropna().index.max() < last_day


def update(today=None, log=print):
    """Bring data/hourly up to date. Returns the list of months that were (re)built."""
    today = today or dt.date.today()
    h = load_hourly()
    have = set(h.index.to_period("M").unique()) if len(h) else set()
    prev = today.replace(day=1) - dt.timedelta(days=1)
    recent = {(today.year, today.month), (prev.year, prev.month)}
    year_ago = pd.Period(today, freq="M") - 12
    built, changed_years = [], set()
    for y, m in months(START, (today.year, today.month)):
        period = pd.Period(year=y, month=m, freq="M")
        if (y, m) in recent:
            refresh = True
        elif period not in have:
            refresh = False  # use the raw cache if present, else download
        elif period >= year_ago and incomplete(h, y, m):
            refresh = True
        else:
            continue
        new = to_hourly(raw_month("demand", y, m, today, refresh), raw_month("generation", y, m, today, refresh))
        if new.empty:
            continue
        h = pd.concat([h[h.index.to_period("M") != period], new]).sort_index()
        built.append(f"{y}-{m:02d}")
        changed_years.add(y)
        log(f"{y}-{m:02d}: {len(new)} hours")
    if changed_years:
        save_hourly(h, changed_years)
    return built


if __name__ == "__main__":
    update()
