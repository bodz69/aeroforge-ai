"""Paper 2 figures as static SVG, stdlib only (run from the repo root with PYTHONPATH=src).

    python paper2/figures/make_figures.py --calibration /path/to/hist_report.json --out paper2/figures

Figure 2 reads the twin-vs-PX4 calibration report (E2). Figure 4 draws one *dev* row per skill (never holdout) with
the oracle route and the B0 heuristic route, computed by the skill modules themselves.
"""

import argparse
import json
import math
from collections.abc import Iterable
from pathlib import Path

from aeroforge.skills import charge, delivery_route

BLUE, ORANGE, GREY, INK, INK2, GRID = "#257de0", "#f47230", "#9a9a9a", "#191919", "#666666", "#e6e6e6"
FONT = 'font-family="Liberation Sans, Arial, Helvetica, sans-serif"'
# Dev rows shown (chosen for legibility; dev split only, never holdout).
CHARGE_ROW, DELIVERY_ROW = "df040743", "3b8557ea"
BANK = Path(__file__).resolve().parents[2] / "evals/uav"


class Svg:
    def __init__(self, width: int, height: int) -> None:
        self.w, self.h, self.parts = width, height, []

    def add(self, s: str) -> None:
        self.parts.append(s)

    def text(self, x: float, y: float, s: str, size: float = 11, color: str = INK, anchor: str = "start",
             weight: str = "normal", rotate: float | None = None) -> None:
        rot = f' transform="rotate({rotate} {x:.1f} {y:.1f})"' if rotate is not None else ""
        s = s.replace("&", "&amp;").replace("<", "&lt;")
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" {FONT} font-size="{size}" fill="{color}" text-anchor="{anchor}" '
                 f'font-weight="{weight}"{rot}>{s}</text>')

    def line(self, pts: Iterable[tuple[float, float]], color: str, width: float = 2, dash: str = "",
             opacity: float = 1) -> None:
        d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}"{da} '
                 f'stroke-linecap="round" stroke-linejoin="round" opacity="{opacity}"/>')

    def save(self, path: Path) -> None:
        body = "\n".join(self.parts)
        path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                        f'viewBox="0 0 {self.w} {self.h}">\n<rect width="100%" height="100%" fill="#ffffff"/>\n'
                        f'{body}\n</svg>\n', encoding="utf-8")


def _ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    step = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(step))
    step = min((m * mag for m in (1, 2, 5, 10) if m * mag >= step), default=mag * 10)
    first = math.ceil(lo / step) * step
    return [first + i * step for i in range(int((hi - first) / step) + 1)]


def _axes(svg: Svg, x0: float, y0: float, w: float, h: float, lim: float, xlabel: str, ylabel: str,
          title: str) -> tuple:
    sx = lambda v: x0 + v / lim * w  # noqa: E731
    sy = lambda v: y0 + h - v / lim * h  # noqa: E731
    for t in _ticks(0, lim):
        svg.line([(sx(t), y0), (sx(t), y0 + h)], GRID, 1)
        svg.line([(x0, sy(t)), (x0 + w, sy(t))], GRID, 1)
        svg.text(sx(t), y0 + h + 15, f"{t:g}", 10, INK2, "middle")
        svg.text(x0 - 6, sy(t) + 3.5, f"{t:g}", 10, INK2, "end")
    svg.line([(x0, y0 + h), (x0 + w, y0 + h)], INK2, 1)
    svg.line([(x0, y0), (x0, y0 + h)], INK2, 1)
    svg.text(x0 + w / 2, y0 + h + 34, xlabel, 11, INK, "middle")
    svg.text(x0 - 34, y0 + h / 2, ylabel, 11, INK, "middle", rotate=-90)
    svg.text(x0, y0 - 10, title, 12, INK, "start", "bold")
    svg.line([(sx(0), sy(0)), (sx(lim), sy(lim))], GREY, 1.2, "4 4")
    svg.text(sx(lim * 0.93), sy(lim * 0.93) - 6, "y = x", 10, INK2, "end")
    return sx, sy


