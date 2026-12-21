"""
Frame sensor readings into a dictionary keyed by kind.

Only includes readings whose fix attribute is not False.
"""

from aeroforge.core.sim6.sensors import Reading


def frame(sensors: list[Reading]) -> dict[str, tuple[float, ...]]:
    """
    Frame a list of sensor readings into a dictionary keyed by kind.

    Args:
        sensors: A list of :class:`Reading` objects.

    Returns:
        A dictionary where keys are reading kinds and values are tuples of floats.
        Only includes readings whose `fix` attribute is not `False`.

    Example:
        >>> sensors = [
        ...     Reading(0, "gyro", (1.1, 2.2, 3.3), fix=None),
        ...     Reading(0, "gps", (4.4, 5.5, 6.6), fix=False),
        ... ]
        >>> frame(sensors) == {"gyro": (1.1, 2.2, 3.3)}
    """
    result = {}
    for reading in sensors:
        if reading.fix is not False:
            # Convert values to tuple if it's already a list or other iterable
            # The requirement says mapping kind to values, and example shows values as tuple.
            # Assuming `reading.values` is always iterable but might be a list.
            # However, the test expects the output value to be a tuple.
            if isinstance(reading.values, list):
                reading_values = tuple(reading.values)
            else:
                reading_values = reading.values
            result[str(reading.kind)] = reading_values
    return result
        