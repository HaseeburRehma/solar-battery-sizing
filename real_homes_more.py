"""Two follow-ups on the measured homes of real_homes.py (20 Dec 2026).

1. The battery that follows the outage schedule, and lifetime value. real_homes.py ran neither on measured homes.
   Same set-ups, 3-hour lookahead, 1 kW charger, prices and 25-year cash flows as schedule_rule.py and npv_setups.py;
   only the home changes. The rule forecasts an outage's need from the same hours the day before; a second run
   gives it the home's real use instead, to show how much of any shortfall is the forecast. Cover: the worst of the six 4-hour schedules, 2019 sun. Value: the 4-hour rotation
   (3, 9, 15, 21 h), five weather years, the worst year's saving. In the leap year 2020, 29 February repeats the 28th.
2. The feeder of 100 measured homes, drawn 100 times. feeder_study.py draws its homes once (seed 5). With homes as
   different as these, the rise of the feeder's highest hour depends on which homes are drawn, so one draw is not
   a result. This repeats the draw with seeds 100 to 199 and reports the spread. First tried with 20 draws in a
   review of the single-draw figures, so the question came from the data, not before it.
   The "typical day" is one day on the 3/9/15/21 schedule, from the draw whose rise there is nearest the median.

Output: results/real_homes_schedule.csv (per home), results/real_homes_schedule_summary.csv,
        results/real_homes_feeder_draws.csv (per draw), results/real_homes_feeder_draws_summary.csv,
        results/real_homes_feeder_day.csv
Run:    python3 real_homes_more.py   (a few minutes; needs data/precon_hourly.csv, which is in the repo)
"""
import random
import statistics

import economics as e
import feeder_study as FS
import feeders as F
import real_homes as R
import schedule_rule as SR
import simulate as m

NAMES = ["ups_only_2.5kWh", "solar_3kW_no_battery", "solar_3kW_2.5kWh_backup_grid_charge", "solar_3kW_5kWh_all_day",
         "solar_3kW_2.5kWh_schedule_aware", "solar_3kW_5kWh_schedule_aware"]
SETUPS = {k: SR.SETUPS[k] for k in NAMES}
ROTATION = (3, 9, 15, 21)
DRAWS = range(100, 200)
FEB28 = 58 * 24  # first hour of 28 February


def with_leap_day(load):
    return load[:FEB28 + 24] + load[FEB28:]


def real_need(load, t, lookahead):
    """As simulate.outage_need, but with the real use of the coming outage block instead of the day before's."""
    for k in range(1, lookahead + 1):
        if (t + k) % 24 in m.outage:
            need, j = 0.0, t + k
            while j % 24 in m.outage and j < t + k + 24:
                need += min(load[j % len(load)], m.cfg["inverter_kw"])
                j += 1
            return need
    return 0.0


def home_values(load_of_year, sanctioned_kw, schedules):
    """One home: cover on the worst schedule and 25-year value at 10% for every set-up."""
    SR.setup_inputs()
    m.cfg["sanctioned_load_kw"] = sanctioned_kw
    pv = m.read_pv(F.YEAR)
    per = [SR.run(pv, load_of_year(F.YEAR), hrs, SETUPS)[1] for hrs in schedules]
    out = {f"{k}_covered_worst_pct": round(100 * min(p[k][0] for p in per), 1) for k in NAMES}
    aware = {k: s for k, s in SETUPS.items() if s.get("lookahead")}
    forecast, m.outage_need = m.outage_need, real_need
    try:
        per = [SR.run(pv, load_of_year(F.YEAR), hrs, aware)[1] for hrs in schedules]
    finally:
        m.outage_need = forecast
    out.update({f"{k}_if_use_were_known_covered_worst_pct": round(100 * min(p[k][0] for p in per), 1) for k in aware})
    years = [SR.run(m.read_pv(y), load_of_year(y), ROTATION, SETUPS) for y in m.YEARS]
    for k in NAMES:
        capex = years[0][1][k][2]
        for base, saving in (("no_backup", min(dark - res[k][1] for dark, res in years)),
                             ("ups_owned", min(res[NAMES[0]][1] - res[k][1] for _, res in years))):
            if base == "ups_owned" and k == NAMES[0]:
                continue
            out[f"{k}_npv10_{base}_pkr"] = round(e.npv(e.cash_flows(capex, saving, SETUPS[k]["battery"]), 0.10))
    return out


def schedule_on_homes(loads, info, schedules):
    SR.setup_inputs()
    example = home_values(m.build_load, F.SOURCED["sanctioned_load_kw"], schedules)
    rows = []
    for h in sorted(loads):
        both = {8760: loads[h], 8784: with_leap_day(loads[h])}
        rows.append({"house": h, **home_values(lambda y: both[8784 if y == 2020 else 8760],
                                               int(info[h]["sanctioned_load_kw_assumed"]), schedules)})
    SR.write("real_homes_schedule.csv", [{"house": "example home (inputs.json)", **example}] + rows)
    summary = []
    for key in example:
        v = [r[key] for r in rows]
        limit = R.LIT if key.endswith("pct") else 0
        summary.append({"measure": key, "example_home": example[key], "median": round(statistics.median(v), 1),
                        "lowest": min(v), "highest": max(v), "counted": f"at least {limit:g}", "homes": sum(x >= limit for x in v)})
    SR.write("real_homes_schedule_summary.csv", summary)


