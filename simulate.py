"""Hour-by-hour solar + battery simulation for one home under scheduled load-shedding.

Inputs: data/pvgis_rawalpindi_<year>_1kwp.json, 2019-2023 (PVGIS-ERA5 hourly output of 1 kWp, EU JRC)
        inputs.json (your bills, outage hours, prices)
Output: results/sizing.csv, one row per weather year x panel size x battery size.
        results/spread.csv, one row per panel size x battery size: worst and best of the five years.
"""
import calendar
import csv
import json
import os

YEARS = range(2019, 2024)
cfg = json.load(open("inputs.json"))
outage = set(cfg["outage_hours"])
grid_hours = set(cfg["grid_charge_hours"])
eff = cfg["battery_round_trip_efficiency"] ** 0.5  # split loss between charge and discharge


def read_pv(year):
    pv = json.load(open(f"data/pvgis_rawalpindi_{year}_1kwp.json"))["outputs"]["hourly"]
    pv_utc = [h["P"] / 1000 for h in pv]  # PVGIS gives W for 1 kWp; 1 h steps -> kWh
    # PVGIS times are UTC; Pakistan is UTC+5, so local hour t is UTC hour t-5.
    return pv_utc[-5:] + pv_utc[:-5]


def build_load(year):
    # Each month's billed units spread over its days with the daily shape.
    shape_sum = sum(cfg["daily_shape"])
    load = []
    for month, kwh in enumerate(cfg["monthly_kwh"], start=1):
        days = calendar.monthrange(year, month)[1]
        for _ in range(days):
            load += [kwh / days * s / shape_sum for s in cfg["daily_shape"]]
    return load


def month_of_hour(n_hours):
    """Month index (0-11) of every hour of a year with n_hours hours (8,784 in a leap year)."""
    year = 2020 if n_hours == 8784 else 2023
    return [m for m in range(12) for _ in range(24 * calendar.monthrange(year, m + 1)[1])]


def a1_month_bill(units, peak_units, max_kw, protected):
    """One month of IESCO tariff A-1 (residential, S.R.O. 279(I)/2026) for grid imports, before export credit.

    Under 5 kW sanctioned load: unprotected homes pay ALL units at the rate of the slab reached (only protected
    homes get the benefit of one previous slab), plus a fixed charge per kW of sanctioned load for that slab.
    5 kW and above: time-of-use rates, fixed charge on 50% of sanctioned load or the month's maximum demand,
    whichever is higher. Then per-kWh adjustments (fuel, quarterly) and GST on the whole.
    """
    kw = cfg["sanctioned_load_kw"]
    if kw >= 5:
        energy = peak_units * cfg["tou_peak_pkr_per_kwh"] + (units - peak_units) * cfg["tou_offpeak_pkr_per_kwh"]
        fixed = cfg["tou_fixed_pkr_per_kw"] * max(0.5 * kw, max_kw)
    elif protected:
        (top1, rate1, fixed1), (_, rate2, fixed2) = cfg["a1_protected_slabs"]
        energy = min(units, top1) * rate1 + max(0.0, units - top1) * rate2
        fixed = (fixed1 if units <= top1 else fixed2) * kw
    else:
        for top, rate, fixed_per_kw in cfg["a1_slabs"]:
            if top is None or units <= top:
                break
        energy = units * rate
        fixed = fixed_per_kw * kw
    return (energy + units * cfg["adjustments_pkr_per_kwh"] + fixed) * (1 + cfg["gst"])


def yearly_bill(units, peak_units, max_kw, exported):
    """Sum of 12 monthly bills; exports are credited each month at the net-billing rate (no GST on the credit)."""
    if cfg["tariff_mode"] == "flat":
        return sum(units) * cfg["tariff_pkr_per_kwh"] - sum(exported) * cfg["export_pkr_per_kwh"]
    top_protected = cfg["a1_protected_slabs"][-1][0]
    units = [round(u) for u in units]  # the meter bills whole units, so 300.4 units stays in the 201-300 slab
    total = 0.0
    for m in range(12):
        # Protected: this month and the 6 before it all at or under 200 units. The year wraps round
        # (January looks back at July-December), i.e. the same use pattern every year.
        protected = (cfg["protected_allowed"] and cfg["sanctioned_load_kw"] < 5
                     and all(units[(m - k) % 12] <= top_protected for k in range(7)))
        total += a1_month_bill(units[m], peak_units[m], max_kw[m], protected) - exported[m] * cfg["export_pkr_per_kwh"]
    return total


