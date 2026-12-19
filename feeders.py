"""Test the model on real outage schedules: every feeder in IESCO's Rawalpindi City & Cantt schedule (Nov 2026).

Input:  data/iesco/iesco_rawalpindi_city_cantt_nov2026.xlsx, from iesco.com.pk/load-shedding (downloaded 4 Dec 2026).
        For each feeder it lists the hours of the day the power is cut at 2, 4, 6, 8, 10 and 12 hours of load-shedding.
Output: results/feeders.csv (every feeder x level x setup) and results/feeders_summary.csv.
Tariff: IESCO A-1 slabs (official). Prices below are sourced estimates (Dec 2026), not quotes; the household load is still inputs.json's example.
With --inputs, your own file is used as it is (tariff, sanctioned load, export rate, prices); only its outage hours are replaced.
"""
import argparse
import csv
import os
import re
import statistics
import xml.etree.ElementTree as ET
import zipfile

import simulate as m

XLSX = os.path.join(m.HERE, "data", "iesco", "iesco_rawalpindi_city_cantt_nov2026.xlsx")
LEVELS = [2, 4, 6]  # hours of load-shedding per day to test
YEAR = 2019  # lowest solar year of 2019-2023
SOURCED = {
    "tariff_mode": "iesco_a1",     # IESCO A-1 slabs and fixed charges, S.R.O. 279(I)/2026 (rates in inputs.json)
    "sanctioned_load_kw": 4,       # under 5 kW: slab tariff; also keeps 3 kW of panels within the net-billing cap
    "protected_allowed": False,    # whether net-billing homes can be "protected" is not confirmed
    "export_pkr_per_kwh": 10,      # net billing for new users from 9 Feb 2026: ~Rs 8-11, contested
    # Every set-up here keeps power on during outages, so it needs a hybrid inverter (an on-grid one switches off):
    "panel_pkr_per_kw": 165000,    # installed hybrid system incl. inverter, ~Rs 150-180k per kW (dealer quotes, late 2026)
    "battery_pkr_per_kwh": 55000,  # LiFePO4, ~Rs 45-65k per kWh (dealer listings, Nov 2026)
}
UPS_CHARGER_PKR = 60000  # ASSUMPTION: a home UPS/charger without solar; not sourced
NIGHT = [h for h in range(24) if h not in range(9, 17)]  # let the grid charge the battery only outside solar hours
SETUPS = {
    "ups_only_2.5kWh": dict(panel=0, battery=2.5, reserve=1, grid_kw=1, grid_hours=range(24)),
    "solar_3kW_no_battery": dict(panel=3, battery=0, reserve=0, grid_kw=0, grid_hours=[]),
    "solar_3kW_2.5kWh_backup_grid_charge": dict(panel=3, battery=2.5, reserve=1, grid_kw=1, grid_hours=NIGHT),
    "solar_3kW_5kWh_all_day": dict(panel=3, battery=5, reserve=0, grid_kw=0, grid_hours=[]),
}


def read_schedule(path):
    """Read the xlsx with the standard library: one dict per feeder with its outage hours per level."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    z = zipfile.ZipFile(path)
    strings = ["".join(t.text or "" for t in si.iter(ns + "t"))
               for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(ns + "si")]
    feeders = []
    for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(ns + "row"):
        cells = []
        for c in row.findall(ns + "c"):
            v = c.find(ns + "v")
            cells.append(((strings[int(v.text)] if c.get("t") == "s" else v.text) or "").strip() if v is not None else "")
        if len(cells) < 10 or not cells[0].isdigit():
            continue  # title and header rows
        hours = {lvl: sorted({int(a) % 24 for a, _ in re.findall(r"(\d{1,2})\s*-+\s*(\d{1,2})", cell)})
                 for lvl, cell in zip([2, 4, 6, 8, 10, 12], cells[4:10])}
        feeders.append({"grid": cells[1], "feeder": cells[2], "code": cells[3], "hours": hours})
    return feeders


def run_schedule(pv, load, hrs):
    """Dark-home bill and each set-up's (covered, bill, capex) for one daily outage schedule."""
    m.outage.clear()
    m.outage.update(hrs)
    dark_bill = m.simulate(pv, load, 0, 0)[3]  # no solar, no battery: outage hours go dark
    results = {}
    for name, s in SETUPS.items():
        m.cfg.update(battery_reserve_fraction=s["reserve"], grid_charge_kw=s["grid_kw"])
        m.grid_hours.clear()
        m.grid_hours.update(s["grid_hours"])
        covered, bought, sold, bill, capex = m.simulate(pv, load, s["panel"], s["battery"])
        results[name] = (covered, bill, capex + (UPS_CHARGER_PKR if s["panel"] == 0 else 0))
    return dark_bill, results


