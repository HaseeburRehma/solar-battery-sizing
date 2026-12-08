"""Lifetime value of the metering.py set-ups: net present value and discounted payback over 25 years.

Simple payback (price / first-year saving) ignores that panels slowly lose output and that batteries and the
inverter must be replaced inside the system's life. This adds those, in real terms (constant 2026 rupees, so no
tariff escalation; a real discount rate instead of a nominal one).

Input:  results/metering.csv (run metering.py first). The worst weather year's saving is used for each set-up.
Output: results/npv.csv, one row per rule x set-up x discount rate.
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LIFE_YEARS = 25
PV_DEGRADATION = 0.005       # ASSUMPTION: output falls 0.5% a year (typical panel warranty); applied to the saving
BATTERY_LIFE_YEARS = 10      # ASSUMPTION: LiFePO4 replaced in years 10 and 20, at today's price (no price fall)
BATTERY_PKR_PER_KWH = 55000  # as feeders.SOURCED (dealer listings, Nov 2026)
INVERTER_YEAR = 12           # ASSUMPTION: hybrid inverter replaced once
INVERTER_PKR = 150000        # ASSUMPTION: near the low end of dealer prices for a 6 kW hybrid inverter (Rs 140-275k)
DISCOUNT_RATES = [0.05, 0.10, 0.15]  # real rates; the result changes a lot with this, so all three are shown


def cash_flows(capex, saving, battery_kwh):
    """Year 0..LIFE_YEARS cash flows in PKR (negative = money out)."""
    flows = [-capex]
    for year in range(1, LIFE_YEARS + 1):
        f = saving * (1 - PV_DEGRADATION) ** (year - 1)
        if battery_kwh and year % BATTERY_LIFE_YEARS == 0 and year < LIFE_YEARS:
            f -= battery_kwh * BATTERY_PKR_PER_KWH
        if year == INVERTER_YEAR:
            f -= INVERTER_PKR
        flows.append(f)
    return flows


def npv(flows, rate):
    return sum(f / (1 + rate) ** t for t, f in enumerate(flows))


def discounted_payback(flows, rate):
    """First year in which the discounted running total turns positive and stays positive; None if never."""
    total, first = 0.0, None
    for t, f in enumerate(flows):
        total += f / (1 + rate) ** t
        if total >= 0 and first is None:
            first = t
        elif total < 0:
            first = None
    return first


def main():
    with open(os.path.join(HERE, "results", "metering.csv")) as fh:
        rows = list(csv.DictReader(fh))
    out = []
    keys = sorted({(r["rule"], float(r["panel_kw"]), float(r["battery_kwh"])) for r in rows})
    for rule, panel, battery in keys:
        sel = [r for r in rows if r["rule"] == rule and float(r["panel_kw"]) == panel and float(r["battery_kwh"]) == battery]
        worst = min(sel, key=lambda r: float(r["saving_pkr"]))
        flows = cash_flows(float(worst["capex_pkr"]), float(worst["saving_pkr"]), battery)
        for rate in DISCOUNT_RATES:
            pb = discounted_payback(flows, rate)
            out.append({"rule": rule, "panel_kw": panel, "battery_kwh": battery, "real_discount_rate": rate,
                        "capex_pkr": round(flows[0] * -1), "first_year_saving_pkr": round(float(worst["saving_pkr"])),
                        "npv_pkr": round(npv(flows, rate)),
                        "discounted_payback_years": pb if pb is not None else "never"})
    with open(os.path.join(HERE, "results", "npv.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    for r in out:
        print(f"{r['rule']:12s} {r['panel_kw']:g} kW + {r['battery_kwh']:g} kWh  r={r['real_discount_rate']:.0%}: "
              f"NPV Rs {r['npv_pkr']:>10,}  discounted payback {r['discounted_payback_years']}"
              f"{' y' if r['discounted_payback_years'] != 'never' else ''}")
    print("Wrote results/npv.csv")


if __name__ == "__main__":
    main()
