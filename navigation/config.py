# API Keys 
GOOGLE_API_KEY = "AIzaSyBkcgMH4tBXHwsYHM3YdicAwcoqKz_FtH0" 

# ── Default Location (KAIST, South Korea) 
# Replace get_current_location() in navigation.py when mobile GPS
# is available — this file does not need to change.

# Dunsan Central Park — public landmark near KAIST, Daejeon
DEFAULT_LAT = 36.3504
DEFAULT_LNG = 127.3845
DEFAULT_LOCATION_NAME = "Dunsan Central Park"

# Google API Endpoints 
PLACES_NEARBY_URL = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
PLACES_TEXT_URL   = "https://maps.googleapis.com/maps/api/place/textsearch/json"
DIRECTIONS_URL= "https://maps.googleapis.com/maps/api/directions/json"
ROADS_URL = "https://roads.googleapis.com/v1/snapToRoads"

# Navigation 
FAR_DISTANCE_METERS = 800    # ask confirmation if route > this distance
API_TIMEOUT         = 8      # seconds for all HTTP requests
VOICE_TIMEOUT       = 9      # seconds to wait for user voice input
PHRASE_LIMIT        = 7      # max seconds for a single voice phrase

# Place type keyword map 

PLACE_TYPE_MAP = {
    "pharmacy":      "pharmacy",
    "hospital":      "hospital",
    "bus stop":      "bus_station",
    "bus station":   "bus_station",
    "restaurant":    "restaurant",
    "cafe":          "cafe",
    "coffee":        "cafe",
    "supermarket":   "supermarket",
    "grocery":       "supermarket",
    "shop":          "supermarket",
    "store":         "supermarket",
    "bank":          "bank",
    "atm":           "atm",
    "police":        "police",
    "park":          "park",
    "school":        "school",
    "university":    "university",
    "hotel":         "lodging",
    "taxi":          "taxi_stand",
    "airport":       "airport",
    "train station": "train_station",
    "subway":        "subway_station",
    "gas station":   "gas_station",
    "fuel":          "gas_station",
    "gym":           "gym",
    "dentist":       "dentist",
    "clinic":        "doctor",
    "doctor":        "doctor",
    "post office":   "post_office",
    "library":       "library",
    "parking":       "parking",
    "convenience":   "convenience_store",
    "toilet":        "point_of_interest",
    "restroom":      "point_of_interest",
    "convenience":   "convenience_store",
}

NEAREST_KEYWORDS = [
    "nearest", "closest", "nearby", "near me", "close to me", "find"
]

# Named-place trigger words (specific destination mode) 
SPECIFIC_TRIGGERS = [
    "take me to", "go to", "navigate to", "directions to",
    "how do i get to", "bring me to", "i want to go to",
    "find", "where is", "locate",
]
