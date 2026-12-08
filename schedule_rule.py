"""A battery rule that follows the outage schedule, and an existing UPS kept alongside solar (added 8 Dec 2026).

The feeder test (feeders.py) found that the battery rule matters more than battery size: a battery kept full all day
covers every outage but gives up most of its bill saving; one spent whenever solar falls short saves more but is
often empty when the outage starts. IESCO publishes the outage hours in advance, so a hybrid inverter can do better:
spend the battery freely, but in the LOOKAHEAD hours before a scheduled outage hold (and let the grid top up) what
the coming outage block needs. The need is forecast from the same hours the day before, since the home's real use
is not known in advance.

Most homes in Rawalpindi already own a UPS. The second new set-up keeps it and adds 3 kW of panels without a battery.
The UPS charges from the house supply (solar first when there is surplus) and powers the home in outages. Two
versions: the panels stop in outages (an on-grid inverter switches off when the grid fails) or keep running (a
hybrid inverter, as every other set-up here assumes). The UPS is already paid for, so only the panels count as cost,
priced as the hybrid systems are (an on-grid system is cheaper, so this overstates its cost).

Every set-up runs on all 352 feeders at 2, 4 and 6 hours a day (2019 weather, as feeders.py), then on all five
weather years on the 4-hour rotation for lifetime value (as npv_setups.py).
Output: results/schedule_rule.csv (summary per level x set-up), results/schedule_rule_npv.csv,
        results/schedule_rule_lookahead.csv (how many hours ahead to start holding).
"""
import csv
import os
import statistics

import economics as e
import feeders as F
import simulate as m

LOOKAHEAD = 3  # hours: a 1 kW charger needs about 2 h to put 2 kWh into the battery
ALL_DAY = range(24)
SETUPS = {
    "ups_only_2.5kWh": dict(F.SETUPS["ups_only_2.5kWh"]),
    "solar_3kW_no_battery": dict(F.SETUPS["solar_3kW_no_battery"]),
    "solar_3kW_2.5kWh_backup_grid_charge": dict(F.SETUPS["solar_3kW_2.5kWh_backup_grid_charge"]),
    "solar_3kW_5kWh_all_day": dict(F.SETUPS["solar_3kW_5kWh_all_day"]),
    "solar_3kW_2.5kWh_schedule_aware": dict(panel=3, battery=2.5, reserve=0, grid_kw=1, grid_hours=ALL_DAY, lookahead=LOOKAHEAD),
    "solar_3kW_5kWh_schedule_aware": dict(panel=3, battery=5, reserve=0, grid_kw=1, grid_hours=ALL_DAY, lookahead=LOOKAHEAD),
    "ups_kept_plus_solar_3kW_off_in_outages": dict(panel=3, battery=2.5, reserve=1, grid_kw=1, grid_hours=ALL_DAY,
                                                   ups_kept=True, solar_in_outages=False),
    "ups_kept_plus_solar_3kW_on_in_outages": dict(panel=3, battery=2.5, reserve=1, grid_kw=1, grid_hours=ALL_DAY,
                                                  ups_kept=True, solar_in_outages=True),
}


def run(pv, load, hrs, setups=SETUPS):
    """Dark-home bill and each set-up's (covered, bill, capex, days with unserved outage load) for one schedule."""
    m.outage.clear()
    m.outage.update(hrs)
    dark = m.simulate(pv, load, 0, 0)[3]
    out = {}
    for name, s in setups.items():
        m.cfg.update(battery_reserve_fraction=s["reserve"], grid_charge_kw=s["grid_kw"])
        m.grid_hours.clear()
        m.grid_hours.update(s["grid_hours"])
        p = pv if s.get("solar_in_outages", True) else [0.0 if t % 24 in m.outage else x for t, x in enumerate(pv)]
        st = {}
        covered, _, _, bill, capex = m.simulate(p, load, s["panel"], s["battery"], stats=st, lookahead=s.get("lookahead"))
        if s.get("ups_kept"):
            capex = s["panel"] * m.cfg["panel_pkr_per_kw"]  # the UPS is already paid for
        elif s["panel"] == 0:
            capex += F.UPS_CHARGER_PKR
        out[name] = (covered, bill, capex, st["days_with_unserved"])
    return dark, out


def setup_inputs():
    m.load_inputs()
    m.cfg.update(F.SOURCED)


