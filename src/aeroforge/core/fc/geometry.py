import math


def rotor_positions(n: int, arm_length: float) -> list[tuple[float, float]]:
    """
    Calculate the positions of n rotors around a circle.

    Args:
        n: Number of rotors (must be even).
        arm_length: Radius of the rotor circle.

    Returns:
        A list of n (x, y) tuples representing points on the circle in the order
        [p0, p1, ..., p_{n/2-1}, -p0, -p1, ..., -p_{n/2-1}].
    """
    half_n = n // 2
    positions = []

    # First collect all positive points for j = 0 .. half_n - 1
    first_half = []
    for j in range(half_n):
        angle = (j + 0.5) * 2 * math.pi / n
        x = arm_length * math.cos(angle)
        y = arm_length * math.sin(angle)
        first_half.append((x, y))

    # Build the full list: first half then opposites
    positions.extend(first_half)
    for x, y in first_half:
        positions.append((-x, -y))

    return positions


def spin_signs(n: int) -> list[int]:
    """
    Calculate the spin signs for n rotors.

    Args:
        n: Number of rotors (must be even).

    Returns:
        A list where index 0,2,... is +1 and index 1,3,... is -1.
    """
    return [1 if i % 2 == 0 else -1 for i in range(n)]
