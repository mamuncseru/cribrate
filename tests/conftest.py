"""Shared test settings."""

import pytest


@pytest.fixture(autouse=True)
def _fixed_terminal_width(monkeypatch):
    # Output is wrapped to the terminal width; CI runners and IDE terminals differ,
    # so tests see the same width everywhere.
    monkeypatch.setenv("COLUMNS", "88")
