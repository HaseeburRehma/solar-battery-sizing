"""Real homes (19 Dec 2026): the example home replaced by measured homes.

Until now the household was inputs.json's example: 12 made-up monthly bills and one daily shape. This script runs
the feeder test and the feeder study on measured homes instead: PRECON (Nadeem & Arshad 2019), 42 homes in
Lahore, the whole-home meter read once a minute from 1 June 2018 to 31 May 2019, CC0 on Open Data Pakistan.
Everything else stays as in feeders.py: Rawalpindi sun (2019), IESCO's schedules, tariff A-1, dealer prices.

  python3 real_homes.py --from-raw DIR   DIR holds House*.csv and metadata.csv (1 GB, not in the repo). Writes
                                         data/precon_hourly.csv and results/real_homes_data.csv (about 3 minutes).
  python3 real_homes.py                  reads those two files and writes results/real_homes.csv,
                                         results/real_homes_summary.csv and results/feeder_study_real_homes*.csv

Data rules, fixed before any home was run through the model:
- A whole-home reading that does not move by 0.1 W for 15 minutes or more is treated as not recorded (the meter
  lost power or stopped logging and the file repeats its last value). Same rule as the PRECON check in the
  household-energy-forecast project.
- An hour counts as recorded if at least 30 of its minutes are; its kWh is the mean of those minutes.
- A home is kept if it has the whole year and at least half of the hours of every month recorded. Other hours
  are filled with the home's own mean for that hour of the day in that month.
- The year is put in calendar order: January to May from 2019, June to December from 2018.
ASSUMPTION, not in the data: the sanctioned load. It is the home's highest hourly kW rounded up, at least 5 kW for
a three-phase connection (time-of-use tariff) and at most 4 kW otherwise (slab tariff).
"""
import csv
import datetime
import glob
import math
import os
import random
import re
import statistics
import sys

import feeder_study as FS
import feeders as F
import simulate as m

HOURLY = os.path.join(m.HERE, "data", "precon_hourly.csv")
HOMES = os.path.join(m.HERE, "results", "real_homes_data.csv")
START, END = datetime.datetime(2018, 6, 1), datetime.datetime(2019, 6, 1)
STUCK_MIN, STUCK_KW = 15, 0.00005
MIN_MINUTES, MIN_MONTH_SHARE = 30, 0.5
JUNE_TO_DEC_HOURS = 214 * 24
MONTHS = m.month_of_hour(8760)
BATTERIES = [2.5, 5, 7.5, 10, 15, 20, 30]  # kWh, for "which battery keeps this home lit"
CHARGE_RATE = 0.4  # kW of grid charging per kWh of battery, as in the 2.5 kWh / 1 kW set-up of feeders.py
LIT = 99.0  # % of outage load covered that counts as "the power stays on"


# ---------- 1. minutes -> one calendar year of hours ----------
def recorded(kw):
    """For each minute reading: False if it sits in a run of STUCK_MIN or more unchanged readings."""
    ok, start = [True] * len(kw), 0
    for i in range(1, len(kw) + 1):
        if i == len(kw) or abs(kw[i] - kw[i - 1]) >= STUCK_KW:
            if i - start >= STUCK_MIN:
                ok[start:i] = [False] * (i - start)
            start = i
    return ok


def hours_from_minutes(kw):
    """kWh for each hour, or None if fewer than MIN_MINUTES of its minutes were recorded."""
    ok = recorded(kw)
    out = []
    for h in range(0, len(kw), 60):
        good = [x for x, k in zip(kw[h:h + 60], ok[h:h + 60]) if k]
        out.append(sum(good) / len(good) if len(good) >= MIN_MINUTES else None)
    return out


def calendar_order(hours):
    """A year that runs June to May, put in the order January to December."""
    return hours[JUNE_TO_DEC_HOURS:] + hours[:JUNE_TO_DEC_HOURS]


