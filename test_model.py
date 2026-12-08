"""Checks for the model. Run: python3 -m unittest -v   (standard library only, takes about a second)"""
import copy
import os
import unittest

import economics
import feeders
import simulate as m

GST = 1.18


class Base(unittest.TestCase):
    def setUp(self):
        m.load_inputs()  # every test starts from the example inputs.json


class InputChecks(Base):
    def test_example_inputs_pass(self):
        self.assertEqual(m.check_inputs(m.cfg), [])

    def test_bad_inputs_are_named(self):
        cases = {
            "monthly_kwh": [100] * 11,
            "outage_hours": [21, 24],
            "battery_round_trip_efficiency": 1.5,
            "tariff_mode": "slabs",
            "a1_slabs": [[200, 28.91, 300], [100, 22.44, 275], [None, 47.2, 675]],
            "tou_peak_start_by_month": [22] * 12,
            "protected_allowed": "no",
        }
        for key, bad in cases.items():
            c = copy.deepcopy(m.cfg)
            c[key] = bad
            problems = m.check_inputs(c)
            self.assertTrue(problems and problems[0].startswith(key), (key, problems))

    def test_missing_key(self):
        c = copy.deepcopy(m.cfg)
        del c["gst"]
        self.assertEqual(m.check_inputs(c), ["missing: gst"])

    def test_user_slips_are_named(self):
        # found in the fresh-clone user test (TEST_SCENARIOS.md): these used to pass without a word
        slips = {"metring": "net_metering", "panel_sizes_kw": [], "inverter_kw": float("inf"), "gst": 18}
        for key, bad in slips.items():
            c = copy.deepcopy(m.cfg)
            c[key] = bad
            problems = m.check_inputs(c)
            self.assertTrue(problems and key in problems[0], (key, problems))

    def test_unreadable_file_is_named(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            fh.write('{"monthly_kwh": [1],}')
        for path, words in [(fh.name, "not valid JSON"), (fh.name + ".none", "not found")]:
            with self.assertRaises(SystemExit) as e:
                m.load_inputs(path)
            self.assertIn(words, str(e.exception))
        os.unlink(fh.name)


class Bills(Base):
    def setUp(self):
        super().setUp()
        m.cfg.update(tariff_mode="iesco_a1", sanctioned_load_kw=4, protected_allowed=False)

    def test_slab_edge(self):  # README: 300 units Rs 14,254; 301 units Rs 15,726
        self.assertAlmostEqual(m.a1_month_bill(300, 0, 0, False), (300 * 33.10 + 300 * 2.5 + 350 * 4) * GST)
        self.assertEqual(round(m.a1_month_bill(300, 0, 0, False)), 14254)
        self.assertEqual(round(m.a1_month_bill(301, 0, 0, False)), 15726)

    def test_protected(self):
        self.assertAlmostEqual(m.a1_month_bill(150, 0, 0, True), (100 * 10.54 + 50 * 13.01 + 150 * 2.5 + 300 * 4) * GST)

    def test_time_of_use(self):
        m.cfg["sanctioned_load_kw"] = 6  # fixed charge on max(50% of 6 kW, 2 kW demand) = 3 kW
        self.assertAlmostEqual(m.a1_month_bill(500, 100, 2, False),
                               (100 * 46.85 + 400 * 34.53 + 500 * 2.5 + 675 * 3) * GST)

    def test_whole_units_and_export_credit(self):
        zero = [0.0] * 12
        a = m.yearly_bill([300.4] + [0.0] * 11, zero, zero, [5.0] + [0.0] * 11)
        b = m.yearly_bill([300.0] + [0.0] * 11, zero, zero, [5.0] + [0.0] * 11)
        self.assertAlmostEqual(a, b)  # the meter bills whole units: still the 201-300 slab
        self.assertAlmostEqual(a, round(m.a1_month_bill(300, 0, 0, False), 6) + 11 * m.a1_month_bill(0, 0, 0, False)
                               - 5 * m.cfg["export_pkr_per_kwh"], places=4)

    def test_protected_needs_seven_low_months(self):
        m.cfg["protected_allowed"] = True
        zero = [0.0] * 12
        low = [150.0] * 12
        one_high = [150.0] * 11 + [250.0]  # December high: Jan-Jun look back at it and lose protection
        self.assertAlmostEqual(m.yearly_bill(low, zero, zero, zero), 12 * m.a1_month_bill(150, 0, 0, True))
        expected = 6 * m.a1_month_bill(150, 0, 0, False) + 5 * m.a1_month_bill(150, 0, 0, True) \
            + m.a1_month_bill(250, 0, 0, False)
        self.assertAlmostEqual(m.yearly_bill(one_high, zero, zero, zero), expected)


class NetMetering(Base):
    """The old rule: exports cancel same-month imports; only the excess earns the old buyback rate."""
    def setUp(self):
        super().setUp()
        m.cfg.update(metering="net_metering", net_metering_excess_pkr_per_kwh=25.32)
        self.zero = [0.0] * 12

    def month(self, units, exported, peak=0.0, kw=0.0):
        return m.yearly_bill([units] + self.zero[1:], [peak] + self.zero[1:], [kw] + self.zero[1:],
                             [exported] + self.zero[1:])

    def test_flat_netting_and_excess(self):  # flat Rs 50
        self.assertAlmostEqual(self.month(300, 100), 200 * 50)
        self.assertAlmostEqual(self.month(300, 400), -100 * 25.32)

    def test_a1_netting_drops_the_slab(self):  # 350 in, 100 out: billed as 250 units (201-300 slab), no credit
        m.cfg.update(tariff_mode="iesco_a1", sanctioned_load_kw=4, protected_allowed=False)
        empty_months = 11 * m.a1_month_bill(0, 0, 0, False)
        self.assertAlmostEqual(self.month(350, 100), m.a1_month_bill(250, 0, 0, False) + empty_months)
        m.cfg["metering"] = "net_billing"  # same month under net billing: 350 units, 100 credited at Rs 10
        self.assertAlmostEqual(self.month(350, 100), m.a1_month_bill(350, 0, 0, False) - 100 * 10 + empty_months)

    def test_exports_cancel_offpeak_first(self):  # time-of-use: 400 off-peak + 100 peak in, 450 out
        m.cfg.update(tariff_mode="iesco_a1", sanctioned_load_kw=6)
        empty_months = 11 * m.a1_month_bill(0, 0, 0, False)
        self.assertAlmostEqual(self.month(500, 450, peak=100, kw=2), m.a1_month_bill(50, 50, 2, False) + empty_months)

    def test_inputs_checked(self):
        c = copy.deepcopy(m.cfg)
        del c["net_metering_excess_pkr_per_kwh"]
        self.assertEqual(m.check_inputs(c), ["net_metering_excess_pkr_per_kwh: needs a number of at least 0 "
                                             "when metering is net_metering"])
        c["metering"] = "old"
        self.assertEqual(m.check_inputs(c), ['metering: needs "net_billing" or "net_metering"'])


class Simulation(Base):
    def test_load_matches_bills(self):
        load = m.build_load(2020)
        months = m.month_of_hour(len(load))
        for month, kwh in enumerate(m.cfg["monthly_kwh"]):
            self.assertAlmostEqual(sum(x for x, mm in zip(load, months) if mm == month), kwh)

    def test_energy_balance(self):
        pv, load = m.read_pv(2020), m.build_load(2020)  # leap year: 8,784 hours
        outage_load = sum(x for t, x in enumerate(load) if t % 24 in m.outage)
        for reserve, grid_kw, panels, battery in [(0, 0, 3, 5), (1, 1, 3, 2.5), (0.5, 3, 6, 15), (1, 1, 0, 2.5)]:
            m.cfg.update(battery_reserve_fraction=reserve, grid_charge_kw=grid_kw)
            covered, bought, sold, bill, capex = m.simulate(pv, load, panels, battery)
            served = sum(load) - (1 - covered) * outage_load
            slack = panels * sum(pv) + bought - served - sold  # losses + solar spilled in outages + charge left
            self.assertGreaterEqual(slack, -1e-6)
            self.assertLessEqual(slack, panels * sum(pv) + bought)

    def test_published_result(self):  # README table: flat Rs 50, 3 kW + 5 kWh, 2023 weather
        pv, load = m.read_pv(2023), m.build_load(2023)
        saving = m.simulate(pv, load, 0, 0)[3] - m.simulate(pv, load, 3, 5)[3]
        self.assertEqual(round(saving), 118315)

    def test_trace(self):
        pv, load = m.read_pv(2019), m.build_load(2019)
        trace = []
        with_trace = m.simulate(pv, load, 3, 5, trace=trace)
        self.assertEqual(with_trace, m.simulate(pv, load, 3, 5))
        self.assertEqual(len(trace), len(load))
        self.assertTrue(all(-1e-9 <= s <= 5 * m.cfg["battery_usable_fraction"] + 1e-9 for s in trace))


class Physics(Base):
    def test_exact_balance_without_battery_or_outages(self):
        pv, load = m.read_pv(2021), m.build_load(2021)
        m.outage.clear()  # grid always on: every kWh of load is solar or bought, every spare solar kWh is sold
        covered, bought, sold, bill, capex = m.simulate(pv, load, 3, 0)
        self.assertAlmostEqual(sum(load) - 3 * sum(pv), bought - sold, places=6)

    def test_nothing_exported_or_bought_in_outages(self):
        pv, load = m.read_pv(2021), m.build_load(2021)
        m.outage.clear()
        m.outage.update(range(24))  # grid never on
        covered, bought, sold, bill, capex = m.simulate(pv, load, 6, 10)
        self.assertEqual((bought, sold), (0.0, 0.0))
        self.assertGreater(covered, 0)

    def test_solar_peaks_near_local_noon(self):
        # PVGIS is in UTC; after the +5 h shift the output-weighted hour should sit near solar noon (~12.1 h here)
        pv = m.read_pv(2022)
        centre = sum((t % 24 + 0.5) * p for t, p in enumerate(pv)) / sum(pv)
        self.assertAlmostEqual(centre, 12.1, delta=0.4)


class Bills(Base):
    def test_grid_on_purchases_reproduce_the_bills(self):
        # a home with no backup buys only in grid-on hours; with bills_are = grid_on_purchases that equals the bills
        m.cfg["bills_are"] = "grid_on_purchases"
        pv, load = m.read_pv(2019), m.build_load(2019)
        bought = m.simulate(pv, load, 0, 0)[1]
        self.assertAlmostEqual(bought, sum(m.cfg["monthly_kwh"]), places=6)

    def test_stats_count_dark_days(self):
        pv, load = m.read_pv(2019), m.build_load(2019)
        st = {}
        covered = m.simulate(pv, load, 0, 0, stats=st)[0]
        self.assertEqual(covered, 0.0)
        self.assertEqual(st["days_with_unserved"], 365)  # no solar, no battery: every outage day is dark
        self.assertEqual(st["unserved_hours"], 365 * len(m.outage))


class Economics(unittest.TestCase):
    def test_flows_and_npv(self):
        f = economics.cash_flows(100000, 20000, 0)
        self.assertEqual(len(f), economics.LIFE_YEARS + 1)
        self.assertEqual(f[0], -100000)
        self.assertAlmostEqual(f[1], 20000)
        self.assertAlmostEqual(f[economics.INVERTER_YEAR],
                               20000 * (1 - economics.PV_DEGRADATION) ** (economics.INVERTER_YEAR - 1) - economics.INVERTER_PKR)
        self.assertAlmostEqual(economics.npv(f, 0.0), sum(f))
        with_battery = economics.cash_flows(100000, 20000, 5)
        self.assertAlmostEqual(f[10] - with_battery[10], 5 * economics.BATTERY_PKR_PER_KWH)
        self.assertAlmostEqual(f[20] - with_battery[20], 5 * economics.BATTERY_PKR_PER_KWH)

    def test_discounted_payback(self):
        self.assertEqual(economics.discounted_payback([-100, 50, 50, 50], 0.0), 2)
        self.assertIsNone(economics.discounted_payback([-100, 10, 10], 0.05))


class Schedules(unittest.TestCase):
    def test_iesco_schedule(self):
        fs = feeders.read_schedule(feeders.XLSX)
        self.assertEqual(len(fs), 352)
        for lvl in feeders.LEVELS:
            self.assertTrue(all(len(f["hours"][lvl]) == lvl for f in fs), lvl)


class ScheduleRuleAndFeeder(Base):
    def test_outage_need_forecasts_the_next_block(self):
        m.outage.clear()
        m.outage.update([20, 21])
        load = [t / 10 for t in range(48)]  # day 2's forecast is day 1's same hours (under the 5 kW inverter)
        self.assertAlmostEqual(m.outage_need(load, 24 + 18, 3), 2.0 + 2.1)
        self.assertEqual(m.outage_need(load, 24 + 12, 3), 0.0)  # next outage more than 3 hours away
        self.assertEqual(m.outage_need(load, 24 + 18, 1), 0.0)

    def test_schedule_rule_spends_more_but_still_covers(self):
        import schedule_rule as S
        S.setup_inputs()
        pv, load = m.read_pv(2019), m.build_load(2019)
        dark, res = S.run(pv, load, [3, 9, 15, 21])
        keep, follow = res["solar_3kW_2.5kWh_backup_grid_charge"], res["solar_3kW_2.5kWh_schedule_aware"]
        self.assertGreater(follow[0], 0.99)                     # outage cover stays near full
        self.assertLess(follow[1], keep[1])                     # and the bill is lower
        self.assertEqual(res["ups_kept_plus_solar_3kW_off_in_outages"][2], 3 * m.cfg["panel_pkr_per_kw"])

    def test_feeder_ups_matches_the_home_model(self):
        import feeder_study as FS
        m.cfg.update(battery_reserve_fraction=1, grid_charge_kw=FS.CHARGER_KW)
        m.grid_hours.clear()
        m.grid_hours.update(range(24))
        pv, load = m.read_pv(2019), m.build_load(2019)
        served, need, _ = FS.ups(load, set(m.outage))
        self.assertAlmostEqual(served / need, m.simulate(pv, load, 0, FS.BATTERY_KWH)[0], places=9)

    def test_a_shared_battery_serves_two_homes(self):
        import feeder_study as FS
        load = [0.9] * 48  # 0.9 kWh in the one outage hour; 2.5 kWh holds 2 kWh usable, 1.9 kWh after losses
        served_one, need, _ = FS.ups(load, {20})
        served_shared, need2, _ = FS.ups([2 * x for x in load], {20}, n=1)
        self.assertAlmostEqual(served_one / need, 1.0)
        self.assertAlmostEqual(served_shared / need2, 1.0)    # one battery is enough for two such homes


if __name__ == "__main__":
    unittest.main()
