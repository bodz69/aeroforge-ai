def edges(old: str | None, new: str | None) -> list[tuple[str,str]]:
    if old == new:
        return []
    result = []
    if old is not None:
        result.append((old, "end"))
    if new is not None:
        result.append((new, "start"))
    return result
