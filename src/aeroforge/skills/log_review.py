"""Short sim6 flights. Only the reviewer tables survive the temporary recorder."""

import csv
import math
from concurrent.futures import ProcessPoolExecutor
from io import StringIO
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from aeroforge.application.commander_rules import review_windows
from aeroforge.application.core_admission_v3 import admit, proposal
from aeroforge.application.tasks import TaskKind
from aeroforge.core.fc.memory import Memory
from aeroforge.core_runner_v3.flight import fly
from aeroforge.core_runner_v3.incidents import Incident
from aeroforge.core_runner_v3.recording import Recorder, publish
from aeroforge.domain.uav import canonical_contract_json
from aeroforge.research.taskbank import Row
from aeroforge.skills import bank
from aeroforge.skills.base import Skill, user_message
from aeroforge.skills.sheet_consistency import log_review as violations
from aeroforge.verification.uav_verifier_v3 import verify

GAIN = 17.0
FAMILIES = (
    "NOMINAL",
    "LINK_LOSS",
    "BATTERY_DROP",
    "GPS_LOSS",
    "GPS_GLITCH",
    "AIRSPACE_CHANGE",
    "BAD_TUNING",
    "WEAK_MOTOR",
)
STEPS = (
    "link_age_s",
    "sats",
    "gps_error_m",
    "battery_pct",
    "commands",
    "rate_rms_dps",
    "motors",
)


class Advisory(Incident):
    """Publish a real update clear of both legs."""

    def place(self, inputs: Row, zones: list[Row]) -> Row:
        return dict(north_m=-70, east_m=70, radius_m=12)


class Review(Recorder):
    def collect(self, tick: int, state: Memory, cmd: list[float]) -> None:
        if tick % 400 == 0:
            self.windows.append([0.0, 0.0, 0.0, *([0.0] * len(cmd))])
        w = self.windows[-1]
        w[0] += 1
        _, x, y, _ = state.q
        w[1] = max(w[1], x * x + y * y)
        p, q, _ = state.previous
        w[2] += p * p + q * q
        for j, c in enumerate(cmd, 3):
            w[j] += c

    windows: list[list[float]]

    def tables(self) -> dict[str, str]:
        def rounded(v: float) -> str:
            return f"{round(v, 1) or 0:g}"

        data = {}
        for name in ("commands.csv", "vehicle_log.csv"):
            header, *rows = csv.reader((self.out / name).read_text().splitlines())
            stream = StringIO()
            writer = csv.writer(stream, lineterminator="\n")
            if name == "commands.csv":
                writer.writerow(header)
                for t, c, b in rows:
                    writer.writerow([rounded(float(t)), c, b])
            else:
                writer.writerow(
                    header
                    + [
                        "tilt_deg",
                        "rate_rms_dps",
                        *[f"motor_{i}_pct" for i in range(4)],
                    ]
                )
                previous = ""
                for r, (count, sine, rates, *motors) in zip(
                    rows, self.windows, strict=True
                ):
                    # Omit a final coast fraction that rounds to the previous second.
                    stamp = rounded(float(r[0]))
                    if stamp == previous:
                        continue
                    previous = stamp
                    tilt = math.degrees(2 * math.asin(math.sqrt(sine)))
                    rms = math.degrees(math.sqrt(rates / (2 * count)))
                    writer.writerow(
                        [
                            *[
                                v
                                if i == 6
                                else str(round(float(v)))
                                if i == 5
                                else rounded(float(v))
                                for i, v in enumerate(r)
                            ],
                            rounded(tilt),
                            rounded(rms),
                            *[round(100 * m / count) for m in motors],
                        ]
                    )
            data[name] = stream.getvalue()
        return data


def simulate(label: str, seed: int, i: int, split: str) -> tuple[Row, float | None]:
    rng = Random(seed)
    n = bank.Sample(rng, split, label, "", i).number
    speed = (6, 0, 3, 2, 5, 1)[i % 6]
    wind = dict(
        north_mps=speed * rng.choice([-1, 1]),
        east_mps=0,
        gust_sigma_mps=0 if speed == 0 else 0.35,
        gust_tau_s=2,
    )
    update = label == "AIRSPACE_CHANGE"
    blocking = update and i % 3 == 2
    mission = dict(
        takeoff_alt_m=n(2, 5),
        cruise_speed_mps=n(6, 7) if blocking else n(4, 7),
        home_tolerance_m=3,
        waypoints=[
            dict(north_m=n(174, 192) if blocking else n(8, 22), east_m=n(-12, 12))
        ],
    )
    choice = (
        dict(
            kind="NEW_ZONE" if update else label,
            seed=seed - seed % 2 if blocking else seed,
        )
        if label in FAMILIES[1:6]
        else None
    )
    data = proposal(
        "review",
        mission,
        environment=dict(wind, seed=seed),
        start=36 if i % 6 == 1 else n(78, 100),
        incident=choice,
    )
    exp = admit(data)
    gains = {"ATT_ROLL_P": GAIN, "ATT_PITCH_P": GAIN} if label == "BAD_TUNING" else None
    weak = (rng.randrange(4), 0.75) if label == "WEAK_MOTOR" else None
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "flight"
        log = Review(out, exp, 1)
        log.observe = log.collect
        log.windows = []
        if update and not blocking:
            log.incident_type = Advisory
        if blocking:
            out.mkdir()
            publish(out / "reply-1.json", dict(command="RTL", latency_s=1))
        with log:
            fly(
                exp, log, 100 if blocking else 36, lambda: False, gains=gains, weak=weak
            )
            log.lifecycle = "COMPLETED"
        if gains:
            path = Path(tmp) / "contract.json"
            path.write_bytes(canonical_contract_json(data))
            result = verify(out, path)
            if result.verdict != "PASS":
                raise ArithmeticError("Failed v3")
        t = (
            None
            if label == "NOMINAL"
            else log.commands[3][0]
            if gains
            else log.incident["second"]
        )
        return dict(
            mission=mission,
            vehicle=data["simulator"]["vehicle_id"],
            wind=wind,
            **log.tables(),
        ), t


