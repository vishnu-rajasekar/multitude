"""Shared test settings."""

import pytest

from multitude import performance


@pytest.fixture(autouse=True)
def few_rooms():
    """The performance study's cost grows with rooms and most tests only need it to run. Tests that
    care about the numbers ask for what they need. This has its own patch, so a test calling
    monkeypatch.undo() does not change the room count, and with it the study's key, midway."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(performance, "TARGET_ROOMS", 12)
        yield
