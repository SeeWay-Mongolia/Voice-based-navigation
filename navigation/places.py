import requests
from config import (
    GOOGLE_API_KEY,
    PLACES_NEARBY_URL,
    PLACES_TEXT_URL,
    PLACE_TYPE_MAP,
    NEAREST_KEYWORDS,
    SPECIFIC_TRIGGERS,
    API_TIMEOUT,
)


#  Intent detection
def detect_intent(command: str) -> tuple[str, str]:
    """
    Returns (intent, query):
      intent = "nearest"  → find closest place of a type
      intent = "specific" → find a named destination
    """
    cmd = command.lower().strip()

    # Check for nearest keywords
    for kw in NEAREST_KEYWORDS:
        if kw in cmd:
            place_type = _match_place_type(cmd)
            if place_type:
                return "nearest", place_type
            # Unknown type — treat as specific search
            return "specific", _strip_fillers(cmd)

    # Check for specific-place triggers
    for trigger in SPECIFIC_TRIGGERS:
        if trigger in cmd:
            destination = cmd.replace(trigger, "").strip()
            if destination:
                return "specific", destination

    # Try matching a known place type
    place_type = _match_place_type(cmd)
    if place_type:
        return "nearest", place_type

    # Default: treat whole command as specific search
    return "specific", _strip_fillers(cmd)


def _match_place_type(text: str) -> str | None:
    for keyword, ptype in PLACE_TYPE_MAP.items():
        if keyword in text:
            return ptype
    return None


def _strip_fillers(text: str) -> str:
    fillers = {
        "find", "me", "the", "a", "an", "some", "please",
        "nearest", "closest", "nearby", "near", "around",
    }
    return " ".join(w for w in text.split() if w not in fillers).strip()


#  Nearest search
def find_nearest_places(
    lat: float, lng: float, place_type: str, count: int = 3
) -> list[dict]:
    """Return up to `count` nearest places of a given type."""
    params = {
        "location": f"{lat},{lng}",
        "rankby":   "distance",
        "type":     place_type,
        "key":      GOOGLE_API_KEY,
    }
    try:
        r = requests.get(PLACES_NEARBY_URL, params=params, timeout=API_TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"[Places] {e}")
        return []

    if data.get("status") != "OK":
        print(f"[Places] Status: {data.get('status')}")
        return []

    return [_parse(p) for p in data.get("results", [])[:count]]


#  Specific search  (by name)
def find_specific_place(query: str, lat: float, lng: float) -> dict | None:
    """Search for a named place near the given coordinates."""
    params = {
        "query":    query,
        "location": f"{lat},{lng}",
        "radius":   5000,
        "key":      GOOGLE_API_KEY,
    }
    try:
        r = requests.get(PLACES_TEXT_URL, params=params, timeout=API_TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"[Places] {e}")
        return None

    if data.get("status") != "OK":
        print(f"[Places] Status: {data.get('status')}")
        return None

    results = data.get("results", [])
    if not results:
        return None

    return _parse(results[0])


#  Helpers
def _parse(raw: dict) -> dict:
    """Extract name, address, and validated coordinates."""
    loc = raw.get("geometry", {}).get("location", {})
    lat = float(loc.get("lat") or 0.0)
    lng = float(loc.get("lng") or 0.0)
    return {
        "name":    raw.get("name", "Unknown"),
        "address": raw.get("vicinity") or raw.get("formatted_address", ""),
        "lat":     lat,
        "lng":     lng,
    }


def valid_coords(place: dict) -> bool:
    """Return True only if coordinates are non-zero valid floats."""
    try:
        return float(place["lat"]) != 0.0 and float(place["lng"]) != 0.0
    except (KeyError, TypeError, ValueError):
        return False
