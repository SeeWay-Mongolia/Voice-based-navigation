import re
import math
import time
import requests
from config import (
    GOOGLE_API_KEY,
    DIRECTIONS_URL,
    DEFAULT_LAT,
    DEFAULT_LNG,
    FAR_DISTANCE_METERS,
    API_TIMEOUT,
)
from speech import speak, listen, listen_yes_no


import math
import threading

# Continuously reads real GPS from GPS2IP in background.
# Always has the latest coordinates ready.
class LiveGPS:
    def __init__(self, ip: str, port: int = 11123):
        self.ip      = ip
        self.port    = port
        self.lat     = DEFAULT_LAT
        self.lng     = DEFAULT_LNG
        self.lock    = threading.Lock()
        self.running = True
        self.ready   = False   
        self.thread  = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self):
        import socket
        import pynmea2

        while self.running:
            try:
                with socket.create_connection((self.ip, self.port), timeout=5) as sock:
                    raw = b""
                    while self.running:
                        raw += sock.recv(1024)
                        lines = raw.decode("ascii", errors="replace").split("\n")
                        raw   = b""   # reset buffer

                        for line in lines:
                            line = line.strip()
                            if not line.startswith(("$GPRMC","$GNRMC","$GPGGA","$GNGGA")):
                                continue
                            try:
                                msg = pynmea2.parse(line)
                                if hasattr(msg, "status") and msg.status != "A":
                                    continue
                                lat = float(msg.latitude)
                                lng = float(msg.longitude)
                                if lat != 0.0 and lng != 0.0:
                                    with self.lock:
                                        self.lat   = lat
                                        self.lng   = lng
                                        self.ready = True
                                    print(f"[GPS] {lat:.6f}, {lng:.6f}")
                            except Exception:
                                continue

            except Exception as e:
                print(f"[GPS] Reconnecting... {e}")
                time.sleep(2)   

    def get(self) -> tuple[float, float]:
        with self.lock:
            return self.lat, self.lng

    def stop(self):
        self.running = False


#  Location
# Returns real GPS from iPhone via GPS2IP if available.
# Falls back to fixed KAIST coordinates if not connected.
# Global LiveGPS instance — started once in main()
_live_gps: LiveGPS | None = None

def init_gps(ip: str, port: int = 11123) -> None:
    """Start the LiveGPS background thread. Call once at startup."""
    global _live_gps
    _live_gps = LiveGPS(ip=ip, port=port)
    print(f"[GPS] Connecting to GPS2IP at {ip}:{port}...")

    # Wait up to 10 seconds for first real fix
    for _ in range(20):
        if _live_gps.ready:
            lat, lng = _live_gps.get()
            print(f"[GPS] First fix: {lat:.6f}, {lng:.6f}")
            return
        time.sleep(0.5)

    print("[GPS] No fix yet. Using default location.")



# Returns latest real GPS position if available.
# Falls back to default KAIST coordinates.
def get_current_location() -> tuple[float, float]:
    global _live_gps
    if _live_gps and _live_gps.ready:
        return _live_gps.get()
    print("[GPS] Using default location.")
    return DEFAULT_LAT, DEFAULT_LNG

def get_location_from_gps2ip(
    ip: str   = "192.168.1.2",  
    port: int = 11123,             
    timeout: int = 5,
) -> tuple[float, float] | None:
    """
    Read real GPS from iPhone via GPS2IP app over WiFi.
    Parses NMEA sentences to extract lat/lng.
    Returns (lat, lng) or None if unavailable.
    """
    import socket
    import pynmea2

    try:
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            # Read enough data to find a valid NMEA sentence
            raw = b""
            for _ in range(30):
                raw += sock.recv(1024)
                lines = raw.decode("ascii", errors="replace").split("\n")
                for line in lines:
                    line = line.strip()
                    if line.startswith(("$GPRMC", "$GNRMC", "$GPGGA", "$GNGGA")):
                        try:
                            msg = pynmea2.parse(line)
                            # GPRMC/GNRMC have status field
                            if hasattr(msg, "status") and msg.status != "A":
                                continue
                            lat = float(msg.latitude)
                            lng = float(msg.longitude)
                            if lat != 0.0 and lng != 0.0:
                                print(f"[GPS2IP] Real location: {lat}, {lng}")
                                return lat, lng
                        except Exception:
                            continue
    except Exception as e:
        print(f"[GPS2IP] Failed: {e}")

    return None

