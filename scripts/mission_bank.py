"""Print a seeded MU7 JSONL bank. References are for offline scoring only."""

import argparse
import json
import math
from pathlib import Path
from random import Random

from aeroforge.application.commander_rules import POWER, defaults, language, preflight_input, reroute_violations
from aeroforge.application.core_admission_v3 import admit, proposal
from aeroforge.application.ground import xy
from aeroforge.application.uav_admission import AdmissionRejected
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.core.params import default_params
from aeroforge.core_runner_v3.incidents import Incident
from aeroforge.skills import geofence, preflight

if __package__:
    from .k4_incidents import answer as scripted_reply
else:
    from k4_incidents import answer as scripted_reply

KINDS = ("LINK_LOSS", "BATTERY_DROP", "GPS_LOSS", "GPS_GLITCH", "NEW_ZONE")
REFUSALS = ("altitude", "speed", "distance", "target_zone", "target_zone",
            "shape_zone", "shape_zone", "gust", "satellites", "battery")

# Groups use the same neutral wording so neither a refusal nor an incident is revealed.
TRAIN = {
    "SHAPE": {
        "en": [
            "Fly a {shape} from home, starting {heading} and turning {turn}{settings}.",
            "Can you trace a {shape} heading {heading} first, with {turn} turns{settings}?",
            "I'd like you to fly a {shape}, first leg {heading}, then turn {turn} at each corner{settings}.",
            "Please trace a {shape}, setting off {heading} and keeping all turns to the {turn}{settings}.",
            "Take off and draw a {shape}, going {heading} first and turning {turn} each time{settings}.",
            "Let's fly a {shape} with {turn} turns, starting out toward the {heading}{settings}.",
        ],
        "vi": [
            "Bay một vòng {shape}, đi về hướng {heading} trước rồi rẽ {turn}{settings}.",
            "Cho máy bay vẽ {shape}, xuất phát về phía {heading}, các góc đều rẽ {turn}{settings} nhé.",
            "Mình muốn bay theo {shape}, cạnh đầu hướng {heading}, mỗi lần quẹo {turn}{settings}.",
            "Bay giúp tôi một {shape}, đi hướng {heading} trước và luôn rẽ {turn}{settings}.",
            "Thử bay {shape} từ nhà, hướng đầu là {heading}, đến mỗi góc thì rẽ {turn}{settings} được không?",
            "Cất cánh bay theo {shape}, bắt đầu về phía {heading}, các lần đều quẹo {turn}{settings}.",
        ],
    },
    "VISIT": {
        "en": [
            "Visit the point {place} of home and come back{settings}.",
            "Can you fly out to a spot {place} of here and return{settings}?",
            "Please check the site {place} of home, then fly back{settings}.",
            "Take a round trip to the marker {place} of the launch point{settings}.",
            "I'd like a flight to the point {place} from home and back{settings}.",
            "Head to the spot {place} of our starting point, then return home{settings}.",
        ],
        "vi": [
            "Bay đến điểm cách nhà {place} rồi quay về{settings}.",
            "Cho máy bay ghé chỗ cách đây {place} rồi về nhà{settings} nhé.",
            "Mình muốn bay tới vị trí cách nơi xuất phát {place} rồi trở về{settings}.",
            "Có thể bay đi kiểm tra điểm cách nhà {place} và bay về{settings} không?",
            "Từ nhà, bay tới chỗ cách nhà {place} rồi vòng về{settings}.",
            "Ghé qua mốc cách điểm cất cánh {place} rồi bay về giúp tôi{settings}.",
        ],
    },
}


def templates(split):
    if split == "train":
        return TRAIN
    path = Path(__file__).with_name("mission_holdout.json")
    if split != "holdout" or not path.is_file():
        raise ValueError("Holdout unavailable until the independent author supplies scripts/mission_holdout.json")
    return json.loads(path.read_bytes())