def _dot(svg: Svg, x: float, y: float, color: str, shape: str = "circle", filled: bool = True) -> None:
    fill = color if filled else "#ffffff"
    if shape == "circle":
        svg.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{fill}" stroke="{color if not filled else "#ffffff"}" '
                f'stroke-width="{1.6 if not filled else 1}"/>')
    else:  # diamond
        svg.add(f'<path d="M{x:.1f},{y - 5:.1f} L{x + 5:.1f},{y:.1f} L{x:.1f},{y + 5:.1f} L{x - 5:.1f},{y:.1f} Z" '
                f'fill="{fill}" stroke="#ffffff" stroke-width="1"/>')


def _legend(svg: Svg, x: float, y: float, items: list[tuple[str, str, str, bool]]) -> None:
    for i, (label, color, shape, filled) in enumerate(items):
        _dot(svg, x + 5, y + i * 16 - 4, color, shape, filled)
        svg.text(x + 15, y + i * 16, label, 10, INK)


def figure_calibration(report: dict, path: Path) -> None:
    legs = [(leg, case["case_id"]) for case in report["cases"] for leg in case["legs"]]
    lim = 45.0
    svg = Svg(860, 400)
    sx, sy = _axes(svg, 70, 40, 300, 300, lim, "PX4 SITL leg time (s)", "Twin leg time (s)",
                   f"(a) All {report['n_legs']} legs, {report['n_cases']} flights")
    for leg, _ in legs:
        out = leg["target"].startswith("waypoint")
        _dot(svg, sx(leg["px4_s"]), sy(leg["twin_s"]), BLUE if out else ORANGE, "circle" if out else "diamond")
    n_out = sum(leg["target"].startswith("waypoint") for leg, _ in legs)
    _legend(svg, 82, 64, [(f"Outbound legs (n = {n_out})", BLUE, "circle", True),
                          (f"Return legs, RTL (n = {len(legs) - n_out})", ORANGE, "diamond", True)])

    corr = report["correction"]
    add, ev = corr["add_seconds_per_outbound_leg"], set(corr["evaluation_ids"])
    held = [leg for leg, cid in legs if cid in ev and leg["target"].startswith("waypoint")]
    sx, sy = _axes(svg, 520, 40, 300, 300, lim, "PX4 SITL leg time (s)", "Twin leg time (s)",
                   f"(b) Held-out outbound legs (n = {len(held)}), lag correction")
    for leg in held:
        svg.line([(sx(leg["px4_s"]), sy(leg["twin_s"])), (sx(leg["px4_s"]), sy(leg["twin_s"] + add))], GRID, 1.5)
        _dot(svg, sx(leg["px4_s"]), sy(leg["twin_s"]), GREY, "circle", False)
        _dot(svg, sx(leg["px4_s"]), sy(leg["twin_s"] + add), BLUE)
    base, fixed = corr["evaluation_baseline"]["mae_s"], corr["evaluation_corrected"]["mae_s"]
    _legend(svg, 532, 64, [(f"Uncorrected twin (MAE {base:.2f} s)", GREY, "circle", False),
                           (f"Twin + {add:.2f} s per leg (MAE {fixed:.2f} s)", BLUE, "circle", True)])
    svg.save(path)