def run_feeders(pv, load, feeders):
    """Every feeder x level x set-up for one home's load: the rows of results/feeders.csv."""
    rows, skipped, cache = [], 0, {}
    for lvl in LEVELS:
        for f in feeders:
            hrs = f["hours"][lvl]
            if len(hrs) != lvl:  # a cell whose hours don't add up to its level
                skipped += 1
                continue
            if tuple(hrs) not in cache:  # many feeders share a schedule: simulate each schedule once
                cache[tuple(hrs)] = run_schedule(pv, load, hrs)
            dark_bill, results = cache[tuple(hrs)]
            ups_bill = results["ups_only_2.5kWh"][1]  # second baseline: the home already has a UPS
            for name, (covered, bill, capex) in results.items():
                rows.append({"level_h": lvl, "grid": f["grid"], "feeder": f["feeder"], "code": f["code"],
                             "outage_hours": " ".join(map(str, hrs)), "setup": name, "capex_pkr": round(capex),
                             "outage_covered_pct": round(100 * covered, 1), "yearly_bill_pkr": round(bill),
                             "saving_vs_dark_pkr": round(dark_bill - bill), "saving_vs_ups_pkr": round(ups_bill - bill)})
    return rows, skipped, len(cache)


def summarise(rows):
    """Per level and set-up over the feeders: the rows of results/feeders_summary.csv."""
    summary = []
    ups_capex = next(r["capex_pkr"] for r in rows if r["setup"] == "ups_only_2.5kWh")
    for lvl in LEVELS:
        for name in SETUPS:
            sel = [r for r in rows if r["level_h"] == lvl and r["setup"] == name]
            cov = [r["outage_covered_pct"] for r in sel]
            sav = statistics.median(r["saving_vs_dark_pkr"] for r in sel)
            sav_ups = statistics.median(r["saving_vs_ups_pkr"] for r in sel)
            capex = sel[0]["capex_pkr"]
            extra = capex - ups_capex
            summary.append({"level_h": lvl, "setup": name, "feeders": len(sel),
                            "covered_pct_worst": min(cov), "covered_pct_median": statistics.median(cov),
                            "median_saving_vs_dark_pkr": round(sav), "median_saving_vs_ups_pkr": round(sav_ups),
                            "capex_pkr": capex,
                            "payback_years_vs_dark": round(capex / sav, 1) if sav >= 1 else "",
                            # buying solar INSTEAD of a new UPS: only the price difference has to pay back
                            "payback_years_extra_cost_vs_ups": round(extra / sav_ups, 1) if sav_ups >= 1 and extra > 0 else "",
                            # the home ALREADY owns a UPS: its cost is sunk, so the whole solar price has to pay back
                            "payback_years_ups_already_owned": round(capex / sav_ups, 1) if sav_ups >= 1 and name != "ups_only_2.5kWh" else ""})
    return summary


def main():
    ap = argparse.ArgumentParser(description="Test the set-ups on IESCO's real feeder schedules.")
    ap.add_argument("--inputs", default=os.path.join(m.HERE, "inputs.json"), help="household inputs (default: inputs.json)")
    ap.add_argument("--feeder", help="only feeders whose name or code contains this text; prints, writes no files")
    args = ap.parse_args()
    if args.feeder is not None and not args.feeder.strip():
        raise SystemExit("--feeder needs part of a feeder name or code, e.g. BANNI")
    m.load_inputs(args.inputs)
    if os.path.abspath(args.inputs) == os.path.join(m.HERE, "inputs.json"):
        m.cfg.update(SOURCED)  # the example file: use the sourced tariff and prices, not its placeholders
    pv, load = m.read_pv(YEAR), m.build_load(YEAR)
    feeders = read_schedule(XLSX)
    if args.feeder:
        feeders = [f for f in feeders if args.feeder.lower() in f["feeder"].lower() or args.feeder == f["code"]]
        if not feeders:
            raise SystemExit(f"No feeder matches {args.feeder!r}. Names are as printed on the IESCO bill, e.g. BANNI.")
    rows, skipped, n_schedules = run_feeders(pv, load, feeders)
    if args.feeder:
        for r in rows:
            print(f"{r['feeder']} ({r['grid']}) {r['level_h']}h, off at {r['outage_hours']}: {r['setup']:38s} "
                  f"covered {r['outage_covered_pct']:5.1f}% | bill Rs {r['yearly_bill_pkr']:>8,} | "
                  f"saving vs dark Rs {r['saving_vs_dark_pkr']:>8,} | vs UPS Rs {r['saving_vs_ups_pkr']:>8,} | "
                  f"cost Rs {r['capex_pkr']:>9,}")
        return
    with open(os.path.join(m.HERE, "results", "feeders.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    summary = summarise(rows)
    with open(os.path.join(m.HERE, "results", "feeders_summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    for s in summary:
        print(f"{s['level_h']}h  {s['setup']:38s} covered worst {s['covered_pct_worst']:5.1f}% median {s['covered_pct_median']:5.1f}% | "
              f"saving vs dark Rs {s['median_saving_vs_dark_pkr']:>8,} | vs UPS Rs {s['median_saving_vs_ups_pkr']:>8,} | "
              f"payback {s['payback_years_vs_dark'] or '-'} y (instead of a new UPS: {s['payback_years_extra_cost_vs_ups'] or '-'} y; "
              f"UPS already owned: {s['payback_years_ups_already_owned'] or '-'} y)")
    print(f"{len(feeders)} feeders, {n_schedules} different schedules; {skipped} feeder-levels skipped (hours didn't match "
          "the level). Wrote results/feeders.csv and results/feeders_summary.csv")


if __name__ == "__main__":
    main()