def month_shares(hours):
    """Share of recorded hours in each month of a calendar-ordered year."""
    n, good = [0] * 12, [0] * 12
    for t, x in enumerate(hours):
        n[MONTHS[t]] += 1
        good[MONTHS[t]] += x is not None
    return [g / k for g, k in zip(good, n)]


def fill(hours):
    """Unrecorded hours get the home's mean for the same hour of the day in the same month."""
    seen = {}
    for t, x in enumerate(hours):
        if x is not None:
            seen.setdefault((MONTHS[t], t % 24), []).append(x)
    return [x if x is not None else statistics.fmean(seen[(MONTHS[t], t % 24)]) for t, x in enumerate(hours)]


def sanctioned_load(peak_kw, connection):
    kw = math.ceil(peak_kw)
    return max(5, kw) if connection.strip().lower() == "3 phase" else min(4, kw)


def build(raw):
    with open(os.path.join(raw, "metadata.csv")) as fh:
        meta = {int(re.findall(r"\d+", r["Website Name"])[0]): r for r in csv.DictReader(fh)}
    files = sorted(glob.glob(os.path.join(raw, "House*.csv")), key=lambda f: int(re.findall(r"\d+", os.path.basename(f))[0]))
    if not files:
        raise SystemExit(f"no House*.csv in {raw}")
    info, kept = [], {}
    for f in files:
        house = int(re.findall(r"\d+", os.path.basename(f))[0])
        with open(f, newline="") as fh:
            reader = csv.reader(fh)
            head = next(reader)
            u = head.index("UPS_kW") if "UPS_kW" in head else None  # the circuit the family put on its UPS
            rows = [(r[0], float(r[1]), float(r[u]) if u is not None else 0.0) for r in reader]
        first, last = datetime.datetime.fromisoformat(rows[0][0]), datetime.datetime.fromisoformat(rows[-1][0])
        assert (last - first).total_seconds() == 60 * (len(rows) - 1), f  # one row a minute, no gaps
        row = {"house": house, "first_day": first.date().isoformat(), "last_day": last.date().isoformat(),
               "connection": meta[house]["Connection_Type"], "air_conditioners": meta[house]["No_of_ACs"],
               "ups_units": meta[house]["No_of_UPS"]}
        if first > START or last < END - datetime.timedelta(minutes=1):
            info.append({**row, "kept": "no", "why_not": "not the whole year"})
            continue
        a = int((START - first).total_seconds() // 60)
        rows = rows[a:a + 525600]
        kw = [r[1] for r in rows]
        ok = recorded(kw)
        hours = calendar_order(hours_from_minutes(kw))
        low = min(month_shares(hours))
        row.update(not_recorded_pct=round(100 * (1 - sum(ok) / len(ok)), 1),
                   hours_filled_pct=round(100 * sum(x is None for x in hours) / len(hours), 1),
                   lowest_month_recorded_pct=round(100 * low))
        if u is not None:  # what the family really backs up
            row["ups_circuit_share_of_use_pct"] = round(100 * sum(r[2] for r, k in zip(rows, ok) if k) / sum(x for x, k in zip(kw, ok) if k), 1)
        if low < MIN_MONTH_SHARE:
            info.append({**row, "kept": "no", "why_not": "a month with under half of its hours recorded"})
            continue
        hours = fill(hours)
        row.update(kept="yes", why_not="", yearly_kwh=round(sum(hours)), peak_hour_kw=round(max(hours), 2),
                   sanctioned_load_kw_assumed=sanctioned_load(max(hours), row["connection"]))
        info.append(row)
        kept[house] = hours
        print(f"house {house}: {sum(hours):,.0f} kWh a year, {row['hours_filled_pct']}% of hours filled")
    cols = ["house", "kept", "why_not", "first_day", "last_day", "not_recorded_pct", "hours_filled_pct", "lowest_month_recorded_pct",
            "yearly_kwh", "peak_hour_kw", "connection", "sanctioned_load_kw_assumed", "air_conditioners", "ups_units",
            "ups_circuit_share_of_use_pct"]
    with open(HOMES, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, restval="")
        w.writeheader()
        w.writerows(info)
    with open(HOURLY, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["hour_of_year"] + [f"house_{h}" for h in kept])
        w.writerows([t] + [round(kept[h][t], 4) for h in kept] for t in range(8760))
    print(f"{len(kept)} of {len(files)} homes kept. Wrote {HOURLY} and {HOMES}")


# ---------- 2. the feeder test and the feeder study on these homes ----------
def read_homes():
    with open(HOURLY, newline="") as fh:
        rows = list(csv.reader(fh))
    loads = {int(name.split("_")[1]): [float(r[i]) for r in rows[1:]] for i, name in enumerate(rows[0]) if i > 0}
    with open(HOMES) as fh:
        info = {int(r["house"]): r for r in csv.DictReader(fh) if r["kept"] == "yes"}
    assert set(loads) == set(info) and all(len(x) == 8760 for x in loads.values())
    return loads, info


def shape(load):
    """Where in the day and the year the use sits (shares in %)."""
    total = sum(load)
    part = lambda hours: round(100 * sum(x for t, x in enumerate(load) if t % 24 in hours) / total, 1)
    by_month = [sum(x for t, x in enumerate(load) if MONTHS[t] == k) for k in range(12)]
    return {"yearly_kwh": round(total), "peak_hour_kw": round(max(load), 2),
            "use_9_to_17h_pct": part(range(9, 17)), "use_18_to_23h_pct": part(range(18, 24)), "use_0_to_6h_pct": part(range(0, 7)),
            "highest_month_over_lowest": round(max(by_month) / min(by_month), 1)}


def smallest_battery(pv, load, schedules):
    """Smallest battery (kept for outages, charged from the grid at night, with 3 kW of panels) that covers LIT% of
    the outage load on every schedule. None if 30 kWh is not enough."""
    m.cfg.update(battery_reserve_fraction=1)
    m.grid_hours.clear()
    m.grid_hours.update(F.NIGHT)
    for b in BATTERIES:
        m.cfg["grid_charge_kw"] = CHARGE_RATE * b
        worst = 1.0
        for hrs in schedules:
            m.outage.clear()
            m.outage.update(hrs)
            worst = min(worst, m.simulate(pv, load, 3, b)[0])
            if 100 * worst < LIT:
                break
        if 100 * worst >= LIT:
            return b
    return None


def run_home(pv, load, sanctioned_kw, feeders):
    """The feeder test of feeders.py for one home: its summary rows, plus the battery this home needs."""
    m.cfg.update(F.SOURCED)
    m.cfg["sanctioned_load_kw"] = sanctioned_kw
    rows, _, _ = F.run_feeders(pv, load, feeders)
    summary = {(s["level_h"], s["setup"]): s for s in F.summarise(rows)}
    out = shape(load)
    out["sanctioned_load_kw"] = sanctioned_kw
    for lvl in F.LEVELS:
        backup, alone, allday = (summary[(lvl, k)] for k in ("solar_3kW_2.5kWh_backup_grid_charge", "solar_3kW_no_battery", "solar_3kW_5kWh_all_day"))
        out[f"{lvl}h_ups_2.5kWh_covered_worst_pct"] = summary[(lvl, "ups_only_2.5kWh")]["covered_pct_worst"]
        out[f"{lvl}h_3kW_2.5kWh_backup_covered_worst_pct"] = backup["covered_pct_worst"]
        out[f"{lvl}h_3kW_2.5kWh_backup_payback_ups_owned_y"] = backup["payback_years_ups_already_owned"]
        out[f"{lvl}h_3kW_no_battery_covered_median_pct"] = alone["covered_pct_median"]
        out[f"{lvl}h_3kW_no_battery_saving_vs_ups_pkr"] = alone["median_saving_vs_ups_pkr"]
        out[f"{lvl}h_3kW_no_battery_payback_ups_owned_y"] = alone["payback_years_ups_already_owned"]
        out[f"{lvl}h_3kW_5kWh_all_day_covered_median_pct"] = allday["covered_pct_median"]
        out[f"{lvl}h_3kW_5kWh_all_day_payback_ups_owned_y"] = allday["payback_years_ups_already_owned"]
    four = sorted({tuple(f["hours"][4]) for f in feeders if len(f["hours"][4]) == 4})
    b = smallest_battery(pv, load, four)
    out["4h_smallest_battery_for_99pct_kwh"] = b if b is not None else f"over {BATTERIES[-1]}"
    # outage load the inverter cannot pass, on the worst 4-hour schedule: above 1%, no battery can reach 99%
    cap = m.cfg["inverter_kw"]
    out["4h_outage_load_above_inverter_pct"] = round(100 * max(
        sum(max(0.0, x - cap) for t, x in enumerate(load) if t % 24 in hrs) / sum(x for t, x in enumerate(load) if t % 24 in hrs)
        for hrs in four), 1)
    return out


def feeder_of_real_homes(loads, pv_len):
    """100 homes for feeder_study.py: drawn from the measured homes (with repeats), each shifted by up to an hour."""
    rng = random.Random(FS.SEED)
    names = sorted(loads)
    out = []
    for _ in range(FS.N_HOMES):
        base, shift = loads[rng.choice(names)], rng.choice([-1, 0, 1])
        out.append([base[(t - shift) % pv_len] for t in range(pv_len)])
    return out


def main():
    loads, info = read_homes()
    m.load_inputs()
    pv = m.read_pv(F.YEAR)
    feeders = F.read_schedule(F.XLSX)
    m.cfg.update(F.SOURCED)
    example = run_home(pv, m.build_load(F.YEAR), F.SOURCED["sanctioned_load_kw"], feeders)
    rows = []
    for house in sorted(loads):
        r = run_home(pv, loads[house], int(info[house]["sanctioned_load_kw_assumed"]), feeders)
        rows.append({"house": house, "connection": info[house]["connection"], **r})
        print(f"house {house}: {r['yearly_kwh']:,} kWh, 2.5 kWh backup covers {r['4h_3kW_2.5kWh_backup_covered_worst_pct']}% at 4 h, "
              f"needs {r['4h_smallest_battery_for_99pct_kwh']} kWh")
    with open(os.path.join(m.HERE, "results", "real_homes.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerow({"house": "example home (inputs.json)", "connection": "", **example})
        w.writerows(rows)
    summary = []
    for key in example:
        vals = [r[key] for r in rows if isinstance(r[key], (int, float))]
        line = {"measure": key, "example_home": example[key], "homes_with_a_number": len(vals), "real_homes_median": "",
                "real_homes_lowest": "", "real_homes_highest": ""}
        if vals:
            line.update(real_homes_median=round(statistics.median(vals), 1), real_homes_lowest=min(vals), real_homes_highest=max(vals))
        summary.append(line)
    for lvl in F.LEVELS:
        for k in (f"{lvl}h_ups_2.5kWh_covered_worst_pct", f"{lvl}h_3kW_2.5kWh_backup_covered_worst_pct"):
            summary.append({"measure": f"homes where {k} is at least {LIT:g}", "example_home": "yes" if example[k] >= LIT else "no",
                            "homes_with_a_number": len(rows), "real_homes_median": sum(r[k] >= LIT for r in rows)})
    with open(os.path.join(m.HERE, "results", "real_homes_summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0]), restval="")
        w.writeheader()
        w.writerows(summary)
    FS.main(feeder_of_real_homes(loads, len(pv)), "feeder_study_real_homes")
    print(f"{len(rows)} homes. Wrote results/real_homes.csv, real_homes_summary.csv and feeder_study_real_homes*.csv")


if __name__ == "__main__":
    if "--from-raw" in sys.argv:
        build(sys.argv[sys.argv.index("--from-raw") + 1])
    else:
        main()
