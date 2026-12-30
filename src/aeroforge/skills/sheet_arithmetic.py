"""Evidence from the commander's written work, independent of grading and admission."""

import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, DecimalException
from itertools import pairwise

from aeroforge.research.taskbank import Row

_NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)"
_SIGNED = rf"[+-]?{_NUMBER}"
_ARG = rf"(?:{_SIGNED}|\({_SIGNED}\))"
_MATH = re.compile(r"(?:sqrt|[\d.()*/+= \t-])+")
_TOKEN = re.compile(rf"sqrt|\*\*|{_NUMBER}|\S")
_PRODUCTS = re.compile(rf"({_ARG}\s*\*\s*{_ARG})\s*([+-])\s*({_ARG}\s*\*\s*{_ARG})")
_TERMS = re.compile(rf"({_ARG})\s*([+-])\s*({_ARG})")


@dataclass(frozen=True)
class _Value:
    """Central value and the interval allowed by the printed operands."""

    mid: Decimal
    low: Decimal
    high: Decimal

    @classmethod
    def literal(cls, token: str) -> "_Value":
        value = Decimal(token)
        half = Decimal("0.5").scaleb(int(value.as_tuple().exponent))
        return cls(value, value - half, value + half)

    def negative(self) -> "_Value":
        return _Value(-self.mid, -self.high, -self.low)

    def combine(self, op: str, other: "_Value") -> "_Value":
        if op in ("+", "-"):
            b = other if op == "+" else other.negative()
            return _Value(self.mid + b.mid, self.low + b.low, self.high + b.high)
        if op == "/":
            if other.low <= 0 <= other.high:
                raise ValueError("uncertain denominator")
            other = _Value(1 / other.mid, 1 / other.high, 1 / other.low)
        bounds = [a * b for a in (self.low, self.high) for b in (other.low, other.high)]
        return _Value(self.mid * other.mid, min(bounds), max(bounds))

    def square(self) -> "_Value":
        ends = self.low**2, self.high**2
        return _Value(self.mid**2, Decimal(0) if self.low <= 0 <= self.high else min(ends), max(ends))

    def root(self) -> "_Value":
        return _Value(self.mid.sqrt(), max(Decimal(0), self.low).sqrt(), self.high.sqrt())


def _parse(text: str) -> _Value:
    tokens = _TOKEN.findall(text)
    if not tokens or len(tokens) > 128 or len(text) > 512:
        raise ValueError
    tokens.reverse()

    def expression(priority: int = 0) -> _Value:
        token = tokens.pop()
        if token in ("-", "+"):
            value = expression(3)
            if token == "-":
                value = value.negative()
        elif token in ("sqrt", "("):
            if token == "sqrt" and tokens.pop() != "(":
                raise ValueError
            value = expression()
            if tokens.pop() != ")":
                raise ValueError
            if token == "sqrt":
                value = value.root()
        else:
            value = _Value.literal(token)
        if tokens and tokens[-1] == "**":
            tokens.pop()
            if tokens.pop() != "2":
                raise ValueError
            value = value.square()
        while tokens:
            level = {"+": 1, "-": 1, "*": 2, "/": 2}.get(tokens[-1], 0)
            if level <= priority:
                break
            value = value.combine(tokens.pop(), expression(level))
        return value

    result = expression()
    if tokens:
        raise ValueError
    return result


def _step(left: str, right: str) -> str | None:
    try:
        a, b = _parse(left), _parse(right)
    except (DecimalException, ValueError, IndexError):
        return None  # Incomplete or unsupported notation is not evidence.
    if a.high < b.low or b.high < a.low:
        if re.fullmatch(_ARG, right):
            right = right.strip("()")
        return f"{left} is {a.mid:.12g}, the sheet says {right}."
    return None


def equations(line: str) -> Iterator[str]:
    """Compare adjacent expressions, restarting the rounding budget at each equals sign."""
    text = line.replace("−", "-").replace("^", "**").replace("[", "(").replace("]", ")")
    for chunk in _MATH.findall(text):
        if "=" not in chunk:
            continue
        parts = [s.strip().rstrip(".") for s in chunk.split("=")]
        # A waypoint number in "distance to 2 sqrt(...)" is a label.
        parts[0] = re.sub(r"^\d+\s+(?=sqrt)", "", parts[0])
        for left, right in pairwise(parts):
            if not left or not right:
                continue
            if issue := _step(left, right):
                # Prefer the offending product when the sheet explicitly expands both.
                products, terms = _PRODUCTS.fullmatch(left), _TERMS.fullmatch(right)
                if products and terms and products[2] == terms[2]:
                    issue = _step(products[1], terms[1]) or _step(products[3], terms[3]) or issue
                yield issue


