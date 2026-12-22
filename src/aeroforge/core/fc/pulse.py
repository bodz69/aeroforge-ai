def pulse(key: str, bad: bool, now: float, delay: float, since: dict[str, float], active: set[str]) -> list[str]:
    if bad:
        if key not in since:
            since[key] = now
        elapsed = now - since[key]
        if elapsed >= delay and key not in active:
            active.add(key)
            return ["FS_" + key]
    elif not bad:
        if key in since:
            del since[key]
        if key in active:
            active.remove(key)
            return ["CLEAR_" + key]
    return []