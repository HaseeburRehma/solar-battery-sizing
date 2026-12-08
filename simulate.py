"""Hour-by-hour solar + battery simulation for one home under scheduled load-shedding.

Inputs: data/pvgis_rawalpindi_<year>_1kwp.json, 2019-2023 (PVGIS-ERA5 hourly output of 1 kWp, EU JRC)
        inputs.json (your bills, outage hours, prices), or another file: --inputs my_home.json
Output: results/sizing.csv, one row per weather year x panel size x battery size.
        results/spread.csv, one row per panel size x battery size: worst and best of the five years.
"""
import argparse
import calendar
import csv
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))  # so the scripts run from any folder
YEARS = range(2019, 2024)
cfg, outage, grid_hours = {}, set(), set()
eff = 1.0


def check_inputs(c):
    """Every problem in an inputs dict, as plain sentences (an empty list means it's fine)."""
    keys = ["monthly_kwh", "daily_shape", "outage_hours", "battery_round_trip_efficiency", "battery_usable_fraction",
            "battery_reserve_fraction", "grid_charge_kw", "grid_charge_hours", "inverter_kw", "tariff_mode",
            "tariff_pkr_per_kwh", "export_pkr_per_kwh", "sanctioned_load_kw", "a1_slabs", "a1_protected_slabs",
            "protected_allowed", "tou_peak_pkr_per_kwh", "tou_offpeak_pkr_per_kwh", "tou_fixed_pkr_per_kw",
            "tou_peak_start_by_month", "adjustments_pkr_per_kwh", "gst", "panel_pkr_per_kw", "battery_pkr_per_kwh",
            "panel_sizes_kw", "battery_sizes_kwh"]
    missing = [k for k in keys if k not in c]
    if missing:
        return [f"missing: {', '.join(missing)}"]
    problems = []

    def num(x, lo=0.0, hi=None):
        return (isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= lo
                and (hi is None or x <= hi))

    def numbers(key, n=None, lo=0.0, hi=None, whole=False):
        v = c[key]
        ok = isinstance(v, list) and (n is None or len(v) == n) and all(
            num(x, lo, hi) and (not whole or x == int(x)) for x in v)
        if not ok:
            what = "whole numbers" if whole else "numbers"
            rng = f" from {lo:g} to {hi:g}" if hi is not None else f" of at least {lo:g}"
            problems.append(f"{key}: needs {n or 'a list of'} {what}{rng}")

    numbers("monthly_kwh", 12)
    numbers("daily_shape", 24)
    if not problems and sum(c["daily_shape"]) == 0:
        problems.append("daily_shape: can't be all zeros")
    numbers("outage_hours", lo=0, hi=23, whole=True)
    numbers("grid_charge_hours", lo=0, hi=23, whole=True)
    numbers("tou_peak_start_by_month", 12, lo=0, hi=20, whole=True)  # the 4 peak hours must end by midnight
    numbers("panel_sizes_kw")
    numbers("battery_sizes_kwh")
    for key in ["panel_sizes_kw", "battery_sizes_kwh"]:
        if c[key] == []:
            problems.append(f"{key}: needs at least one size (0 means none)")
    for key in ["battery_round_trip_efficiency", "battery_usable_fraction"]:
        if not num(c[key], 0.01, 1):
            problems.append(f"{key}: needs a number above 0 and at most 1")
    if not num(c["battery_reserve_fraction"], 0, 1):
        problems.append("battery_reserve_fraction: needs a number from 0 to 1")
    if not num(c["inverter_kw"], 0.01):
        problems.append("inverter_kw: needs a number above 0")
    for key in ["grid_charge_kw", "tariff_pkr_per_kwh", "export_pkr_per_kwh", "sanctioned_load_kw",
                "tou_peak_pkr_per_kwh", "tou_offpeak_pkr_per_kwh", "tou_fixed_pkr_per_kw",
                "adjustments_pkr_per_kwh", "panel_pkr_per_kw", "battery_pkr_per_kwh"]:
        if not num(c[key]):
            problems.append(f"{key}: needs a number of at least 0")
    if not num(c["gst"], 0, 1):
        problems.append("gst: needs a rate from 0 to 1 (18% is 0.18)")
    if c["tariff_mode"] not in ("flat", "iesco_a1"):
        problems.append('tariff_mode: needs "flat" or "iesco_a1"')
    if not isinstance(c["protected_allowed"], bool):
        problems.append("protected_allowed: needs true or false")
    # Optional: "metering" is "net_billing" (the 2026 rule, default) or "net_metering" (the old rule, still
    # held by homes whose contract predates 9 Feb 2026), which also needs net_metering_excess_pkr_per_kwh.
    if c.get("metering", "net_billing") not in ("net_billing", "net_metering"):
        problems.append('metering: needs "net_billing" or "net_metering"')
    elif c.get("metering") == "net_metering" and not num(c.get("net_metering_excess_pkr_per_kwh")):
        problems.append("net_metering_excess_pkr_per_kwh: needs a number of at least 0 when metering is net_metering")
    # Optional: "bills_are" says what monthly_kwh means. "demand" (default): everything the home would use, outage
    # hours included. "grid_on_purchases": the units on a bill of a home with no backup, i.e. use in grid-on hours
    # only; demand is then scaled up so that the no-solar home buys exactly the billed units.
    if c.get("bills_are", "demand") not in ("demand", "grid_on_purchases"):
        problems.append('bills_are: needs "demand" or "grid_on_purchases"')
    for key, n in [("a1_slabs", None), ("a1_protected_slabs", 2)]:
        slabs = c[key]
        tops = [s[0] for s in slabs[:-1]] if isinstance(slabs, list) else []
        ok = (isinstance(slabs, list) and len(slabs) >= 1 and (n is None or len(slabs) == n)
              and all(isinstance(s, list) and len(s) == 3 and all(num(x) for x in s[1:]) for s in slabs)
              and all(num(t) for t in tops) and tops == sorted(set(tops)))
        last_ok = ok and (slabs[-1][0] is None if key == "a1_slabs" else num(slabs[-1][0]) and slabs[-1][0] > slabs[0][0])
        if not last_ok:
            ending = "the last top is null (no upper limit)" if key == "a1_slabs" else "both tops are numbers"
            problems.append(f"{key}: needs [top units, rate, fixed charge per kW] rows with rising tops; {ending}")
    # A misspelt optional key would otherwise be ignored without a word (keys starting with _ are notes).
    optional = ["metering", "net_metering_excess_pkr_per_kwh", "bills_are"]
    unknown = [k for k in c if k not in keys + optional and not k.startswith("_")]
    if unknown:
        problems.append(f"unknown key: {', '.join(unknown)} (check the spelling; optional keys are {', '.join(optional)})")
    return problems


