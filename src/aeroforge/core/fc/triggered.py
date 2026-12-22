def triggered(messages: list[str]) -> bool:
    for m in messages:
        if m.startswith("FS_"):
            return True
    return False