#  Directions
def get_directions(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
) -> tuple[list[dict], int] | tuple[None, None]:
    """
    Smart walking-first navigation with full fallback chain:
    1. Try walking directly
    2. Snap to road → retry walking
    3. Try transit (bus/subway)
    4. Manual walking instructions (never fails)
    """
    if not _valid(dest_lat, dest_lng):
        speak("Invalid destination.")
        return None, None

    # Step 1: Try walking directly 
    print("[Nav] Trying walking...")
    steps, total = _fetch(origin_lat, origin_lng, dest_lat, dest_lng, "walking")
    if steps:
        print(f"[Nav] Walking OK. {len(steps)} steps, {total}m")
        return steps, total

    # Step 2: Snap to road → retry walking 
    print("[Nav] Snapping to roads...")
    snapped_origin = _snap_to_road(origin_lat, origin_lng)
    snapped_dest   = _snap_to_road(dest_lat, dest_lng)

    olat = snapped_origin[0] if snapped_origin else origin_lat
    olng = snapped_origin[1] if snapped_origin else origin_lng
    dlat = snapped_dest[0]   if snapped_dest   else dest_lat
    dlng = snapped_dest[1]   if snapped_dest   else dest_lng

    print("[Nav] Retrying walking with snapped coords...")
    steps, total = _fetch(olat, olng, dlat, dlng, "walking")
    if steps:
        print(f"[Nav] Walking OK after snap. {len(steps)} steps, {total}m")
        return steps, total

    # Step 3: Try transit
    print("[Nav] Trying transit...")
    steps, total = _fetch(origin_lat, origin_lng, dest_lat, dest_lng, "transit")
    if steps:
        print(f"[Nav] Transit OK. {len(steps)} steps, {total}m")
        return steps, total

    # Step 4: Manual walking fallback 
    print("[Nav] All API modes failed. Using manual instructions.")
    return _manual_walking_fallback(origin_lat, origin_lng, dest_lat, dest_lng)


# Use Google Roads API to snap a coordinate to the nearest road.
# Returns (lat, lng) of snapped point, or None if API fails.

def _snap_to_road(lat: float, lng: float) -> tuple[float, float] | None:

    from config import ROADS_URL
    params = {
        "path":             f"{lat},{lng}",
        "interpolate":      "false",
        "key":              GOOGLE_API_KEY,
    }
    try:
        r = requests.get(ROADS_URL, params=params, timeout=API_TIMEOUT)
        r.raise_for_status()
        data = r.json()

        snapped = data.get("snappedPoints", [])
        if snapped:
            loc  = snapped[0].get("location", {})
            slat = float(loc.get("latitude",  lat))
            slng = float(loc.get("longitude", lng))
            print(f"[Roads] Snapped ({lat},{lng}) → ({slat},{slng})")
            return slat, slng

    except Exception as e:
        print(f"[Roads] Snap failed: {e}")

    return None