def load_inputs(path=os.path.join(HERE, "inputs.json")):
    """Read and check an inputs file; stop with a list of every problem if it isn't usable."""
    global eff
    try:
        with open(path) as fh:
            c = json.load(fh)
    except FileNotFoundError:
        raise SystemExit(f"{path} not found")
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path} is not valid JSON: {e}")
    if not isinstance(c, dict):
        raise SystemExit(f"{path} can't be used: it needs to be one {{...}} object of named inputs")
    problems = check_inputs(c)
    if problems:
        raise SystemExit(f"{path} can't be used:\n- " + "\n- ".join(problems))
    cfg.clear()
    cfg.update(c)
    outage.clear()
    outage.update(c["outage_hours"])
    grid_hours.clear()
    grid_hours.update(c["grid_charge_hours"])
    eff = c["battery_round_trip_efficiency"] ** 0.5  # split loss between charge and discharge


load_inputs()


def read_pv(year):
    with open(os.path.join(HERE, "data", f"pvgis_rawalpindi_{year}_1kwp.json")) as fh:
        pv = json.load(fh)["outputs"]["hourly"]
    pv_utc = [h["P"] / 1000 for h in pv]  # PVGIS gives W for 1 kWp; 1 h steps -> kWh
    # PVGIS times are UTC; Pakistan is UTC+5, so local hour t is UTC hour t-5.
    return pv_utc[-5:] + pv_utc[:-5]


