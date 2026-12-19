"""Feeder-level study (added 8 Dec 2026): how many batteries kept for outages does a feeder need before its
scheduled load-shedding stops mattering?

One feeder, 100 homes. ASSUMPTION: the homes are the example home scaled up or down (lognormal, median 1, spread
0.4, kept between 0.4x and 2.5x) with their daily routine shifted by up to an hour either way; real homes on one
feeder are not known. Every battery is the UPS of feeders.py: 2.5 kWh (2 kWh usable), charged from the grid at
1 kW whenever the power is on, used only in outages, no solar.

Two questions, on every distinct IESCO schedule at 2, 4 and 6 hours a day (2019):
1. Share of the feeder's outage load that stays lit, for 0-100 batteries, (a) when each battery serves only its own
   home, as today, and (b) if the batteries could be shared across the feeder during outages (a feeder that keeps
   running on its own batteries, i.e. a community battery; not allowed on IESCO's grid today).
2. What the batteries do to the feeder when the power comes back: they all recharge at once. How much higher is
   the feeder's highest hour of the year, and does charging them slowly (0.3 kW) avoid that?
Output: results/feeder_study.csv (per level x schedule x number of batteries), results/feeder_study_summary.csv
"""
import csv
import math
import os
import random
import statistics

import feeders as F
import simulate as m

N_HOMES = 100
SEED = 5
SPREAD = 0.4
BATTERY_KWH, CHARGER_KW = 2.5, 1.0
SLOW_KW = 0.3  # a slower charger: 2 kWh back in about 7 hours
STEPS = list(range(0, N_HOMES + 1, 5))


def homes(base, rng):
    out = []
    for _ in range(N_HOMES):
        scale = min(2.5, max(0.4, math.exp(rng.gauss(0, SPREAD))))
        shift = rng.choice([-1, 0, 1])
        out.append([base[(t - shift) % len(base)] * scale for t in range(len(base))])
    return out


def ups(load, out_hours, n=1, charger_kw=CHARGER_KW):
    """n pooled batteries serving `load`. Returns (served outage kWh, outage kWh, grid charging per hour)."""
    usable = n * BATTERY_KWH * m.cfg["battery_usable_fraction"]
    eff = m.cfg["battery_round_trip_efficiency"] ** 0.5
    soc = served = need_total = 0.0
    charge = [0.0] * len(load)
    for t, x in enumerate(load):
        if t % 24 in out_hours:
            give = min(x, soc * eff)
            soc -= give / eff
            served += give
            need_total += x
        else:
            c = min(n * charger_kw, max(0.0, usable - soc) / eff)
            soc += c * eff
            charge[t] = c
    return served, need_total, charge


