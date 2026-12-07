"""
Declarative configuration descriptors for lookup providers.

Each provider describes its configuration requirements in code via a
:class:`ProviderConfig` holding :class:`ConfigField` descriptors (see
``lookups/providers/*/config.py``).  The same descriptors drive:

* defaults for the central configuration file,
* validation of persisted configuration (field-level),
* web UI form fields (label, type, help text),
* sensitive/private-field handling (masking in the settings page and
  redaction in the safe-to-post config export).

The central configuration system (``setup/configuration.py``) owns
persistence; provider modules never read or write config files themselves.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

# Sentinel rendered/sent by the web UI in place of a stored secret.
# Posting this exact value back means "keep the existing value".
MASK = "**********"

# Redaction marker used by the safe-to-post config export.
REDACTED = "***REDACTED***"


# ---------------------------------------------------------------------------
# Field / provider descriptors
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConfigField:
    """One provider setting.

    ``type``      - "text" | "password" | "int" | "float" | "bool".
    ``required``  - provider cannot be used until this field is non-empty.
    ``sensitive`` - the value must never appear in the settings page HTML
                    or the safe-to-post config export.  Note that this is
                    independent of ``type``: text fields may be sensitive.
    """

    key: str
    label: str
    type: str = "text"
    default: Any = ""
    description: str = ""
    required: bool = False
    sensitive: bool = False

    def coerce(self, value: Any) -> Any:
        """Coerce *value* to the field's type; raises ValueError/TypeError when invalid."""
        if self.type == "int":
            return int(value)
        if self.type == "float":
            return float(value)
        if self.type == "bool":
            if isinstance(value, bool):
                return value
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "on")
            return bool(value)
        # text & password
        if value is None:
            return ""
        return str(value)

    @classmethod
    def password(cls, key: str, label: str, **kwargs) -> ConfigField:
        kwargs.setdefault("type", "password")
        kwargs.setdefault("sensitive", True)
        return cls(key=key, label=label, **kwargs)

    def as_dict_view(self) -> dict:
        """JSON-safe descriptor for the web UI (values are added by the caller).

        The default rides along so the renderer can offer a
        restore-default affordance for editable numeric fields
        (sensitive-field defaults are always "" - nothing is exposed).
        """
        return {
            "key": self.key,
            "label": self.label,
            "type": self.type,
            "default": self.default,
            "description": self.description,
            "required": self.required,
            "sensitive": self.sensitive,
        }


@dataclass(frozen=True)
class ProviderConfig:
    """A provider's configuration descriptor.

    This is the single source of truth for a provider: identity (id, name,
    description), the capabilities it implements, and its settings fields.
    The registry catalogue in ``lookups/registry.py`` derives everything
    else (adapter wiring, startup probes) from here.
    """

    id: str
    name: str
    description: str = ""
    # Capability ids served by this provider ("flights", "routes", "aircraft").
    capabilities: tuple[str, ...] = ()
    fields: tuple[ConfigField, ...] = ()
    # Field names the provider's live feed carries for free (e.g.
    # "squawk").  Informational only - it drives the provider-card badge
    # in the web UI.  Deliberately NOT part of capabilities, which
    # declares interface classes for registry wiring.
    live_fields: tuple[str, ...] = ()

    def field(self, key: str) -> ConfigField | None:
        for f in self.fields:
            if f.key == key:
                return f
        return None

    def defaults(self) -> dict:
        """Default values for every field, keyed by field name."""
        return {f.key: f.default for f in self.fields}

    def missing_required(self, values: dict) -> list[str]:
        """Return the keys of required fields missing (or blank) in *values*."""
        missing = []
        for f in self.fields:
            if not f.required:
                continue
            value = (values or {}).get(f.key)
            if value is None or str(value).strip() == "":
                missing.append(f.key)
        return missing

    def is_configured(self, values: dict | None) -> bool:
        """True when the provider has everything it needs to be used."""
        return not self.missing_required(values or {})

    def sensitive_fields(self) -> list[ConfigField]:
        return [f for f in self.fields if f.sensitive]


# ---------------------------------------------------------------------------
# Shared per-provider rate-limit fields
# ---------------------------------------------------------------------------

# Default per-provider call limit (values <= 0 mean unlimited).
DEFAULT_API_LIMIT = 500


def rate_limit_fields() -> tuple[ConfigField, ...]:
    """The shared rate-limit fields appended to every provider descriptor.

    Declared once here and splatted into each ``providers/*/config.py``
    descriptor, so defaults, persistence, validation and the settings
    page rendering come for free.  Keys (part of every provider's
    settings subtree, filled from these defaults on load - no
    migration needed):

    * ``api_limiting_enabled`` - bool, default False.  Limiting is
      opt-in per provider; the shared global switch is
      ``api_limit_mode`` ("none" / "daily" / "monthly", see
      ``setup/configuration.py``).  Enforcement lives in
      :mod:`utilities.lookups.ratelimit`.
    * ``api_limit`` - int, default 500.  Calls allowed per period;
      ``<= 0`` means unlimited.
    """
    return (
        ConfigField(
            key="api_limiting_enabled",
            label="Rate limiting",
            type="bool",
            default=False,
        ),
        ConfigField(
            key="api_limit",
            label="Max API calls",
            type="int",
            default=DEFAULT_API_LIMIT,
            description="0 = Unlimited calls",
        ),
    )


# ---------------------------------------------------------------------------
# Shared per-provider polling-rate field
# ---------------------------------------------------------------------------

# Settings key carrying a flight provider's poll interval (seconds).
POLLING_INTERVAL_KEY = "polling_interval"

