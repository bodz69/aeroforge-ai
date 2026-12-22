def priority(current: str, requested: list[str]) -> str:
    order = ["NONE", "WARN", "HOLD", "RTL", "LAND"]

    def idx_or_error(name: str) -> int:
        if name not in order:
            raise ValueError(f"Unknown action: {name}")
        return order.index(name)

    current_idx = idx_or_error(current)
    for req in requested:
        req_idx = idx_or_error(req)
        if req_idx > current_idx:
            current_idx = req_idx

    return order[current_idx]