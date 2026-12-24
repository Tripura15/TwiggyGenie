from __future__ import annotations

import math

# Approximate city-center coordinates used when a user profile does not supply lat/lng.
CITY_DEFAULT_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "chennai": (13.0827, 80.2707),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "mumbai": (19.0760, 72.8777),
    "pune": (18.5204, 73.8567),
}

DEFAULT_CITY_SPEED_KMPH = 22.0
ROAD_FACTOR = 1.25  # Accounts for non-straight urban road distance.
MIN_TRAVEL_MINUTES = 5
MAX_TRAVEL_MINUTES = 65
HANDOFF_BUFFER_MINUTES = 3


def default_coords_for_city(city: str | None) -> tuple[float, float]:
    """Return representative coordinates for a supported Indian city."""
    if city:
        coords = CITY_DEFAULT_COORDS.get(city.strip().lower())
        if coords is not None:
            return coords
    return CITY_DEFAULT_COORDS["bengaluru"]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return earth_radius_km * c


def estimate_delivery_eta(
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float,
    user_lng: float,
    prep_minutes: int,
    speed_kmph: float = DEFAULT_CITY_SPEED_KMPH,
) -> dict[str, float | int]:
    """Return distance (km), travel minutes, prep minutes, and total ETA minutes."""
    straight_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    road_km = round(straight_km * ROAD_FACTOR, 2)
    raw_travel = (road_km / max(speed_kmph, 1.0)) * 60.0
    travel_minutes = min(MAX_TRAVEL_MINUTES, max(MIN_TRAVEL_MINUTES, int(math.ceil(raw_travel))))
    safe_prep = max(0, int(prep_minutes))
    eta_minutes = safe_prep + travel_minutes + HANDOFF_BUFFER_MINUTES

    return {
        "distance_km": road_km,
        "prep_minutes": safe_prep,
        "travel_minutes": travel_minutes,
        "handoff_minutes": HANDOFF_BUFFER_MINUTES,
        "eta_minutes": eta_minutes,
    }