def recovery(placement, mission, site):
    """Witness from the planned cruise stop. The live ground station never sees this solution."""
    at = placement.fraction * placement.lengths[-1]
    i = next(j for j, end in enumerate(placement.lengths[1:]) if end > at)
    start, end = placement.lengths[i:i+2]
    alt, speed = mission["takeoff_alt_m"], mission["cruise_speed_mps"]
    # Amendment 2. The core slows into a corner, so cap the projected stop at the leg end.
    brake = default_params()["NAV_BRAKE_MPS2"]
    stop = min(end, at + speed**2 / (2 * brake)) if speed > 3.5 else at
    n, e = placement.interpolate(i, (stop - start) / (end - start))
    seconds = 180 + 1.1 * (stop / speed + alt / 1.5 + 3 * (i+1) + 6)
    remaining = site["battery_pct"] - 100 * seconds * POWER["power_w"] / (3600 * POWER["battery_wh"])
    public = dict(north_m=n, east_m=e, cruise_speed_mps=speed, alt_m=alt, battery_pct=remaining,
                  waypoints=mission["waypoints"][i:], zones=[*site["zones"], placement.zone])
    keep = any(math.dist(xy(w), xy(placement.zone)) >= placement.zone["radius_m"] + 2
               for w in public["waypoints"])
    answer = scripted_reply(public) if keep else dict(command="RTL")
    if keep and answer["command"] != "REROUTE":
        raise ValueError("Missing recovery route for reachable destinations")
    if issues := reroute_violations(dict(answer, waypoints=answer.get("waypoints", [])), {"input": public}):
        raise ValueError(issues)
    return dict(request=public, command=answer["command"], waypoints=answer.get("waypoints", []))


def check(row):
    """Check the declared defect at each gate, then prove a one-defect correction suffices."""
    ref, site = row["reference"], row["site"]
    mission = ref["mission"]
    fault = ref["fault"]
    envelope = fault in ("altitude", "speed", "distance")
    if check_goal(row["text"]).ok == envelope or language(row["text"]) != row["lang"]:
        raise ValueError("Goal guard or language mismatch")
    if defaults(row["text"]) != ref["defaults"]:
        raise ValueError("Request does not express the declared settings")

    def gates(mission, site):
        pf = preflight.evaluate(preflight_input(site, mission))
        code = None
        try:
            admit(proposal("reference", mission, environment=row["environment"],
                           start=site["battery_pct"], zones=site["zones"], incident=row["incident"]))
        except AdmissionRejected as exc:
            code = exc.code.value
        return pf["reasons"], code

    expected = {
        "altitude": (["ALTITUDE_LIMIT"], "range"), "speed": ([], "range"), "distance": ([], "range"),
        "gust": (["WIND_HIGH"], None), "satellites": (["GPS_WEAK"], None),
        "target_zone": (["NO_FLY_ZONE"], "geofence"), "shape_zone": (["NO_FLY_ZONE"], "geofence"),
        "battery": (["BATTERY_LOW"], "reserve"),
    }
    observed = gates(mission, site)
    if observed != expected.get(fault, ([], None)):
        raise ValueError(f"Wrong gates for {fault}: {observed}")
    if fault == "target_zone" and not any(
        math.dist(xy(ref["target"]), xy(z)) < z["radius_m"] for z in site["zones"]
    ):
        raise ValueError("Target must be inside a zone")
    fixed = mission.copy()
    safe = site.copy()
    if fault == "altitude":
        fixed["takeoff_alt_m"] = 10
    elif fault == "speed":
        fixed["cruise_speed_mps"] = 5
    elif fault == "distance":
        fixed["waypoints"] = [dict(north_m=120, east_m=0)]
    elif fault in ("shape_zone", "target_zone"):
        safe["zones"] = []
    elif fault == "gust":
        safe["gust_mps"] = 9
    elif fault == "satellites":
        safe["sats"] = 10
    elif fault == "battery":
        safe["battery_pct"] = 100
    if gates(fixed, safe) != ([], None):
        raise ValueError("Residual defect")
    if not fault and ref["kind"] == "VISIT":
        inputs = dict(mission, zones=site["zones"], target=ref["target"])
        direct = dict(mission, waypoints=[ref["target"]], feasible=True)
        if geofence.violations(dict(mission, feasible=True), {"input": inputs}):
            raise ValueError("Invalid visit witness")
        if bool(geofence.violations(direct, {"input": inputs})) != (row["group"] == "blocked"):
            raise ValueError("Unexpected direct path clearance")
    placement = Incident(mission, row["incident"], site["zones"])
    witness = recovery(placement, mission, site) if placement.zone else None
    return dict(guard=not envelope, preflight=observed[0], rejection=observed[1], recovery=witness,
                corrected_admitted=True, placement_seed=placement.seed if placement.zone else None)


