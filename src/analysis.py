"""Metrics and charts for the Malaysia grid tracker.

Deterministic: the same data gives the same numbers. Windows are the 12 months ending at the last
complete month, so every figure refreshes monthly. Definitions and sources: README.md.
"""
import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "out"
CHARTS = OUT / "charts"

FUELS = ["coal", "gas", "cogen", "oil", "hydro", "solar"]
# tCO2 per MWh generated: (central, low, high). Basis in README.
EF = {"coal": (0.90, 0.82, 0.98), "gas": (0.42, 0.37, 0.50), "cogen": (0.45, 0.40, 0.55),
      "oil": (0.75, 0.70, 0.80), "hydro": (0.0, 0.0, 0.0), "solar": (0.0, 0.0, 0.0)}
CASES = ["central", "low", "high"]
# Coal capacity whose power purchase agreements end 2029-2031 (MW, month). Sources in README.
COAL_RETIRING = {"Kapar Energy Ventures, coal units 3-6": (1474, "2029-07"),
                 "TNB Janamanjung, units 1-3": (2070, "2030-08"),
                 "Tanjung Bin, units 1-3": (2100, "2031-09")}
NIGHT = (0, 6)          # 00:00-05:59 Malaysia time
BASE_YEAR = 2017        # first full year of GSO data
DC_MAX_GAP_MONTHS = 6   # how far a TNB data-centre figure is carried before the share is withheld

BG, INK, MUTED, GRID = "#FBF8F3", "#1F1F1F", "#7D766E", "#E8E1D7"
ACCENT, OLD, NIGHT_BAND = "#C8442F", "#B3ABA0", "#F1EBE2"
COLOURS = {"coal": "#3A3A3A", "gas": "#E8833A", "hydro": "#3F88C5", "oil": "#8C5A3C",
           "cogen": "#C9C2B8", "solar": "#F2C14E"}


def clock(hour):
    return f"{hour % 12 or 12} {'am' if hour < 12 else 'pm'}"


def load():
    files = sorted((DATA / "hourly").glob("*.csv"))
    h = pd.concat([pd.read_csv(f, parse_dates=["datetime_myt"], index_col="datetime_myt") for f in files])
    h = h.sort_index()
    h.columns = [c.replace("_mw", "") for c in h.columns]
    tnb = pd.read_csv(DATA / "tnb_dc_load.csv", parse_dates=["date"])
    tnb = tnb.set_index("date")["dc_actual_load_mw"].astype(float).sort_index()
    energy = pd.read_csv(DATA / "tnb_dc_energy.csv", parse_dates=["start", "end"])
    return h, tnb, energy


def last_complete_month(h):
    demand = h["demand"].dropna()
    per_day = demand.groupby(demand.index.normalize()).size()
    full_days = per_day[per_day >= 20].index
    return full_days[full_days.is_month_end].max().to_period("M")


def in_months(x, first, last):
    p = x.index.to_period("M")
    return x[(p >= first) & (p <= last)]


def night(x):
    return x[(x.index.hour >= NIGHT[0]) & (x.index.hour < NIGHT[1])]


def by_hour(x):
    return x.groupby(x.index.hour).mean()


def intensity(gen, case=0):
    """tCO2 per MWh for each hour of generation data."""
    total = gen[FUELS].sum(axis=1)
    emissions = sum(gen[f].fillna(0) * EF[f][case] for f in FUELS)
    return (emissions / total).where(total > 5000)


def rolling_12m_mean(x):
    x = x.dropna()
    p = x.index.to_period("M")
    s, n = x.groupby(p).sum(), x.groupby(p).size()
    idx = pd.period_range(s.index.min(), s.index.max(), freq="M")
    s, n = s.reindex(idx, fill_value=0), n.reindex(idx, fill_value=0)
    return s.rolling(12).sum() / n.rolling(12).sum()


