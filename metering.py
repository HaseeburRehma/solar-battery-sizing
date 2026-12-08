"""What the switch from net metering to net billing (9 Feb 2026) did to the value of solar and of a battery.

Same home, tariff and prices as feeders.py (IESCO A-1, 4 kW sanctioned load, installed hybrid prices), on IESCO's
4-hour schedules (off at 3, 9, 15 and 21 h; 58 feeders). That is one of six near-equal 4-hour rotations (58-60 feeders
each); the others move the 3 kW net-billing payback by up to ~0.4 years. All five weather years.
- net billing (new users since 9 Feb 2026): every imported unit billed, exports earn Rs 10 (reports say 8.13-11).
- net metering (homes with an older contract, until it ends): exports cancel same-month imports unit for unit;
  only the excess earns Rs 25.32 (Profit, 10 Feb 2026; other reports Rs 26-27).
Output: results/metering.csv, and a summary printed per set-up (worst-best over the five years).
"""
import csv
import os

import feeders
import simulate as m

OUTAGES = [3, 9, 15, 21]
RULES = {"net_billing": {"metering": "net_billing"},
         "net_metering": {"metering": "net_metering", "net_metering_excess_pkr_per_kwh": 25.32}}
SETUPS = [(3, 0), (3, 5), (4, 0), (4, 5)]  # (panel kW, battery kWh); 4 kW = the sanctioned load, net billing's cap


def main():
    rows = []
    for year in m.YEARS:
        m.load_inputs()
        m.cfg.update(feeders.SOURCED)
        m.cfg.update(battery_reserve_fraction=0, grid_charge_kw=0)
        m.outage.clear()
        m.outage.update(OUTAGES)
        pv, load = m.read_pv(year), m.build_load(year)
        for rule, settings in RULES.items():
            m.cfg.update(settings)
            dark_bill = m.simulate(pv, load, 0, 0)[3]
            for panel, battery in SETUPS:
                covered, bought, sold, bill, capex = m.simulate(pv, load, panel, battery)
                saving = dark_bill - bill
                rows.append({"year": year, "rule": rule, "panel_kw": panel, "battery_kwh": battery,
                             "kwh_exported": round(sold), "yearly_bill_pkr": round(bill),
                             "saving_pkr": round(saving), "capex_pkr": round(capex),
                             "payback_years": round(capex / saving, 1) if saving >= 1 else ""})
    with open(os.path.join(m.HERE, "results", "metering.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def span(values, fmt):
        return f"{fmt.format(min(values))}-{fmt.format(max(values))}"

    for panel, battery in SETUPS:
        line = f"{panel} kW + {battery:>3} kWh:"
        for rule in RULES:
            sel = [r for r in rows if r["rule"] == rule and r["panel_kw"] == panel and r["battery_kwh"] == battery]
            line += (f"  {rule}: saving Rs {span([r['saving_pkr'] for r in sel], '{:,}')}, "
                     f"payback {span([r['payback_years'] for r in sel], '{}')} y")
        print(line)
    for panel in sorted({p for p, _ in SETUPS}):
        for rule in RULES:
            gain = [b["saving_pkr"] - a["saving_pkr"] for a in rows for b in rows
                    if a["rule"] == b["rule"] == rule and a["year"] == b["year"] and a["panel_kw"] == b["panel_kw"] == panel
                    and a["battery_kwh"] == 0 and b["battery_kwh"] == 5]
            print(f"Adding 5 kWh to {panel} kW under {rule}: bill saving rises by Rs {span(gain, '{:,}')} a year")
    print("Wrote results/metering.csv")


if __name__ == "__main__":
    main()
