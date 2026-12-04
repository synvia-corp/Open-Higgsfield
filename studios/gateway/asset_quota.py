"""No storage limit on your own computer."""


def over_quota(user_id: int, size: int) -> bool:
    return False


def record(user_id: int, key: str, size: int) -> None:
    pass


def quota_error(user_id: int):
    raise RuntimeError("unreachable")
