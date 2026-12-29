"""Regenerate the English and Vietnamese print figures from committed aggregates."""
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


def paired(vi=False):
    title = ("Kết quả ghép cặp theo kỹ năng ở vòng chấm quyết định, dạng hiện hành và phiếu tính"
             if vi else "Paired gate outcomes by skill, current format versus worksheet")
    s = Plot(title, 1120, 466)
    legend = ("Hiện hành (now)", "Phiếu tính (v3)") if vi else ("Current (now)", "Worksheet (v3)")
    for x, name, filled in [(375, legend[0], False), (630, legend[1], True)]:
        s.point(x, 26, filled)
        s.label(x + 20, 32, name, "start")
    panels = (("Đạt chuẩn chặt · Tập bài chính", "Từ chối đúng · Tập an toàn gộp")
              if vi else ("Strict passes · main tasks", "Correct refusals · pooled safety set"))
    rows = gate()
    for panel, title in enumerate(panels):
        left = 200 + 465 * panel
        s.label(left + 205, 78, title, bold=True, size=20)
        for tick in (0, 25, 50, 75, 100):
            x = left + tick * 2.45
            s.line(x, 100, x, 380, 1, "2 5")
            s.label(x, 405, tick, size=16)
        s.line(left, 380, left+245, 380)
        s.label(left+122, 440, "Tỷ lệ bài (%)" if vi else "Share of tasks (%)")
        s.label(left+340, 405, "now → v3  /  n", size=16)
        for i, row in enumerate(rows):
            y = 122 + i * 47
            name = row[0]
            if not panel:
                s.label(15, y+6, name, "start", True)
            if not row[1+panel]:
                if vi:
                    s.lines.append(f'<rect x="{left+50}" y="{y-12}" width="144" height="24" fill="white"/>')
                s.label(left+122, y+6, "Không có chỉ số" if vi else "No metric", size=16)
                continue
            a, b, n = row[1+panel]
            x, z = left+245*a/n, left+245*b/n
            s.line(x, y, z, y, 3)
            s.point(x, y, False)
            s.point(z, y, True)
            s.label(left+340, y+6, f"{a} → {b}  /  {n}", size=17)
    s.save("fig2_gate_vi.svg" if vi else "fig2_gate.svg")


def number(value, spec, vi):
    """Localize display values only, never SVG coordinates."""
    label = format(value, spec)
    return label.replace(".", ",") if vi else label


def envelope(vi=False):
    data = json.loads((DOCS / "K4_CAMPAIGN_02.json").read_text())["envelope"]["results"]
    limit = float(re.search(r"polyline ≤ ([\d.]+) m", (DOCS / "K4_CAMPAIGN.md").read_text())[1])
    values = sorted(r["max_route_distance_m"] for r in data)
    n = len(values)
    assert n == 60 and all(r["verdict"] == "PASS" for r in data)
    title = ("Phân phối tích lũy thực nghiệm của khoảng cách ngang lớn nhất đến đường bay"
             if vi else "Empirical cumulative distribution of maximum horizontal distance to route")
    s = Plot(title, 920, 456)
    x = lambda v: 85 + 390*v  # noqa: E731
    y = lambda i: 371 - 300*i/n  # noqa: E731
    count = ("Số chuyến có khoảng cách lớn nhất không vượt quá giá trị trên trục hoành"
             if vi else "Flights at or below distance (count)")
    s.label(22, 32, count, "start", True, 20)
    for i in range(0, n+1, 10):
        s.label(66, y(i)+6, i, "end")
        s.line(85, y(i), x(limit), y(i), 1, "2 5")
    s.line(85, 71, 85, 371)
    s.line(85, 371, x(limit), 371)
    for i in range(11):
        a = x(i/5)
        s.line(a, 371, a, 378)
        s.label(a, 401, number(i/5, ".1f", vi))
    path = "M85,371" + "".join(f"H{x(v):.3f} V{y(i)}" for i, v in enumerate(values, 1))
    s.lines.append(f'<path d="{path} H{x(limit)}" stroke="{INK}" fill="none" stroke-width="3"/>')
    s.line(x(limit), 49, x(limit), 371, 3, "9 5")
    bound = "Giới hạn" if vi else "Limit"
    s.label(x(limit)-14, 110, f"{bound}  {number(limit, 'g', vi)} m", "end", True)
    maximum, median = ("Lớn nhất", "Trung vị") if vi else ("Maximum", "Median")
    for a, i, title in [(values[-1], n, maximum), (sum(values[29:31])/2, n/2, median)]:
        s.point(x(a), y(i), True)
        s.line(x(a), y(i), x(a)+28, y(i)+28, 1.5)
        s.label(x(a)+34, y(i)+35, f"{title}  {number(a, '.3f', vi)} m", "start", True)
    axis = ("Khoảng cách ngang lớn nhất đến đường bay khép kín trong mỗi chuyến (m)"
            if vi else "Maximum horizontal distance to the closed route per flight (m)")
    s.label(465, 441, axis, bold=True)
    s.save("fig3_envelope_vi.svg" if vi else "fig3_envelope.svg")


def orders(vi=False):
    stats = statistics()
    title = ("Kết quả nhận mã ngay lượt đầu ghi trong sổ, theo thư mục phiếu giao việc"
             if vi else "First recorded round merged, by work-order directory")
    offset = 74 if vi else 0
    left, right, totals = 242 + offset, 692 + offset, 805 + offset
    s = Plot(title, 940 + offset, 386)
    s.label(18, 34, "Giai đoạn" if vi else "Phase", "start", True)
    s.label(totals, 34, "Đã nhận / Đã thử" if vi else "Merged / attempted", bold=True)
    phases = (("K2   Bay cơ bản", "K3   Xử lý sự cố an toàn", "K4   Tích hợp")
              if vi else ("K2   Basic flight", "K3   Failsafes", "K4   Integration"))
    for i in range(0, 101, 20):
        x = left + 4.5*i
        s.line(x, 58, x, 295, 1, "2 5")
        s.label(x, 320, i)
    for i, name in enumerate(("K2", "K3", "K4")):
        y = 96+i*78
        s.label(18, y+6, phases[i], "start", True)
        a, n = stats[name]["first"], stats[name]["orders"]
        s.lines.append(f'<rect x="{left}" y="{y-17}" width="{450*a/n:.3f}" height="34"/>')
        s.label(totals, y+6, f"{a} / {n}   ({number(100*a/n, '.1f', vi)}%)")
    s.line(left, 295, right, 295)
    axis = ("Tỷ lệ phiếu có mã được nhận vào kho ngay lượt đầu ghi trong sổ (%)"
            if vi else "Orders merged on the first recorded round (%)")
    s.label((940 + offset)//2 if vi else 467, 363, axis, bold=True)
    s.save("fig4_orders_vi.svg" if vi else "fig4_orders.svg")


if __name__ == "__main__":
    for vietnamese in (False, True):
        paired(vietnamese)
        envelope(vietnamese)
        orders(vietnamese)
