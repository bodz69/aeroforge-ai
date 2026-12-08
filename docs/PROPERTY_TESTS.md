# Property tests for code changes

A property takes generated arguments and returns `True` or `False`, or uses `assert` and returns `None` on success. An exception fails the check unless the property expects it with `with raises(ValueError):`. The engine stops each property at its first failure and tries simpler arguments while the property keeps failing.

## Write a suite

Put a list of named `Property` objects in an importable module such as `property_suite.py`. Each property pairs a function with one strategy per positional argument.

```python
from aeroforge.verification.properties import Property, integers, raises
from clamp import clamp

VALUES = integers(-(2**60), 2**60)


def clamping_is_idempotent(value, first, second):
    lower, upper = sorted((first, second))
    result = clamp(value, lower, upper)
    assert lower <= result <= upper
    assert clamp(result, lower, upper) == result


def reversed_bounds_raise(value, bound):
    with raises(ValueError):
        clamp(value, bound + 1, bound)


SUITE = [
    Property("idempotence", clamping_is_idempotent, (VALUES, VALUES, VALUES)),
    Property("reversed_bounds", reversed_bounds_raise, (VALUES, VALUES)),
]
```

Use `integers` and `floats` for inclusive numeric ranges, `booleans()` for `False` and `True`, `sampled_from(values)` for an ordered collection, and `tuples(...)` for a single tuple argument. Numeric strategies sample bounds and values near zero and the floating-point precision threshold around `2**53`. Float bounds must be finite. Use `.map(function)` to construct related inputs and `.filter(predicate)` when valid inputs occur frequently enough to draw. For example, sort a pair of generated values to form ordered bounds. A filter that rejects 1,000 consecutive draws reports a configuration error.

The included clamp suite binds directly to a candidate with `SUITE = clamp_suite(clamp)` after importing `clamp_suite` from `aeroforge.verification.clamp_properties`. It checks bounds, idempotence, identity, monotonicity, reversed intervals, and reference agreement. Where numerically equal operands have different types, it accepts the type of any tied operand. Python's `bool` inputs are included because `bool` is a subclass of `int` and the blind evaluation includes them.

## Run locally or through code_change

Run the suite locally from the candidate repository root with the engine and suite on Python's import path.

```sh
python3.12 -m aeroforge.verification.properties property_suite:SUITE --seed 0 --examples 500
```

The CLI prints a JSON summary with the seed, per-property example counts, and any shrunk counterexamples and failure messages. It exits `0` when all properties pass, `1` when any property fails, and `2` for invalid configuration. To reproduce a failure, rerun the same suite with the same seed and example count. Keep properties and strategy callbacks deterministic so both drawing and shrinking are repeatable.

The gate runs the command in a read-only candidate worktree with a fresh environment. Make the suite and engine importable from that worktree. For a candidate with the engine at `src/aeroforge/verification/properties.py` and its suite at the repository root, pass the import path inside the command.

```sh
python3.12 -m aeroforge.code run \
  --data-dir /path/to/run-data \
  --repo /path/to/candidate \
  --requirement /path/to/requirement.md \
  --producer-profile coder_qwen3_30b \
  --test-cmd '/usr/bin/env PYTHONPATH=src:. /usr/bin/python3.12 -m aeroforge.verification.properties property_suite:SUITE --seed 0 --examples 500'
```

The gate parses `--test-cmd` as arguments and uses its exit status. If you also need to run example tests in the gate, use a single test script that invokes both suites and propagates failures.

From the AeroForge repository root, measure the clamp suite against the blind holdout with the same seed and example count. The evaluator runs each replacement in the blind review evaluator's restricted execution environment. It reports detection, false failures, escaped case IDs, and runtime using the case labels for scoring.

```sh
python3.12 evals/runners/property_eval.py --cases evals/holdout/review_blind_v1.jsonl
```