def dc_by_month(tnb, months):
    """Average data-centre load per month (MW), from TNB/PETRA point figures.

    Figures are read as end-of-month values and joined with straight lines; a month's average is the
    mean of its start and end values. Up to DC_MAX_GAP_MONTHS before the first or after the last
    figure, the nearest slope is extended and the month is listed as estimated."""
    s = tnb.copy()
    s.index = s.index.to_period("M")
    s = s[~s.index.duplicated(keep="last")]
    first, last = s.index[0], s.index[-1]
    span = pd.period_range(min(first, months.min() - 1), max(last, months.max()), freq="M")
    ends = s.reindex(span).interpolate(limit_area="inside")
    if len(s) >= 2:
        k_first = (s.iloc[1] - s.iloc[0]) / (s.index[1] - first).n
        k_last = (s.iloc[-1] - s.iloc[-2]) / (last - s.index[-2]).n
        for m in span:
            before, after = (first - m).n, (m - last).n
            if 0 < before <= DC_MAX_GAP_MONTHS:
                ends[m] = s.iloc[0] - k_first * before
            elif 0 < after <= DC_MAX_GAP_MONTHS:
                ends[m] = s.iloc[-1] + k_last * after
    average = (ends + ends.shift(1)) / 2
    estimated = [m for m in months if m - 1 < first or m > last]
    return average.reindex(months), estimated


def dc_load_factor(tnb, energy):
    """Ratio of average load implied by TNB's data-centre energy totals to the TNB load figures
    over the same months. TNB's 'actual load' sits above the average, so this scales it down."""
    ratios = []
    for row in energy.itertuples():
        months = pd.period_range(row.start, row.end, freq="M")
        hours = ((row.end - row.start).days + 1) * 24
        series, _ = dc_by_month(tnb, months)
        if series.notna().all():
            ratios.append(row.dc_energy_gwh * 1000 / hours / series.mean())
    return (round(sum(ratios) / len(ratios), 2) if ratios else 1.0), [round(r, 3) for r in ratios]


def compute(h, tnb, energy):
    end = last_complete_month(h)
    h = h[h.index.to_period("M") <= end]
    t12, p12 = (end - 11, end), (end - 23, end - 12)
    months_t12 = pd.period_range(t12[0], t12[1], freq="M")
    months_p12 = pd.period_range(p12[0], p12[1], freq="M")
    demand, gen = h["demand"], h[FUELS]

    night_demand = night(demand)
    nd_t12, nd_p12 = in_months(night_demand, *t12).mean(), in_months(night_demand, *p12).mean()
    r12 = rolling_12m_mean(night_demand)
    yearly_change = (r12 - r12.shift(12)).dropna()
    rank = int((yearly_change > yearly_change[end]).sum()) + 1

    prof_t12 = by_hour(in_months(demand, *t12))
    prof_base = by_hour(demand[demand.index.year == BASE_YEAR])

    factor, ratios = dc_load_factor(tnb, energy)
    dc, estimated = dc_by_month(tnb, months_p12.append(months_t12))
    if dc.notna().all():
        dc_t12, dc_p12 = factor * dc[months_t12].mean(), factor * dc[months_p12].mean()
        share = (dc_t12 - dc_p12) / (nd_t12 - nd_p12) if nd_t12 > nd_p12 else None
    else:
        dc_t12 = dc_p12 = share = None

    mix_t12 = in_months(night(gen), *t12).mean()
    mix_p12 = in_months(night(gen), *p12).mean()
    gen_t12 = in_months(gen, *t12)
    int_all = {c: float(intensity(gen_t12, i).mean()) for i, c in enumerate(CASES)}
    int_night = {c: float(intensity(night(gen_t12), i).mean()) for i, c in enumerate(CASES)}

    d = demand.dropna()
    per_day = d.groupby(d.index.normalize())
    lows = per_day.min()[per_day.size() >= 22]

    def r(x):
        return None if x is None else int(round(float(x)))

    m = {
        "data_through": str(end.to_timestamp(how="end").date()),
        "window_12m": [str(t12[0]), str(t12[1])],
        "previous_12m": [str(p12[0]), str(p12[1])],
        "quietest_hour_12m": {"hour": int(prof_t12.idxmin()), "mw": r(prof_t12.min())},
        "busiest_hour_base_year": {"year": BASE_YEAR, "hour": int(prof_base.idxmax()), "mw": r(prof_base.max())},
        "night_demand_mw": {"12m": r(nd_t12), "previous_12m": r(nd_p12), "change": r(nd_t12 - nd_p12)},
        "night_demand_change_rank": rank,
        "night_demand_change_ranked_since": str(yearly_change.index.min()),
        "record_daily_low": {"date": str(lows.idxmax().date()), "mw": r(lows.max())},
        "coal_record_hour": {"datetime": str(gen["coal"].idxmax()), "mw": r(gen["coal"].max())},
        "data_centres": {
            "avg_load_12m_mw": r(dc_t12),
            "avg_load_previous_12m_mw": r(dc_p12),
            "change_mw": None if dc_t12 is None else r(dc_t12 - dc_p12),
            "share_of_night_demand_change": None if share is None else round(float(share), 3),
            "estimated_months": [str(x) for x in estimated],
            "load_factor": factor,
            "load_factor_by_energy_period": ratios,
            "latest_disclosure": {"date": str(tnb.index[-1].date()), "mw": r(tnb.iloc[-1])},
        },
        "night_supply_mw": {
            "12m": {f: r(mix_t12[f]) for f in FUELS},
            "previous_12m": {f: r(mix_p12[f]) for f in FUELS},
            "change": {f: r(mix_t12[f] - mix_p12[f]) for f in FUELS},
        },
        "night_coal_share_12m": round(float(mix_t12["coal"] / mix_t12.sum()), 3),
        "intensity_tco2_per_mwh_12m": {"all_hours": {c: round(v, 3) for c, v in int_all.items()},
                                       "night": {c: round(v, 3) for c, v in int_night.items()}},
        "dc_emissions_mtco2_per_year_at_latest_load": {
            c: round(float(tnb.iloc[-1]) * factor * 8760 * v / 1e6, 1) for c, v in int_all.items()},
        "coal_retiring_2029_2031_mw": sum(mw for mw, _ in COAL_RETIRING.values()),
    }
    return m, h, prof_base, prof_t12


