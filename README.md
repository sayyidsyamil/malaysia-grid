<!-- results:start (written by src/report.py on each run; edit the template there) -->
# Malaysia's grid no longer sleeps

Peninsular Malaysia, 12 months to November 2026. Refreshed every month from Grid System Operator data.

- **15.6 GW** in the quietest hour of the day (7 am). In 2017, the busiest hour averaged 15.5 GW (3 pm).
- **+1.3 GW** overnight demand (midnight to 6 am) versus the previous 12 months, the largest 12-month rise in GSO data.
- **42%** of that rise is data centres: their average load grew 0.5 GW (TNB figures).
- **59%** of night power comes from coal. The extra came mainly from gas: +1.4 GW (coal +0.1 GW).
- **5.6 GW** of coal capacity retires between 2029 and 2031.

![Average demand by hour of day](out/charts/load_curve.png)

![Average supply by fuel, midnight to 6 am](out/charts/night_supply_by_fuel.png)

![Grid carbon intensity by hour of day](out/charts/hourly_intensity.png)

Data through 30 Nov 2026. Data-centre load for Dec 2024, Sep 2026, Oct 2026 and Nov 2026 is estimated from the nearest TNB figures. Method, sources and caveats below.
<!-- results:end -->

## What this is

An open tracker of when Peninsular Malaysia uses power and what generates it. It reads the Grid System Operator's public 10-minute data (September 2016 onwards), keeps an hourly copy in `data/hourly/`, and refreshes the numbers and charts above every month. Nothing needs a person, except adding new data-centre figures when TNB publishes them.

## Method

- **Night**: 00:00 to 05:59, Malaysia time.
- **12 months**: the 12 calendar months up to the last complete month, compared with the 12 months before.
- **Quietest and busiest hour**: the hour of day with the lowest or highest average demand over the period. 2017 is the first full year of GSO data.
- **Largest 12-month rise**: compared with every 12-month window in the data. The first comparison ends in August 2018.
- **Data-centre share**: the change in data centres' average load divided by the change in average night demand, same 12-month windows. Data-centre load runs nearly flat around the clock, so its growth shows up at night in full. TNB's "actual load" figures are joined with straight lines, then scaled to TNB's own data-centre energy totals (1.9 TWh in the first half of 2025, 4.0 TWh in the first half of 2026). Those totals put the average at about 88% of the reported load. Up to 6 months before the first or after the last figure, the nearest slope is extended and the month is listed as estimated. Further out, the share is not shown.
- **Carbon intensity**: each hour's generation by fuel times the emission factors below. `out/metrics.json` also has the low and high cases.

| Fuel | tCO2 per MWh: central (low to high) | Basis |
|---|---|---|
| Coal | 0.90 (0.82 to 0.98) | IPCC 2006 fuel factor, net efficiency 35 to 42% |
| Gas | 0.42 (0.37 to 0.50) | IPCC 2006 fuel factor, net efficiency 40 to 55% |
| Cogeneration | 0.45 (0.40 to 0.55) | Gas-fired, electricity share |
| Oil | 0.75 (0.70 to 0.80) | Diesel, net efficiency 33 to 38% |
| Hydro, solar | 0 | No direct emissions |

## Data

| What | Source |
|---|---|
| System demand and generation by fuel (coal, gas, cogeneration, oil, hydro, solar), 10-minute, MW | Grid System Operator (GSO), [gso.org.my](https://www.gso.org.my). Chart endpoints `SystemData/SystemDemand.aspx/GetChartDataSource` and `SystemData/CurrentGen.aspx/GetChartDataSource`, POST `{"Fromdate": "dd/mm/yyyy", "Todate": "dd/mm/yyyy"}` |
| Data-centre actual load, MW | `data/tnb_dc_load.csv`: one row per figure, with its source (TNB analyst briefings, PETRA reply to Parliament) |
| Data-centre energy use, GWh | `data/tnb_dc_energy.csv`: TNB analyst briefing 2QFY2026 |
| Coal retirements, 2029 to 2031 | Kapar Energy Ventures coal units 3 to 6, 1,474 MW (Jul 2029); TNB Janamanjung units 1 to 3, 2,070 MW (Aug 2030); Tanjung Bin units 1 to 3, 2,100 MW (Sep 2031). Energy Commission, Peninsular Malaysia Generation Development Plan 2020, Tables 1 and 2; The Edge, 20 Jul 2026, citing GSO |

`data/hourly/YYYY.csv` holds hourly means of the 10-minute readings, in MW, labelled by the start of the hour (Malaysia time). Columns: demand, coal, gas, cogen, oil, hydro, solar. Totals below 5,000 MW are treated as gaps, and an hour needs at least 3 of its 6 readings. Over the record, generation and demand agree within 2% in 99.9% of hours.

## Caveats

- **Grid view only.** GSO covers transmission-connected plants. Rooftop solar sits behind the meter, so it shows up as lower midday demand, not as solar supply. That is why night is compared with past nights, not with midday.
- **Data-centre figures.** TNB publishes data-centre load a few times a year. Its "actual load" runs above the average, so it is scaled to TNB's energy totals (factor in `out/metrics.json`). Months between or beyond figures are estimates.
- **Weather.** Hot years raise night demand through air conditioning. The 12-month comparison does not adjust for it.
- **Emission factors** are fleet averages, not plant by plant, so the level of carbon intensity is approximate. The pattern across the day holds under the low and high cases.
- **Peninsular Malaysia only.** Sabah and Sarawak run separate grids.

## Run it

Needs Python 3.9 or newer.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py
```

`run.py` downloads missing or recent months from GSO, rebuilds `out/metrics.json` and the charts, and rewrites the results block at the top of this file. With `--no-fetch` it uses the committed hourly data only. GSO may not answer requests from outside Malaysia; `--no-fetch` still reproduces every number here.

## Monthly schedule (macOS)

```sh
scheduler/install.sh     # checks daily at 09:00 and at login
scheduler/uninstall.sh   # removes it
```

The check does nothing until a new month is complete. Then it updates everything, commits, and pushes if a remote is set. Log: `~/Library/Logs/malaysia-grid.log`. A notification appears if a run fails. Keep the folder outside Documents, Desktop and Downloads: macOS does not let background jobs read those.

## Adding a data-centre figure

When TNB (quarterly results) or the government publishes a new data-centre load figure, add one line to `data/tnb_dc_load.csv`:

```csv
date,dc_actual_load_mw,source
2026-09-30,<MW>,<where it was published>
```

New half-year energy totals go in `data/tnb_dc_energy.csv` the same way. The next run uses them.

## Licence

Code: MIT. Data: Grid System Operator, Malaysia; the hourly files are derived from its public data.