def build_load(year):
    # Each month's billed units spread over its days with the daily shape.
    shape_sum = sum(cfg["daily_shape"])
    if cfg.get("bills_are", "demand") == "grid_on_purchases":
        # the billed units cover grid-on hours only, so spread them over the grid-on part of the shape
        on = sum(x for h, x in enumerate(cfg["daily_shape"]) if h not in outage)
        shape_sum = on if on > 0 else shape_sum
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
    """Sum of 12 monthly bills; exports are credited each month (no GST on the credit).

    Net billing (default): every imported unit is billed, every exported unit earns export_pkr_per_kwh.
    Net metering (old rule): exported units first cancel imported units of the same month, and only the excess
    earns net_metering_excess_pkr_per_kwh. Exports happen in daylight, before the evening peak, so they cancel
    off-peak units first (only matters for time-of-use at 5 kW and above).
    """
    rate = cfg["export_pkr_per_kwh"]
    if cfg.get("metering", "net_billing") == "net_metering":
        rate = cfg["net_metering_excess_pkr_per_kwh"]
        net_units, net_peak, excess = [], [], []
        for u, p, e in zip(units, peak_units, exported):
            offpeak = u - p
            rest = max(0.0, e - offpeak)  # exports left after cancelling off-peak units
            net_peak.append(max(0.0, p - rest))
            net_units.append(max(0.0, offpeak - e) + net_peak[-1])
            excess.append(max(0.0, rest - p))
        units, peak_units, exported = net_units, net_peak, excess
    if cfg["tariff_mode"] == "flat":
        return sum(units) * cfg["tariff_pkr_per_kwh"] - sum(exported) * rate
    top_protected = cfg["a1_protected_slabs"][-1][0]
    units = [round(u) for u in units]  # the meter bills whole units, so 300.4 units stays in the 201-300 slab
    total = 0.0
    for m in range(12):
        # Protected: this month and the 6 before it all at or under 200 units. The year wraps round
        # (January looks back at July-December), i.e. the same use pattern every year.
        protected = (cfg["protected_allowed"] and cfg["sanctioned_load_kw"] < 5
                     and all(units[(m - k) % 12] <= top_protected for k in range(7)))
        total += a1_month_bill(units[m], peak_units[m], max_kw[m], protected) - exported[m] * rate
    return total


