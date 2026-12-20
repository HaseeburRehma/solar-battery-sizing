# How much solar and battery does a Rawalpindi home need, and does it still pay under net billing?

Haseeb Ur Rehman · December 2026 (revised 8 Dec 2026 after a second review) · Code and data: github.com/HaseeburRehma/solar-battery-sizing
*The code was written with the help of an AI coding assistant. **The household in this report is an example home:** its monthly units, daily load shape and outage hours are placeholders until real bills and an outage log are collected. Tariffs, export rates, prices, solar data and the feeder schedule are sourced (section 2).*

***Added 20 Dec 2026:** the model has since been run on 33 measured homes in Lahore. Two results below do not hold there: a 2.5 kWh battery covers the outages in only 8 of the 33 homes, and the battery that follows the schedule (section 4) covers 85% at the median, not 99.9%. See "Real homes" in the [README](README.md).*

## 1. Question and decision rule
Homes in Rawalpindi live with scheduled load-shedding, and many already run a UPS for it. Rooftop solar with a battery promises both backup and a lower bill. In February 2026 the rules for selling solar back to the grid changed from net metering to net billing, which pays far less for exported units. This report asks, for one home: **which panel and battery sizes keep the power on during outages, what do they save on the IESCO bill, and does the investment still pay back under the new rules?**

The two goals pull against each other, so the report fixes its rule in advance: **if the household needs every scheduled outage covered, choose the set-up with the highest 25-year value (NPV at 10% real) among those that cover every outage on the worst feeder; if it doesn't, choose the highest NPV overall.** The 10% rate is a middle case; 5% and 15% are always shown beside it.

## 2. Data
| Input | Value used | Source | Status |
|---|---|---|---|
| Solar output | 1,518–1,646 kWh per kWp a year, hourly, 2019–2023, panels 30° south, 14% losses | PVGIS-ERA5, EU Joint Research Centre, downloaded 8 Dec 2026 | sourced (modelled, not measured) |
| Tariff | IESCO A-1 residential slabs, fixed charges, Rs 2.5/kWh adjustments, 18% GST | S.R.O. 279(I)/2026, iesco.com.pk | sourced |
| Export rate | Rs 10 per unit (net billing); Rs 25.32 excess rate (net metering) | NEPRA Prosumer Regulations 2026, as reported by Dawn and Profit, 10 Feb 2026 | sourced, contested (Rs 8.13–11) |
| System price | Rs 165,000 per kW installed with hybrid inverter; Rs 55,000 per kWh LiFePO4 | dealer listings, Oct–Dec 2026 | sourced estimate, not a quote |
| Outage schedule | 352 feeders sharing 22 distinct schedules, 2/4/6 h a day in one-hour blocks | IESCO Rawalpindi City & Cantt schedule, Nov 2026 | sourced (a contingency plan) |
| Monthly units | 160–470 kWh a month, 3,650 kWh a year | — | **example** |
| Daily load shape | one 24-hour shape, evening peak | — | **example** |
| Battery | 80% usable, 90% round trip | typical LiFePO4 datasheets | assumption |
| Lifetime | 25 years, 0.5%/year output loss, battery replaced every 10 years, inverter in year 12 (Rs 150k) | typical warranties | assumption (tested in section 4) |

## 3. Method
An hour-by-hour simulation runs each of the five weather years (8,760 hours; 8,784 in 2020). PVGIS times are UTC and are shifted to Pakistan time. Each hour, solar first serves the house, surplus charges the battery, the battery covers what solar can't, and the rest comes from the grid, or goes unserved if the grid is off. The bill is computed month by month exactly as IESCO's A-1 tariff does: all units at the rate of the slab reached, a fixed charge per kW of sanctioned load, adjustments and GST, minus the export credit.

**Worked example (12 July 2019, 3 kW + 5 kWh, 4-hour schedule).** Usable battery 4.0 kWh, one-way efficiency √0.9 = 0.949.
- 19:00–20:00, grid on: load 1.238 kWh, solar 0. The battery gives 1.238 kWh, which takes 1.238 / 0.949 = 1.305 kWh out of it: 1.902 → 0.597 kWh.
- 20:00–21:00, grid on: load 1.238 kWh. The battery gives its last 0.597 × 0.949 = 0.566 kWh; the grid supplies the rest. Battery empty.
- 21:00–22:00, **outage**: load 1.083 kWh, solar 0, battery empty, so all 1.083 kWh are unserved. The battery was spent on the bill an hour before it was needed for the outage.

