from datetime import datetime, timedelta

from app import rules

T0 = datetime(2026, 1, 1, 10, 0)


def test_reaction_time_is_minutes_between_creation_and_first_response():
    assert rules.reaction_minutes(T0, T0 + timedelta(minutes=45)) == 45


def test_reaction_time_is_none_without_response():
    assert rules.reaction_minutes(T0, None) is None


def test_norm_not_violated_when_answered_in_time():
    assert not rules.is_norm_violated(T0, T0 + timedelta(minutes=30), 60, T0 + timedelta(days=1))


def test_norm_violated_when_answered_late():
    assert rules.is_norm_violated(T0, T0 + timedelta(minutes=90), 60, T0 + timedelta(days=1))


def test_norm_violated_when_no_response_and_norm_expired():
    assert rules.is_norm_violated(T0, None, 60, T0 + timedelta(minutes=61))


def test_status_transitions_new_to_progress_to_closed_only():
    assert rules.can_transition("new", "in_progress")
    assert rules.can_transition("in_progress", "closed")
    assert not rules.can_transition("closed", "new")