def simulate(pv, load, panel_kw, battery_kwh, trace=None, stats=None, lookahead=None):
    """trace: an optional list; gets the battery's stored kWh at the end of every hour.
    stats: an optional dict; gets how OFTEN outage load went unserved, which covered % hides:
    unserved_hours, days_with_unserved and worst_day_unserved_kwh.
    lookahead: hours. If given, the battery follows the outage schedule instead of a fixed reserve: while the grid
    is on it is free to serve the home, except in the `lookahead` hours before a scheduled outage, when it holds
    (and the grid tops it up to) what the coming outage block needs, forecast from the same hours the day before."""
    usable = battery_kwh * cfg["battery_usable_fraction"]
    soc = 0.0  # start empty so a battery alone can't look like a saving
    bought = sold = unserved = outage_load = 0.0
    months = month_of_hour(len(load))
    units, peak_units, max_kw, exported = [0.0] * 12, [0.0] * 12, [0.0] * 12, [0.0] * 12
    day_short = {}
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
        if grid_on and lookahead is not None:
            floor = min(usable, outage_need(load, t, lookahead) / eff)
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
            short = need + max(0.0, load[t] - cfg["inverter_kw"])
            unserved += short
            if stats is not None and short > 1e-9:
                stats["unserved_hours"] = stats.get("unserved_hours", 0) + 1
                day_short[t // 24] = day_short.get(t // 24, 0.0) + short
        if trace is not None:
            trace.append(soc)
    covered = 1 - unserved / outage_load if outage_load else 1.0
    if stats is not None:
        stats.setdefault("unserved_hours", 0)
        stats["days_with_unserved"] = len(day_short)
        stats["worst_day_unserved_kwh"] = max(day_short.values(), default=0.0)
    bill = yearly_bill(units, peak_units, max_kw, exported)
    capex = panel_kw * cfg["panel_pkr_per_kw"] + battery_kwh * cfg["battery_pkr_per_kwh"]
    return covered, bought, sold, bill, capex


def outage_need(load, t, lookahead):
    """kWh the next outage block needs, if it starts within `lookahead` hours of hour t (else 0).
    Forecast: the same hours one day earlier (the home's real use is not known in advance)."""
    for k in range(1, lookahead + 1):
        if (t + k) % 24 in outage:
            need, j = 0.0, t + k
            while j % 24 in outage and j < t + k + 24:
                past = j - 24 if j >= 24 else j
                need += min(load[past % len(load)], cfg["inverter_kw"])
                j += 1
            return need
    return 0.0


def main():
    ap = argparse.ArgumentParser(description="Size panels and battery for one home under load-shedding.")
    ap.add_argument("--inputs", default=os.path.join(HERE, "inputs.json"), help="inputs file (default: inputs.json)")
    ap.add_argument("--out", default=os.path.join(HERE, "results"), help="folder for the CSVs (default: results)")
    args = ap.parse_args()
    load_inputs(args.inputs)
    out = args.out
    if os.path.exists(out) and not os.path.isdir(out):
        raise SystemExit(f"--out {out} is a file; give a folder")
    os.makedirs(out, exist_ok=True)
    rows = []
    for year in YEARS:
        pv, load = read_pv(year), build_load(year)
        assert len(load) == len(pv), (year, len(load), len(pv))
        # Without solar you only buy power while the grid is on; outage hours simply go dark.
        baseline_bill = simulate(pv, load, 0, 0)[3]
        for p in cfg["panel_sizes_kw"]:
            for b in cfg["battery_sizes_kwh"]:
                st = {}
                covered, bought, sold, bill, capex = simulate(pv, load, p, b, stats=st)
                saving = baseline_bill - bill
                payback = round(capex / saving, 1) if saving >= 1 and capex > 0 else ""
                rows.append([year, p, b, round(100 * covered, 1), round(bought), round(sold),
                             round(bill), round(saving), round(capex), payback,
                             "yes" if p <= cfg["sanctioned_load_kw"] else "no",
                             st["days_with_unserved"], st["unserved_hours"]])
        print(f"{year}: load {sum(load):.0f} kWh, PV yield {sum(pv):.0f} kWh per kWp")

    with open(os.path.join(out, "sizing.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year", "panel_kw", "battery_kwh", "outage_load_covered_pct", "grid_kwh_bought",
                    "kwh_exported", "yearly_bill_pkr", "saving_vs_no_solar_pkr", "capex_pkr", "payback_years",
                    "panels_within_sanctioned_load",  # net billing allows panels up to the sanctioned load only
                    "days_with_unserved_load", "unserved_hours"])
        w.writerows(rows)

    # Spread over the weather years: size for the worst year, not the average one.
    with open(os.path.join(out, "spread.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["panel_kw", "battery_kwh", "covered_pct_worst", "covered_pct_best",
                    "payback_years_best", "payback_years_worst", "days_with_unserved_worst"])
        for p in cfg["panel_sizes_kw"]:
            for b in cfg["battery_sizes_kwh"]:
                same = [r for r in rows if r[1] == p and r[2] == b]
                cov = [r[3] for r in same]
                pay = [r[9] for r in same if r[9] != ""]
                w.writerow([p, b, min(cov), max(cov),
                            min(pay) if len(pay) == len(same) else "",
                            max(pay) if len(pay) == len(same) else "", max(r[11] for r in same)])
    print(f"Wrote {os.path.join(out, 'sizing.csv')} and spread.csv")


if __name__ == "__main__":
    main()