That hour is the core trade-off of the whole study, and it is why the battery rule is a setting (`battery_reserve_fraction`): 0 spends the battery whenever solar falls short, 1 keeps it for outages.

Four tests use different parts of the model:
1. **Feeder stress test** (`feeders.py`): four set-ups on all 352 feeders at 2, 4 and 6 hours a day, against two baselines, a home with no backup and a home with a UPS.
2. **Net billing vs net metering** (`metering.py`), all five weather years.
3. **Lifetime value** (`economics.py`, `npv_setups.py`): 25 years in constant 2026 rupees at real discount rates of 5, 10 and 15%, using each set-up's worst weather year.
4. **Sensitivity** (`sensitivity.py`, `results/npv_sensitivity.csv`): one input changed at a time.

Two outage measures are reported: the **share of outage load covered**, and the **number of days on which some outage load still goes unserved**, because a high share can hide frequent short blackouts.

## 4. Results

**Outage cover depends on the battery rule more than on battery size.** On IESCO's schedules, where power is cut in one-hour blocks spread over the day, a 2.5 kWh battery kept for outages and topped up from the grid at night covers 99.9–100% of outage load on every feeder. A 5 kWh battery spent whenever solar falls short covers only 60–74%, because it is often empty when the outage starts.

| Feeder stress test, 2 h a day, median feeder | Outage load covered (worst / median feeder) | Bill saving vs a home with no backup | Payback, home already has a UPS |
|---|---|---|---|
| UPS only, 2.5 kWh | 99.9% / 100% | −Rs 15,123 (costs money to run) | – |
| 3 kW solar, no battery | 7.1% / 49.7% | Rs 98,084 | 4.3 years |
| 3 kW + 2.5 kWh kept for outages | 99.9% / 100% | Rs 92,102 | 5.8 years |
| 3 kW + 5 kWh used whenever needed | 60.4% / 73.6% | Rs 139,476 | 4.9 years |

The share covered understates how often the lights go out. In the main sizing run (example evening outage), 3 kW + 7.5 kWh used whenever needed covers 91–95% of outage load, yet some outage load goes unserved on 112 days of the worst year; 3 kW + 5 kWh on 199 days.

**Net billing roughly doubled the payback of solar without a battery,** from 3.1–3.3 to 5.4–5.7 years for 3 kW. An exported afternoon unit now earns Rs 10 instead of cancelling a unit worth Rs 37–49 on this home's bill. It also turned the battery into a bill saver: adding 5 kWh raises the yearly saving by Rs 38,104–40,035 under net billing, against Rs 3,006–4,608 under net metering.

**Over 25 years, full outage cover has a clear price** (net billing, 4-hour rotation, worst weather year; `results/npv_feeder_setups.csv`):

| Set-up | Outage load covered | NPV at 5% / 10% / 15%, home already owns a UPS | NPV at 10%, home with no backup |
|---|---|---|---|
| 3 kW, no battery | 43% | Rs 1,102k / 551k / 262k | Rs 216k |
| 3 kW + 2.5 kWh kept for outages | 100% | Rs 577k / 176k / −35k | −Rs 158k |
| 3 kW + 5 kWh used whenever needed | 66% | Rs 1,067k / 463k / 142k | Rs 128k |

Keeping the battery for outages gives up most of its bill saving, since it no longer moves solar into the evening. At 10%, going from 66% to 100% cover costs about Rs 290k of lifetime value. Against a home with no backup, the full-cover set-up only pays at a 5% rate (Rs 63k), because lighting the outage hours costs electricity the dark home never bought.

**What moves the payback** (3 kW + 5 kWh, range over five weather years; `results/sensitivity.csv`):

| Change from the base case (6.0–6.2 years) | Payback |
|---|---|
| Household uses 20% less / 20% more | 6.9–7.0 / 5.2–5.4 years |
| Bills read as grid-on purchases instead of demand | 5.4–5.6 years |
| Old net-metering rule | 4.7–5.0 years |
| No load-shedding / 6 h a day | 5.0–5.1 / 6.8–7.0 years |
| System Rs 150k / 180k per kW | 5.6–5.8 / 6.3–6.5 years |
| Battery Rs 45k / 65k per kWh | 5.6–5.8 / 6.3–6.6 years |
| Panels flat instead of tilted 30° | 6.2–6.4 years |
| Export Rs 8.13 / Rs 11 | 6.1–6.3 / 5.9–6.1 years |
| Weather year (2019–2023) | within 0.3 years |

