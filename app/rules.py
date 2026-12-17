"""Бизнес-правила варианта 2 (заявки в службу поддержки). Чистые функции без БД."""
from datetime import datetime

STATUSES = ("new", "in_progress", "closed")
TRANSITIONS = {"new": {"in_progress", "closed"}, "in_progress": {"closed"}, "closed": set()}


def can_transition(old: str, new: str) -> bool:
    return new in TRANSITIONS.get(old, set())


def reaction_minutes(created_at: datetime, first_response_at: datetime | None) -> float | None:
    if first_response_at is None:
        return None
    return (first_response_at - created_at).total_seconds() / 60


def is_norm_violated(created_at: datetime, first_response_at: datetime | None,
                     norm_minutes: int, now: datetime) -> bool:
    """Норматив нарушен, если ответ пришёл позже нормы или ответа нет и норма уже истекла."""
    minutes = reaction_minutes(created_at, first_response_at)
    if minutes is None:
        return (now - created_at).total_seconds() / 60 > norm_minutes
    return minutes > norm_minutes