def setup():
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 12,
        "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "axes.edgecolor": GRID, "axes.grid": True, "axes.grid.axis": "y", "axes.axisbelow": True,
        "grid.color": GRID, "grid.linewidth": 0.9,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": MUTED,
        "xtick.major.size": 0, "ytick.major.size": 0, "xtick.major.pad": 8, "ytick.major.pad": 6,
    })


def frame(title, subtitle):
    fig, ax = plt.subplots(figsize=(10, 5.8))
    fig.subplots_adjust(left=0.07, right=0.84, top=0.80, bottom=0.11)
    fig.text(0.07, 0.925, title, fontsize=21, fontweight="bold", color=INK)
    fig.text(0.07, 0.868, subtitle, fontsize=12.5, color=MUTED)
    fig.text(0.07, 0.025, "Data: GSO Malaysia", fontsize=9.5, color=MUTED)
    return fig, ax


def hour_axis(ax, top):
    ax.axvspan(-0.5, NIGHT[1] - 0.5, color=NIGHT_BAND, lw=0, zorder=0)
    ax.text((NIGHT[1] - 1) / 2, top, "Night", ha="center", va="top", fontsize=10.5, color=MUTED)
    ax.set_xlim(-0.5, 23.5)
    ticks = list(range(0, 24, 3))
    ax.set_xticks(ticks)
    ax.set_xticklabels([clock(t) for t in ticks])


def end_label(ax, y, text, colour, bold=False):
    ax.text(23.8, y, text, color=colour, fontsize=12, va="center", fontweight="bold" if bold else "normal",
            clip_on=False)


def save(fig, name):
    fig.savefig(CHARTS / name, dpi=200, metadata={"Software": None})
    plt.close(fig)


