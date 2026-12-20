# Solar and battery sizing for a home under load-shedding (Rawalpindi, Pakistan)

**Status: work in progress.** The model, the solar data, the charts, a test on IESCO's real outage schedules and a written report ([REPORT.md](REPORT.md)) are done. The household inputs in `inputs.json` are still **example values**; they will be replaced with real bills, a measured outage log and current local prices (see To do).

**Since 20 Dec 2026** the feeder test and the feeder study also run on 33 measured homes from Lahore instead of the example home: see [Real homes](#real-homes-20-dec-2026-the-example-home-against-33-measured-homes). Several results of the example home do not hold there.

## Question
For one home in Rawalpindi with scheduled load-shedding: which panel and battery sizes keep the power on during outages, what do they save on the electricity bill, and how long do they take to pay back?

## Data
- **Solar:** hourly output of 1 kWp for 2019–2023 at 33.6 N, 73.05 E from PVGIS (European Commission, Joint Research Centre), ERA5 database, 14% system loss, panels **tilted 30° facing south** (free-standing mounting, as on a flat concrete roof). Yearly yield per kWp: 2019 1,518 · 2020 1,568 · 2021 1,646 · 2022 1,594 · 2023 1,592 kWh. Files: `data/pvgis_rawalpindi_<year>_1kwp.json` (downloaded 8 Dec 2026). The first version used flat panels (0° tilt), which give 13–15% less (1,317–1,394 kWh); those files are kept in `data/pvgis_flat_0deg/` for comparison. Source: PVGIS © European Union.
- **Household load:** 12 monthly bills (kWh), spread over each day with a daily load shape. `bills_are` (optional) says what those units mean: "demand" (default) is everything the home would use, outage hours included; "grid_on_purchases" is what a bill really shows for a home without backup (use in grid-on hours only), and demand is then scaled up so that the home without solar buys exactly the billed units. With the example inputs and the 4-hour schedule, reading the bills as purchases raises demand by about 20% and the 3 kW + 5 kWh saving by about 11%.
- **Measured homes (since 20 Dec 2026):** [PRECON](https://doi.org/10.1145/3307772.3328317) (Nadeem & Arshad, 2019): 42 homes in Lahore, the whole-home meter read once a minute from 1 June 2018 to 31 May 2019, CC0 on [Open Data Pakistan](https://opendata.com.pk/dataset/precon-pakistan-residential-electricity-consumption-dataset). `data/precon_hourly.csv` holds one year of hourly use for the 33 homes kept; `results/real_homes_data.csv` says why each of the others was left out.
- **Outages:** the hours of the day the grid is off. For the feeder test: IESCO's published schedule for Rawalpindi City & Cantt (Nov 2026, 352 feeders), `data/iesco/`, from iesco.com.pk/load-shedding.
- **Prices:** tariff, export rate, panel and battery cost per kW / kWh. Net metering vs net billing: Prosumer Regulations 2026 (NEPRA, in force 9 Feb 2026), as reported by Dawn and Profit, 10 Feb 2026.
- **Tariff:** a flat rate (default), or IESCO's residential tariff A-1 from S.R.O. 279(I)/2026 (iesco.com.pk/tariff-guide): slab rates, fixed charges, time-of-use rates and peak hours (peak hours from a 2025 NEPRA decision: Dec–Feb 17–21 h, Mar–May 18–22 h, Jun–Aug 19–23 h, Sep–Nov 18–22 h).

## Method
Hour-by-hour simulation over each weather year (8,760 hours; 8,784 in 2020). PVGIS times are UTC and are shifted to Pakistan time (UTC+5). Each hour:
1. Solar goes to the house first.
2. Surplus solar charges the battery (usable capacity and round-trip efficiency applied).
3. The battery covers what solar can't.
4. The rest comes from the grid if it is on, and is unserved if it is off (also capped by the inverter rating).

The battery starts empty. `battery_reserve_fraction` sets how much of the battery is kept for outages while the grid is on: 0 (the default) uses it whenever solar falls short, which cuts the bill most; 1 keeps it for outages only, like a backup reserve on a hybrid inverter. `grid_charge_kw` lets the grid charge the battery, UPS-style, up to that reserve and never beyond it, so the battery is never filled from the grid only to be emptied while the grid is on; `grid_charge_hours` limits this to set hours, like the charging time slots of a hybrid inverter (0 kW, the default, turns it off). The bill without solar counts only grid-on hours, since outage hours go dark either way.

**Bill.** `tariff_mode` "flat" multiplies yearly grid units by one rate. "iesco_a1" bills each month's grid imports, in whole units as the meter counts them, as IESCO does:
- **Under 5 kW sanctioned load:** all units at the rate of the slab reached (IESCO: "only protected residential consumers will be given the benefits of one previous slab"), plus a fixed charge per kW of sanctioned load for that slab (Rs 275–675).
- **Protected** (this month and the 6 before it at or under 200 units) gets one previous slab at Rs 10.54 / 13.01. Off by default (`protected_allowed`), because no source confirms whether homes with net billing can be protected.
- **5 kW and above:** time-of-use (Rs 46.85 peak, 34.53 off-peak), fixed charge Rs 675 per kW on half the sanctioned load or the month's maximum demand, whichever is higher.
- Then per-kWh adjustments (fuel and quarterly, `adjustments_pkr_per_kwh`) and 18% GST. Exports are credited each month at the net-billing rate.
- `metering` (optional): "net_billing" (default, the rule for new users since 9 Feb 2026) or "net_metering" (the old rule, kept by homes with an older contract until it ends): exported units cancel imported units of the same month, and only the excess earns `net_metering_excess_pkr_per_kwh`.
- `results/sizing.csv` flags sizes with more panels than the sanctioned load, which net billing does not allow.

## Run
```bash
python3 simulate.py   # writes results/sizing.csv and results/spread.csv
python3 charts.py     # writes results/coverage.svg and results/monthly_pv.svg
python3 feeders.py    # test on IESCO's real outage schedules: results/feeders.csv, results/feeders_summary.csv
python3 metering.py   # net metering (old rule) vs net billing (since Feb 2026): results/metering.csv
python3 economics.py  # 25-year NPV and discounted payback of the metering set-ups: results/npv.csv, results/npv_sensitivity.csv
python3 sensitivity.py  # one input changed at a time, 3 kW + 5 kWh: results/sensitivity.csv
python3 npv_setups.py   # 25-year NPV of the feeder-test set-ups, incl. the battery kept for outages: results/npv_feeder_setups.csv
python3 schedule_rule.py  # battery that follows the outage schedule; existing UPS kept with solar (about 1 min): results/schedule_rule*.csv
python3 feeder_study.py   # 100 homes on one feeder: batteries needed, shared vs own, recharge peak: results/feeder_study*.csv
python3 real_homes.py     # feeder test and feeder study on 33 measured homes (about 1.5 min): results/real_homes*.csv, results/feeder_study_real_homes*.csv
python3 real_homes_more.py  # the schedule-following battery and lifetime value on those homes, and 100 draws of the feeder (about 7 min): results/real_homes_schedule*.csv, results/real_homes_feeder*.csv
python3 -m unittest   # 38 checks: energy balance, solar timing, bills worked out by hand, NPV, input checks (incl. misspelt keys and unreadable files), bill reading, a published result, the schedule rule, the feeder model, and the data rules for the measured homes
```
Python 3 standard library only, no packages to install. `real_homes.py` reads the committed `data/precon_hourly.csv`; to rebuild it, download PRECON's four archives and `metadata.csv` from Open Data Pakistan (link under Data), unpack the `House*.csv` files into one folder with `metadata.csv`, and run `python3 real_homes.py --from-raw that_folder` (1 GB of files, about 2 minutes). The scripts run from any folder. `TEST_SCENARIOS.md` records a fresh-clone run and 28 input files, from a realistic home to common slips, and what each one does.

Your own home: copy `inputs.json` to e.g. `my_home.json`, put in your numbers, then
```bash
python3 simulate.py --inputs my_home.json --out results_my_home
python3 feeders.py --inputs my_home.json --feeder BANNI   # your feeder's name from the bill; prints, writes no files
```
With `--inputs`, `feeders.py` uses your file's tariff, sanctioned load, export rate and prices as they are (set `tariff_mode` to `iesco_a1` for the real IESCO bill); only the outage hours come from the schedule. Without it, the example load runs with the sourced A-1 tariff and dealer prices described below.
Every input is checked first, and a mistake is reported in plain words (e.g. "monthly_kwh: needs 12 numbers of at least 0"). `feeders.py` simulates each distinct schedule once (352 feeders share 22 schedules across the three levels), so the full run takes a few seconds.

- `results/sizing.csv`: one row per weather year × panel size × battery size: outage load covered, kWh bought and exported, yearly bill, saving, cost, payback, and how often the lights still go out (days with any unserved load, hours with unserved load).
- `results/spread.csv`: per size, the worst and best of the five years.

## First results (example inputs only)

![Outage load covered vs battery size](results/coverage.svg)

![Monthly solar output per kWp](results/monthly_pv.svg)

| Panels | Battery | Outage load covered (worst–best year) | Days with some outage load unserved (worst year) | Payback (years) |
|---|---|---|---|---|
| 3 kW | none | 51.9–52.8% | every day | 2.6–2.7 |
| 3 kW | 5 kWh | 72.3–73.6% | 199 | 3.4–3.5 |
| 3 kW | 7.5 kWh | 91.3–95.1% | 112 | 4.2–4.3 |
| 5 kW | 7.5 kWh | 97.6–99.0% | 50 | 4.2–4.4 (not allowed: above the example's 4 kW sanctioned load) |

The share of outage load covered hides how often the lights go out: 91–95% covered still means about one dark spell every three days.

- The weather year changes the answer very little (payback within 0.3 years across 2019–2023, usually 0.1–0.2).
- With the battery used whenever solar falls short (table above), coverage stops rising after about 7.5 kWh, because the battery is often already drained when an evening outage starts.
- **How the battery is used matters more than its size.** Kept for outages only (`battery_reserve_fraction` = 1), 3 kW + 2.5 kWh covers 98–99% of outage load with a 4.4–4.6 year payback; the trade-off is a smaller bill saving, since the battery no longer shifts solar into the evening.
- Solar output drops in July–August (monsoon cloud). The 30° tilt evens out the year: November–January give 57–77% more than flat panels, May–July 5–10% less.
- The example prices are low: they cover panels only, not installation or the inverter. A first test with installed hybrid-system prices from local dealer quotes (late 2026: ~Rs 165k per kW including the hybrid inverter, Rs 55k per kWh of battery) roughly doubled the payback, to about 6.5–8.5 years. The system price moves the answer far more than the weather does, which is why real local prices are the next step.

### Flat rate vs IESCO's real tariff (example home and prices, 2023 weather)
| Set-up | Flat Rs 50/kWh | A-1 slabs, 4 kW sanctioned | Same, protected allowed | A-1 time-of-use, 6 kW sanctioned |
|---|---|---|---|---|
| Yearly bill without solar | Rs 134,082 | Rs 132,695 | Rs 132,695 | Rs 157,271 |
| 3 kW, no battery: saving / payback | Rs 67,692 / 2.7 y | Rs 72,093 / 2.5 y | Rs 80,035 / 2.2 y | Rs 61,947 / 2.9 y |
| 3 kW + 5 kWh: saving / payback | Rs 118,315 / 3.4 y | Rs 111,413 / 3.6 y | Rs 125,934 / 3.2 y | Rs 116,148 / 3.5 y |
| 3 kW + 7.5 kWh: saving / payback | Rs 123,072 / 4.2 y | Rs 114,449 / 4.5 y | Rs 125,571 / 4.1 y | Rs 120,187 / 4.3 y |

- For this home a flat Rs 50 is a fair stand-in for the A-1 slabs: payback moves by 0.2–0.3 years (by up to 0.5 years if the home could be protected).
- **The fixed charge stays.** At 4 kW sanctioned load it is at least Rs 15,576 a year (Rs 275 per kW per month plus GST, more in higher slabs) whatever you import, so big batteries save a little less than a flat rate suggests.
- **Slabs reward cutting imports below a slab edge:** all units drop to the lower rate. 300 units in a month cost Rs 14,254 with 4 kW sanctioned load; 301 units cost Rs 15,726.
- **Protected status would be worth about Rs 8,000–15,000 a year** for the 3 kW set-ups above, if homes with net billing can get it (not confirmed).
- **A sanctioned load of 5 kW or more moves the home to time-of-use,** whose fixed charge raises the bill even without solar. Net billing allows panels up to the sanctioned load, so bigger systems can mean this tariff.

## Test on real outage schedules (IESCO, Nov 2026)
IESCO's sheet is a contingency plan, to be used "according to generation shortfall/frequency issue", and NEPRA calls IESCO's actual load-shedding negligible. So this is a **stress test**: what the set-ups do if the plan is applied every day. A base case needs a real outage log.

`feeders.py` runs four set-ups on every one of the 352 feeders in IESCO's Rawalpindi City & Cantt schedule, at 2, 4 and 6 hours of load-shedding a day. It uses the 2019 weather (the lowest solar year), IESCO's A-1 tariff for a home with 4 kW sanctioned load (slabs and fixed charges, Rs 2.5/kWh adjustments, 18% GST, not protected), an export rate of Rs 10/kWh (net billing since Feb 2026) and dealer prices from late 2026 (installed hybrid system ~Rs 165k per kW of panels, since every set-up must keep power on during outages; LiFePO4 ~Rs 55k per kWh). A UPS without solar is assumed to cost 2.5 kWh of battery plus Rs 60k (not sourced). The household load is still the example.

Median over the feeders, 2 hours a day:

| Set-up | Outage load covered (worst / median feeder) | Saving vs. no UPS | Saving vs. a UPS | Payback, bought instead of a new UPS | Payback, UPS already owned |
|---|---|---|---|---|---|
| UPS only, 2.5 kWh, grid charging | 99.9% / 100% | −Rs 15,123 (costs money to run) | – | – | – |
| 3 kW solar, no battery | 7.1% / 49.7% | Rs 98,084 | Rs 115,685 | 2.6 years | 4.3 years |
| 3 kW + 2.5 kWh kept for outages, grid charging at night | 99.9% / 100% | Rs 92,102 | Rs 108,810 | 4.0 years | 5.8 years |
| 3 kW + 5 kWh used whenever needed | 60.4% / 73.6% | Rs 139,476 | Rs 157,621 | 3.6 years | 4.9 years |

At 4 and 6 hours a day the coverage results hold. Savings against "no UPS" shrink as outages get longer, because keeping the lights on during more hours costs electricity that the dark home never bought; against a UPS, the solar savings stay about the same (battery kept for outages) or grow (battery used whenever needed). Full table: `results/feeders_summary.csv`.

What the real schedules show:
- **IESCO cuts power in one-hour blocks spread over the day,** so a small battery kept for outages and topped up from the grid covers them on every feeder. The example's two-hour evening block is harsher than the real schedule.
- **Which baseline you compare with changes the story.** Bought instead of a new UPS, the battery set-ups pay back their extra cost in 3.4–4.2 years at every load-shedding level tested (solar alone 2.2–2.6 years, but it keeps only part of the outage hours lit). If the home already owns a UPS, its cost is spent either way, so the whole solar price must pay back: 4.6–6.0 years for the battery set-ups, 3.6–4.3 for solar alone. Against a home with no backup at all, the same systems take 5–13 years, longest for the small backup battery at 6 hours a day.
- **Grid charging needs a time slot.** Allowed at all hours, the grid refills the battery overnight and next day's solar gets exported at Rs 10 instead of stored: with example inputs (3 kW + 5 kWh, reserve 1) this cost ~Rs 21,700–22,400 a year compared with charging only from 17:00 to 20:00.

## A battery that follows the schedule, an existing UPS with solar, and a feeder of 100 homes (8 Dec 2026)
Full write-up: [REPORT.md](REPORT.md), section 4. Earlier results are unchanged.

**Schedule-following battery** (`schedule_rule.py`): the battery serves the home freely, except in the 3 hours before a scheduled outage, when it holds what the coming block needs (forecast from the same hours the day before) and the grid tops it up. On measured homes this rule does much worse: see [Real homes](#real-homes-20-dec-2026-the-example-home-against-33-measured-homes). **Existing UPS kept** and 3 kW of panels added, priced at the panels only.

| All 352 feeders | Covered, worst feeder (2 / 4 / 6 h) | Days with unserved outage load, worst feeder | Saving vs a UPS home, median feeder, 4 h | Price | NPV at 10%, UPS owned |
|---|---|---|---|---|---|
| 3 kW + 2.5 kWh kept full (before) | 99.9 / 100 / 100% | 1 | Rs 107,054 | Rs 632,500 | Rs 176k |
| 3 kW + 2.5 kWh following the schedule | 99.8 / 99.9 / 99.9% | 6 | Rs 129,356 | Rs 632,500 | Rs 383k |
| 3 kW + 5 kWh following the schedule | 99.9 / 99.9 / 99.9% | 5 | Rs 151,651 | Rs 770,000 | Rs 358k |
| UPS kept + 3 kW, panels run in outages | 99.9 / 100 / 100% | 1 | Rs 106,964 | Rs 495,000 | Rs 387k |
| UPS kept + 3 kW, panels stop in outages | 99.9 / 100 / 100% | 1 | Rs 100,070 | Rs 495,000 | Rs 300k |

- Following the schedule roughly doubles the 2.5 kWh battery's lifetime value for almost the same cover. Holding for 1 hour is too short (97.0%, 125 days with unserved load); 2–6 hours give the same cover.
- A home that already owns a UPS gets full cover most cheaply by keeping it and adding panels.

**Feeder of 100 homes** (`feeder_study.py`; homes are the example home scaled 0.4–2.5×, an assumption; 2.5 kWh UPS batteries; 22 level × schedule cases):
- With each battery serving its own home, 92–95 batteries per 100 homes are needed to light 90% of the feeder's outage load, and 99% isn't reached on 7 of 22 schedules even with 100.
- If the batteries could be shared across the feeder (a community battery, not allowed on IESCO's grid today), 33–50 would light 90% and 43–70 would light 99%.
- When the power returns, the batteries all recharge: with one in every home, the feeder's highest hour rises by a median 17–63% (up to 72%), and on 21 of 22 schedules the year's peak becomes the hour after an outage. Slow 0.3 kW chargers cap the rise at 23%, but cover drops to 93% at 6 hours a day.

## Real homes (20 Dec 2026): the example home against 33 measured homes
`real_homes.py`; earlier results are unchanged. Everything above uses one invented home: 12 monthly bills and one daily shape. This section puts measured homes in its place and runs the same feeder test and feeder study. The homes are from PRECON: Lahore, one reading a minute for a year. The rest is as in the feeder test: Rawalpindi sun of 2019, IESCO's schedules, tariff A-1, late-2026 dealer prices, 3 kW of panels, a 5 kW inverter.

**Data rules, fixed before any home was run through the model.** A whole-home reading that does not move by 0.1 W for 15 minutes or more is treated as not recorded. An hour counts if at least 30 of its minutes were recorded. A home is kept if it has the whole year and at least half of the hours of every month; its other hours are filled with its own mean for that hour of the day in that month. This keeps 33 of the 41 homes in the files: four do not cover the whole year and four have a month that is mostly missing (in those four the worst month has 0 to 16% of its hours; in the homes kept it has 75% or more, so any limit between gives the same 33). In the homes kept, 0 to 4.8% of the hours are filled (median 1.6%).

**One assumption that is not in the data: the sanctioned load.** I take the home's highest hourly kW rounded up, at least 5 kW for a three-phase connection (time-of-use tariff, 23 homes) and at most 4 kW otherwise (slab tariff, 10 homes).

| | Example home | 33 measured homes: median (lowest to highest) |
|---|---|---|
| Use in a year | 3,650 kWh | 6,221 kWh (3,074 to 21,252) |
| Highest hour of the year | 1.2 kW | 4.6 kW (2.5 to 14.8) |
| Share of use from midnight to 7 am | 17% | 31% (19 to 39) |
| Share of use from 6 pm to midnight | 39% | 28% (23 to 36) |
| Share of use from 9 am to 5 pm | 30% | 29% (22 to 37) |
| Highest month divided by lowest month | 2.9 | 5.3 (2.4 to 11.0) |

| At 4 hours of load-shedding a day (2 and 6 hours: `results/real_homes_summary.csv`) | Example home | 33 measured homes: median (lowest to highest) |
|---|---|---|
| 3 kW + 2.5 kWh kept for outages: outage load covered on the worst feeder | 100% | 95.2% (67.3 to 99.8) |
| The same, homes where it is at least 99% | yes | **8 of 33** |
| UPS only, 2.5 kWh: outage load covered on the worst feeder | 100% | 93.2% (62.2 to 99.6) |
| 3 kW, no battery: outage load covered, median feeder | 40.8% | 31.4% (16.4 to 42.8) |
| 3 kW + 5 kWh used whenever needed: outage load covered, median feeder | 73.5% | 50.0% (20.5 to 75.6) |
| 3 kW, no battery: saving a year against a home with a UPS | Rs 128,227 | Rs 157,596 (89,967 to 275,653) |
| 3 kW, no battery: payback, UPS already owned | 3.9 years | 3.1 years (1.8 to 5.5) |
| 3 kW + 2.5 kWh kept for outages: payback, UPS already owned | 5.9 years | 5.3 years (3.4 to 9.1) |
| 3 kW + 5 kWh used whenever needed: payback, UPS already owned | 4.8 years | 3.9 years (2.6 to 6.4) |
| Smallest battery kept for outages that covers 99% on every 4-hour schedule | 2.5 kWh | 2.5 kWh in 8 homes, 5 in 14, 7.5 in 6, 10 in 1, not reached in 4 |

- **"A small battery covers every outage" was true of the example home, not of homes.** With 2.5 kWh kept for outages the example home is lit on every feeder. Of the 33 measured homes, 8 are (5 at 2 hours a day). Most need 5 to 7.5 kWh.
- **Real homes use far more at night than the example.** The example put 39% of its use between 6 pm and midnight and 17% between midnight and 7 am. In the measured homes the two are close (medians 28% and 31%; 18 of the 33 use more after midnight), and the highest month is five times the lowest. Between midnight and 7 am the median home draws 1.3 kW in June to September and 0.2 kW in November to February. That fits air conditioning through summer nights (31 of the 33 homes have two or more units), though I did not separate it out. A battery kept for outages has to carry a summer night hour, not an average evening.
- **Solar pays back sooner in the measured homes, and the home matters more than the weather.** 3 kW of panels without a battery pays back in 3.1 years at the median against 3.9 for the example home, because the measured homes use more of the solar directly (median 43% of it against 31%). Homes that use more pay back sooner (rank correlation −0.89); 4 of the 33 pay back later than the example. Across homes the payback runs from 1.8 to 5.5 years; across the five weather years it moved by 0.3.
- **In four homes no battery in the test reaches 99%,** because some hours draw more than the 5 kW inverter can pass: 1.3 to 4.2% of their outage load sits above 5 kW on the worst schedule. The limit "the inverter rating never limits anything" below holds for the example home only.
- **Solar without a battery lights less of the outage hours** than the example suggested: 31% against 41% of the outage load on the median feeder.

**The battery that follows the schedule does not hold up on measured homes** (`real_homes_more.py`; same rule, prices and cash flows as `schedule_rule.py`). Cover is for the worst of the six 4-hour schedules; value is 25-year NPV at 10% on the 4-hour rotation, against a home with no backup:

| | Cover: example home | Cover: 33 homes, median (lowest to highest) | NPV: example home | NPV: 33 homes, median | Homes where NPV is above zero |
|---|---|---|---|---|---|
| UPS only, 2.5 kWh | 100% | 93.2% (62.2 to 99.6) | −Rs 654k | −Rs 808k | 0 of 33 |
| 3 kW, no battery | 28.1% | 20.9% (15.4 to 26.8) | Rs 216k | Rs 283k | 32 of 33 |
| 3 kW + 2.5 kWh kept full | 100% | 95.2% (67.3 to 99.8) | −Rs 158k | −Rs 237k | 2 of 33 |
| 3 kW + 5 kWh used whenever needed | 66.0% | 44.4% (18.8 to 66.0) | Rs 128k | Rs 235k | 32 of 33 |
| 3 kW + 2.5 kWh following the schedule | 99.9% | **85.4%** (64.7 to 94.1) | Rs 48k | **−Rs 33k** | **10 of 33** |
| 3 kW + 5 kWh following the schedule | 99.9% | 89.3% (71.8 to 95.4) | Rs 23k | −Rs 68k | 9 of 33 |

- **Why: the rule expects today to be like yesterday.** In the example home every day of a month is the same, so its forecast was always right, and the test could not show the weakness. Real days differ. If the rule knew the home's real use in advance, the 2.5 kWh battery would cover 95.2% at the median and 99% in 8 homes, the same as when it is kept full. Holding for longer than 3 hours does not help, because the forecast is the limit, not the time to charge.
- In none of the 33 homes does it reach 99%. For a home that wants its outages covered, keeping the battery full is the safer rule; the schedule rule needs a better forecast or a margin on top, which is not built yet.
- Against a home that already owns a UPS, the set-up with the schedule rule has an NPV above zero in all 33 homes, as it does in the example. Solar without a battery is worth more in both comparisons.

**Feeder of 100 measured homes** (100 homes drawn from the 33, each shifted by up to an hour, in place of the example home scaled 0.4 to 2.5 times; same 2.5 kWh UPS batteries, same 22 cases). The homes differ so much that the answer depends on which 100 are drawn, so `real_homes_more.py` draws them 100 times. Each figure is the median of the 100 draws, with the lowest and highest draw in brackets. The first version of this table showed one draw (seed 5, `results/feeder_study_real_homes_summary.csv`), which had a lower recharge peak than most:

| | 100 scaled example homes | 100 measured homes |
|---|---|---|
| Batteries needed, each serving its own home, to light 90% of the feeder's outage load | 92 to 95 | rarely reached: 100 batteries light 84 to 88%, depending on the schedule (80 to 92) |
| Batteries needed if shared across the feeder, for 90% | 33 to 40 (median by level), 50 at worst | 70 (60 to 75); on the worst schedule 80 (65 to 85) |
| The same for 99% | 43 to 60 (median), 70 at worst | not reached with 100 on 13 of 22 cases (one draw) |
| Rise of the feeder's highest hour when 100 batteries recharge | median 17 to 63%, at most 72% | 22% at 2 hours a day (15 to 31), 30% at 4 hours (23 to 40), 33% at 6 hours (28 to 40); highest case 36% (32 to 42) |
| Cases where the year's highest hour comes right after an outage | 21 of 22 | 22 of 22 (20 to 22) |
| Slow 0.3 kW chargers: highest rise, and lowest share lit | 23%; 93% | 11% (10 to 13); 64% (58 to 70) |

- The shape of the earlier answer holds: sharing batteries lights far more than one battery per home, and the recharge peak after an outage is real. The sizes do not hold: the measured homes need about twice as many shared batteries, and one 2.5 kWh battery per home is not enough.
- The recharge peak no longer reaches the 63 to 72% of the example, because these homes already draw more. At 2 hours a day it is about the same or higher (22% against 17%).
- Slow chargers cost no light at 2 hours of cuts a day, 6 points at 4 hours (86% to 80%) and 22 points at 6 hours (86% to 64%). In the example the cost was smaller (93% left at 6 hours).

**Limits of this run.**
- These are Lahore homes of 2018 and 2019 under Rawalpindi's sun of 2019, IESCO's schedules and 2026 tariffs and prices. June to December use is from 2018 and the sun from 2019, so for those months the link between a hot day's sun and its use is lost; for all months the sun is another city's.
- PRECON homes are not a sample of Pakistani homes: 23 of the 33 have a three-phase connection and 31 of the 33 have two or more air conditioners. A small single-phase home may be closer to the example than to these.
- The sanctioned load is assumed (above). It decides the tariff and the largest panel size allowed.
- The meter saw only grid power. What a home needed during the real outages of 2018 and 2019 was not recorded; those hours are among the filled ones.
- "Outage load" here is the whole home, air conditioners included. In the 9 kept homes that have their UPS circuit metered, that circuit carried a median 22% of the home's use: families back up a part of the home. So "covered" above answers a harder question than most homes ask.
- Panel, battery and inverter sizes are the example's. A home using four times as much would buy a larger system; sizing per home is not done here.
- Hours are averages. A minute inside the hour can be far above its mean, so the inverter limit is understated.

**Next (not done):** a better forecast for the schedule rule, solar for Lahore on the same days, a size per home, backup of the UPS circuit only, and peaks by the minute.

## Net metering vs net billing
`metering.py` runs the same home, tariff and hybrid prices as the feeder test on one of IESCO's six near-equal 4-hour rotations (off at 3, 9, 15 and 21 h; 58 feeders; across all six rotations the 3 kW net-billing payback is 5.1–5.7 years), over all five weather years, under both rules: **net billing** (exports earn Rs 10, every imported unit is billed) and **net metering** (exports cancel same-month imports, the excess earns Rs 25.32 per Profit, 10 Feb 2026; other reports say Rs 26–27).

| Set-up | Saving a year, net billing | Payback | Saving a year, net metering | Payback |
|---|---|---|---|---|
| 3 kW, no battery | Rs 86,749–91,269 | 5.4–5.7 y | Rs 150,461–158,547 | 3.1–3.3 y |
| 3 kW + 5 kWh | Rs 124,876–129,373 | 6.0–6.2 y | Rs 153,467–163,155 | 4.7–5.0 y |
| 4 kW, no battery | Rs 101,593–106,189 | 6.2–6.5 y | Rs 183,823–194,307 | 3.4–3.6 y |
| 4 kW + 5 kWh | Rs 141,576–146,723 | 6.4–6.6 y | Rs 190,367–201,958 | 4.6–4.9 y |

- **Net billing nearly doubled the payback of solar without a battery** (3.1–3.3 → 5.4–5.7 years for 3 kW), because a unit sent to the grid in the afternoon now earns Rs 10 instead of cancelling a unit worth Rs 37–49 on this home's bill (160–470 units a month; slab rate plus adjustments and GST).
- **It also made the battery worth having for the bill, not only for outages.** Adding 5 kWh to 3 kW of panels raises the yearly saving by Rs 38,104–40,035 under net billing, against Rs 3,006–4,608 under net metering, where the grid already worked as a free battery.
- Prices are the installed hybrid prices of the feeder test for every set-up. A home on net metering that doesn't need outage cover could use a cheaper on-grid inverter, which shortens its payback further.

## Lifetime value (net present value)
Simple payback ignores that panels lose output over time and that the battery and inverter must be replaced. `economics.py` takes the worst-year saving of each `metering.py` set-up and runs 25 years in constant 2026 rupees: output (and so the saving) falls 0.5% a year, the battery is replaced in years 10 and 20 at today's price, and the hybrid inverter once in year 12 for Rs 150,000. These three are assumptions, marked as such in the code. Results for three real discount rates: `results/npv.csv`.

| Set-up | Net billing: NPV at 5% / 10% / 15% | Net metering: NPV at 5% / 10% / 15% |
|---|---|---|
| 3 kW, no battery | Rs 588k / 216k / 22k | Rs 1,444k / 773k / 422k |
| 3 kW + 5 kWh | Rs 553k / 128k / −99k | Rs 937k / 378k / 81k |
| 4 kW, no battery | Rs 622k / 181k / −50k | Rs 1,728k / 900k / 466k |
| 4 kW + 5 kWh | Rs 613k / 109k / −159k | Rs 1,268k / 536k / 147k |

- **Under net billing, whether solar is worth it depends on the discount rate.** At 5% real every set-up is clearly positive; at 15% only 3 kW without a battery stays (just) positive. At 10% all are positive, but the battery set-ups least, because the battery is bought three times in 25 years.
- **Under net metering, every set-up stays positive even at 15%,** solar without a battery by far the most.
- So with real inputs, the report should state the discount rate it uses and why (for example, the interest a household could earn on savings, or pays on a loan).
- **Full outage cover costs lifetime value.** `npv_setups.py` values the feeder-test set-ups the same way (4-hour rotation, worst year). If the home already owns a UPS, NPV at 10% is Rs 551k for 3 kW without a battery (43% of outage load covered), Rs 463k for 3 kW + 5 kWh used whenever needed (66%) and Rs 176k for 3 kW + 2.5 kWh kept for outages (100%).
- **These savings come from the 4-hour stress schedule.** With no load-shedding the yearly saving is higher (see `results/sensitivity.csv`), so the NPVs above lean low.
- **Which assumption matters most** (`results/npv_sensitivity.csv`, NPV at 10%, 3 kW + 5 kWh, base Rs 128k): tariffs rising 3% a year in real terms Rs 414k, falling 2% a year −Rs 14k; battery lasting 7 years Rs 24k, 15 years Rs 209k; O&M of 1% of the price a year Rs 58k; system price ±10% Rs 51k–205k. Future tariffs and battery life move the answer more than anything in the yearly simulation.

## Limits
- Example household inputs (see Status). The feeder test and the feeder study also run on measured homes (Real homes, above); every other result is still the example home.
- Tariff: maximum demand for the time-of-use fixed charge is taken from hourly averages (meters use 30-minute peaks, so it is underestimated); lifeline rates, late-payment surcharges and income tax on bills are not modelled; protected status assumes the same use pattern every year; net-billing credit is assumed to offset the bill month by month; under net metering, excess units are paid each month (carrying them forward is not modelled) and exports are assumed to cancel off-peak units first.
- One daily load shape all year; the same outage hours every day.
- **Solar without a battery is assumed to run during outages.** That needs a hybrid inverter with backup output; an ordinary on-grid inverter switches off when the grid goes down, so its outage coverage is zero.
- Grid charging follows fixed hours, except in the schedule-following rule, which knows the published schedule exactly and forecasts use from the day before; no solar forecast.
- The battery follows one fixed rule all year; no limit on charge or discharge rate.
- Modelled weather (ERA5), not measured on the roof, one panel angle (30° south); no shading or dust. Panel degradation and battery and inverter replacement are only in `economics.py`, not in the yearly simulation.
- **Bills read as demand by default.** A real bill of a home without backup counts only grid-on hours; use `bills_are: grid_on_purchases` with real bills.
- **The schedule-following rule assumes outages come as published.** Unscheduled or moved outages would leave it short more often than a battery kept full; it needs testing against a real outage log. It also assumes today's use is like yesterday's, which fails on measured homes (Real homes, above).
- **The feeder of 100 homes is made up** from the example home (scaled 0.4–2.5×), so it shows the shape of the answer, not a real feeder's. The run on measured homes draws its 100 from 33 homes of one city sample; that is not one real feeder either.
- **Five of 19 ERA5 years.** PVGIS has 2005–2023; the five used (1,518–1,646 kWh/kWp) sit around the 19-year mean of about 1,596.
- **The UPS baseline is priced as LiFePO4.** Most existing home UPS units use lead-acid batteries, which are cheaper and wear out sooner.
- **The inverter rating never limits anything at hourly steps** for the example home, because its hourly loads stay below it. In four of the measured homes it does.
- **Reliability has no price.** Lit outage hours are reported but not valued in rupees, so the NPV undervalues backup.
- No inverter standby use. A hybrid inverter draws roughly 30–60 W all the time (about 260–525 kWh a year), which would lower every saving a little.
- The main sizing table (`simulate.py` with `inputs.json`) still uses the example flat rate and panels-only price; the feeder test, metering comparison and NPV use the sourced A-1 tariff and installed hybrid prices.

## To do
- Real inputs: 12 months of bills, a two-week outage log, current tariff and export rate, two local price quotes.
- A summer and a winter daily load shape (AC vs no AC). Measured homes now give this (Real homes); the example home still has one shape.
- Separate cost lines for panels, inverter, battery and installation.
- Charging that is spread out or follows the schedule, so that many batteries on one feeder don't create a new peak when the power returns.

## Authorship
By Haseeb Ur Rehman. The code (model, grid charging, tariff, feeder test) was written with the help of an AI coding assistant.

## Licence
Code: MIT, Haseeb Ur Rehman, 2026. Solar data: PVGIS © European Union, reused with attribution. Household data: PRECON, Nadeem & Arshad 2019, CC0; `data/precon_hourly.csv` is derived from it.