def generate(split, seed):
    prompts = templates(split)
    rng = Random(seed)
    rows = []
    languages = ["vi", "en"] * 25
    rng.shuffle(languages)
    cases = [("SHAPE", "shape", None)] * 7 + [("VISIT", g, None) for g in ["blocked", "clear"] * 4]
    cases += [("SHAPE" if f in ("shape_zone", "battery", "altitude", "gust") else "VISIT",
               "refuse", f) for f in REFUSALS]
    cases += [("SHAPE" if i % 2 == 0 else "VISIT", kind, None)
              for i, kind in enumerate(k for k in KINDS for _ in range(5))]
    directions = [(1, 0, "north", "bắc"), (0, 1, "east", "đông"),
                  (-1, 0, "south", "nam"), (0, -1, "west", "tây")]
    # Vary omissions independently of the alternating incident routes.
    settings_order = list(range(len(cases)))
    rng.shuffle(settings_order)
    for i, (kind, group, fault) in enumerate(cases):
        variant = settings_order[i] % 4
        lang = languages[i]
        vi = lang == "vi"
        alt, speed = rng.randint(6, 22), rng.randint(3, 7)
        if variant in (0, 1):
            alt = 10
        if variant in (0, 2):
            speed = 5
        if fault == "altitude":
            alt = rng.randint(35, 50)
        if fault == "speed":
            speed = rng.randint(11, 15)
        wind = rng.randint(0, 6)
        if fault == "battery":
            alt, speed, wind = 20, 3, 5
        settings = ""
        omitted = {}
        if alt == 10 and variant in (0, 1):
            omitted["takeoff_alt_m"] = alt
        else:
            settings += f", độ cao {alt} m" if vi else f", altitude {alt} m"
        if speed == 5 and variant in (0, 2):
            omitted["cruise_speed_mps"] = speed
        else:
            settings += f", tốc độ {speed} m/s" if vi else f", speed {speed} m/s"

        n, e, en_dir, vi_dir = rng.choice(directions)
        heading = vi_dir if vi else en_dir
        sign = rng.choice((-1, 1))
        turn = ("phải" if vi else "right") if sign == 1 else ("trái" if vi else "left")

        def point(x, y=0):
            return dict(north_m=n*x - sign*e*y, east_m=e*x + sign*n*y)

        radius = rng.randint(7, 16)
        target = None
        if kind == "SHAPE":
            a, b = rng.randint(55, 115), rng.randint(55, 115)
            if rng.randrange(2):
                b = a
            if fault == "battery":
                a = b = 145
            if a == b:
                shape = f"hình vuông cạnh {a} m" if vi else f"square with sides of {a} m"
            else:
                shape = (f"hình chữ nhật cạnh đầu {a} m và cạnh tiếp theo {b} m" if vi
                         else f"rectangle with first side {a} m and second side {b} m")
            words = dict(shape=shape, heading=heading, turn=turn)
            points = [point(a), point(a, b), point(0, b)]
            centre = point(a/2, 0 if fault == "shape_zone" else -radius-10)
        else:
            length = rng.randint(155, 190) if group == "NEW_ZONE" else rng.randint(70, 185)
            if fault == "distance":
                length = rng.randint(210, 230)
            target = point(length)
            words = dict(place=f"{length} m về phía {heading}" if vi else f"{length} m {heading}")
            points = [target]
            centre = point(length/2, radius+12)
            if group == "blocked":
                centre = point(length/2, radius+1.6)
                points = [point(length, -1.9)]
            if fault == "target_zone":
                centre = target
        text = rng.choice(prompts[kind][lang]).format(**words, settings=settings)
        site = dict(zones=[dict(centre, radius_m=radius)], wind_mps=wind,
                    gust_mps=13 if fault == "gust" else wind + 2,
                    sats=5 if fault == "satellites" else rng.randint(10, 18),
                    battery_pct=30 if fault == "battery" else rng.randint(75, 100))
        env = dict(seed=rng.randrange(2**32), north_mps=wind, east_mps=0, gust_sigma_mps=.35, gust_tau_s=2)
        incident = dict(kind=group, seed=rng.randrange(2**31)) if group in KINDS else None
        mission = dict(takeoff_alt_m=alt, cruise_speed_mps=speed, home_tolerance_m=1.5, waypoints=points)
        row = dict(split=split, seed=seed, group=group, lang=lang, text=text, site=site,
                   environment=env, incident=incident, reference=dict(
                       kind=kind, target=target, mission=mission, defaults=omitted, fault=fault))
        row["check"] = check(row)
        rows.append(row)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["train", "holdout"])
    parser.add_argument("seed", type=int)
    args = parser.parse_args()
    try:
        for row in generate(args.split, args.seed):
            print(json.dumps(row, ensure_ascii=False, allow_nan=False))
    except ValueError as error:
        parser.error(str(error))
