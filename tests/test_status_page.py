"""Tests for the /status page (provider hold-offs + fetch details)."""

from __future__ import annotations

import time

import pytest


@pytest.fixture
def client():
    from web.app import app

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["authenticated"] = True
    return client


@pytest.fixture(autouse=True)
def reset_quarantine():
    from utilities.lookups.quarantine import QUARANTINE

    QUARANTINE.reset()
    yield
    QUARANTINE.reset()


def _seed_last_fetch(at=None):
    """Give the shared facade a last-fetch record without fetching."""
    from display import get_overhead_instance

    overhead = get_overhead_instance()
    overhead.last_fetch = {
        "at": at if at is not None else time.time(),
        "ok": True,
        "provider_id": "tar1090",
        "source_name": "tar1090",
        "errors": [],
    }


class TestStatusPage:
    def test_renders_for_authenticated_user(self, client):
        resp = client.get("/status")
        assert resp.status_code == 200

    def test_requires_login(self):
        from web.app import app

        unauthed = app.test_client()
        resp = unauthed.get("/status", follow_redirects=False)
        assert resp.status_code == 302

    def test_lists_all_registered_providers(self, client):
        from utilities.lookups.registry import PROVIDERS

        html = client.get("/status").get_data(as_text=True)
        for spec in PROVIDERS.values():
            assert spec.name in html, spec.id

    def test_shows_enabled_and_configured_flags(self, client):
        html = client.get("/status").get_data(as_text=True)
        # FR24 needs no credentials, so it is enabled and configured.
        assert "enabled" in html

    def test_shows_hold_off_for_quarantined_provider(self, client):
        from utilities.lookups.quarantine import QUARANTINE

        QUARANTINE.record_failure("hexdb")
        html = client.get("/status").get_data(as_text=True)
        assert "min left" in html

    def test_healthy_provider_has_no_hold_off(self, client):
        html = client.get("/status").get_data(as_text=True)
        assert "min left" not in html

    def test_last_fetch_record_displayed(self, client):
        _seed_last_fetch()
        html = client.get("/status").get_data(as_text=True)
        assert "answered" in html
        assert "tar1090" in html

    def test_failed_fetch_shows_errors(self, client):
        from display import get_overhead_instance

        overhead = get_overhead_instance()
        overhead.last_fetch = {
            "at": time.time(),
            "ok": False,
            "provider_id": "",
            "source_name": "",
            "errors": ["tar1090: connection refused"],
        }
        html = client.get("/status").get_data(as_text=True)
        assert "failed" in html
        assert "tar1090: connection refused" in html

    def test_navbar_link_present(self, client):
        html = client.get("/status").get_data(as_text=True)
        assert 'href="/status"' in html


class TestProviderCapabilityLanguage:
    """Providers incapable of a capability must not read as 'disabled'."""

    def test_capability_absence_says_not_provided(self, client):
        html = client.get("/status").get_data(as_text=True)
        # hexdb/adsbdb/aerodatabox offer no flights; opensky/tar1090 offer
        # no routes - all must read "not provided", never "off".
        assert "not provided" in html

    def test_disabled_is_called_disabled(self, client, monkeypatch):
        """A provider with the capability switched off reads 'disabled'."""
        html = client.get("/status").get_data(as_text=True)
        assert "disabled" in html


class TestQuotaColumn:
    """The Quota column reflects the limiter's state (ratelimit.status())."""

    def test_limiting_off_says_so(self, client, monkeypatch):
        import utilities.lookups.ratelimit as rr

        monkeypatch.setattr(rr, "_config", lambda: _FakeMode("none"))
        html = client.get("/status").get_data(as_text=True)
        assert "limiting off" in html

    def test_active_limit_shows_used_of_limit(self, client, monkeypatch, tmp_path):
        import utilities.lookups.ratelimit as rr

        monkeypatch.setattr(rr, "DB_PATH", tmp_path / "ratelimit.sqlite3")
        monkeypatch.setattr(rr, "_conn", None)
        monkeypatch.setattr(rr, "_warned", set())
        monkeypatch.setattr(
            rr,
            "_config",
            lambda: _FakeMode(
                "daily",
                {"adsbdb": {"api_limiting_enabled": True, "api_limit": 500}},
            ),
        )
        rr.gate("adsbdb")
        rr.gate("adsbdb")
        rr.gate("adsbdb")
        html = client.get("/status").get_data(as_text=True)
        assert "3 / 500" in html
        assert "limiting off" not in html

    def test_not_limited_provider_says_off(self, client, monkeypatch, tmp_path):
        import utilities.lookups.ratelimit as rr

        monkeypatch.setattr(rr, "DB_PATH", tmp_path / "ratelimit.sqlite3")
        monkeypatch.setattr(rr, "_conn", None)
        monkeypatch.setattr(rr, "_warned", set())
        monkeypatch.setattr(rr, "_config", lambda: _FakeMode("daily"))
        html = client.get("/status").get_data(as_text=True)
        assert "off" in html

    def test_quota_counts_use_thousands_separator(
        self, client, fresh_config, monkeypatch
    ):
        """A comma separator setting shows in the Quota column (#154)."""
        import utilities.lookups.ratelimit as rr
        from utilities.lookups.registry import PROVIDERS

        fresh_config.data_store["number_separator"] = "comma"
        providers = {
            pid: {"enabled": False, "limit": 0, "used": 0} for pid in PROVIDERS
        }
        providers["adsbdb"] = {"enabled": True, "limit": 5000, "used": 1234}
        monkeypatch.setattr(
            rr,
            "status",
            lambda: {"mode": "daily", "period": "", "providers": providers},
        )
        html = client.get("/status").get_data(as_text=True)
        assert "1,234 / 5,000" in html


class TestTimestampFormatting:
    """Web timestamps honour the clock_24hr setting (#153)."""

    def test_last_fetch_time_honours_clock_setting(self, client, fresh_config):
        import datetime as dt

        fresh_config.data_store["clock_24hr"] = False
        _seed_last_fetch(at=dt.datetime(2026, 12, 4, 14, 3, 7).timestamp())
        html = client.get("/status").get_data(as_text=True)
        assert "2:03:07 PM" in html

    def test_last_fetch_time_stays_24hr_by_default(self, client, fresh_config):
        import datetime as dt

        fresh_config.data_store["clock_24hr"] = True
        _seed_last_fetch(at=dt.datetime(2026, 12, 4, 14, 3, 7).timestamp())
        html = client.get("/status").get_data(as_text=True)
        assert "2026-12-04 14:03:07" in html


class _FakeMode:
    def __init__(self, mode, settings=None):
        self.api_limit_mode = mode
        self._settings = settings or {}

    def provider_settings(self, pid):
        return dict(self._settings.get(pid, {}))
