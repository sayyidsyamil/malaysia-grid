"""Rewrite the results block at the top of README.md from out/metrics.json."""
import json
import pathlib

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
START = "<!-- results:start (written by src/report.py on each run; edit the template there) -->"
END = "<!-- results:end -->"


def clock(hour):
    return f"{hour % 12 or 12} {'am' if hour < 12 else 'pm'}"


def gw(mw, sign=False):
    return f"{mw / 1000:+.1f} GW" if sign else f"{mw / 1000:.1f} GW"


def small(mw):
    return f"{mw:+,} MW" if abs(mw) < 100 else gw(mw, sign=True)


def month_list(periods):
    names = [pd.Period(p, "M").strftime("%b %Y") for p in periods]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def block(m):
    end = pd.Timestamp(m["data_through"])
    q, b = m["quietest_hour_12m"], m["busiest_hour_base_year"]
    nd, dc = m["night_demand_mw"], m["data_centres"]
    change = m["night_supply_mw"]["change"]
    lines = [
        START,
        "# Malaysia's grid no longer sleeps",
        "",
        f"Peninsular Malaysia, 12 months to {end:%B %Y}. Refreshed every month from Grid System Operator data.",
        "",
        f"- **{gw(q['mw'])}** in the quietest hour of the day ({clock(q['hour'])}). "
        f"In {b['year']}, the busiest hour averaged {gw(b['mw'])} ({clock(b['hour'])}).",
    ]
    rise = nd["change"] > 0
    text = (f"- **{gw(nd['change'], sign=True)}** overnight demand (midnight to 6 am) "
            f"versus the previous 12 months")
    if rise and m["night_demand_change_rank"] == 1:
        text += ", the largest 12-month rise in GSO data"
    lines.append(text + ".")
    if dc["share_of_night_demand_change"] is not None:
        lines.append(f"- **{dc['share_of_night_demand_change']:.0%}** of that rise is data centres: "
                     f"their average load grew {gw(dc['change_mw'])} (TNB figures).")
    elif rise:
        lines.append("- Data-centre share: paused until a newer TNB figure is added (see below).")
    lead = max((f for f in change if f != "solar"), key=lambda f: change[f])
    other = "gas" if lead == "coal" else "coal"
    coal_share = f"- **{m['night_coal_share_12m']:.0%}** of night power comes from coal."
    if rise:
        coal_share += (f" The extra came mainly from {lead}: {gw(change[lead], sign=True)} "
                       f"({other} {small(change[other])}).")
    lines.append(coal_share)
    lines.append(f"- **{gw(m['coal_retiring_2029_2031_mw'])}** of coal capacity retires between 2029 and 2031.")
    lines += [
        "",
        "![Average demand by hour of day](out/charts/load_curve.png)",
        "",
        "![Average supply by fuel, midnight to 6 am](out/charts/night_supply_by_fuel.png)",
        "",
        "![Grid carbon intensity by hour of day](out/charts/hourly_intensity.png)",
        "",
    ]
    note = f"Data through {end.day} {end:%b %Y}."
    if dc["estimated_months"]:
        note += f" Data-centre load for {month_list(dc['estimated_months'])} is estimated from the nearest TNB figures."
    lines += [note + " Method, sources and caveats below.", END]
    return "\n".join(lines)


def main(m=None):
    m = m or json.loads((ROOT / "out" / "metrics.json").read_text())
    new = block(m)
    text = README.read_text() if README.exists() else ""
    if START in text and END in text:
        head, rest = text.split(START, 1)
        text = head + new + rest.split(END, 1)[1]
    else:
        text = new + "\n\n" + text
    README.write_text(text)
    return new


if __name__ == "__main__":
    print(main())
