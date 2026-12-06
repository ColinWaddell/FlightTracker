"""
flyitalyadsb provider configuration descriptor.

The single source of truth for this provider: name, description,
capabilities and settings fields. utilities/lookups/registry.py derives the
adapter wiring and startup probe from these.
"""

from __future__ import annotations

from utilities.lookups.config import (
    ConfigField,
    ProviderConfig,
    polling_fields,
    rate_limit_fields,
)

PROVIDER = ProviderConfig(
    id="flyitalyadsb",
    name="FlyItalyADSB",
    description=(
        "Global ADS-B network API (free plan: 300,000 requests a month, 30 a "
        "minute). Get a free API key here: <a "
        'href="https://flyitalyadsb.com/data/api/" target="_blank" '
        'rel="noopener noreferrer">flyitalyadsb.com/data/api</a>. Despite the '
        "name it covers the whole world; route data comes from observed flight "
        "history rather than schedules, licensed CC BY-SA 4.0."
    ),
    capabilities=("flights", "routes", "aircraft"),
    live_fields=("squawk",),
    fields=(
        ConfigField(
            key="api_key",
            label="FlyItalyADSB API key",
            type="password",
            default="",
            required=True,
            sensitive=True,
            description=("Your X-Api-Key. Stored securely and never displayed."),
        ),
        *rate_limit_fields(),
        *polling_fields(15),
    ),
)
