"""
adsblol provider configuration descriptor.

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
    id="adsblol",
    name="ADSB.lol",
    description=(
        "Community-run ADS-B aggregator (donation funded). Free, no key required. "
        "An optional free API key raises your daily request limit: get one at "
        '<a href="https://www.adsb.lol/mmb" target="_blank" '
        'rel="noopener noreferrer">adsb.lol/mmb</a>.'
    ),
    capabilities=("flights",),
    live_fields=("squawk",),
    fields=(
        ConfigField(
            key="api_key",
            label="ADSB.lol API key",
            type="password",
            default="",
            sensitive=True,
            # Optional - the API answers keyless; a key only raises the
            # per-day limit, so a blank value stays fully configured.
            description="Optional - raises your daily request limit.",
        ),
        *rate_limit_fields(),
        *polling_fields(15),
    ),
)