# Single Directions API call for one travel mode
def _fetch(
    olat: float, olng: float,
    dlat: float, dlng: float,
    mode: str,
) -> tuple[list[dict], int] | tuple[None, None]:
    params = {
        "origin":      f"{olat},{olng}",
        "destination": f"{dlat},{dlng}",
        "mode":        mode,
        "key":         GOOGLE_API_KEY,
    }
    try:
        r = requests.get(DIRECTIONS_URL, params=params, timeout=API_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        status = data.get("status")

        if status != "OK" or not data.get("routes"):
            print(f"[Nav] {mode}: {status}")
            return None, None

        leg   = data["routes"][0]["legs"][0]
        total = leg.get("distance", {}).get("value", 0)
        steps = [
            {
                "instruction":   _clean(s.get("html_instructions", "")),
                "distance_m":    s.get("distance", {}).get("value", 0),
                "distance_text": s.get("distance", {}).get("text", ""),
            }
            for s in leg.get("steps", [])
        ]
        return steps, total

    except requests.exceptions.ConnectionError:
        speak("No internet.")
        return None, None
    except Exception as e:
        print(f"[Nav] {mode} error: {e}")
        return None, None

def _clean(html: str) -> str:
    """Strip HTML, apply replacements, and simplify transit steps."""
    # Remove HTML tags
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text).strip()

    # Walking replacements 
    replacements = {
        # Directional starts
        "Head north":               "Go north",
        "Head south":               "Go south",
        "Head east":                "Go east",
        "Head west":                "Go west",
        "Head northwest":           "Go northwest",
        "Head northeast":           "Go northeast",
        "Head southwest":           "Go southwest",
        "Head southeast":           "Go southeast",
        # Straight
        "Continue straight onto":   "Continue on",
        "Continue straight":        "Go straight",
        "Continue onto":            "Continue on",
        # Turns
        "Turn left onto":           "Turn left",
        "Turn right onto":          "Turn right",
        "Slight left":              "Slight left",
        "Slight right":             "Slight right",
        "Sharp left":               "Sharp left",
        "Sharp right":              "Sharp right",
        # Destination
        "Destination will be on the left":  "Destination on left",
        "Destination will be on the right": "Destination on right",
    }
    for long, short in replacements.items():
        text = text.replace(long, short)

    # Transit step simplification 
    # "Walk to X" → "Walk to X" (trim long addresses)
    if text.lower().startswith("walk to"):
        parts = text.split(",")
        text = parts[0].strip()   # keep only "Walk to [place name]"

    # "Bus towards X" → "Take bus to X"
    if "bus towards" in text.lower():
        text = re.sub(r"(?i)bus towards", "Take bus to", text)
        parts = text.split(",")
        text = parts[0].strip()

    # "Subway towards X" → "Take subway to X"
    if "subway towards" in text.lower():
        text = re.sub(r"(?i)subway towards", "Take subway to", text)
        parts = text.split(",")
        text = parts[0].strip()

    # "Train towards X" → "Take train to X"
    if "train towards" in text.lower():
        text = re.sub(r"(?i)train towards", "Take train to", text)
        parts = text.split(",")
        text = parts[0].strip()

    # Remove long address tails (anything after a long comma chain)
    # Addresses like "19 Guseong-dong, Yuseong District, Daejeon, South Korea"
    parts = text.split(",")
    if len(parts) > 2:
        text = ", ".join(parts[:2]).strip()

    return text