_POINT = re.compile(rf"N\s*=\s*({_SIGNED})\s+E\s*=\s*({_SIGNED})", re.I)
_NAME = r"(?:home|UAV|target|(?:waypoint )?\d+)"
_LEG = re.compile(rf"\b({_NAME}) to ({_NAME})\b", re.I)
_ZONE = re.compile(r"\bzone (\d+)\b", re.I)
_SUB = re.compile(rf"\b([NE])\s+({_ARG})\s*-\s*({_ARG})\s*=")
_AXIS = {"N": "north_m", "E": "east_m"}
_HOME = dict(north_m=0, east_m=0)


def _copy(leg: str, field: str, point: Row | None, axis: str, token: str) -> Iterator[str]:
    if point is None or _AXIS[axis] not in point:
        return
    value = point[_AXIS[axis]]
    # Coordinates in the examples are copied to two places with trailing zeros stripped.
    written = Decimal(token.strip("()"))
    if abs(written - Decimal(str(value))) > Decimal(".005"):
        yield f"Leg {leg}: {field} {axis} is {value:g} in the input, the sheet uses {token}."


def _copies(field: str, lines: list[str], inputs: Row, name: str) -> Iterator[str]:
    """Read the labels, never infer which waypoint the model should have kept."""
    stops = {"home": _HOME, "uav": inputs, "target": inputs.get("target")}
    for i, point in enumerate(inputs.get("mission", inputs).get("waypoints", []), 1):
        stops[str(i)] = stops[f"waypoint {i}"] = point
    zones = {str(i): z for i, z in enumerate(inputs.get("zones", []), 1)}
    start = end = zone = None
    leg = ""
    for line in lines:
        named = _LEG.search(line)
        if named:
            leg = named[0]
            start, end = (stops.get(q.lower()) for q in named.groups())
        elif name == "geofence":
            leg, start, end = "home to target", _HOME, stops["target"]
        elif field == "kept" and (wp := re.match(r"waypoint (\d+)\b", line)):
            leg, start, end = wp[0], zones.get(str(len(zones))), stops.get(wp[1])
        elif field != "bends" or not leg:
            yield from equations(line)
            continue
        if found := _ZONE.search(line):
            zone = zones.get(found[1])
            if zone is None:
                yield f"Leg {leg}: zone {found[1]} is absent from the input."
        elif field != "bends":
            zone = None
        # Only the outer endpoints are public. The bend itself is a proposal.
        if field == "bends" and "start to bend:" in line:
            end = None
        if field == "bends" and "bend to end:" in line:
            start = None
            if match := _LEG.fullmatch(leg):
                end = stops.get(match[2].lower())
        for coords in _POINT.finditer(line):
            before = line[:coords.start()].lower().rstrip()
            if before.endswith(("centre", "center")):
                label, expected = "zone centre", zone
            elif before.endswith("from"):
                label, expected = "start", start
            elif before.endswith("to") or field == "kept":
                label, expected = "end", end
            else:
                continue
            for axis, token in zip("NE", coords.groups(), strict=True):
                yield from _copy(leg, label, expected, axis, token)
        if field == "shift":
            for axis, token in re.findall(rf"\b([NE])\s*=\s*({_ARG})\s*[+-]", line):
                yield from _copy(leg, "end", end, axis, token)
        for match in _SUB.finditer(line):
            axis, a, b = match.groups()
            if field == "kept":
                yield from _copy(leg, "end", end, axis, a)
                yield from _copy(leg, "new zone centre", start, axis, b)
            elif field == "legs" or field == "bends" and not found:
                yield from _copy(leg, "end", end, axis, a)
                yield from _copy(leg, "start", start, axis, b)
            elif field != "shift":
                yield from _copy(leg, "zone centre", zone, axis, a)
                distance = re.search(rf"distance to ({_NAME})\b", line[:match.start()], re.I)
                if distance:
                    dest = distance[1].lower()
                    yield from _copy(leg, f"point {dest}", stops.get(dest), axis, b)
                elif name == "geofence":
                    yield from _copy(leg, "end", end, axis, b)
                else:
                    yield from _copy(leg, "start", start, axis, b)
        yield from equations(line)


