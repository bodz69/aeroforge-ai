import math

def arrival(
    position: tuple[float, float, float],
    home: tuple[float, float, float]
) -> tuple[bool, bool]:
    """Evaluate arrival conditions relative to a home position.

    Args:
        position: The current 3D position (x, y, z).
        home: The target 3D home position (x, y, z).

    Returns:
        A tuple of two booleans:
        - True if the absolute difference of component 2 (the third element, index 2) is at most 0.4.
        - True if the Euclidean distance between the full vectors is at most 0.75.
    """
    dy = abs(position[2] - home[2])
    dist = math.dist(position, home)

    return (dy <= 0.4, dist <= 0.75)