**What moves the lifetime value** (NPV at 10%, 3 kW + 5 kWh, base Rs 128k; `results/npv_sensitivity.csv`):

| Assumption | NPV at 10% |
|---|---|
| Tariff rises 3% a year in real terms / falls 2% | Rs 414k / −Rs 14k |
| Battery lasts 7 / 15 years | Rs 24k / Rs 209k |
| O&M of 1% of the price each year | Rs 58k |
| System price 10% lower / higher | Rs 205k / Rs 51k |

The household's own consumption and the metering rule move the payback most; future tariffs and battery life move the lifetime value even more. The weather year and the disputed export rate matter least. Longer load-shedding makes the *bill* saving smaller, not larger: during outages the system powers load that a dark home would simply have done without, so the value of backup shows up as hours of light, not as rupees.

Tilting the panels 30° south gives 13–15% more energy than flat panels but only about 4% more yearly saving for 3 kW + 5 kWh, because much of the extra output is exported at Rs 10.

### Added 8 Dec 2026: a battery that follows the schedule, and an existing UPS kept with solar
IESCO publishes its outage hours, so a hybrid inverter need not choose between keeping the battery full all day and spending it freely. In the new rule (`schedule_rule.py`) the battery serves the home whenever it can, except in the 3 hours before a scheduled outage, when it holds, and lets the grid top it up to, what the coming outage block needs. The need is forecast from the same hours the day before, since the home's real use isn't known in advance. The 3 hours were set before the run (a 1 kW charger needs about 2 hours to put 2 kWh in). The second new set-up keeps the home's UPS and adds 3 kW of panels without a battery. It is priced at the panels alone, since the UPS is already paid for, and run with the panels either stopping in outages (an on-grid inverter) or running (a hybrid inverter, as every other set-up assumes).

| All 352 feeders, 2019 | Outage load covered, worst feeder (2 / 4 / 6 h) | Days with some outage load unserved, worst feeder | Saving vs a UPS home, median feeder at 4 h | Price | NPV at 10%, UPS already owned (4-h rotation, worst year) |
|---|---|---|---|---|---|
| 3 kW + 2.5 kWh kept full (until now) | 99.9 / 100 / 100% | 1 | Rs 107,054 | Rs 632,500 | Rs 176k |
| **3 kW + 2.5 kWh following the schedule** | 99.8 / 99.9 / 99.9% | 6 | Rs 129,356 | Rs 632,500 | **Rs 383k** |
| 3 kW + 5 kWh following the schedule | 99.9 / 99.9 / 99.9% | 5 | Rs 151,651 | Rs 770,000 | Rs 358k |
| **UPS kept + 3 kW, panels run in outages** | 99.9 / 100 / 100% | 1 | Rs 106,964 | Rs 495,000 | **Rs 387k** |
| UPS kept + 3 kW, panels stop in outages | 99.9 / 100 / 100% | 1 | Rs 100,070 | Rs 495,000 | Rs 300k |
| 3 kW, no battery (for comparison) | 7.1 / 28.1 / 30.9% | 365 | Rs 128,227 | Rs 495,000 | Rs 551k |
| 3 kW + 5 kWh used whenever needed (for comparison) | 60.4 / 66.0 / 67.4% | 279 | Rs 159,756 | Rs 770,000 | Rs 463k |

- **Following the schedule keeps nearly all the cover and most of the saving.** The 2.5 kWh battery saves about Rs 22,000 a year more than when it is kept full, about as much as solar with no battery, and its lifetime value roughly doubles (Rs 176k → Rs 383k at 10%). Against a home with no backup it turns from −Rs 158k to +Rs 48k at 10%. The price is a little cover: on up to 6 days a year some outage load goes unserved, when a day's use runs above the day before's.
- **Holding for 1 hour is too short** (97.0% covered on the worst feeder at 4 h, unserved load on 125 days); 2 to 6 hours give the same cover, and the saving falls slightly as the hold gets longer (Rs 130,771 at 2 hours, Rs 127,714 at 5–6; `results/schedule_rule_lookahead.csv`).
- **A home that already owns a UPS gets full cover most cheaply by keeping it** and adding 3 kW of panels: the same cover as the battery kept full, for Rs 137,500 less, and the highest lifetime value of any full-cover set-up (Rs 387k at 10% with a hybrid inverter, Rs 300k with an on-grid one). The UPS keeps its own battery replacements, which are the same in both homes and left out.