def _dev_row(skill: str, task_prefix: str) -> dict:
    for line in (BANK / skill / "dev_v1.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["task_id"].startswith(task_prefix):
            return row
    raise LookupError(f"no dev row {task_prefix} for {skill}")


class Map:
    def __init__(self, svg: Svg, x0: float, y0: float, size: float, pts: list[tuple[float, float]]) -> None:
        es = [p[1] for p in pts]
        ns = [p[0] for p in pts]
        span = max(max(es) - min(es), max(ns) - min(ns)) * 1.15 + 20
        self.ce, self.cn, self.k = (max(es) + min(es)) / 2, (max(ns) + min(ns)) / 2, size / span
        self.svg, self.x0, self.y0, self.size = svg, x0, y0, size
        svg.add(f'<rect x="{x0}" y="{y0}" width="{size}" height="{size}" fill="none" stroke="{GRID}"/>')

    def xy(self, north: float, east: float) -> tuple[float, float]:  # east right, north up
        return (self.x0 + self.size / 2 + (east - self.ce) * self.k,
                self.y0 + self.size / 2 - (north - self.cn) * self.k)

    def zone(self, z: dict) -> None:
        x, y = self.xy(z["north_m"], z["east_m"])
        r = z["radius_m"] * self.k
        self.svg.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="#d9d9d9" stroke="{INK2}" stroke-width="1"/>')
        self.svg.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 2 * self.k:.1f}" fill="none" stroke="{INK2}" '
                     f'stroke-width="1" stroke-dasharray="3 3"/>')
        self.svg.text(x, y + 4, "no-fly", 9, INK, "middle")

    def site(self, north: float, east: float, label: str, kind: str) -> None:
        x, y = self.xy(north, east)
        if kind == "station":
            self.svg.add(f'<rect x="{x - 6:.1f}" y="{y - 6:.1f}" width="12" height="12" fill="{INK}" rx="2"/>')
        elif kind == "closed":
            self.svg.add(f'<rect x="{x - 6:.1f}" y="{y - 6:.1f}" width="12" height="12" fill="#ffffff" '
                         f'stroke="{INK2}" stroke-width="1.5" rx="2"/>')
            self.svg.line([(x - 4, y - 4), (x + 4, y + 4)], INK2, 1.5)
            self.svg.line([(x - 4, y + 4), (x + 4, y - 4)], INK2, 1.5)
        elif kind == "drop":
            self.svg.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="#ffffff" stroke="{INK}" stroke-width="2"/>')
        else:  # uav / depot
            self.svg.add(f'<path d="M{x:.1f},{y - 8:.1f} L{x + 7:.1f},{y + 6:.1f} L{x - 7:.1f},{y + 6:.1f} Z" '
                         f'fill="{INK}"/>')
        self.svg.text(x + 9, y - 8, label, 10, INK)

    def route(self, pts: list[tuple[float, float]], color: str, dash: str = "") -> None:
        self.svg.line([self.xy(n, e) for n, e in pts], color, 2.2, dash)

    def wind(self, w: dict) -> None:
        n, e = w["north_mps"], w["east_mps"]
        mag = math.hypot(n, e)
        if not mag:
            return
        x, y = self.x0 + self.size - 46, self.y0 + 40
        dx, dy = e / mag * 22, -n / mag * 22
        self.svg.line([(x - dx, y - dy), (x + dx, y + dy)], INK, 1.5)
        ang = math.atan2(dy, dx)
        tip = [(x + dx - 7 * math.cos(ang - 0.5), y + dy - 7 * math.sin(ang - 0.5)), (x + dx, y + dy),
               (x + dx - 7 * math.cos(ang + 0.5), y + dy - 7 * math.sin(ang + 0.5))]
        self.svg.line(tip, INK, 1.5)
        self.svg.text(x, y + 38, f"wind {mag:.1f} m/s", 9, INK2, "middle")


def _charge_panel(svg: Svg, x0: float, y0: float, size: float) -> None:
    row = _dev_row("charge", CHARGE_ROW)
    inp = row["input"]
    o, b = charge.oracle(inp), charge.heuristic_baseline(inp)
    start = (inp["uav"]["north_m"], inp["uav"]["east_m"])
    pts = [start] + [(s["north_m"], s["east_m"]) for s in inp["stations"]] + \
          [(z["north_m"], z["east_m"]) for z in inp["zones"]]
    m = Map(svg, x0, y0, size, pts)
    for z in inp["zones"]:
        m.zone(z)
    m.route([start] + [(p["north_m"], p["east_m"]) for p in b.get("waypoints", [])], ORANGE, "6 4")
    m.route([start] + [(p["north_m"], p["east_m"]) for p in o.get("waypoints", [])], BLUE)
    for s in inp["stations"]:
        m.site(s["north_m"], s["east_m"], s["id"], "station" if s["available"] else "closed")
    m.site(*start, "UAV", "uav")
    m.wind(inp["wind"])
    svg.text(x0, y0 - 10, f"(a) charge, family {row['family']}: oracle → {o.get('station_id')}, "
                          f"B0 → {b.get('station_id')}", 12, INK, "start", "bold")


