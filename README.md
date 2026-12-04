# Solar and battery sizing for a home under load-shedding (Rawalpindi, Pakistan)

**Status: work in progress.** The model, the solar data, the charts and a test on IESCO's real outage schedules are done. The household inputs in `inputs.json` are still **example values**; they will be replaced with real bills, a measured outage log and current local prices (see To do).

## Question
For one home in Rawalpindi with scheduled load-shedding: which panel and battery sizes keep the power on during outages, what do they save on the electricity bill, and how long do they take to pay back?

## Data
- **Solar:** hourly output of 1 kWp for 2019–2023 at 33.6 N, 73.05 E from PVGIS (European Commission, Joint Research Centre), ERA5 database, 14% system loss. Yearly yield per kWp: 2019 1,317 · 2020 1,348 · 2021 1,394 · 2022 1,358 · 2023 1,360 kWh. Files: `data/pvgis_rawalpindi_<year>_1kwp.json`. Source: PVGIS © European Union.
- **Household load:** 12 monthly bills (kWh), spread over each day with a daily load shape.
- **Outages:** the hours of the day the grid is off. For the feeder test: IESCO's published schedule for Rawalpindi City & Cantt (Nov 2026, 352 feeders), `data/iesco/`, from iesco.com.pk/load-shedding.
- **Prices:** tariff, export rate, panel and battery cost per kW / kWh.

## Method
Hour-by-hour simulation over each weather year (8,760 hours; 8,784 in 2020). PVGIS times are UTC and are shifted to Pakistan time (UTC+5). Each hour:
1. Solar goes to the house first.
2. Surplus solar charges the battery (usable capacity and round-trip efficiency applied).
3. The battery covers what solar can't.
4. The rest comes from the grid if it is on, and is unserved if it is off (also capped by the inverter rating).

The battery starts empty. `battery_reserve_fraction` sets how much of the battery is kept for outages while the grid is on: 0 (the default) uses it whenever solar falls short, which cuts the bill most; 1 keeps it for outages only, like a backup reserve on a hybrid inverter. `grid_charge_kw` lets the grid charge the battery, UPS-style, up to that reserve and never beyond it, so the battery is never filled from the grid only to be emptied while the grid is on; `grid_charge_hours` limits this to set hours, like the charging time slots of a hybrid inverter (0 kW, the default, turns it off). The bill without solar counts only grid-on hours, since outage hours go dark either way.

## Run
```bash
python3 simulate.py   # writes results/sizing.csv and results/spread.csv
python3 charts.py     # writes results/coverage.svg and results/monthly_pv.svg
python3 feeders.py    # test on IESCO's real outage schedules: results/feeders.csv, results/feeders_summary.csv
```
Python 3 standard library only, no packages to install.

- `results/sizing.csv`: one row per weather year × panel size × battery size: outage load covered, kWh bought and exported, yearly bill, saving, cost, payback.
- `results/spread.csv`: per size, the worst and best of the five years.

## First results (example inputs only)

![Outage load covered vs battery size](results/coverage.svg)

![Monthly solar output per kWp](results/monthly_pv.svg)

| Panels | Battery | Outage load covered (worst–best year) | Payback (years) |
|---|---|---|---|
| 3 kW | none | 50.5–51.0% | 2.8–2.9 |
| 3 kW | 5 kWh | 72.2–73.4% | 3.6–3.7 |
| 3 kW | 7.5 kWh | 92.2–95.8% | 4.4–4.5 |
| 5 kW | 7.5 kWh | 97.9–99.4% | 4.4–4.5 |

- The weather year changes the answer very little (payback within ~0.2 years across 2019–2023).
- With the battery used whenever solar falls short (table above), coverage stops rising after about 7.5 kWh, because the battery is often already drained when an evening outage starts.
- **How the battery is used matters more than its size.** Kept for outages only (`battery_reserve_fraction` = 1), 3 kW + 2.5 kWh covers 98–99% of outage load with a 4.6–4.8 year payback; the trade-off is a smaller bill saving, since the battery no longer shifts solar into the evening.
- Solar output drops in July–August (monsoon cloud).
- The example prices are low: they cover panels only, not installation or the inverter. A first test with installed-system prices from local dealer quotes (late 2026) roughly doubled the payback, to 7–9 years. The system price moves the answer far more than the weather does, which is why real local prices are the next step.

