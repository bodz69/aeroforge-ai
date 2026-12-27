def ready(loaded: bool, started: bool, mode: str) -> bool:
    return loaded and not started and mode == 'DISARMED'
