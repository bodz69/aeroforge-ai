def delay(params: dict[str, float], key: str) -> float:
    lookup_key = f"FS_{key}_DELAY_S"
    return params.get(lookup_key, 0.0)