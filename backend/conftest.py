"""Shared fixtures for the backend test suite."""

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_cache():
    """
    Clear the cache around every test.

    Rate-limit counters live in the cache and every test shares one client IP,
    so without this a whole-suite run trips rate limits on endpoints an earlier
    test already used.
    """
    cache.clear()
    yield
    cache.clear()