# Allowed band for a user-chosen rate: fractional seconds are allowed so
# a fast local feed can be polled twice a second (0.5), while the
# ceiling keeps a typo from hammering a public feed.
DEFAULT_POLLING_FLOOR = 0.5  # seconds; fastest allowed poll (two a second)
DEFAULT_POLLING_CEILING = 300  # seconds; slowest allowed poll


def polling_fields(default_seconds: int) -> tuple[ConfigField, ...]:
    """The shared polling-rate field appended to flight provider descriptors.

    Declared once here and splatted into each flight-capable
    ``providers/*/config.py`` descriptor with its shipped rate (the
    interval ``lookups/flights.py`` used to hardcode), so defaults,
    persistence, validation and the settings page rendering come for
    free.  Routing-only providers never declare it.

    * ``polling_interval`` - float, seconds between flight polls,
      default *default_seconds* (the provider's shipped rate;
      0.5-300 enforced by :func:`resolve_polling_interval`).
    """
    return (
        ConfigField(
            key=POLLING_INTERVAL_KEY,
            label="Polling (Seconds)",
            type="float",
            default=default_seconds,
            description=(
                f"Seconds between polls (default {default_seconds}s; 0.5-300)"
            ),
        ),
    )


def resolve_polling_interval(
    provider: ProviderConfig | None,
    settings: Any,
    fallback: int,
) -> float:
    """Resolve a provider's effective polling interval in seconds.

    One rule for every stored/posted value:

    * within ``0.5``-``300`` the user's value wins (decimals allowed, so
      ``0.5`` polls twice a second; above ``300`` clamps to ``300``),
    * missing, blank, non-numeric, zero, negative or sub-floor values
      (below ``0.5``) fall back to the provider's shipped descriptor
      default,
    * a shipped default outside the band (should never happen) or a
      config hiccup degrades to *fallback*.

    Never raises - callers never arm the polling loop with garbage.
    """
    default = None
    if provider is not None:
        field = provider.field(POLLING_INTERVAL_KEY)
        if field is not None:
            with contextlib.suppress(TypeError, ValueError):
                default = float(field.default)
    raw = None
    if isinstance(settings, dict):
        raw = settings.get(POLLING_INTERVAL_KEY)
    value = None
    if raw is not None and not isinstance(raw, bool):
        with contextlib.suppress(TypeError, ValueError):
            value = float(raw)
    if value is not None and value >= DEFAULT_POLLING_FLOOR:
        return min(value, DEFAULT_POLLING_CEILING)
    if default is not None and default >= DEFAULT_POLLING_FLOOR:
        return min(default, DEFAULT_POLLING_CEILING)
    return fallback


# ---------------------------------------------------------------------------
# Settings validation (field-level, schema-driven)
# ---------------------------------------------------------------------------


def validate_provider_settings(
    provider: ProviderConfig,
    values: Any,
) -> tuple[dict, list[str]]:
    """Validate persisted settings for *provider* against its descriptor.

    Returns ``(clean_settings, warnings)``.

    * Missing fields are filled from the descriptor defaults (nested
      defaults - a partial stored subtree never overrides whole defaults).
    * Unknown keys are dropped (no requirement to preserve them).
    * Invalid typed values are replaced by the field default with a
      warning - one bad value never invalidates the rest of the subtree.
    """
    stored = values if isinstance(values, dict) else {}
    clean: dict = {}
    warnings: list[str] = []

    defaults = provider.defaults()
    clean.update(defaults)

    for f in provider.fields:
        if f.key not in stored:
            continue
        raw = stored[f.key]
        try:
            clean[f.key] = f.coerce(raw)
        except (TypeError, ValueError):
            clean[f.key] = f.default
            warnings.append(f"Invalid value for {provider.id}.{f.key} - using default")

    for key in stored:
        if key not in defaults:
            warnings.append(f"Ignoring unknown setting {provider.id}.{key}")

    for w in warnings:
        logger.warning(w)

    return clean, warnings


def provider_settings_view(provider: ProviderConfig, settings: dict) -> dict:
    """Build the web-UI view of one provider's settings.

    Sensitive fields are replaced by the masked sentinel (the real value
    never reaches the browser); empty fields are rendered as "".
    """
    view = {}
    for f in provider.fields:
        value = settings.get(f.key, f.default)
        if f.sensitive:
            value = MASK if str(value) else ""
        view[f.key] = value
    return view


def apply_submitted_settings(
    provider: ProviderConfig,
    stored: dict,
    submitted: dict,
) -> tuple[dict, bool]:
    """Merge submitted form values into stored settings.

    Sensitive fields use mask-token semantics:
    * :data:`MASK` (or blank *submitted* for a sensitive field that is set,
      depending on the UI contract) keeps the existing value,
    * an empty string clears the value,
    * anything else replaces it.

    Returns ``(clean_settings, changed)``.
    """
    merged = dict(stored)
    changed = False
    for f in provider.fields:
        if f.key not in submitted:
            continue
        if f.sensitive:
            current = str(stored.get(f.key, "") or "")
            posted = str(submitted[f.key] or "")
            if posted == MASK:
                # Masked value posted back - keep whatever is stored.
                new = current
            elif posted == "":
                new = ""
            else:
                new = posted
            if new != current:
                changed = True
            merged[f.key] = new
        else:
            try:
                new = f.coerce(submitted[f.key])
            except (TypeError, ValueError):
                continue  # invalid form input ignored - keep stored/default
            if new != merged.get(f.key, f.default):
                changed = True
            merged[f.key] = new

    clean, _ = validate_provider_settings(provider, merged)
    return clean, changed


# ---------------------------------------------------------------------------
# Schema-driven redaction
# ---------------------------------------------------------------------------
