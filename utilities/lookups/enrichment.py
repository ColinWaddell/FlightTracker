"""
Enrichment pipeline: turns a live :class:`FlightObservation` into a fully
resolved :class:`RouteInfo`.

The observation itself carries the highest-priority answers (a provider's
live feed often supplies origin/destination IATA codes, the operating
airline, even the aircraft type for free).  The route and aircraft
pipelines then fill whatever remains:

1.  Build a prefill :class:`RouteInfo` from the observation fields.
2.  Route pipeline (callsign-keyed): persistent cache, then the configured
    route providers.  ``merge_missing`` semantics mean the prefill can
    never be overwritten - providers only fill blanks.
3.  Aircraft pipeline (mode-s-keyed): runs whenever airframe identity
    (type, registration or registered operator) is still unknown -
    independent of whether the route is complete.  The airframe's data is
    cached per mode-s (default 7 days), so identity costs one provider
    chain per airframe, not per poll.  Operator/owner from the mode-s
    lookup *replace* any flight-level answer - the airframe's registered
    operator is stronger evidence for logo resolution than a
    callsign-prefix guess.
4.  Position-gated providers (FR24's live-feed bubble) only participate
    when the context carries a position; the aircraft pipeline requests
    the expensive type lookup (``want_plane``) only while the type is
    still unknown.
"""

from __future__ import annotations

import logging
from dataclasses import fields

from utilities.lookups.results import (
    AircraftInfo,
    FlightObservation,
    LookupContext,
    RouteInfo,
)

logger = logging.getLogger(__name__)

# knots -> m/s
_KT_TO_MPS = 0.514444


def build_context(observation: FlightObservation) -> LookupContext:
    """Build the per-aircraft lookup context from a live observation."""
    return LookupContext(
        callsign=(observation.callsign or "").strip(),
        mode_s=(observation.icao or "").strip().lower(),
        lat=observation.latitude,
        lng=observation.longitude,
        ground_speed_mps=(observation.ground_speed_kt or 0) * _KT_TO_MPS,
        want_plane=not observation.plane,
    )


def build_prefill(observation: FlightObservation) -> RouteInfo:
    """Route-seeded values from the observation's own prefill fields.

    Fields the feed supplied for free are credited to the feed's provider
    (``observation.source``, stamped by ``fetch_flights``), so the Cache
    page can distinguish "the receiver told us" from "a lookup provider
    told us" for the highest-priority values.
    """
    route = RouteInfo(
        plane=observation.plane,
        icao_type=observation.icao_type,
        registration=observation.registration,
        airline_icao=observation.airline_icao,
        origin=observation.origin,
        destination=observation.destination,
    )
    source = (observation.source or "").strip()
    if source:
        for f in fields(route):
            if getattr(route, f.name):
                route.sources[f.name] = source
    return route


def _fill_from_aircraft(result: RouteInfo, info: AircraftInfo) -> None:
    """Airframe fields from *info* into *result*, provenance moving too.

    ``plane``/``icao_type``/``registration`` fill blanks only (the mode-s
    answer never displaces feed- or route-supplied values); the airframe's
    registered ``operator_icao``/``owner`` replace any flight-level answer,
    as the stronger identity signal.  Provenance follows each value;
    replaces drop the previous credit so the cache never shows a stale
    source beside a value it no longer describes.
    """
    for name in ("plane", "icao_type", "registration"):
        if not getattr(result, name) and getattr(info, name):
            setattr(result, name, getattr(info, name))
            provenance = info.sources.get(name)
            if provenance:
                result.sources[name] = provenance
    for name in ("operator_icao", "owner"):
        if getattr(info, name):
            setattr(result, name, getattr(info, name))
            provenance = info.sources.get(name)
            if provenance:
                result.sources[name] = provenance
            else:
                result.sources.pop(name, None)


def enrich(observation: FlightObservation) -> RouteInfo:
    """Fully resolve *observation* into a :class:`RouteInfo`.

    Never raises.  See module docstring for the pipeline order.
    """
    from utilities.lookups import aircraft as aircraft_service
    from utilities.lookups import routes as route_service

    result = route_service.lookup_route(
        build_context(observation),
        prefill=build_prefill(observation),
    )

    ctx = build_context(observation)
    if ctx.mode_s and not (
        result.plane and result.registration and result.operator_icao
    ):
        # The mode-s lookup fills two independent gaps: the aircraft type
        # and the airframe's registered operator (the only per-airframe
        # identity signal).  Its operator/owner answers are authoritative
        # for the airframe, so they replace rather than merge.  This runs
        # even when the route is already complete - but the airframe
        # cache (default 7 days) means it costs one provider chain per
        # airframe, not per poll.
        info = aircraft_service.lookup_aircraft(ctx)
        _fill_from_aircraft(result, info)

    return result
