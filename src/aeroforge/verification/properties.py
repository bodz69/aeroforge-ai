"""Seeded property checks and shrinking using only the standard library."""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import import_module
from random import Random

DEFAULT_SEED = 0
DEFAULT_EXAMPLES = 500


@dataclass(frozen=True, slots=True)
class _Example[T]:
    value: T
    shrinks: Callable[[], Iterable[_Example[T]]]

    def map[U](self, transform: Callable[[T], U]) -> _Example[U]:
        return _Example(transform(self.value), lambda: (item.map(transform) for item in self.shrinks()))

    def filter(self, predicate: Callable[[T], bool]) -> _Example[T]:
        return _Example(self.value, lambda: (
            item.filter(predicate) for item in self.shrinks() if predicate(item.value)
        ))


@dataclass(frozen=True, slots=True)
class Strategy[T]:
    """Generate values and retain their shrink candidates through composition."""

    _draw: Callable[[Random], _Example[T]]

    def map[U](self, transform: Callable[[T], U]) -> Strategy[U]:
        return Strategy(lambda rng: self._draw(rng).map(transform))

    def filter(self, predicate: Callable[[T], bool]) -> Strategy[T]:
        def draw(rng: Random) -> _Example[T]:
            for _ in range(1000):
                item = self._draw(rng)
                if predicate(item.value):
                    return item.filter(predicate)
            raise ValueError("strategy filter rejected 1000 consecutive draws")

        return Strategy(draw)


def _numeric_example[T](value: T, candidates: Callable[[T], Iterable[T]]) -> _Example[T]:
    return _Example(value, lambda: (_numeric_example(item, candidates) for item in candidates(value)))