def pick_homes(names, seed):
    """100 homes with repeats, each shifted by up to an hour: {(house, shift): how many}. Same draw as real_homes.py."""
    rng, n = random.Random(seed), {}
    for _ in range(FS.N_HOMES):
        key = (rng.choice(names), rng.choice([-1, 0, 1]))
        n[key] = n.get(key, 0) + 1
    return n


def total(n, series):
    """Hourly sum over the drawn homes."""
    keys = list(n)
    return [sum(c * x for c, x in zip([n[k] for k in keys], hour)) for hour in zip(*(series[k] for k in keys))]


def draws(loads, cases):
    SR.setup_inputs()
    names = sorted(loads)
    L = {(h, s): [loads[h][(t - s) % 8760] for t in range(8760)] for h in names for s in (-1, 0, 1)}
    fast = {c: {k: FS.ups(x, set(c[1])) for k, x in L.items()} for c in cases}
    slow = {c: {k: FS.ups(x, set(c[1]), charger_kw=FS.SLOW_KW) for k, x in L.items()} for c in cases}
    fast_ch = {c: {k: v[2] for k, v in fast[c].items()} for c in cases}
    slow_ch = {c: {k: v[2] for k, v in slow[c].items()} for c in cases}
    rows, days = [], {}
    for seed in [FS.SEED, *DRAWS]:
        n = pick_homes(names, seed)
        load = total(n, L)
        res = []
        for c in cases:
            grid = [0.0 if t % 24 in c[1] else x for t, x in enumerate(load)]
            peak0 = max(grid)
            with_fast = [a + b for a, b in zip(grid, total(n, fast_ch[c]))]
            with_slow = [a + b for a, b in zip(grid, total(n, slow_ch[c]))]
            peak = max(with_fast)
            need = sum(q * fast[c][k][1] for k, q in n.items())
            shared = next((b for b in FS.STEPS[1:] if FS.ups(load, set(c[1]), b)[0] / need >= 0.9), 999)
            res.append({"level": c[0], "rise": 100 * (peak / peak0 - 1), "slow_rise": 100 * (max(with_slow) / peak0 - 1),
                        "lit": 100 * sum(q * fast[c][k][0] for k, q in n.items()) / need,
                        "slow_lit": 100 * sum(q * slow[c][k][0] for k, q in n.items()) / need,
                        "after": (with_fast.index(peak) - 1) % 24 in c[1], "shared": shared})
            if c == (4, ROTATION):
                d = with_fast.index(peak) // 24 * 24
                days[seed] = (res[-1]["rise"], d // 24, [x[d:d + 24] for x in (grid, with_fast, with_slow)], peak0, peak, max(with_slow))
        row = {"seed": seed}
        for lvl in F.LEVELS:
            row[f"{lvl}h_peak_rise_median_pct"] = round(statistics.median(r["rise"] for r in res if r["level"] == lvl), 1)
            for key in ("lit", "slow_lit"):
                row[f"{lvl}h_{key}_median_pct"] = round(statistics.median(r[key] for r in res if r["level"] == lvl), 1)
        row.update(peak_rise_max_pct=round(max(r["rise"] for r in res), 1), cases_peak_right_after_an_outage=sum(r["after"] for r in res),
                   rotation_4h_peak_rise_pct=round(days[seed][0], 1),
                   lit_100_own_batteries_lowest_pct=round(min(r["lit"] for r in res), 1),
                   lit_100_own_batteries_highest_pct=round(max(r["lit"] for r in res), 1),
                   shared_batteries_for_90pct_median=statistics.median(r["shared"] for r in res),
                   shared_batteries_for_90pct_worst=max(r["shared"] for r in res),
                   slow_chargers_peak_rise_max_pct=round(max(r["slow_rise"] for r in res), 1),
                   slow_chargers_lit_lowest_pct=round(min(r["slow_lit"] for r in res), 1))
        rows.append(row)
    SR.write("real_homes_feeder_draws.csv", rows)
    many = rows[1:]
    summary = []
    for key in list(rows[0])[1:]:
        v = sorted(r[key] for r in many)
        summary.append({"measure": key, "one_draw_seed_5": rows[0][key], "draws": len(v), "median": round(statistics.median(v), 1),
                        "lowest": v[0], "5th_lowest": v[4], "5th_highest": v[-5], "highest": v[-1]})
    SR.write("real_homes_feeder_draws_summary.csv", summary)
    mid = statistics.median(days[s][0] for s in DRAWS)
    seed = min(DRAWS, key=lambda s: abs(days[s][0] - mid))
    _, day, series, p0, p1, p2 = days[seed]
    SR.write("real_homes_feeder_day.csv", [{"seed": seed, "day_of_year": day + 1, "hour": h, "no_batteries_kw": round(a, 1),
                                           "batteries_kw": round(b, 1), "slow_chargers_kw": round(c, 1), "year_peak_no_batteries_kw": round(p0, 1),
                                           "year_peak_batteries_kw": round(p1, 1), "year_peak_slow_kw": round(p2, 1)}
                                          for h, (a, b, c) in enumerate(zip(*series))])


def main():
    loads, info = R.read_homes()
    feeders = F.read_schedule(F.XLSX)
    cases = sorted({(lvl, tuple(f["hours"][lvl])) for f in feeders for lvl in F.LEVELS if len(f["hours"][lvl]) == lvl})
    schedule_on_homes(loads, info, [c[1] for c in cases if c[0] == 4])
    draws(loads, cases)


if __name__ == "__main__":
    main()