Full tables: `results/schedule_rule.csv`, `results/schedule_rule_npv.csv`.

### Added 8 Dec 2026: a feeder of 100 homes
Load-shedding is applied to whole feeders, so the community question is how many batteries kept for outages a feeder needs before load-shedding stops mattering. `feeder_study.py` puts 100 homes on one feeder. ASSUMPTION: they are the example home scaled from 0.4 to 2.5 times (median 0.95) with their routine shifted by up to an hour, since the real homes on a feeder are unknown. Each battery is the 2.5 kWh UPS, charged from the grid at 1 kW. Every distinct IESCO schedule is tested (22 level × schedule cases).

| Batteries per 100 homes needed (median schedule / worst) | 90% of the feeder's outage load lit | 99% lit |
|---|---|---|
| Each battery serves its own home (today) | 92–95 / 95 | not reached on 7 of 22 schedules even with 100 (worst 98.0%) |
| Batteries shared across the feeder (a community battery) | 33–40 / 50 | 43–60 / 70 |

- **On their own, batteries make load-shedding stop mattering only when nearly every home has one.** Each home's battery lights only that home, and even 100 leave 1–2% of outage load unlit on some schedules, because the largest homes need more than 2 kWh in one evening hour.
- **Shared, half as many would do.** A 2.5 kWh battery is mostly idle in a one-hour block of a typical home. If the feeder could run on its own batteries during an outage, 40–70 per 100 homes would light 99%. IESCO's grid doesn't allow this today, so this is a question for community energy schemes, not advice for a household.
- **The batteries create a new peak when the power comes back.** They all recharge at once: with a battery in every home, the feeder's highest hour of the year rises by a median 17% (2 h a day), 53% (4 h) or 63% (6 h), up to 72%, and on 21 of 22 schedules the year's peak becomes the hour after an outage. With 50 batteries the rise is up to 36%, with 20 up to 15%. Slower 0.3 kW chargers cap the rise at 23% but cover less: 98% of outage load at 2 or 4 hours a day, 93% at 6. Load-shedding exists to cut a feeder's demand, so batteries that all recharge when the power returns work against it unless their charging is spread out or follows the schedule.

Full tables: `results/feeder_study.csv`, `results/feeder_study_summary.csv`.

## 5. What this means for the example home
Applying the rule from section 1, for this example home under net billing:
- **If every scheduled outage must stay lit and the home already has a UPS: keep it and add 3 kW of panels** (added 8 Dec 2026, above). It covers every outage on every feeder, costs Rs 495,000 and is worth Rs 300–387k at 10%. Without a UPS, **3 kW with a 2.5 kWh battery that follows the schedule** covers 99.8–99.9% (some unserved load on up to 6 days a year) and is worth Rs 383k at 10% for a UPS owner, Rs 48k for a home with no backup. The earlier recommendation, the same battery kept full all day, covers every outage but is worth only Rs 176k.
- **If the bill matters more than full cover: 3 kW without a battery.** It has the highest lifetime value in every case tested at 10% and 15% (at 5% with no load-shedding, 3 kW + 5 kWh is slightly ahead). During outages it keeps only daytime hours lit.
- **A bigger battery used whenever needed sits in between:** more saving, about two-thirds of outage load covered, and two battery replacements in 25 years.

So whether the battery is worth it is a question of how much the household values light during outages, which the model reports but doesn't price. The answer would change with real consumption (the largest single driver of payback), with expected tariff changes, or if load-shedding turns out to be rare, as NEPRA's reports suggest. With no load-shedding at all, every set-up covers everything and 3 kW without a battery is worth Rs 396k at 10%.