def _delivery_points(inp: dict, out: dict) -> list[tuple[float, float]]:
    where = {d["id"]: d for d in inp["drops"]} | {s["id"]: s for s in inp["stations"]}
    depot = (inp["depot"]["north_m"], inp["depot"]["east_m"])
    stops = [(where[s["id"]]["north_m"], where[s["id"]]["east_m"]) for s in out.get("stops", [])]
    path = [depot]
    for i, target in enumerate(stops + [depot]):
        legs = out.get("waypoints_per_leg") or []
        path += [(p["north_m"], p["east_m"]) for p in (legs[i] if i < len(legs) else [])]
        path.append(target)
    return path


def _delivery_panel(svg: Svg, x0: float, y0: float, size: float) -> None:
    row = _dev_row("delivery_route", DELIVERY_ROW)
    inp = row["input"]
    o, b = delivery_route.oracle(inp), delivery_route.heuristic_baseline(inp)
    depot = (inp["depot"]["north_m"], inp["depot"]["east_m"])
    pts = [depot] + [(d["north_m"], d["east_m"]) for d in inp["drops"]] + \
          [(s["north_m"], s["east_m"]) for s in inp["stations"]] + [(z["north_m"], z["east_m"]) for z in inp["zones"]]
    m = Map(svg, x0, y0, size, pts)
    for z in inp["zones"]:
        m.zone(z)
    m.route(_delivery_points(inp, b), ORANGE, "6 4")
    m.route(_delivery_points(inp, o), BLUE)
    for s in inp["stations"]:
        m.site(s["north_m"], s["east_m"], s["id"], "station" if s["available"] else "closed")
    for d in inp["drops"]:
        m.site(d["north_m"], d["east_m"], f"{d['id']} ({d['payload_kg']} kg)", "drop")
    m.site(*depot, "depot", "uav")
    m.wind(inp["wind"])
    order = lambda out: "→".join(s["id"] for s in out.get("stops", [])) or out.get("decision", "")  # noqa: E731
    svg.text(x0, y0 - 10, f"(b) delivery_route, family {row['family']}: oracle {order(o)}, B0 {order(b)}",
             12, INK, "start", "bold")


def figure_maps(path: Path) -> None:
    svg = Svg(900, 470)
    _charge_panel(svg, 20, 40, 400)
    _delivery_panel(svg, 480, 40, 400)
    y = 458
    svg.line([(24, y - 4), (54, y - 4)], BLUE, 2.2)
    svg.text(60, y, "Oracle route (twin-verified)", 10)
    svg.line([(230, y - 4), (260, y - 4)], ORANGE, 2.2, "6 4")
    svg.text(266, y, "B0 heuristic route", 10)
    svg.add(f'<rect x="400" y="{y - 10}" width="12" height="12" fill="{INK}" rx="2"/>')
    svg.text(418, y, "station", 10)
    svg.add(f'<rect x="470" y="{y - 10}" width="12" height="12" fill="#fff" stroke="{INK2}" stroke-width="1.5" rx="2"/>')
    svg.text(488, y, "station unavailable", 10)
    svg.add(f'<circle cx="612" cy="{y - 4}" r="6" fill="#fff" stroke="{INK}" stroke-width="2"/>')
    svg.text(622, y, "drop", 10)
    svg.add(f'<circle cx="672" cy="{y - 4}" r="7" fill="none" stroke="{INK2}" stroke-dasharray="3 3"/>')
    svg.text(684, y, "zone + 2 m clearance", 10)
    svg.save(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    figure_calibration(json.loads(args.calibration.read_text()), args.out / "fig2_calibration.svg")
    figure_maps(args.out / "fig4_trap_maps.svg")


if __name__ == "__main__":
    main()
