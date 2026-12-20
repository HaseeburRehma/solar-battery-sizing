"""Checks for real_homes_more.py. Run: python3 -m unittest -v"""
import csv
import os
import unittest

import feeder_study as FS
import real_homes as R
import real_homes_more as X
import schedule_rule as SR
import simulate as m


class MoreOnRealHomes(unittest.TestCase):
    def test_the_leap_day_repeats_the_28th(self):
        year = X.with_leap_day(list(range(8760)))
        self.assertEqual(len(year), 8784)
        self.assertEqual(year[58 * 24:59 * 24], year[59 * 24:60 * 24])
        self.assertEqual(year[60 * 24], 59 * 24)                      # 1 March follows

    def test_one_draw_is_the_draw_of_real_homes(self):
        loads = {7: [float(t) for t in range(8760)], 9: [2.0 * t for t in range(8760)]}
        n = X.pick_homes([7, 9], FS.SEED)
        self.assertEqual(sum(n.values()), FS.N_HOMES)
        series = {(h, s): [loads[h][(t - s) % 8760] for t in range(8760)] for h in loads for s in (-1, 0, 1)}
        want = [sum(x) for x in zip(*R.feeder_of_real_homes(loads, 8760))]
        self.assertEqual(X.total(n, series), want)

    def test_the_example_home_gives_the_published_schedule_results(self):
        SR.setup_inputs()
        got = X.home_values(m.build_load, 4, [(3, 9, 15, 21)])
        with open(os.path.join(m.HERE, "results", "schedule_rule_npv.csv")) as fh:
            want = {r["setup"]: r for r in csv.DictReader(fh)}
        for k in X.NAMES[1:]:
            for base in ("no_backup", "ups_owned"):
                self.assertEqual(got[f"{k}_npv10_{base}_pkr"], int(want[k][f"npv_{base}_10pct_pkr"]))

    def test_the_rule_is_short_when_today_is_not_like_yesterday(self):
        """One dark hour a day; use in it jumps from 0.1 to 1 kWh every second day."""
        SR.setup_inputs()
        m.outage.clear()
        m.outage.add(20)
        load = [(1.0 if t // 24 % 2 else 0.1) if t % 24 == 20 else 0.5 for t in range(8760)]
        rule = {"s": X.SETUPS["solar_3kW_2.5kWh_schedule_aware"]}
        night = [0.0] * 8760
        forecast = SR.run(night, load, [20], rule)[1]["s"][0]
        old, m.outage_need = m.outage_need, X.real_need
        try:
            known = SR.run(night, load, [20], rule)[1]["s"][0]
        finally:
            m.outage_need = old
        self.assertLess(forecast, 0.25)
        self.assertGreater(known, 0.99)


if __name__ == "__main__":
    unittest.main()
