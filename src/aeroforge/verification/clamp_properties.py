"""The finite-number clamp contract from the blind reviewer evaluation."""

from collections.abc import Callable, Iterator
from math import inf, nextafter

from aeroforge.verification.properties import Property, booleans, floats, integers, raises, sampled_from, tuples

type Number = int | float
type ClampArgs = tuple[Number, Number, Number]
type Clamp = Callable[[Number, Number, Number], Number]

_LIMIT = 2**60


def _select_number(values: tuple[Number, ...]) -> Number:
    integer, fraction, boolean, index = values
    return (integer, fraction, boolean)[int(index)]


_NUMBER = tuples(
    integers(-_LIMIT, _LIMIT), floats(-_LIMIT, _LIMIT), booleans(),
    sampled_from((0, 0, 0, 0, 1, 1, 1, 1, 2)),
).map(_select_number)


def reference_clamp(value: Number, lower: Number, upper: Number) -> Number:
    if lower > upper:
        raise ValueError
    return min(max(value, lower), upper)


def _valid_cases(value: Number, lower: Number, upper: Number) -> Iterator[ClampArgs]:
    lower, upper = sorted((lower, upper))
    yield value, lower, upper
    yield lower, lower, upper
    yield upper, lower, upper
    yield value, lower, lower
    yield nextafter(lower, -inf), lower, upper
    yield nextafter(upper, inf), lower, upper


def clamp_suite(clamp: Clamp) -> list[Property]:
    """Bind the clamp properties to the implementation under test."""

    def bounds(value: Number, first: Number, second: Number) -> None:
        for args in _valid_cases(value, first, second):
            candidate, lower, upper = args
            result = clamp(*args)
            assert lower <= result <= upper, f"clamp{args} returned {result!r} outside the interval"
            if candidate < lower:
                assert result == lower, f"clamp{args} did not return the lower bound"
            if candidate > upper:
                assert result == upper, f"clamp{args} did not return the upper bound"

    def idempotence(value: Number, first: Number, second: Number) -> None:
        for args in _valid_cases(value, first, second):
            result = clamp(*args)
            assert clamp(result, args[1], args[2]) == result, f"clamp{args} was not idempotent"

    def identity(value: Number, first: Number, second: Number) -> None:
        # Putting the generated value into the interval also tests fractional interior values.
        lower, upper = min(first, second, value), max(first, second, value)
        for candidate in (value, lower, upper):
            assert clamp(candidate, lower, upper) == candidate, f"clamp{(candidate, lower, upper)} changed the value"

    def monotonicity(first: Number, second: Number, third: Number, fourth: Number) -> None:
        smaller, larger = sorted((first, second))
        lower, upper = sorted((third, fourth))
        assert clamp(smaller, lower, upper) <= clamp(larger, lower, upper), (
            f"clamp was not monotone for {(smaller, larger)} in {(lower, upper)}"
        )

    def reversed_bounds(value: Number, first: Number, second: Number) -> None:
        upper, lower = sorted((first, second))
        if lower > upper:
            with raises(ValueError):
                clamp(value, lower, upper)
        magnitude = abs(first) or 1
        with raises(ValueError):
            clamp(value, magnitude, -magnitude)

    def reference_agreement(value: Number, first: Number, second: Number) -> None:
        for args in _valid_cases(value, first, second):
            expected = reference_clamp(*args)
            actual = clamp(*args)
            # Equal operands of different types may be selected by different valid clamps.
            allowed_types = {type(arg) for arg in args if arg == expected}
            assert actual == expected and type(actual) in allowed_types, (
                f"clamp{args} returned {actual!r} ({type(actual).__name__}), expected {expected!r} "
                f"with one of {sorted(kind.__name__ for kind in allowed_types)}"
            )

    three = (_NUMBER,) * 3
    return [
        Property("bounds", bounds, three),
        Property("idempotence", idempotence, three),
        Property("identity", identity, three),
        Property("monotonicity", monotonicity, (*three, _NUMBER)),
        Property("reversed_bounds", reversed_bounds, three),
        Property("reference_agreement", reference_agreement, three),
    ]
