def cross(u: tuple[float, float, float], v: tuple[float, float, float]) -> tuple[float, float, float]:
    x1, y1, z1 = u
    x2, y2, z2 = v
    return (y1 * z2 - z1 * y2, z1 * x2 - x1 * z2, x1 * y2 - y1 * x2)