def chart_load_curve(m, prof_base, prof_t12):
    fig, ax = frame("Malaysia's grid no longer sleeps", "Average demand by hour of day, Peninsular Malaysia (GW)")
    base, now = prof_base / 1000, prof_t12 / 1000
    lo, hi = int(min(base.min(), now.min())) - 1, int(max(base.max(), now.max())) + 2
    ax.set_ylim(lo, hi)
    hour_axis(ax, hi - 0.15)
    ax.plot(base.index, base.values, color=OLD, lw=2.6, solid_capstyle="round")
    ax.plot(now.index, now.values, color=ACCENT, lw=3.2, solid_capstyle="round")
    q, b = m["quietest_hour_12m"], m["busiest_hour_base_year"]
    ax.hlines(b["mw"] / 1000, -0.5, 23.5, colors=INK, linestyles=(0, (1.5, 3)), lw=1.1, zorder=1)
    ax.scatter([q["hour"]], [q["mw"] / 1000], s=80, color=ACCENT, zorder=5, edgecolor=BG, linewidth=1.8)
    ax.scatter([b["hour"]], [b["mw"] / 1000], s=70, color=OLD, zorder=5, edgecolor=BG, linewidth=1.8)
    ax.annotate(f"Quietest hour now\n{q['mw'] / 1000:.1f} GW at {clock(q['hour'])}", (q["hour"], q["mw"] / 1000),
                xytext=(q["hour"] - 0.3, q["mw"] / 1000 - 0.6), fontsize=11.5, color=ACCENT, va="top", ha="right",
                fontweight="bold")
    ax.annotate(f"Busiest hour in {b['year']}\n{b['mw'] / 1000:.1f} GW at {clock(b['hour'])}",
                (b["hour"], b["mw"] / 1000), xytext=(b["hour"] - 0.4, b["mw"] / 1000 - 1.35), fontsize=11.5,
                color=MUTED, va="top", ha="center")
    end_label(ax, now.iloc[-1], "Last 12 months", ACCENT, bold=True)
    end_label(ax, base.iloc[-1], str(b["year"]), MUTED)
    save(fig, "load_curve.png")


def chart_night_mix(h, end):
    ng = night(h[FUELS])
    mn = ng.groupby(ng.index.to_period("M")).mean()
    mn = mn[mn.index >= pd.Period(f"{BASE_YEAR}-01", "M")]
    x = mn.index.to_timestamp()
    order = ["coal", "gas", "hydro", "oil", "cogen"]
    fig, ax = frame("After dark, coal and gas carry the grid", "Average supply by fuel, midnight to 6 am (GW)")
    ax.stackplot(x, *[mn[f] / 1000 for f in order], colors=[COLOURS[f] for f in order], lw=0)
    tail = mn.tail(6).mean() / 1000
    ax.set_xlim(x[0], x[-1])
    ax.set_ylim(0, (mn[order].sum(axis=1).max() / 1000) * 1.12)
    edge = x[-1] + pd.Timedelta(days=45)
    ax.text(edge, tail["coal"] / 2, "Coal", color=COLOURS["coal"], fontsize=12, va="center", fontweight="bold")
    ax.text(edge, tail["coal"] + tail["gas"] / 2, "Gas", color=COLOURS["gas"], fontsize=12, va="center",
            fontweight="bold")
    ax.text(edge, tail["coal"] + tail["gas"] + tail[["hydro", "oil", "cogen"]].sum() / 2 + 0.35,
            "Hydro, other", color=COLOURS["hydro"], fontsize=11, va="center")
    save(fig, "night_supply_by_fuel.png")


def chart_intensity(h, end):
    last = in_months(h, end - 11, end)
    p = by_hour(intensity(last)) * 1000
    fig, ax = frame("Night power is the dirtiest", "Grid carbon intensity by hour of day, last 12 months (gCO2 per kWh)")
    lo, hi = (p.min() - 20) // 25 * 25, (p.max() + 45) // 25 * 25
    ax.set_ylim(lo, hi)
    hour_axis(ax, hi - 3)
    ax.plot(p.index, p.values, color=ACCENT, lw=3.2, solid_capstyle="round")
    for hour, va, dy, word in [(p.idxmax(), "bottom", 6, "Highest"), (p.idxmin(), "top", -6, "Lowest")]:
        ax.scatter([hour], [p[hour]], s=70, color=ACCENT, zorder=5, edgecolor=BG, linewidth=1.8)
        ax.text(hour, p[hour] + dy, f"{word}: {p[hour]:.0f} at {clock(hour)}", ha="center", va=va, fontsize=11.5,
                color=ACCENT if word == "Highest" else MUTED, fontweight="bold" if word == "Highest" else "normal")
    save(fig, "hourly_intensity.png")


def main():
    CHARTS.mkdir(parents=True, exist_ok=True)
    h, tnb, energy = load()
    m, h, prof_base, prof_t12 = compute(h, tnb, energy)
    end = pd.Period(m["window_12m"][1], "M")
    setup()
    chart_load_curve(m, prof_base, prof_t12)
    chart_night_mix(h, end)
    chart_intensity(h, end)
    (OUT / "metrics.json").write_text(json.dumps(m, indent=2) + "\n")
    return m


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
