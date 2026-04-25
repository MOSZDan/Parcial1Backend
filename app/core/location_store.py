"""In-memory store for real-time technician GPS locations.

Keyed by tecnico_id (str UUID). Data resets on server restart,
which is acceptable for a real-time tracking demo.
"""
from datetime import datetime
from typing import TypedDict


class LocationEntry(TypedDict):
    lat: float
    lon: float
    updated_at: str  # ISO format


_store: dict[str, LocationEntry] = {}


def set_location(tecnico_id: str, lat: float, lon: float) -> None:
    _store[tecnico_id] = {
        "lat": lat,
        "lon": lon,
        "updated_at": datetime.utcnow().isoformat(),
    }


def get_location(tecnico_id: str) -> LocationEntry | None:
    return _store.get(tecnico_id)
