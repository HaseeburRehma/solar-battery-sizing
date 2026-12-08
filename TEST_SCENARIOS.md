# User test scenarios (8 Dec 2026)

A new user's run of the project, from a fresh clone of GitHub commit `e56f6a9`, plus the "your own home" path from the README with 28 input files. The input files run from a realistic home to every common slip.

**Set-up:** macOS, Python 3.14.7, standard library only (nothing to install). The input scenarios are run by a small script that writes each file and runs `simulate.py --inputs` and `feeders.py --inputs … --feeder BANNI` on it.

## 1. Following the README
| # | Step | Expected | Result |
|---|---|---|---|
| R1 | `simulate.py`, `charts.py`, `feeders.py`, `metering.py`, `economics.py`, `sensitivity.py`, `npv_setups.py` | each runs with no errors | Pass. All seven exit 0; the whole set takes under 10 s |
| R2 | `python3 -m unittest` | all tests pass | Pass, 19 of 19 (21 of 21 after the new checks below) |
| R3 | Compare `results/` with the committed files | same numbers | Pass: every CSV and SVG is byte-identical |

## 2. Your own home (`--inputs my_home.json`)
| # | Scenario | Expected | Result |
|---|---|---|---|
| U1 | Smaller home (120–320 kWh a month), real IESCO A-1 bill tariff | runs; 180 sizing rows, no NaN or infinity | Pass |
| U2 | Old net-metering contract (`metering`: `net_metering` + excess rate) | runs, lower bill than net billing | Pass (bill Rs 21,050 vs Rs 91,885) |
| U3 | Bills read as grid-on purchases | runs, demand scaled up | Pass (load 4,968 vs 3,650 kWh) |
| B1 | 11 monthly values instead of 12 | refused, named | Pass: "monthly_kwh: needs 12 numbers of at least 0" |
| B2 | Numbers typed as text ("180") | refused | Pass |
| B3 | A negative month | refused | Pass |
| B4 | Empty house (all months 0) | runs | Pass. The yearly bill is negative (exports earn more than the fixed charges), which is what net billing pays out |
| B5 | 10,000 kWh a month | runs | Pass (3 kW covers 13% of outage load) |
| B6 | Outage hour 24 | refused | Pass: "outage_hours: needs … whole numbers from 0 to 23" |
| B7 | No outages | runs | Pass |
| B8 | Outage all 24 hours | runs | Pass |
| B9 | Battery efficiency 1.5 | refused | Pass |
| B10 | Efficiency typed as a percent (90) | refused | Pass |
| B11 | Empty list of panel sizes | refused | **Failed before the fix:** wrote an empty results file without a word. Now: "panel_sizes_kw: needs at least one size (0 means none)" |
| B12 | Only size 0 | runs, no-solar rows only | Pass |
| B13 | Free panels and battery (price 0) | runs; no division by zero | Pass (payback left blank) |
| B14 | Free electricity (tariff 0) | runs; saving 0 | Pass |
| B15 | A required key missing | refused, named | Pass: "missing: gst" |
| B16 | Misspelt optional key (`metring`) | refused, named | **Failed before the fix:** silently ignored, so the user got net-billing results while thinking they had net metering. Now: "unknown key: metring (check the spelling; …)" |
| B17 | `true` instead of a number | refused | Pass |
| B18 | `Infinity` in a field | refused | **Failed before the fix:** accepted. Now refused like any bad number |
| B19 | `NaN` in a field | refused | Pass |
| B20 | Invalid JSON (trailing comma) | plain message | **Failed before the fix:** Python traceback. Now: "my_home.json is not valid JSON: Illegal trailing comma … line 177" |
| B21 | Inputs file doesn't exist | plain message | **Failed before the fix:** traceback. Now: "… not found" |
| B22 | GST typed as a percent (18) | refused | **Failed before the fix:** accepted (in the A-1 tariff, bills would come out about 16 times too high: ×19 instead of ×1.18). Now: "gst: needs a rate from 0 to 1 (18% is 0.18)" |
| B23 | Inverter 1,000,000,000 kW | runs | Pass |
| B24 | Outage hour 9.5 | refused | Pass |
| B25 | The same size twice | runs | Pass (duplicate rows, harmless) |

## 3. Command-line slips
| # | Scenario | Expected | Result |
|---|---|---|---|
| C1 | `--feeder banni` (lower case) | finds BANNI | Pass |
| C2 | `--feeder NOSUCHFEEDER` | plain message | Pass: "No feeder matches 'NOSUCHFEEDER'…" |
| C3 | `--feeder ""` | refused (the README says `--feeder` writes no files) | **Failed before the fix:** ran the full test and overwrote `results/feeders*.csv`. Now: "--feeder needs part of a feeder name or code, e.g. BANNI" |
| C4 | `--out` pointing at an existing file | plain message | **Failed before the fix:** traceback. Now: "--out … is a file; give a folder" |
| C5 | `--out` to a new nested folder | creates it | Pass |

After the fixes, all seven scripts were run again: every file in `results/` is unchanged. Two new tests cover the slips found here (`test_user_slips_are_named`, `test_unreadable_file_is_named`). The 28 input scenarios now finish with no traceback.

## 4. Not covered here
- **Real inputs:** 12 real bills, an outage log and shop quotes are still needed for a real home's answer. Every result so far uses the example and sourced inputs.
- **Load and security testing** do not apply. These are offline scripts with no server, logins or personal data.

## 5. Later the same day
`schedule_rule.py` and `feeder_study.py` were added with four more tests (the outage-need forecast, the schedule rule covering with a lower bill, the feeder's UPS loop matching the home model exactly, and one shared battery serving two small homes): 25 of 25 pass. `simulate.py` gained an optional `lookahead` setting; without it, all seven earlier scripts were re-run and every file in `results/` is unchanged.
