"""Lifetime value of the feeder-test set-ups, including the battery kept for outages (added after review, 8 Dec 2026).

economics.py values only the metering.py set-ups, so the set-up the report recommends (3 kW + 2.5 kWh kept for
outages, grid charging at night) had no NPV. This runs the feeders.py set-ups on all five weather years, on the
4-hour rotation used by metering.py (off at 3, 9, 15, 21 h) and with no load-shedding, and values the worst year's
saving with economics.cash_flows, against both baselines: a home with no backup, and a home that already owns a UPS.

Output: results/npv_feeder_setups.csv
"""
import csv
import os

import economics as e
import feeders
import simulate as m

SCHEDULES = {"4-hour rotation": [3, 9, 15, 21], "no load-shedding": []}


def main():
    rows = []
    for label, hrs in SCHEDULES.items():
        per = {}
        for year in m.YEARS:
            m.load_inputs()
            m.cfg.update(feeders.SOURCED)
            pv, load = m.read_pv(year), m.build_load(year)
            dark, res = feeders.run_schedule(pv, load, hrs)
            ups_bill = res["ups_only_2.5kWh"][1]
            for name, (covered, bill, capex) in res.items():
                per.setdefault(name, []).append((covered, dark - bill, ups_bill - bill, capex))
        for name, v in per.items():
            if name.startswith("ups"):
                continue
            capex, battery = v[0][3], feeders.SETUPS[name]["battery"]
            row = {"schedule": label, "setup": name, "covered_pct_worst": round(min(x[0] for x in v) * 100, 1),
                   "capex_pkr": round(capex)}
            for base, i in (("no_backup", 1), ("ups_owned", 2)):
                saving = min(x[i] for x in v)
                flows = e.cash_flows(capex, saving, battery)
                row[f"saving_vs_{base}_pkr"] = round(saving)
                for rate in e.DISCOUNT_RATES:
                    row[f"npv_{base}_{round(rate * 100)}pct_pkr"] = round(e.npv(flows, rate))
            rows.append(row)
            print(row)
    with open(os.path.join(m.HERE, "results", "npv_feeder_setups.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("Wrote results/npv_feeder_setups.csv")


if __name__ == "__main__":
    main()
