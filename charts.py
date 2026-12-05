"""Two report charts as SVG (no plotting library needed). Run after simulate.py.

results/coverage.svg   outage load covered vs battery size, one line per panel size, worst of 2019-2023
results/monthly_pv.svg solar yield per kWp by month: range over 2019-2023 and the 5-year mean
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))  # so it runs from any folder

W, H, L, R, T, B = 640, 380, 64, 90, 48, 56  # size and margins in px
INK, MUTED, GRID = "#1f2328", "#59636e", "#d8dee4"
BLUES = ["#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#08306b"]  # light -> dark = small -> big


def frame(title, xlab, ylab, xticks, yticks, sx, sy):
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Arial, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#fff"/>',
         f'<text x="{L}" y="24" font-size="15" font-weight="bold" fill="{INK}">{title}</text>']
    for v, lab in yticks:
        y = sy(v)
        s.append(f'<line x1="{L}" x2="{W - R}" y1="{y}" y2="{y}" stroke="{GRID}"/>')
        s.append(f'<text x="{L - 8}" y="{y + 4}" font-size="11" fill="{MUTED}" text-anchor="end">{lab}</text>')
    for v, lab in xticks:
        s.append(f'<text x="{sx(v)}" y="{H - B + 18}" font-size="11" fill="{MUTED}" text-anchor="middle">{lab}</text>')
    s.append(f'<text x="{(L + W - R) / 2}" y="{H - 12}" font-size="12" fill="{MUTED}" text-anchor="middle">{xlab}</text>')
    s.append(f'<text x="16" y="{(T + H - B) / 2}" font-size="12" fill="{MUTED}" text-anchor="middle" '
             f'transform="rotate(-90 16 {(T + H - B) / 2})">{ylab}</text>')
    return s


def line(pts, color, width=2):
    d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round"/>'


# Chart 1: coverage
rows = list(csv.DictReader(open(os.path.join(HERE, "results", "spread.csv"))))
batteries = sorted({float(r["battery_kwh"]) for r in rows})
panels = sorted({float(r["panel_kw"]) for r in rows} - {0.0})
sx = lambda v: L + (v - batteries[0]) / (batteries[-1] - batteries[0]) * (W - L - R)
sy = lambda v: H - B - v / 100 * (H - T - B)
s = frame("Share of outage-hour load covered (worst weather year, 2019–2023)",
          "Battery size (kWh)", "Covered (%)",
          [(b, f"{b:g}") for b in batteries], [(v, f"{v}%") for v in range(0, 101, 20)], sx, sy)
ends = []
for p, color in zip(panels, BLUES[-len(panels):]):
    pts = [(sx(float(r["battery_kwh"])), sy(float(r["covered_pct_worst"])))
           for r in rows if float(r["panel_kw"]) == p]
    s.append(line(pts, color))
    s += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}" stroke="#fff" stroke-width="2"/>' for x, y in pts]
    ends.append([pts[-1][1], p])
ends.sort()  # top line first; push each label down until it clears the one above
for i in range(1, len(ends)):
    ends[i][0] = max(ends[i][0], ends[i - 1][0] + 14)
for y, p in ends:
    s.append(f'<text x="{W - R + 10}" y="{y + 4:.1f}" font-size="11" fill="{INK}">{p:g} kW panels</text>')
s.append("</svg>")
open(os.path.join(HERE, "results", "coverage.svg"), "w").write("\n".join(s))

# Chart 2: monthly solar yield per kWp
monthly = []
for year in range(2019, 2024):
    m = [0.0] * 12
    for h in json.load(open(os.path.join(HERE, "data", f"pvgis_rawalpindi_{year}_1kwp.json")))["outputs"]["hourly"]:
        m[int(h["time"][4:6]) - 1] += h["P"] / 1000
    monthly.append(m)
lo = [min(y[i] for y in monthly) for i in range(12)]
hi = [max(y[i] for y in monthly) for i in range(12)]
mean = [sum(y[i] for y in monthly) / 5 for i in range(12)]
top = 20 * (int(max(hi) / 20) + 1)
sx = lambda i: L + i / 11 * (W - L - R)
sy = lambda v: H - B - v / top * (H - T - B)
s = frame("Solar output of 1 kW of panels in Rawalpindi, by month",
          "Month", "kWh per month",
          [(i, m) for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())],
          [(v, str(v)) for v in range(0, top + 1, 40)], sx, sy)
band = [(sx(i), sy(v)) for i, v in enumerate(hi)] + [(sx(i), sy(v)) for i, v in reversed(list(enumerate(lo)))]
s.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in band)}" fill="{BLUES[0]}" fill-opacity="0.55"/>')
s.append(line([(sx(i), sy(v)) for i, v in enumerate(mean)], BLUES[3]))
s.append(f'<text x="{sx(11) + 10}" y="{sy(mean[11]) + 4}" font-size="11" fill="{INK}">5-year mean</text>')
s.append(f'<text x="{sx(5)}" y="{sy(hi[5]) - 10}" font-size="11" fill="{MUTED}" text-anchor="middle">shaded: lowest to highest year</text>')
s.append("</svg>")
open(os.path.join(HERE, "results", "monthly_pv.svg"), "w").write("\n".join(s))
print("Wrote results/coverage.svg and results/monthly_pv.svg")
