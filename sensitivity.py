"""Which input moves the answer most? One input changed at a time, all five weather years.

Base case: the metering.py home (IESCO A-1 tariff, 4 kW sanctioned load, installed hybrid prices, net billing at
Rs 10 per exported unit) with 3 kW of panels and a 5 kWh battery used whenever solar falls short, on the 4-hour
schedule off at 3, 9, 15 and 21 h. The household load is still the example in inputs.json.
Output: results/sensitivity.csv
"""
import csv
import json
import os

import feeders
import simulate as m

PANEL, BATTERY = 3, 5
BASE_OUTAGES = [3, 9, 15, 21]


def flat_pv(year):
    with open(os.path.join(m.HERE, "data", "pvgis_flat_0deg", f"pvgis_rawalpindi_{year}_1kwp.json")) as fh:
        pv = [h["P"] / 1000 for h in json.load(fh)["outputs"]["hourly"]]
    return pv[-5:] + pv[:-5]


def run(changes, outages=BASE_OUTAGES, pv_reader=None):
    paybacks, savings = [], []
    for year in m.YEARS:
        m.load_inputs()
        m.cfg.update(feeders.SOURCED)
        m.cfg.update(battery_reserve_fraction=0, grid_charge_kw=0)
        m.cfg.update(changes)
        m.outage.clear()
        m.outage.update(outages)
        pv, load = (pv_reader or m.read_pv)(year), m.build_load(year)
        dark = m.simulate(pv, load, 0, 0)[3]
        _, _, _, bill, capex = m.simulate(pv, load, PANEL, BATTERY)
        savings.append(dark - bill)
        paybacks.append(capex / (dark - bill))
    return min(paybacks), max(paybacks), min(savings), max(savings)


def main():
    load = json.load(open(os.path.join(m.HERE, "inputs.json")))["monthly_kwh"]
    cases = [
        ("base", {}, {}),
        ("export Rs 8.13 (low report)", {"export_pkr_per_kwh": 8.13}, {}),
        ("export Rs 11 (high report)", {"export_pkr_per_kwh": 11}, {}),
        ("system Rs 150k per kW", {"panel_pkr_per_kw": 150000}, {}),
        ("system Rs 180k per kW", {"panel_pkr_per_kw": 180000}, {}),
        ("battery Rs 45k per kWh", {"battery_pkr_per_kwh": 45000}, {}),
        ("battery Rs 65k per kWh", {"battery_pkr_per_kwh": 65000}, {}),
        ("load 20% lower", {"monthly_kwh": [x * 0.8 for x in load]}, {}),
        ("load 20% higher", {"monthly_kwh": [x * 1.2 for x in load]}, {}),
        ("no load-shedding", {}, {"outages": []}),
        ("6 h a day (three 2-hour blocks)", {}, {"outages": [9, 10, 15, 16, 21, 22]}),
        ("flat panels instead of 30 degrees", {}, {"pv_reader": flat_pv}),
        ("net metering (old rule)", {"metering": "net_metering", "net_metering_excess_pkr_per_kwh": 25.32}, {}),
        ("bills read as grid-on purchases", {"bills_are": "grid_on_purchases"}, {}),
    ]
    rows = []
    for name, changes, extra in cases:
        p_lo, p_hi, s_lo, s_hi = run(changes, **extra)
        rows.append({"case": name, "payback_years_best": round(p_lo, 1), "payback_years_worst": round(p_hi, 1),
                     "saving_pkr_low": round(s_lo), "saving_pkr_high": round(s_hi)})
        print(f"{name:36s} payback {p_lo:.1f}-{p_hi:.1f} y   saving Rs {s_lo:,.0f}-{s_hi:,.0f}")
    with open(os.path.join(m.HERE, "results", "sensitivity.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("Wrote results/sensitivity.csv")


if __name__ == "__main__":
    main()