_SHAPE = re.compile(r"(square|rectangle|hình vuông|hình chữ nhật)\b", re.I)


def _corners(sheet: Row, refused: bool) -> Iterator[str]:
    if not refused and not any("broken" in s.lower() for s in sheet.get("limits", [])):
        return
    request = sheet.get("request", "")
    shape = _SHAPE.search(request)
    if not shape:
        return
    sides = re.findall(_NUMBER, re.split("altitude|speed|độ cao|tốc độ", request[shape.end():])[0])
    count = 1 if shape[0].lower() in ("square", "hình vuông") else 2
    if len(sides) < count:
        return
    points = [(0., 0.)]
    for line in sheet.get("directions", []):
        if not (match := _POINT.search(line)):
            break
        points.append((float(match[1]), float(match[2])))
    # The role asks for displacements. Some answers switch to cumulative corners instead.
    lengths = [float(sides[i % count]) for i in range(len(points) - 1)]
    if all(abs(math.hypot(*p) - d) <= .5 for p, d in zip(points[1:], lengths, strict=True)):
        return
    for i, (a, b) in enumerate(pairwise(points)):
        distance = math.dist(a, b)
        if abs(distance - lengths[i]) > .5:
            yield (f"SHAPE leg {i + 1}: corners {a} and {b} are {distance:.6g} m apart, "
                   f"the stated side is {lengths[i]:g} m. Write one displacement per leg.")


_REASONS = {"WIND_HIGH", "BATTERY_LOW", "GPS_WEAK", "NO_FLY_ZONE", "ALTITUDE_LIMIT"}


def _conclusion(name: str, answer: Row, sheet: Row) -> Iterator[str]:
    if name == "preflight":
        marks = [line.split()[-1] for field in ("limits", "zones") for line in sheet.get(field, [])
                 if line.strip() and line.split()[-1] in _REASONS | {"OK"}]
        if not marks:
            return
        reasons = set(marks) - {"OK"}
        if set(answer["reasons"]) != reasons or (answer["decision"] == "NO_GO") != bool(reasons):
            yield (f"Limits and zone lines end in {', '.join(sorted(reasons)) or 'only OK'}, "
                   f"but the decision is {answer['decision']} with reasons {answer['reasons']}.")
    if name == "geofence":
        checks = sheet.get("check") or sheet.get("zones") or []
        if not checks or not all(line.endswith(("OK", "TOO CLOSE", "TARGET INSIDE")) for line in checks):
            return
        if not sheet.get("check") and any("BROKEN" in line for line in sheet.get("limits", [])):
            return
        failed = next((line for line in checks if not line.endswith("OK")), None)
        if bool(failed) == answer["feasible"]:
            mark = failed.split(":")[-1].strip() if failed else "only OK"
            yield f"The final zone checks say {mark}, but feasible is {answer['feasible']}."


_FIELDS = {
    "commander": "request directions limits decision",
    "plan": "request directions route limits",
    "preflight": "legs time energy limits zones",
    "geofence": "distance limits zones decision shift check",
    "reroute": "kept legs zones blocked bends decision route",
}


def _evidence(name: str, answer: Row, inputs: Row) -> Iterator[str]:
    sheet = answer.get("sheet", {})
    if name == "commander":
        yield from _corners(sheet, answer["kind"] == "REFUSE")
    for field in _FIELDS.get(name, "").split():
        lines = sheet.get(field, [])
        if field in ("kept", "legs", "zones", "blocked", "bends", "shift", "check"):
            yield from _copies(field, lines, inputs, name)
        else:
            for line in [lines] if isinstance(lines, str) else lines:
                yield from equations(line)
    yield from _conclusion(name, answer, sheet)


def issues(name: str, answer: Row, inputs: Row) -> list[str]:
    """At most three distinct observations, in worksheet order."""
    messages: list[str] = []
    for message in _evidence(name, answer, inputs):
        if message not in messages:
            messages.append(message)
            if len(messages) == 3:
                break
    return messages
