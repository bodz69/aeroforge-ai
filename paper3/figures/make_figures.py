"""Regenerate the three print figures from committed aggregates with Python only."""
from html import escape
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[1] / "docs"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
from ledger_stats import statistics  # noqa: E402

INK = "#173f52"


class Plot:
    def __init__(self, title, width, height):
        self.lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" role="img">',
            f'<title>{escape(title)}</title>',
            '<rect width="100%" height="100%" fill="white"/>',
            f'<g fill="{INK}" font-family="DejaVu Sans, sans-serif" font-size="18">',
        ]

    def label(self, x, y, value, anchor="middle", bold=False, size=18):
        weight = "bold" if bold else "normal"
        self.lines.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                          f'font-weight="{weight}">{escape(str(value))}</text>')

    def line(self, x, y, a, b, width=1, dash="none"):
        self.lines.append(f'<path d="M{x},{y} L{a},{b}" stroke="{INK}" '
                          f'stroke-width="{width}" stroke-dasharray="{dash}"/>')

    def point(self, x, y, filled):
        fill = INK if filled else "white"
        if filled:
            self.lines.append(f'<rect x="{x-6}" y="{y-6}" width="12" height="12"/>')
        else:
            self.lines.append(f'<circle cx="{x}" cy="{y}" r="9" fill="{fill}" '
                              f'stroke="{INK}" stroke-width="2.5"/>')

    def save(self, name):
        (HERE / name).write_text("\n".join([*self.lines, "</g>", "</svg>", ""]), encoding="utf-8")


def gate():
    doc = (DOCS / "protocols/answer_format_v3.md").read_text(encoding="utf-8")
    rows = []
    for line in doc.split("### Results ·")[-1].splitlines():
        if re.match(r"^\| [a-z_]+ \|", line):
            cells = [c.strip() for c in line.strip("|").split("|")]
            pair = lambda i: tuple(map(int, re.findall(r"\d+", cells[i])))  # noqa: E731
            strict, refusal = pair(1), pair(5)
            assert len(strict) == 3 and len(refusal) in (0, 3)
            rows.append((cells[0], strict, refusal))
    assert len(rows) == 6
    return rows


def paired():
    s = Plot("Paired gate outcomes by skill, current format versus worksheet", 1120, 466)
    for x, name, filled in [(375, "Current (now)", False), (630, "Worksheet (v3)", True)]:
        s.point(x, 26, filled)
        s.label(x + 20, 32, name, "start")
    for panel, title in enumerate(["Strict passes · main tasks", "Correct refusals · pooled safety set"]):
        left = 200 + 465 * panel
        s.label(left + 205, 78, title, bold=True, size=20)
        for tick in (0, 25, 50, 75, 100):
            x = left + tick * 2.45
            s.line(x, 100, x, 380, 1, "2 5")
            s.label(x, 405, tick, size=16)
        s.line(left, 380, left+245, 380)
        s.label(left+122, 440, "Share of tasks (%)")
        s.label(left+340, 405, "now → v3  /  n", size=16)
        for i, row in enumerate(gate()):
            y = 122 + i * 47
            name = row[0]
            if not panel:
                s.label(15, y+6, name, "start", True)
            if not row[1+panel]:
                s.label(left+122, y+6, "No metric", size=16)
                continue
            a, b, n = row[1+panel]
            x, z = left+245*a/n, left+245*b/n
            s.line(x, y, z, y, 3)
            s.point(x, y, False)
            s.point(z, y, True)
            s.label(left+340, y+6, f"{a} → {b}  /  {n}", size=17)
    s.save("fig2_gate.svg")


def envelope():
    data = json.loads((DOCS / "K4_CAMPAIGN_02.json").read_text())["envelope"]["results"]
    limit = float(re.search(r"polyline ≤ ([\d.]+) m", (DOCS / "K4_CAMPAIGN.md").read_text())[1])
    values = sorted(r["max_route_distance_m"] for r in data)
    n = len(values)
    assert n == 60 and all(r["verdict"] == "PASS" for r in data)
    s = Plot("Empirical cumulative distribution of maximum horizontal distance to route", 920, 456)
    x = lambda v: 85 + 390*v  # noqa: E731
    y = lambda i: 371 - 300*i/n  # noqa: E731
    s.label(22, 32, "Flights at or below distance (count)", "start", True, 20)
    for i in range(0, n+1, 10):
        s.label(66, y(i)+6, i, "end")
        s.line(85, y(i), x(limit), y(i), 1, "2 5")
    s.line(85, 71, 85, 371)
    s.line(85, 371, x(limit), 371)
    for i in range(11):
        a = x(i/5)
        s.line(a, 371, a, 378)
        s.label(a, 401, f"{i/5:.1f}")
    path = "M85,371" + "".join(f"H{x(v):.3f} V{y(i)}" for i, v in enumerate(values, 1))
    s.lines.append(f'<path d="{path} H{x(limit)}" stroke="{INK}" fill="none" stroke-width="3"/>')
    s.line(x(limit), 49, x(limit), 371, 3, "9 5")
    s.label(x(limit)-14, 110, f"Limit  {limit:g} m", "end", True)
    for a, i, title in [(values[-1], n, "Maximum"), (sum(values[29:31])/2, n/2, "Median")]:
        s.point(x(a), y(i), True)
        s.line(x(a), y(i), x(a)+28, y(i)+28, 1.5)
        s.label(x(a)+34, y(i)+35, f"{title}  {a:.3f} m", "start", True)
    s.label(465, 441, "Maximum horizontal distance to the closed route per flight (m)", bold=True)
    s.save("fig3_envelope.svg")


def orders():
    stats = statistics()
    s = Plot("First recorded round merged, by work-order directory", 940, 386)
    s.label(18, 34, "Phase", "start", True)
    s.label(805, 34, "Merged / attempted", bold=True)
    for i in range(0, 101, 20):
        x = 242 + 4.5*i
        s.line(x, 58, x, 295, 1, "2 5")
        s.label(x, 320, i)
    for i, name in enumerate(("K2", "K3", "K4")):
        y = 96+i*78
        s.label(18, y+6, ("K2   Basic flight", "K3   Failsafes", "K4   Integration")[i], "start", True)
        a, n = stats[name]["first"], stats[name]["orders"]
        s.lines.append(f'<rect x="242" y="{y-17}" width="{450*a/n:.3f}" height="34"/>')
        s.label(805, y+6, f"{a} / {n}   ({100*a/n:.1f}%)")
    s.line(242, 295, 692, 295)
    s.label(467, 363, "Orders merged on the first recorded round (%)", bold=True)
    s.save("fig4_orders.svg")


if __name__ == "__main__":
    paired()
    envelope()
    orders()
