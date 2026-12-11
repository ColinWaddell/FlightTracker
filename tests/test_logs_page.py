"""Tests for the /logs page.

The page renders the in-memory log buffer with timestamps that honour
the clock_24hr setting (#153).
"""

from __future__ import annotations

import datetime

import pytest


@pytest.fixture
def client():
    from web.app import app

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["authenticated"] = True
    return client


@pytest.fixture(autouse=True)
def clean_buffer():
    """The in-memory buffer is a process-wide singleton: start empty."""
    from setup.logging import get_buffer

    get_buffer()._records.clear()
    yield


def _seed_log(at: float) -> None:
    """Push one record with a fixed epoch into the in-memory buffer."""
    from setup.logging import get_buffer

    get_buffer()._records.append(
        {
            "time": at,
            "level": "INFO",
            "source": "web",
            "message": "display-prefs test entry",
        }
    )


class TestLogsPage:
    def test_requires_login(self):
        from web.app import app

        unauthed = app.test_client()
        resp = unauthed.get("/logs", follow_redirects=False)
        assert resp.status_code == 302

    def test_times_stay_24hr_by_default(self, client, fresh_config):
        import re

        fresh_config.data_store["clock_24hr"] = True
        _seed_log(datetime.datetime(2026, 12, 4, 14, 3, 7).timestamp())
        html = client.get("/logs").get_data(as_text=True)
        assert "2026-12-04 14:03:07" in html
        # No stray AM/PM markers anywhere on the page
        assert not re.search(r"\d{1,2}:\d{2}:\d{2} [AP]M", html)

    def test_times_honour_clock_setting(self, client, fresh_config):
        fresh_config.data_store["clock_24hr"] = False
        _seed_log(datetime.datetime(2026, 12, 4, 14, 3, 7).timestamp())
        html = client.get("/logs").get_data(as_text=True)
        assert "2026-12-04 2:03:07 PM" in html

    def test_download_honours_clock_setting(self, client, fresh_config):
        fresh_config.data_store["clock_24hr"] = False
        _seed_log(datetime.datetime(2026, 12, 4, 14, 3, 7).timestamp())
        resp = client.get("/logs/download")
        assert "2026-12-04 2:03:07 PM" in resp.get_data(as_text=True)


class TestLogBufferSizeConfig:
    """The /logs ring-buffer capacity is user-configurable (#174)."""

    def test_default_is_200(self, fresh_config):
        assert fresh_config.log_buffer_size == 200

    def test_configured_value_is_kept(self, fresh_config):
        fresh_config.data_store["log_buffer_size"] = 800
        assert fresh_config.log_buffer_size == 800

    def test_string_values_coerce(self, fresh_config):
        fresh_config.data_store["log_buffer_size"] = "900"
        assert fresh_config.log_buffer_size == 900

    def test_values_clamped_to_range(self, fresh_config):
        fresh_config.data_store["log_buffer_size"] = 1
        assert fresh_config.log_buffer_size == 10
        fresh_config.data_store["log_buffer_size"] = 99999
        assert fresh_config.log_buffer_size == 5000

    def test_garbage_falls_back_to_default(self, fresh_config):
        fresh_config.data_store["log_buffer_size"] = "many"
        assert fresh_config.log_buffer_size == 200

    def test_buffer_resizes_on_next_setup(self, fresh_config, monkeypatch):
        from setup import logging as log_setup

        fresh_config.data_store["log_buffer_size"] = 500
        previous = log_setup._buffer
        try:
            log_setup.setup_logging()
            buffer = log_setup.get_buffer()
            assert buffer._records.maxlen == 500
            # Logging is live across the whole suite - restore the normal
            # buffer so the change cannot linger for other tests.
        finally:
            fresh_config.data_store["log_buffer_size"] = 200
            log_setup.setup_logging()
        assert log_setup.get_buffer() is not previous
        assert log_setup.get_buffer()._records.maxlen == 200

    def test_page_header_shows_configured_count(self, client, fresh_config):
        fresh_config.data_store["log_buffer_size"] = 350
        html = client.get("/logs").get_data(as_text=True)
        assert "Last 350 entries" in html