def _manual_walking_fallback(
    olat: float, olng: float,
    dlat: float, dlng: float,
) -> tuple[list[dict], int]:
    """
    Generate simple manual walking instructions using
    Haversine distance and compass bearing.
    Used when all Google Directions attempts fail.
    Designed for visually impaired users — minimal, clear steps.
    """
    import math

    # Haversine distance 
    R      = 6371000
    lat1   = math.radians(olat)
    lat2   = math.radians(dlat)
    dlat_r = math.radians(dlat - olat)
    dlng_r = math.radians(dlng - olng)

    a    = (math.sin(dlat_r / 2) ** 2 +
            math.cos(lat1) * math.cos(lat2) * math.sin(dlng_r / 2) ** 2)
    dist = int(R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

    # Compass bearing → cardinal direction 
    y       = math.sin(dlng_r) * math.cos(lat2)
    x       = (math.cos(lat1) * math.sin(lat2) -
               math.sin(lat1) * math.cos(lat2) * math.cos(dlng_r))
    bearing = (math.degrees(math.atan2(y, x)) + 360) % 360

    compass = [
        (22.5,  "north"),     (67.5,  "northeast"),
        (112.5, "east"),      (157.5, "southeast"),
        (202.5, "south"),     (247.5, "southwest"),
        (292.5, "west"),      (337.5, "northwest"),
        (360.0, "north"),
    ]
    direction = next(label for limit, label in compass if bearing < limit)

    # Format distance 
    dist_text = (f"{dist} meters" if dist < 1000
                 else f"{dist / 1000:.1f} kilometers")

    # Break into smaller steps if distance is large 
    steps = []
    if dist > 500:
        half      = dist // 2
        half_text = (f"{half} meters" if half < 1000
                     else f"{half / 1000:.1f} kilometers")
        steps.append({
            "instruction":   f"Go {direction}",
            "distance_m":    half,
            "distance_text": half_text,
        })
        steps.append({
            "instruction":   "Continue straight",
            "distance_m":    half,
            "distance_text": half_text,
        })
    else:
        steps.append({
            "instruction":   f"Go {direction}",
            "distance_m":    dist,
            "distance_text": dist_text,
        })

    steps.append({
        "instruction":   "You are near your destination",
        "distance_m":    0,
        "distance_text": "",
    })

    print(f"[Manual] Direction: {direction}, Distance: {dist_text}")
    return steps, dist


def _valid(lat: float, lng: float) -> bool:
    try:
        return float(lat) != 0.0 and float(lng) != 0.0
    except (TypeError, ValueError):
        return False

def confirm_start(steps: list[dict], total_meters: int, name: str) -> bool:
    """
    Always ask user before starting navigation.
    Speaks step count and distance clearly.
    Example: "7 steps, 522 meters. Walk?"
    """
    step_count = len(steps)

    if total_meters < 1000:
        dist_str = f"{total_meters} meters"
    else:
        dist_str = f"{total_meters / 1000:.1f} kilometers"

    minutes = max(1, round(total_meters / 80))

    prompt = f"{step_count} steps, {dist_str}, {minutes} minutes. Walk?"
    confirmed = listen_yes_no(prompt)

    if not confirmed:
        speak("Cancelled.")
    return confirmed

# Distance confirmation 
# Ask confirmation only when route exceeds FAR_DISTANCE_METERS.
# Uses short walking-specific prompt.

def confirm_if_far(total_meters: int, name: str) -> bool:
    """
    Always ask confirmation before starting navigation.
    Shows steps count and distance.
    """
    km      = total_meters / 1000
    minutes = max(1, round(total_meters / 80))

    if total_meters < 1000:
        dist_str = f"{total_meters}m"
    else:
        dist_str = f"{km:.1f}km"

    confirmed = listen_yes_no(f"{dist_str}. Walk?")

    if not confirmed:
        speak("Cancelled.")
    return confirmed


# Step-by-step navigation
# Navigation constants 
ARRIVAL_THRESHOLD_M  = 15    # meters — consider arrived
PREPARE_THRESHOLD_M  = 30    # meters — warn about upcoming turn
DEVIATE_THRESHOLD_M  = 35    # meters — off route warning
STEP_TIMEOUT_S       = 180   # max seconds per step


def navigate(steps: list[dict], destination_name: str) -> None:
    """
    Minimal-speech real-time navigation.
    Silent when user is on track.
    Speaks only when action needed.
    """
    if not steps:
        speak("No steps.")
        return

    speak(f"To {destination_name}.")
    time.sleep(0.3)

    total = len(steps)
    i     = 0

    while i < total:
        step     = steps[i]
        instr    = step["instruction"]
        dist_m   = step["distance_m"]
        dist_txt = step["distance_text"]
        is_last  = (i == total - 1)

        # Announce step
        msg   = f"{instr}, {dist_txt}." if dist_txt else f"{instr}."
        words = msg.split()
        if len(words) > 8:
            msg = " ".join(words[:8]) + "."
        speak(msg)

        if is_last:
            _monitor_arrival()
            break

        next_instr = steps[i + 1]["instruction"] if i + 1 < total else None
        result     = _monitor_step(instr, dist_m, next_instr)

        if result == "arrived":
            break
        i += 1

    speak("Arrived.")


def _monitor_step(
    step_instruction: str,
    step_dist_m: float,
    next_instruction: str | None,
) -> str:
    """
    Monitor GPS silently.
    Speak ONLY when:
      - User approaching turn (30m)
      - User at turn
      - User deviates
    Returns: "next" | "arrived"
    """
    global _live_gps

    # No GPS — minimal voice fallback
    if not _live_gps or not _live_gps.ready:
        resp = listen()
        if resp and any(w in resp for w in ["stop", "cancel", "arrived"]):
            return "arrived"
        return "next"

    start_lat, start_lng  = _live_gps.get()
    threshold             = max(15, step_dist_m * 0.80)
    elapsed               = 0
    warned_prepare        = False
    warned_deviate        = False
    last_moved            = 0.0

    while elapsed < STEP_TIMEOUT_S:
        time.sleep(1)
        elapsed += 1

        curr_lat, curr_lng = _live_gps.get()
        moved              = _haversine(start_lat, start_lng, curr_lat, curr_lng)
        remaining          = max(0, step_dist_m - moved)

        # Step complete
        if moved >= threshold:
            return "next"

        # Deviation check 
        # User moved but remaining distance not decreasing
        if moved > DEVIATE_THRESHOLD_M and remaining > step_dist_m * 0.85:
            if not warned_deviate:
                speak("Off route. Turn back.")
                warned_deviate = True
                # Reset to current position as new origin
                start_lat, start_lng = curr_lat, curr_lng
            continue

        # Back on track — reset deviate warning
        if warned_deviate and remaining < last_moved:
            warned_deviate = False
            direction = _extract_direction(step_instruction)
            speak(direction)

        last_moved = remaining

        # Approaching turn — one early warning only 
        if (remaining <= PREPARE_THRESHOLD_M
                and not warned_prepare
                and next_instruction):
            short = " ".join(next_instruction.split()[:3])
            speak(f"{short} soon.")
            warned_prepare = True

        # At turn — speak final instruction 
        if remaining <= ARRIVAL_THRESHOLD_M and next_instruction:
            short = " ".join(next_instruction.split()[:4])
            speak(short)
            return "next"

        # Silent otherwise
        # No speech — user is correctly on route

    return "next"


def _monitor_arrival() -> None:
    """
    Monitor final step silently.
    Speak only when very close.
    """
    global _live_gps

    if not _live_gps or not _live_gps.ready:
        speak("Almost there.")
        time.sleep(3)
        return

    start_lat, start_lng = _live_gps.get()
    elapsed              = 0
    said_almost          = False

    while elapsed < STEP_TIMEOUT_S:
        time.sleep(1)
        elapsed += 1

        curr_lat, curr_lng = _live_gps.get()
        moved = _haversine(start_lat, start_lng, curr_lat, curr_lng)

        # Say "almost there" once when close
        if moved >= ARRIVAL_THRESHOLD_M and not said_almost:
            speak("Almost there.")
            said_almost = True

        # Consider fully arrived
        if moved >= ARRIVAL_THRESHOLD_M * 2:
            return

        # Silent otherwise — no continuous speech


def _extract_direction(instruction: str) -> str:
    """
    Extract a short directional command from a full instruction.
    Used for repeat guidance while user is walking.
    """
    instruction = instruction.lower()

    if "straight" in instruction or "continue" in instruction:
        return "Go straight."
    if "turn left" in instruction or "slight left" in instruction:
        return "Keep left."
    if "turn right" in instruction or "slight right" in instruction:
        return "Keep right."
    if "north" in instruction:
        return "Go north."
    if "south" in instruction:
        return "Go south."
    if "east" in instruction:
        return "Go east."
    if "west" in instruction:
        return "Go west."
    if "sharp left" in instruction:
        return "Sharp left."
    if "sharp right" in instruction:
        return "Sharp right."

    # Default — repeat first 4 words
    words = instruction.split()
    return " ".join(words[:4]).capitalize() + "."


def _haversine(lat1: float, lng1: float,
               lat2: float, lng2: float) -> float:
    """Distance in metres between two GPS coordinates."""
    R      = 6371000
    rlat1  = math.radians(lat1)
    rlat2  = math.radians(lat2)
    dlat   = math.radians(lat2 - lat1)
    dlng   = math.radians(lng2 - lng1)
    a      = (math.sin(dlat / 2) ** 2 +
               math.cos(rlat1) * math.cos(rlat2) * math.sin(dlng / 2) ** 2)
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


#  Multi-option selection
def choose_from_list(places: list[dict]) -> dict | None:
    """Read up to 3 options and let user pick by voice."""
    if not places:
        return None
    if len(places) == 1:
        return places[0]

    speak(f"{len(places)} options.")
    time.sleep(0.2)

    for i, p in enumerate(places, 1):
        speak(f"{i}: {p['name']}.")
        time.sleep(0.2)

    speak("First, second, or third?")
    response = listen()

    if not response:
        speak("Choosing nearest.")
        return places[0]

    if any(w in response for w in ["first", "one", "1"]):
        return places[0]
    if any(w in response for w in ["second", "two", "2"]) and len(places) > 1:
        return places[1]
    if any(w in response for w in ["third", "three", "3"]) and len(places) > 2:
        return places[2]

    speak("Choosing nearest.")
    return places[0]