def integers(min_value: int, max_value: int) -> Strategy[int]:
    """Generate inclusive integers with extra weight on bounds, zero and precision edges."""
    if min_value > max_value:
        raise ValueError("integer minimum must not exceed maximum")
    precision = 2**53
    edges = tuple(dict.fromkeys(
        value for value in (min_value, min_value + 1, max_value, max_value - 1, 0, -1, 1, -2, 2,
                            precision - 1, precision, precision + 1,
                            -precision + 1, -precision, -precision - 1)
        if min_value <= value <= max_value
    ))
    target = max(min_value, min(0, max_value))

    def candidates(value: int) -> Iterator[int]:
        distance = abs(value - target)
        for simple in dict.fromkeys((target, min_value, max_value)):
            if abs(simple - target) < distance:
                yield simple
        step = target
        while abs(value - step) > 1:
            step += (abs(value - step) // 2) * (1 if value > step else -1)
            yield step

    def draw(rng: Random) -> _Example[int]:
        value = rng.choice(edges) if rng.randrange(3) else rng.randint(min_value, max_value)
        return _numeric_example(value, candidates)

    return Strategy(draw)


def floats(min_value: float, max_value: float) -> Strategy[float]:
    """Generate finite floats, emphasizing signed zero, fractions and precision edges."""
    min_value, max_value = float(min_value), float(max_value)
    if not (math.isfinite(min_value) and math.isfinite(max_value) and min_value <= max_value):
        raise ValueError("float bounds must be finite and ordered")
    precision = float(2**53)
    magnitudes = (math.ulp(0.0), 1e-12, 0.125, 0.5, 1.0, 1.5, 2.0,
                  precision - 1, precision, math.nextafter(precision, math.inf), float(2**60))
    edges = tuple(value for value in (
        min_value, max_value, math.nextafter(min_value, max_value), math.nextafter(max_value, min_value),
        0.0, -0.0, *magnitudes, *(-value for value in magnitudes),
    ) if min_value <= value <= max_value)
    target = max(min_value, min(0.0, max_value))

    def candidates(value: float) -> Iterator[float]:
        distance = abs(value - target)
        if value == 0.0 and math.copysign(1.0, value) < 0:
            yield 0.0
        for simple in dict.fromkeys((target, min_value, max_value, -1.0, 1.0, float(math.trunc(value)))):
            if min_value <= simple <= max_value and abs(simple - target) < distance:
                yield simple
        step = target
        while step != value:
            midpoint = step + (value - step) * 0.5
            if midpoint in (step, value):
                break
            yield midpoint
            step = midpoint

    def draw(rng: Random) -> _Example[float]:
        if rng.randrange(3):
            return _numeric_example(rng.choice(edges), candidates)
        fraction = rng.random()
        # Interpolating across zero this way avoids an overflowing bounds difference.
        if min_value < 0 < max_value:
            value = min_value * (1 - fraction) + max_value * fraction
        else:
            value = min_value + (max_value - min_value) * fraction
        return _numeric_example(max(min_value, min(value, max_value)), candidates)

    return Strategy(draw)


def sampled_from[T](values: Iterable[T]) -> Strategy[T]:
    """Sample in input order, shrinking toward earlier entries."""
    choices = tuple(values)
    if not choices:
        raise ValueError("sampled_from needs at least one value")

    def example(index: int) -> _Example[T]:
        return _Example(choices[index], lambda: (example(i) for i in range(index)))

    return Strategy(lambda rng: example(rng.randrange(len(choices))))


def booleans() -> Strategy[bool]:
    return sampled_from((False, True))


def _elementwise[T](items: tuple[_Example[T], ...]) -> _Example[tuple[T, ...]]:
    def shrinks() -> Iterator[_Example[tuple[T, ...]]]:
        for index, item in enumerate(items):
            for smaller in item.shrinks():
                yield _elementwise((*items[:index], smaller, *items[index + 1:]))

    return _Example(tuple(item.value for item in items), shrinks)


def tuples[T](*strategies: Strategy[T]) -> Strategy[tuple[T, ...]]:
    return Strategy(lambda rng: _elementwise(tuple(strategy._draw(rng) for strategy in strategies)))


@contextmanager
def raises(expected: type[Exception]) -> Iterator[None]:
    """Assert that the enclosed code raises the expected exception (or a subclass)."""
    try:
        yield
    except expected:
        return
    raise AssertionError(f"expected {expected.__name__}")


@dataclass(frozen=True, slots=True)
class CheckResult:
    examples_run: int
    counterexample: tuple[object, ...] | None = None
    failure: str | None = None

    @property
    def passed(self) -> bool:
        return self.counterexample is None


def _failure(prop: Callable[..., bool | None], args: tuple[object, ...]) -> str | None:
    try:
        result = prop(*args)
        if result is None or result is True:
            return None
        return f"property returned {result!r}"
    except Exception as exc:
        message = str(exc)
        return f"{type(exc).__name__}: {message}" if message else type(exc).__name__


def check(
    prop: Callable[..., bool | None], *strategies: Strategy[object],
    examples: int = DEFAULT_EXAMPLES, seed: int = DEFAULT_SEED,
) -> CheckResult:
    """Check up to `examples` draws, then greedily shrink the first failure."""
    if examples < 1:
        raise ValueError("examples must be positive")
    rng = Random(seed)
    inputs = tuples(*strategies)
    for index in range(1, examples + 1):
        example = inputs._draw(rng)
        failure = _failure(prop, example.value)
        if failure is not None:
            for _ in range(1000):
                for smaller in example.shrinks():
                    reason = _failure(prop, smaller.value)
                    if reason is not None:
                        example, failure = smaller, reason
                        break
                else:
                    break
            return CheckResult(index, example.value, failure)
    return CheckResult(examples)


@dataclass(frozen=True, slots=True)
class Property:
    """A named property and its arguments for use in a CLI suite."""

    name: str
    test: Callable[..., bool | None]
    strategies: tuple[Strategy[object], ...]

    def run(self, *, examples: int = DEFAULT_EXAMPLES, seed: int = DEFAULT_SEED) -> CheckResult:
        return check(self.test, *self.strategies, examples=examples, seed=seed)


def _load_suite(spec: str) -> Sequence[Property]:
    module, separator, name = spec.partition(":")
    if not (module and separator and name):
        raise ValueError("suite must be specified as MODULE:SUITE")
    suite = getattr(import_module(module), name)
    if not isinstance(suite, (list, tuple)) or not suite or not all(isinstance(item, Property) for item in suite):
        raise ValueError("suite must be a nonempty list or tuple of Property instances")
    return suite


def _json_value(value: object) -> object:
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        return repr(value)
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", metavar="MODULE:SUITE")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--examples", type=int, default=DEFAULT_EXAMPLES, help="Examples per property")
    args = parser.parse_args()
    try:
        results = []
        for prop in _load_suite(args.suite):
            result = prop.run(examples=args.examples, seed=args.seed)
            results.append({
                "name": prop.name, "passed": result.passed, "examples_run": result.examples_run,
                "counterexample": None if result.counterexample is None else [
                    _json_value(value) for value in result.counterexample
                ],
                "failure": result.failure,
            })
    except (AttributeError, ImportError, ValueError) as exc:
        parser.error(str(exc))
    passed = all(result["passed"] for result in results)
    print(json.dumps({"seed": args.seed, "examples": args.examples, "passed": passed, "properties": results}))
    return int(not passed)


if __name__ == "__main__":
    # Load suites with the same Property class that their modules import.
    from aeroforge.verification.properties import main as cli_main

    raise SystemExit(cli_main())