def main(H=None, out="feeder_study"):
    """H: 100 hourly home loads to use instead of the scaled example home (real_homes.py passes measured ones)."""
    m.load_inputs()
    m.cfg.update(F.SOURCED)
    base = m.build_load(F.YEAR)
    H = H or homes(base, random.Random(SEED))
    order = random.Random(SEED + 1).sample(range(N_HOMES), N_HOMES)  # which homes buy a battery first
    feeder_load = [sum(h[t] for h in H) for t in range(len(base))]
    schedules = {}
    for f in F.read_schedule(F.XLSX):
        for lvl in F.LEVELS:
            if len(f["hours"][lvl]) == lvl:
                schedules.setdefault((lvl, tuple(f["hours"][lvl])), 0)
                schedules[(lvl, tuple(f["hours"][lvl]))] += 1
    rows = []
    for (lvl, hrs), n_feeders in sorted(schedules.items()):
        out_h = set(hrs)
        own = [ups(h, out_h) for h in H]
        outage_kwh = sum(o[1] for o in own)
        grid = [0.0 if t % 24 in out_h else x for t, x in enumerate(feeder_load)]  # no batteries: outage hours dark
        peak0 = max(grid)
        added = 0
        for k in range(0, N_HOMES + 1):
            if k > 0:
                ch = own[order[k - 1]][2]
                grid = [g + c for g, c in zip(grid, ch)]
            if k not in STEPS:
                continue
            lit_own = sum(own[i][0] for i in order[:k]) / outage_kwh
            lit_pool = ups(feeder_load, out_h, k)[0] / outage_kwh if k else 0.0
            peak = max(grid)
            rows.append({"level_h": lvl, "outage_hours": " ".join(map(str, hrs)), "feeders": n_feeders, "batteries": k,
                         "lit_pct_own_home_only": round(100 * lit_own, 1), "lit_pct_shared": round(100 * lit_pool, 1),
                         "feeder_peak_kw": round(peak, 1), "peak_rise_pct": round(100 * (peak / peak0 - 1), 1),
                         "peak_hour_is_after_an_outage": (grid.index(peak) - 1) % 24 in out_h})
        # every home with a slow charger
        slow = [ups(h, out_h, charger_kw=SLOW_KW) for h in H]
        g = [0.0 if t % 24 in out_h else x for t, x in enumerate(feeder_load)]
        g = [a + sum(s[2][t] for s in slow) for t, a in enumerate(g)]
        rows.append({"level_h": lvl, "outage_hours": " ".join(map(str, hrs)), "feeders": n_feeders,
                     "batteries": f"{N_HOMES}, slow {SLOW_KW} kW chargers",
                     "lit_pct_own_home_only": round(100 * sum(s[0] for s in slow) / outage_kwh, 1), "lit_pct_shared": "",
                     "feeder_peak_kw": round(max(g), 1), "peak_rise_pct": round(100 * (max(g) / peak0 - 1), 1),
                     "peak_hour_is_after_an_outage": (g.index(max(g)) - 1) % 24 in out_h})
    with open(os.path.join(m.HERE, "results", f"{out}.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def first(sel, col, pct):
        return next((r["batteries"] for r in sel if r[col] >= pct), None)

    summary = []
    for lvl in F.LEVELS:
        scheds = sorted({r["outage_hours"] for r in rows if r["level_h"] == lvl})
        per = [[r for r in rows if r["level_h"] == lvl and r["outage_hours"] == s and isinstance(r["batteries"], int)]
               for s in scheds]
        slow = [r for r in rows if r["level_h"] == lvl and not isinstance(r["batteries"], int)]
        row = {"level_h": lvl, "schedules": len(scheds)}
        for target in (90, 99):
            for col, name in (("lit_pct_own_home_only", "own_home"), ("lit_pct_shared", "shared")):
                need = [first(sel, col, target) for sel in per]
                row[f"batteries_for_{target}pct_lit_{name}_median"] = (statistics.median(need) if None not in need
                                                                       else f"over {N_HOMES} on {need.count(None)} schedules")
                row[f"batteries_for_{target}pct_lit_{name}_worst"] = max(need) if None not in need else f"over {N_HOMES}"
        row["lit_pct_100_batteries_own_home_worst"] = min(sel[-1]["lit_pct_own_home_only"] for sel in per)
        for k in (20, 50, 100):
            rise = [next(r["peak_rise_pct"] for r in sel if r["batteries"] == k) for sel in per]
            row[f"peak_rise_pct_{k}_batteries_median"] = round(statistics.median(rise), 1)
            row[f"peak_rise_pct_{k}_batteries_max"] = max(rise)
        row["schedules_peaking_right_after_an_outage_100_batteries"] = sum(sel[-1]["peak_hour_is_after_an_outage"] for sel in per)
        row["slow_chargers_peak_rise_pct_max"] = max(r["peak_rise_pct"] for r in slow)
        row["slow_chargers_lit_pct_worst"] = min(r["lit_pct_own_home_only"] for r in slow)
        summary.append(row)
    with open(os.path.join(m.HERE, "results", f"{out}_summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    for s in summary:
        print(s)
    scales = sorted(sum(h) / sum(base) for h in H)
    print(f"{N_HOMES} homes, yearly use {min(scales):.2f}-{max(scales):.2f}x the example home (median {statistics.median(scales):.2f}); "
          f"{len(schedules)} level x schedule cases. Wrote results/{out}.csv and {out}_summary.csv")


if __name__ == "__main__":
    main()