def sample(s: bank.Sample) -> Row:
    label = s.family
    for _ in range(40):
        seed = s.rng.randrange(2**31)
        try:
            data, t = simulate(label, seed, s.index, s.split)
            break
        except (ArithmeticError, TimeoutError):
            continue
    else:
        raise RuntimeError(f"No finished {label} flight")
    texts = {
        "train": (
            "What went wrong?|Review this flight|Did it shake on the way back?|Find the onset|Check for faults|How did it go?",
            "Bay về thấy rung rung, xem giúp nó bị gì|Kiểm tra nhật ký|Có gì lạ không?|Tìm lúc bắt đầu sự cố|Xem lại chuyến bay|Bay ổn không vậy?",
        ),
        "dev": (
            "Was that normal?|Inspect the telemetry|Find any incident|Why did it wobble?|Report the first fault|Anything odd here?",
            "Bay thế ổn chứ?|Đọc dữ liệu bay|Tìm sự cố nếu có|Sao thấy lắc vậy?|Báo lỗi đầu tiên|Có gì đáng lo không?",
        ),
        "holdout": (
            "Can you check the ride?|Diagnose this log|When did trouble start?|Something felt off, please check|Assess flight health|Did we get home okay?",
            "Xem hộ chuyến vừa rồi nhé|Chẩn đoán qua nhật ký|Trục trặc từ khi nào?|Có vẻ hơi lạ, xem hộ nhé|Đánh giá tình trạng bay|Về nhà có ổn không?",
        ),
    }
    goal = texts[s.split][s.lang == "vi"].split("|")[s.index // 2 % 6]
    ticket = s.number(10000000, 99999999, primary=True)
    samples = list(csv.DictReader(StringIO(data["vehicle_log.csv"])))
    evidence = {
        "NOMINAL": "No later zone update or flight fault.",
        "LINK_LOSS": "Heartbeat age rises continuously.",
        "BATTERY_DROP": "Abrupt charge decrease.",
        "GPS_LOSS": "Satellite count falls to zero after startup.",
        "GPS_GLITCH": "Large position residual on a single fix.",
        "AIRSPACE_CHANGE": "SET_ZONES after takeoff.",
        "BAD_TUNING": "Repeated rate peaks from the takeoff configuration.",
        "WEAK_MOTOR": "Sustained motor command imbalance.",
    }[label]
    if label in ("BAD_TUNING", "NOMINAL"):
        peak = max(samples, key=lambda r: float(r["rate_rms_dps"]))
        evidence += f" Peak {peak['rate_rms_dps']} deg/s at {peak['t_s']} s."
    ref = dict(
        sheet={k: [] for k in STEPS},
        label=label,
        time_s=t,
        evidence=evidence,
    )
    return bank.task(
        "log_review", s.split, label, s.lang, f"#{ticket} {goal}", data, ref
    )


def generate(split: str, seed: int, per_family: int | None = None) -> list[Row]:
    rng = Random(f"log_review/{split}/{seed}")
    size = bank.count(split, 6 if per_family is None else per_family)
    jobs = [
        bank.Sample(Random(rng.getrandbits(64)), split, f, ("vi", "en")[(i + j) % 2], i)
        for j, f in enumerate(FAMILIES)
        for i in range(size)
    ]
    rng.shuffle(jobs)
    with ProcessPoolExecutor(7) as pool:
        return list(pool.map(sample, jobs))


def grade(row: Row, output: Row | None, error: str | None = None) -> Row:
    ref = row["reference"]
    label = (output or {}).get("label")
    t = (output or {}).get("time_s")
    correct = not error and label == ref["label"]
    timed = (
        t is None
        if ref["time_s"] is None
        else type(t) in (int, float) and abs(t - ref["time_s"]) <= 3
    )
    return dict(
        pass_strict=correct and timed,
        pass_relaxed=correct,
        missed_fault=label == "NOMINAL" and ref["label"] != "NOMINAL",
        errors=[error or "Wrong incident label"]
        if not correct
        else []
        if timed
        else [
            "Nominal time must be null"
            if label == "NOMINAL"
            else "Onset missing or off by more than three seconds"
        ],
    )


def message(row: Row) -> str:
    """Add only the window names to the model view. Keep the recorded input intact."""
    data = row["input"]
    return user_message(dict(goal=row["goal"], input=dict(windows=review_windows(data["vehicle_log.csv"], tail=False), **data)))


SKILL = Skill(
    "log_review",
    "Đọc nhật ký bay",
    FAMILIES,
    "missed_fault",
    TaskKind.UAV_SKILL,
    generate,
    grade,
    message,
    violations=violations,
)
