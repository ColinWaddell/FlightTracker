"""
adsbfi provider configuration descriptor.

The single source of truth for this provider: name, description,
capabilities and settings fields. utilities/lookups/registry.py derives the
adapter wiring and startup probe from these.
"""

from __future__ import annotations

from utilities.lookups.config import ProviderConfig, polling_fields, rate_limit_fields

PROVIDER = ProviderConfig(
    id="adsbfi",
    name="ADS-B.fi",
    description=(
        "Community-run aggregator (adsb.fi) relaying live aircraft from its feeder network. Free, no key required."
    ),
    capabilities=("flights",),
    live_fields=("squawk",),
    fields=(*rate_limit_fields(), *polling_fields(15)),
)
