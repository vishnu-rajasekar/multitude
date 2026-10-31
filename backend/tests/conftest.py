"""Shared test settings."""

import pytest

from multitude import performance


@pytest.fixture(autouse=True)
def few_rooms(monkeypatch):
    """The performance study's cost grows with rooms and most tests only need it to run. Tests that
    care about the numbers ask for what they need."""
    monkeypatch.setattr(performance, "TARGET_ROOMS", 12)