def simulate(pv, load, panel_kw, battery_kwh, trace=None):
    """trace: an optional list; gets the battery's stored kWh at the end of every hour."""
    usable = battery_kwh * cfg["battery_usable_fraction"]
    soc = 0.0  # start empty so a battery alone can't look like a saving
    bought = sold = unserved = outage_load = 0.0
    months = month_of_hour(len(load))
    units, peak_units, max_kw, exported = [0.0] * 12, [0.0] * 12, [0.0] * 12, [0.0] * 12
    for t in range(len(load)):
        grid_on = (t % 24) not in outage
        need = min(load[t], cfg["inverter_kw"]) if not grid_on else load[t]
        solar = panel_kw * pv[t]
        direct = min(solar, need)
        need -= direct
        surplus = solar - direct
        charge = min(surplus, (usable - soc) / eff)
        soc += charge * eff
        surplus -= charge
        # While the grid is on, keep battery_reserve_fraction of the battery for the next outage.
        floor = usable * cfg["battery_reserve_fraction"] if grid_on else 0.0
        discharge = min(need, max(0.0, soc - floor) * eff)
        soc -= discharge / eff
        need -= discharge
        if grid_on:
            # UPS-style charging: the grid tops the battery up to the reserve, never beyond it,
            # so the battery is never filled from the grid only to be emptied while the grid is on.
            # Only in grid_charge_hours, like the charging time slots of a hybrid inverter.
            rate = cfg["grid_charge_kw"] if (t % 24) in grid_hours else 0.0
            grid_charge = min(rate, max(0.0, floor - soc) / eff)
            soc += grid_charge * eff
            bought += need + grid_charge
            sold += surplus
            m = months[t]
            units[m] += need + grid_charge
            exported[m] += surplus
            max_kw[m] = max(max_kw[m], need + grid_charge)  # hourly average: real meters use 30-min peaks
            start = cfg["tou_peak_start_by_month"][m]
            if start <= t % 24 < start + 4:
                peak_units[m] += need + grid_charge
        else:
            outage_load += load[t]
            unserved += need + max(0.0, load[t] - cfg["inverter_kw"])
        if trace is not None:
            trace.append(soc)
    covered = 1 - unserved / outage_load if outage_load else 1.0
    bill = yearly_bill(units, peak_units, max_kw, exported)
    capex = panel_kw * cfg["panel_pkr_per_kw"] + battery_kwh * cfg["battery_pkr_per_kwh"]
    return covered, bought, sold, bill, capex


def main():
    os.makedirs("results", exist_ok=True)
    rows = []
    for year in YEARS:
        pv, load = read_pv(year), build_load(year)
        assert len(load) == len(pv), (year, len(load), len(pv))
        # Without solar you only buy power while the grid is on; outage hours simply go dark.
        baseline_bill = simulate(pv, load, 0, 0)[3]
        for p in cfg["panel_sizes_kw"]:
            for b in cfg["battery_sizes_kwh"]:
                covered, bought, sold, bill, capex = simulate(pv, load, p, b)
                saving = baseline_bill - bill
                payback = round(capex / saving, 1) if saving >= 1 and capex > 0 else ""
                rows.append([year, p, b, round(100 * covered, 1), round(bought), round(sold),
                             round(bill), round(saving), round(capex), payback,
                             "yes" if p <= cfg["sanctioned_load_kw"] else "no"])
        print(f"{year}: load {sum(load):.0f} kWh, PV yield {sum(pv):.0f} kWh per kWp")

    with open("results/sizing.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year", "panel_kw", "battery_kwh", "outage_load_covered_pct", "grid_kwh_bought",
                    "kwh_exported", "yearly_bill_pkr", "saving_vs_no_solar_pkr", "capex_pkr", "payback_years",
                    "panels_within_sanctioned_load"])  # net billing allows panels up to the sanctioned load only
        w.writerows(rows)

    # Spread over the weather years: size for the worst year, not the average one.
    with open("results/spread.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["panel_kw", "battery_kwh", "covered_pct_worst", "covered_pct_best",
                    "payback_years_best", "payback_years_worst"])
        for p in cfg["panel_sizes_kw"]:
            for b in cfg["battery_sizes_kwh"]:
                same = [r for r in rows if r[1] == p and r[2] == b]
                cov = [r[3] for r in same]
                pay = [r[9] for r in same if r[9] != ""]
                w.writerow([p, b, min(cov), max(cov),
                            min(pay) if len(pay) == len(same) else "",
                            max(pay) if len(pay) == len(same) else ""])
    print("Wrote results/sizing.csv and results/spread.csv")


if __name__ == "__main__":
    main()
