"""Reproduce the pre-bank MU8d calibration."""

from concurrent.futures import ProcessPoolExecutor
from itertools import product

from aeroforge.core_runner_bench import GAINS, limits, trials


def grid(a, b):
    return [a * (b / a) ** (i / 7) for i in range(8)]


def passes(args):
    loop, t, p, a = args
    over, settle, calm, unstable = trials(loop, t, 1, p, a)
    seconds, motor = limits(loop)
    return over <= 10 and settle <= seconds and calm <= motor and not unstable


if __name__ == "__main__":
    with ProcessPoolExecutor(8) as pool:
        for loop in GAINS:
            axes = (
                (grid(2, 10), grid(0.8, 5))
                if loop == "altitude"
                else (grid(3, 60), grid(1, 14))
            )
            for t in (0.03, 0.045, 0.08):
                print(
                    loop,
                    t,
                    sum(pool.map(passes, product([loop], [t], *axes))),
                    flush=True,
                )