## Test on real outage schedules (IESCO, Nov 2026)
`feeders.py` runs four set-ups on every one of the 352 feeders in IESCO's Rawalpindi City & Cantt schedule, at 2, 4 and 6 hours of load-shedding a day. It uses the 2019 weather (the lowest solar year), a tariff of Rs 46/kWh (IESCO 301–400 unit slab, SRO 279(I)/2026, plus adjustments and 18% GST), an export rate of Rs 10/kWh (net billing since Feb 2026) and dealer prices from late 2026 (installed system ~Rs 110k per kW of panels, LiFePO4 ~Rs 55k per kWh). A UPS without solar is assumed to cost 2.5 kWh of battery plus Rs 60k (not sourced). The household load is still the example.

Median over the feeders, 2 hours a day:

| Set-up | Outage load covered (worst / median feeder) | Saving vs. no UPS | Saving vs. a UPS | Payback of the extra cost over a UPS |
|---|---|---|---|---|
| UPS only, 2.5 kWh, grid charging | 99.9% / 100% | −Rs 11,519 (costs money to run) | – | – |
| 3 kW solar, no battery | 12.3% / 49.7% | Rs 82,565 | Rs 96,361 | 1.4 years |
| 3 kW + 2.5 kWh kept for outages, grid charging at night | 99.9% / 100% | Rs 75,808 | Rs 88,872 | 3.0 years |
| 3 kW + 5 kWh used whenever needed | 58.4% / 73.2% | Rs 125,496 | Rs 139,368 | 2.9 years |

At 4 and 6 hours a day the coverage results hold. Savings against "no UPS" shrink as outages get longer, because keeping the lights on during more hours costs electricity that the dark home never bought; against a UPS, the solar savings stay about the same (battery kept for outages) or grow (battery used whenever needed). Full table: `results/feeders_summary.csv`.

What the real schedules show:
- **IESCO cuts power in one-hour blocks spread over the day,** so a small battery kept for outages and topped up from the grid covers them on every feeder. The example's two-hour evening block is harsher than the real schedule.
- **Which baseline you compare with changes the story.** Against a home that already has a UPS, adding 3 kW of solar pays back its extra cost in about 3 years at every load-shedding level tested.
- **Grid charging needs a time slot.** Allowed at all hours, the grid refills the battery overnight and next day's solar gets exported at Rs 10 instead of stored: with example inputs (3 kW + 5 kWh, reserve 1) this cost ~Rs 22,000–23,000 a year compared with charging only from 17:00 to 20:00.

## Limits
- Example household inputs (see Status).
- One flat tariff rate; real bills use slabs and a fixed charge per kW of sanctioned load.
- One daily load shape all year; the same outage hours every day.
- **Solar without a battery is assumed to run during outages.** That needs a hybrid inverter with backup output; an ordinary on-grid inverter switches off when the grid goes down, so its outage coverage is zero.
- Grid charging follows fixed hours; no forecasting of outages or solar.
- The battery follows one fixed rule all year; no limit on charge or discharge rate.
- Modelled weather (ERA5), not measured on the roof; no shading, dust, panel degradation or battery ageing.

## To do
- Real inputs: 12 months of bills, a two-week outage log, current tariff and export rate, two local price quotes.
- Tariff slabs and the fixed charge per kW of sanctioned load.
- Separate cost lines for panels, inverter, battery and installation.
- A short written report.

## Authorship
By Haseeb Ur Rehman. The code (model, grid charging, feeder test) was written with the help of an AI coding assistant.

## Licence
Code: MIT, Haseeb Ur Rehman, 2026. Solar data: PVGIS © European Union, reused with attribution.
