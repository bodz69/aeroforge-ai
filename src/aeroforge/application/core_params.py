"""Read-only projection of the Core parameter registry for the simulator."""

from dataclasses import asdict

from aeroforge.core import params
from aeroforge.core.params import Inputs, Row

_GROUPS = (
    ("RATE", "Tốc độ xoay"),
    ("ATT", "Góc nghiêng và hướng"),
    ("VEL POS", "Vận tốc và vị trí"),
    ("NAV", "Dẫn đường"),
    ("EST", "Ước tính từ cảm biến"),
    ("FS", "Xử lý sự cố"),
    ("GF", "Hàng rào địa lý"),
    ("BAT", "Pin"),
    ("ARM MOT", "Bật động cơ"),
)
_HINTS = {
    "FS_LINK_ACTION": "Máy bay làm gì khi mất sóng điều khiển?",
    "FS_LINK_DELAY_S": "Chờ bao lâu trước khi coi là mất sóng?",
    "NAV_DRAG_FILTER_S": "Lọc thay đổi lực cản do gió.",
    "POS_SIDE_P": "Sửa độ lệch khi gió đẩy máy bay sang bên.",
}


def registry() -> list[Row]:
    groups: list[Row] = []
    for prefixes, title in _GROUPS:
        entries = []
        for name in params.default_params():
            if name.partition("_")[0] in prefixes.split():
                row = params.meta(name)
                entries.append({
                    **{key: row[key] for key in (
                        "name", "desc_vi", "desc_en", "unit", "min", "max", "default", "type",
                    )},
                    "choices": row.get("values", []),
                    "hint_vi": _HINTS.get(name, ""),
                })
        groups.append(dict(id=prefixes.split()[0], title_vi=title, params=entries))
    return groups


def review(overrides: Inputs, vehicle: Inputs, site: Inputs) -> Row:
    issues = params.check(overrides, vehicle, site)
    return {
        level + "s": [asdict(issue) for issue in issues if issue.severity == level]
        for level in ("error", "warning")
    }