def main():
    setup_inputs()
    pv, load = m.read_pv(F.YEAR), m.build_load(F.YEAR)
    feeders = F.read_schedule(F.XLSX)
    rows, cache = [], {}
    for lvl in F.LEVELS:
        per = {name: [] for name in SETUPS}
        for f in feeders:
            hrs = f["hours"][lvl]
            if len(hrs) != lvl:
                continue
            if tuple(hrs) not in cache:
                cache[tuple(hrs)] = run(pv, load, hrs)
            dark, res = cache[tuple(hrs)]
            ups_bill = res["ups_only_2.5kWh"][1]
            for name, (cov, bill, capex, days) in res.items():
                per[name].append((cov, dark - bill, ups_bill - bill, capex, days))
        for name, v in per.items():
            sav_ups = statistics.median(x[2] for x in v)
            capex = v[0][3]
            rows.append({"level_h": lvl, "setup": name, "feeders": len(v),
                         "covered_pct_worst": round(100 * min(x[0] for x in v), 1),
                         "covered_pct_median": round(100 * statistics.median(x[0] for x in v), 1),
                         "days_with_unserved_worst": max(x[4] for x in v),
                         "median_saving_vs_dark_pkr": round(statistics.median(x[1] for x in v)),
                         "median_saving_vs_ups_pkr": round(sav_ups), "capex_pkr": round(capex),
                         "payback_years_ups_already_owned": round(capex / sav_ups, 1) if sav_ups >= 1 and not name.startswith("ups_only") else ""})
    write("schedule_rule.csv", rows)

    # lifetime value: five weather years, 4-hour rotation, worst year's saving (as npv_setups.py)
    hrs = [3, 9, 15, 21]
    per = {}
    for year in m.YEARS:
        setup_inputs()
        pv, load = m.read_pv(year), m.build_load(year)
        dark, res = run(pv, load, hrs)
        ups_bill = res["ups_only_2.5kWh"][1]
        for name, (cov, bill, capex, days) in res.items():
            per.setdefault(name, []).append((cov, dark - bill, ups_bill - bill, capex))
    npv_rows = []
    for name, v in per.items():
        if name.startswith("ups_only"):
            continue
        s = SETUPS[name]
        battery = 0 if s.get("ups_kept") else s["battery"]  # the UPS battery is replaced in both homes
        row = {"setup": name, "covered_pct_worst": round(100 * min(x[0] for x in v), 1), "capex_pkr": round(v[0][3])}
        for base, i in (("no_backup", 1), ("ups_owned", 2)):
            if base == "no_backup" and s.get("ups_kept"):
                row.update({f"saving_vs_{base}_pkr": ""} | {f"npv_{base}_{round(r * 100)}pct_pkr": "" for r in e.DISCOUNT_RATES})
                continue
            saving = min(x[i] for x in v)
            flows = e.cash_flows(v[0][3], saving, battery)
            row[f"saving_vs_{base}_pkr"] = round(saving)
            for r in e.DISCOUNT_RATES:
                row[f"npv_{base}_{round(r * 100)}pct_pkr"] = round(e.npv(flows, r))
        npv_rows.append(row)
    write("schedule_rule_npv.csv", npv_rows)

    # how many hours ahead to start holding: 2.5 kWh, all feeders at 4 h a day, 2019
    setup_inputs()
    pv, load = m.read_pv(F.YEAR), m.build_load(F.YEAR)
    la_rows = []
    for la in range(1, 7):
        one = {"s": dict(SETUPS["solar_3kW_2.5kWh_schedule_aware"], lookahead=la), "ups": SETUPS["ups_only_2.5kWh"]}
        res = [run(pv, load, f["hours"][4], one)[1] for f in feeders if len(f["hours"][4]) == 4]
        la_rows.append({"lookahead_h": la, "covered_pct_worst": round(100 * min(r["s"][0] for r in res), 1),
                        "days_with_unserved_worst": max(r["s"][3] for r in res),
                        "median_saving_vs_ups_pkr": round(statistics.median(r["ups"][1] - r["s"][1] for r in res))})
    write("schedule_rule_lookahead.csv", la_rows)


def write(name, rows):
    with open(os.path.join(m.HERE, "results", name), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)
    print(f"Wrote results/{name}")


if __name__ == "__main__":
    main()