## 6. Limits
- **Example household.** The monthly units, the single daily load shape and the outage hours are placeholders.
- **What a bill means.** By default the monthly units are treated as the home's full demand. A real bill of a home without backup shows only what was bought while the grid was on. Read that way (`bills_are: grid_on_purchases`), demand is about 20% higher, the saving about 11% higher, and the share of outage load covered lower (66% → 60% for 3 kW + 5 kWh). Real bills should use this setting.
- **Outage schedule is a plan, not a log.** IESCO's sheet is applied "according to generation shortfall"; NEPRA calls actual load-shedding in IESCO's area negligible, so the feeder test is a stress test, and the lifetime values above use the 4-hour stress schedule.
- **The schedule-following rule knows the published schedule perfectly.** It assumes outages come exactly as listed and forecasts the home's use from the day before. Unscheduled outages, or a schedule that shifts at short notice, would leave it short more often than the battery kept full.
- **The existing UPS is modelled simply.** It charges at 1 kW whenever the grid is on and powers the whole home in outages; real UPS units are smaller, lead-acid and less efficient.
- **The feeder of 100 homes is made up** from the example home, so its numbers show the shape of the answer, not a real feeder's.
- **Reliability has no price.** Lit outage hours are reported, not valued in rupees, so every NPV undervalues backup.
- **The UPS baseline is priced as LiFePO4.** Most home UPS units use cheaper lead-acid batteries that wear out sooner, and the UPS home's own battery replacements are not in its cash flows.
- **Hourly steps.** Peaks within an hour and the 30-minute maximum demand used for time-of-use fixed charges are smoothed out; at hourly steps the inverter rating never limits anything.
- **Modelled sun.** ERA5 data for five of the 19 available years (their mean, about 1,584 kWh/kWp, is close to the 19-year mean of about 1,596), one panel angle, no shading or dust.
- **Inverter.** No standby draw (about 30–60 W, all day), and solar without a battery is assumed to keep running during outages, which needs a hybrid inverter.

## 7. Next steps
The strongest improvement is real data: 12 months of bills, a two-week outage log and two shop quotes, followed by a summer and a winter load shape. The battery rule that follows the schedule, the existing UPS with solar and the feeder of 100 homes were added on 8 Dec 2026 (section 4). Next in the model: test the schedule rule against a real outage log with unscheduled cuts; charging that is spread out or follows the schedule, so that a feeder full of batteries doesn't create a new peak; and real homes on one feeder (from bills, with consent) instead of scaled copies of one example. These are the community-energy questions SMACCs studies.

## Design choices and why
| Choice | Why | Alternative considered |
|---|---|---|
| Hourly simulation | PVGIS gives hourly data, and outages come in one-hour blocks | 15-minute steps would need measured load data |
| Five real weather years | Shows year-to-year spread and lets the design be sized for the worst year | A typical meteorological year hides that spread |
| Panels at 30° south | Free-standing frames on flat concrete roofs are usual; close to PVGIS's optimum (35°, 0.5% more energy) | Flat panels are kept as a sensitivity case |
| Battery rule as a setting | The reserve setting decides outage cover more than battery size does | One fixed rule would hide the main trade-off |
| Schedule rule forecasts from the day before | The home's real use isn't known in advance; perfect foresight would flatter the rule | Using the day's actual load |
| Two baselines (no backup and UPS) | Most homes already own a UPS, which changes payback by years | A dark home alone overstates the case for solar |
| Real IESCO tariff, not a flat rate | Slabs and fixed charges change the saving of large batteries | A flat rate is simpler and is kept as a comparison |
| Net billing as the base | It is the rule for every new connection since Feb 2026 | Net metering is shown for homes with older contracts |
| NPV in real terms, three rates | The battery is replaced inside the system's life, and the right rate depends on the household | Simple payback alone ignores replacements |
| Worst weather year for NPV | A household should plan for a poor year | The mean year would flatter the answer slightly |
| Days with unserved load beside share covered | A share hides how often the lights go out | Share covered alone |
| Start with an empty battery | A battery alone can't look like a saving | Starting full flatters small batteries |

## Review notes (8 Dec 2026)
A second review of the method led to these changes; no earlier result was altered except where stated:
- Added the decision rule (section 1) and the lifetime value of the recommended set-up, which earlier versions never computed (`npv_setups.py`). It is lower than the alternatives, so section 5 now presents the recommendation as a choice between full outage cover and the best bill.
- Added days with unserved load to `sizing.csv` and `spread.csv`.
- Added the `bills_are` setting and a test that it reproduces the billed units.
- Added NPV sensitivity to tariff growth, battery life, O&M and price.
- Solar data switched from flat to 30° tilted panels on 8 Dec 2026; all numbers above use the tilted data.
- Later on 8 Dec 2026: the battery rule that follows the schedule, the existing UPS with solar (`schedule_rule.py`) and the feeder of 100 homes (`feeder_study.py`), with four new tests. `simulate.py` gained an optional `lookahead` setting; without it every earlier result is unchanged (all seven scripts re-run, files identical).
