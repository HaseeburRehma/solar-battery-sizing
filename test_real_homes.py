"""Checks for real_homes.py: the data rules and the link to the feeder test. Run: python3 -m unittest -v"""
import csv
import os
import unittest

import feeder_study as FS
import feeders as F
import real_homes as R
import simulate as m


def moving(n, kw=1.0):
    """n minute readings around kw that never sit still."""
    return [kw + 0.001 * (i % 2) for i in range(n)]


class DataRules(unittest.TestCase):
    def test_fifteen_unchanged_minutes_are_not_recorded_fourteen_are(self):
        kw = moving(20) + [0.7] * 15 + moving(20) + [0.7] * 14 + moving(5)
        ok = R.recorded(kw)
        self.assertEqual(ok[20:35], [False] * 15)
        self.assertEqual(sum(ok), len(kw) - 15)
        self.assertFalse(any(R.recorded([0.70000] * 8 + [0.70004] * 8)))  # 0.04 W is not a move
        self.assertTrue(all(R.recorded([0.7] * 8 + [0.7001] * 8)))          # 0.1 W is

    def test_an_hour_needs_thirty_recorded_minutes(self):
        hour_ok = moving(30, 2.0) + [5.0] * 30       # 30 recorded minutes at about 2 kW, then 30 stuck at 5 kW
        hour_bad = moving(29, 2.0) + [5.0] * 31
        a, b = R.hours_from_minutes(hour_ok + hour_bad)
        self.assertAlmostEqual(a, 2.0005, places=4)   # the stuck 5 kW is left out, not averaged in
        self.assertIsNone(b)

    def test_june_to_may_becomes_january_to_december(self):
        year = list(range(8760))                      # hour 0 = 1 June
        cal = R.calendar_order(year)
        self.assertEqual(len(cal), 8760)
        self.assertEqual(cal[0], 214 * 24)            # 1 January is 214 days after 1 June
        self.assertEqual(cal[151 * 24], 0)            # 1 June sits after January to May (151 days)
        self.assertEqual(sorted(cal), year)

    def test_a_gap_gets_the_same_hour_of_the_same_month(self):
        hours = [float(t % 24) + (10 if R.MONTHS[t] == 6 else 0) for t in range(8760)]
        july_3pm = next(t for t in range(8760) if R.MONTHS[t] == 6 and t % 24 == 15)
        hours[july_3pm] = None
        hours[40] = None                              # 2 January, 16:00
        self.assertAlmostEqual(min(R.month_shares(hours)), 743 / 744)
        filled = R.fill(hours)
        self.assertEqual(filled[july_3pm], 25.0)
        self.assertEqual(filled[40], 16.0)
        self.assertEqual(sum(x is None for x in filled), 0)

    def test_sanctioned_load_follows_the_connection(self):
        self.assertEqual(R.sanctioned_load(3.2, "3 phase"), 5)    # three-phase: at least 5 kW, time-of-use
        self.assertEqual(R.sanctioned_load(9.2, "3 phase"), 10)
        self.assertEqual(R.sanctioned_load(2.6, "1 phase"), 3)
        self.assertEqual(R.sanctioned_load(5.5, "1 phase"), 4)    # not three-phase: stays on the slab tariff
        self.assertEqual(R.sanctioned_load(4.4, "2 phase"), 4)

    def test_shape_shares(self):
        flat = R.shape([1.0] * 8760)
        self.assertEqual((flat["yearly_kwh"], flat["use_9_to_17h_pct"], flat["use_18_to_23h_pct"], flat["use_0_to_6h_pct"]),
                         (8760, 33.3, 25.0, 29.2))
        self.assertEqual(flat["highest_month_over_lowest"], 1.1)  # 31 days over 28


class OnTheModel(unittest.TestCase):
    def setUp(self):
        m.load_inputs()

    def test_the_example_home_gives_the_published_feeder_numbers(self):
        """run_home on the example load must repeat results/feeders_summary.csv, or the comparison is not like for like."""
        feeders = F.read_schedule(F.XLSX)
        m.cfg.update(F.SOURCED)
        got = R.run_home(m.read_pv(F.YEAR), m.build_load(F.YEAR), F.SOURCED["sanctioned_load_kw"], feeders)
        with open(os.path.join(m.HERE, "results", "feeders_summary.csv")) as fh:
            want = {(r["level_h"], r["setup"]): r for r in csv.DictReader(fh)}
        for lvl in ("2", "4", "6"):
            self.assertEqual(got[f"{lvl}h_3kW_2.5kWh_backup_covered_worst_pct"], float(want[(lvl, "solar_3kW_2.5kWh_backup_grid_charge")]["covered_pct_worst"]))
            self.assertEqual(got[f"{lvl}h_3kW_no_battery_saving_vs_ups_pkr"], int(want[(lvl, "solar_3kW_no_battery")]["median_saving_vs_ups_pkr"]))
            self.assertEqual(got[f"{lvl}h_3kW_5kWh_all_day_payback_ups_owned_y"], float(want[(lvl, "solar_3kW_5kWh_all_day")]["payback_years_ups_already_owned"]))
        self.assertEqual(got["4h_smallest_battery_for_99pct_kwh"], 2.5)

    def test_a_home_that_draws_more_needs_a_bigger_battery(self):
        pv = m.read_pv(F.YEAR)
        m.cfg.update(F.SOURCED)
        one_block = [(0, 1, 2, 3)]                                  # four dark hours in a row, at night
        self.assertEqual(R.smallest_battery(pv, [0.4] * 8760, one_block), 2.5)   # 1.6 kWh needed, 2 kWh usable
        self.assertEqual(R.smallest_battery(pv, [1.0] * 8760, one_block), 7.5)   # 4 kWh needed: 5 kWh holds 4 but loses some on the way out
        self.assertIsNone(R.smallest_battery(pv, [6.0] * 8760, one_block))       # above the 5 kW inverter: never fully lit

    def test_the_feeder_is_made_of_measured_homes(self):
        loads = {7: [float(t) for t in range(8760)], 9: [float(-t) for t in range(8760)]}
        H = R.feeder_of_real_homes(loads, 8760)
        self.assertEqual(len(H), FS.N_HOMES)
        for h in H:
            base = loads[7] if h[100] > 0 else loads[9]
            self.assertTrue(any(h == [base[(t - s) % 8760] for t in range(8760)] for s in (-1, 0, 1)))
        self.assertTrue(any(h[100] > 0 for h in H) and any(h[100] < 0 for h in H))


if __name__ == "__main__":
    unittest.main()
