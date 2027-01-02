"""MU20. Express the same integer peak in units of one percent of its column limit."""

from functools import partial

if __package__:
    from . import real_log_columns as columns
else:
    import real_log_columns as columns

INSTRUCTION = columns.INTRO + """Each peak is raw=percent% (100 times the raw peak divided by the limit, rounded up).
In sheet.windows copy each line in order, including every span, raw peak and percent.
Immediately after each cell write OVER for 101% or more, ok for 100% or less, missing for a dash.
Finish every line, even after OVER. Use raw peaks and raw limits in broken and evidence.
""" + columns.CONCLUSION


def percent(value, limit):
    return (100 * value + limit - 1) // limit


def cell(start, end, value, limit):
    raw = columns.cell(start, end, value)
    return raw if value is None else f"{raw}={percent(value, limit)}%"


message = partial(columns.message, render=cell)
solve = partial(columns.solve, render=cell)
violations = partial(columns.violations, render=cell)


def near_limit(pair):
    """Use the shortest correct motor example showing both sides of the boundary."""
    drive = next(i for i, (name, _, _) in enumerate(columns.CHECKS) if name == "drive")
    limit = columns.CHECKS[drive][1]
    peaks = [w[drive + 2] for w in pair[0]["input"] if w[drive + 2] is not None]
    first = next(v for v in peaks if v > limit)
    return (101 * limit <= 100 * first <= 103 * limit
            and any(97 <= percent(v, limit) <= 100 for v in peaks))


def examples(train, schema):
    return columns.examples(train, schema, render=cell, instruction=INSTRUCTION, motor=near_limit)
