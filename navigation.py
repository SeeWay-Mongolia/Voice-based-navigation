#  IMPORTS
import os
import re
import sys
import time
import tempfile
import requests
import subprocess
import sounddevice  
import threading
import speech_recognition as sr
from gtts import gTTS
try:
    import serial
    import pynmea2
except ImportError:
    pass
 
#  CONFIGURATION  ← INSERT YOUR KEY HERE

GOOGLE_API_KEY = "AIzaSyBkcgMH4tBXHwsYHM3YdicAwcoqKz_FtH0"   
CHIMEGE_TOKEN = "8cbec6a5d2aab62c0a05ba954489278736597ebad30d947badd108c8ff584171"
OFFLINE_MODE   = False  
 
# Simulated GPS coordinates (Ulaanbaatar city centre)
# Replace get_location() with real GPS logic when deploying on hardware.
DEFAULT_LAT = 47.9185
DEFAULT_LNG = 106.9177
 
# Maps natural-language keywords → Google Places type strings
PLACE_TYPE_MAP = {
    # English 
    "pharmacy":        "pharmacy",
    "hospital":        "hospital",
    "bus stop":        "bus_station",
    "bus station":     "bus_station",
    "restaurant":      "restaurant",
    "cafe":            "cafe",
    "coffee":          "cafe",
    "supermarket":     "supermarket",
    "shop":            "supermarket",
    "bank":            "bank",
    "atm":             "atm",
    "police":          "police",
    "park":            "park",
    # NEW English entries 
    "school":          "school",
    "university":      "university",
    "hotel":           "lodging",
    "taxi":            "taxi_stand",
    "airport":         "airport",
    "train station":   "train_station",
    "subway":          "subway_station",
    "gas station":     "gas_station",
    "fuel":            "gas_station",
    "gym":             "gym",
    "dentist":         "dentist",
    "clinic":          "doctor",
    "post office":     "post_office",
    "library":         "library",
    "toilet":          "tourist_attraction",
    "parking":         "parking",

    # Mongolian 
    "эмийн сан":            "pharmacy",
    "эмнэлэг":              "hospital",
    "автобусны буудал":     "bus_station",
    "зогсоол":              "bus_station",
    "ресторан":             "restaurant",
    "кафе":                 "cafe",
    "дэлгүүр":              "supermarket",
    "банк":                 "bank",
    "цагдаа":               "police",
    "цэцэрлэгт хүрээлэн":  "park",
    # NEW Mongolian entries 
    "сургууль":             "school",
    "их сургууль":          "university",
    "зочид буудал":         "lodging",
    "такси":                "taxi_stand",
    "нисэх буудал":         "airport",
    "галт тэрэгний буудал": "train_station",
    "метро":                "subway_station",
    "шатахуун":             "gas_station",
    "шүдний эмч":           "dentist",
    "эмч":                  "doctor",
    "шуудан":               "post_office",
    "номын сан":            "library",
    "зогсоолын газар":      "parking",
}
 
#  1.  VOICE OUTPUT  (Text → Speech)

def speak(text, language="en"):
    """
    English  → gTTS
    Mongolian (language='mn') → Chimege TTS, falls back to gTTS if token invalid
    """
    print(f"\n🔊  SeeWay says: {text}\n")
    
    # Offline mode check 
    
    if OFFLINE_MODE:
        speak_offline(text, language)
        return

    tmp_path = None
    try:
        if language == "mn":
            # Try Chimege TTS first 
            try:
                url     = "https://api.chimege.com/v1.2/synthesize"
                headers = {
                    "Content-Type": "application/json",
                    "token": CHIMEGE_TOKEN,
                }
                payload  = {"text": text, "voice": 1}
                response = requests.post(url, json=payload,
                                         headers=headers, timeout=10)
                response.raise_for_status()
                audio_bytes = response.content
                suffix = ".wav"
                print("  ✅ Chimege TTS ашиглав")

            except Exception as chimege_err:
                # Fallback → gTTS Russian voice for Mongolian 
                print(f"  ⚠  Chimege TTS алдаа: {chimege_err}")
                print("  🔄  gTTS fallback ашиглаж байна...")
                import io
                tts = gTTS(text=text, lang="ru", slow=False)
                buf = io.BytesIO()
                tts.write_to_fp(buf)
                audio_bytes = buf.getvalue()
                suffix = ".mp3"

        else:
            # gTTS for English 
            import io
            tts = gTTS(text=text, lang=language, slow=False)
            buf = io.BytesIO()
            tts.write_to_fp(buf)
            audio_bytes = buf.getvalue()
            suffix = ".mp3"

        # Save to temp file 
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as fp:
            tmp_path = fp.name
        with open(tmp_path, "wb") as f:
            f.write(audio_bytes)

        # Play audio 
        try:
            import pygame
            pygame.mixer.init()
            pygame.mixer.music.load(tmp_path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
            pygame.mixer.music.unload()
        except Exception:
            players = ["afplay", "mpg123", "mpg321", "aplay"]
            for player in players:
                try:
                    subprocess.run(
                        [player, tmp_path], check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    break
                except (FileNotFoundError, subprocess.CalledProcessError):
                    continue

    except Exception as exc:
        print(f"  ⚠  TTS error: {exc}")
    finally:
            if tmp_path:
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

def speak_offline(text, language="en"):
    """
    Offline TTS using pyttsx3.
    Works without internet — no Chimege or gTTS needed.
    Note: Mongolian text will be read with default system voice.
    """
    print(f"\n🔊  SeeWay says: {text}\n")
    try:
        import pyttsx3
        engine = pyttsx3.init()

        # Set voice properties
        engine.setProperty("rate",   150)   # speed
        engine.setProperty("volume", 1.0)   # volume 0.0 to 1.0

        # Try to find a matching voice
        voices = engine.getProperty("voices")
        for voice in voices:
            if language == "en" and "english" in voice.name.lower():
                engine.setProperty("voice", voice.id)
                break

        engine.say(text)
        engine.runAndWait()
        engine.stop()

    except Exception as exc:
        print(f"  ⚠  Offline TTS error: {exc}")
 
#  2.  VOICE INPUT  (Speech → Text)

def recognize_voice(language="en-US", timeout=8, phrase_limit=10):

    recognizer = sr.Recognizer()
    recognizer.energy_threshold = 200
    recognizer.dynamic_energy_threshold = True
    recognizer.pause_threshold = 1.5

    with sr.Microphone() as source:
        print(f"🎙  Listening in {'Mongolian' if language == 'mn-MN' else 'English'} … (speak now)")
        try:
            recognizer.adjust_for_ambient_noise(source, duration=1)
            audio = recognizer.listen(
                source, timeout=timeout, phrase_time_limit=phrase_limit
            )
        except sr.WaitTimeoutError:
            print("  ⚠  No speech detected within timeout.")
            return None

    if language == "mn-MN":
        # Chimege STT for Mongolian
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fp:
                tmp_path = fp.name
            with open(tmp_path, "wb") as f:
                f.write(audio.get_wav_data())

            url     = "https://api.chimege.com/v1.2/transcribe"
            headers = {"token": CHIMEGE_TOKEN}
            with open(tmp_path, "rb") as f:
                response = requests.post(
                    url, headers=headers,
                    files={"file": ("audio.wav", f, "audio/wav")},
                    timeout=15,
                )
            response.raise_for_status()
            text = response.json().get("text", "").strip().lower()
            print(f"  ✅ Chimege таньсан: \"{text}\"")
            return text if text else None

        except Exception as exc:
            print(f"  ⚠  Chimege STT алдаа: {exc}")
            # Fallback → Google STT
            try:
                text = recognizer.recognize_google(audio, language="mn-MN").lower()
                print(f"  ✅ Google fallback: \"{text}\"")
                return text
            except Exception:
                return None
        finally:
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    else:
        # Google STT for English 
        try:
            text = recognizer.recognize_google(audio, language=language)
            print(f"  ✅ You said: \"{text}\"")
            return text.lower()
        except sr.UnknownValueError:
            print("  ⚠  Could not understand the audio.")
            return None
        except sr.RequestError as exc:
            print(f"  ⚠  Speech recognition service error: {exc}")
            return None
 
#  3.  GPS LOCATION

class LiveGPS:
    """
    Runs GPS reading in background thread.
    Always has the latest coordinates ready.
    """
    def __init__(self, mode="simulation"):
        self.mode    = mode
        self.lat     = DEFAULT_LAT
        self.lng     = DEFAULT_LNG
        self.lock    = threading.Lock()
        self.running = True
        self.thread  = threading.Thread(target=self._update_loop, daemon=True)
        self.thread.start()
        print(f"  📡 Live GPS started in {mode} mode")

    def _update_loop(self):
        while self.running:
            try:
                if self.mode == "gpsd":
                    import gpsd
                    gpsd.connect()
                    packet = gpsd.get_current()
                    with self.lock:
                        self.lat = packet.lat
                        self.lng = packet.lon

                elif self.mode == "serial":
                    import serial
                    import pynmea2
                    with serial.Serial("/dev/ttyUSB0", 9600, timeout=5) as ser:
                        while self.running:
                            line = ser.readline().decode("ascii", errors="replace")
                            if line.startswith(("$GPRMC", "$GNRMC")):
                                msg = pynmea2.parse(line)
                                if msg.status == "A":
                                    with self.lock:
                                        self.lat = float(msg.latitude)
                                        self.lng = float(msg.longitude)

                elif self.mode == "simulation":
                    pass   # stays at DEFAULT coordinates

            except Exception as exc:
                print(f"  ⚠  LiveGPS error: {exc}")

            time.sleep(1)   # update every 1 second

    def get(self) -> tuple[float, float]:
        with self.lock:
            return self.lat, self.lng

    def stop(self):
        self.running = False

def get_location(mode="simulation") -> tuple[float, float]:
    """
    mode options:
      "simulation" → returns hardcoded coordinates
      "gpsd"       → reads from gpsd daemon (Raspberry Pi)
      "serial"     → reads directly from USB GPS module
    """

    # Simulation mode 
    if mode == "simulation":
        lat, lng = DEFAULT_LAT, DEFAULT_LNG
        print(f"  📍 Location: lat={lat}, lng={lng}  (simulated)")
        return lat, lng

    # gpsd mode 
    elif mode == "gpsd":
        try:
            import gpsd
            gpsd.connect()
            packet = gpsd.get_current()
            lat = packet.lat
            lng = packet.lon
            print(f"  📍 GPS location: lat={lat}, lng={lng}  (gpsd)")
            return lat, lng
        except Exception as exc:
            print(f"  ⚠  gpsd error: {exc}. Falling back to simulation.")
            return DEFAULT_LAT, DEFAULT_LNG

    # Serial / USB GPS mode 
    elif mode == "serial":
        try:
            # Change "/dev/ttyUSB0" to your actual GPS port
            # Common ports: /dev/ttyUSB0, /dev/ttyAMA0, /dev/ttyS0
            with serial.Serial("/dev/ttyUSB0", baudrate=9600, timeout=5) as ser:
                for _ in range(20):   # try up to 20 NMEA sentences
                    line = ser.readline().decode("ascii", errors="replace")
                    if line.startswith("$GPRMC") or line.startswith("$GNRMC"):
                        msg = pynmea2.parse(line)
                        if msg.status == "A":   # A = active/valid fix
                            lat = float(msg.latitude)
                            lng = float(msg.longitude)
                            print(f"  📍 GPS location: lat={lat}, lng={lng}  (serial)")
                            return lat, lng
            print("  ⚠  No GPS fix yet. Falling back to simulation.")
            return DEFAULT_LAT, DEFAULT_LNG
        except Exception as exc:
            print(f"  ⚠  Serial GPS error: {exc}. Falling back to simulation.")
            return DEFAULT_LAT, DEFAULT_LNG

    else:
        print("  ⚠  Unknown GPS mode. Using simulation.")
        return DEFAULT_LAT, DEFAULT_LNG
 
#  4.  PARSE VOICE COMMAND → PLACE TYPE

def parse_place_type(command: str, lang_tts: str = "en") -> str | None:
    """
    Keyword matching for both English and Mongolian commands.
    Chimege STT already handles accurate recognition —
    so keyword matching is sufficient here.
    """
    for keyword, place_type in PLACE_TYPE_MAP.items():
        if keyword in command:
            return place_type
    return None
 

#  5.  NEARBY PLACE SEARCH  (Google Places API)

def find_nearby_place(lat: float, lng: float, place_type: str) -> dict | None:
    """
    Query the Google Places Nearby Search API and return the closest result.
 
    Parameters
    ----------
    lat, lng     : current position
    place_type   : Google Places type string (e.g. "pharmacy")
 
    Returns
    -------
    A dict with keys: name, address, lat, lng
    or None on failure / no results.
    """
    url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
    params = {
        "location": f"{lat},{lng}",
        "rankby":   "distance",       # closest first
        "type":     place_type,
        "key":      GOOGLE_API_KEY,
    }
 
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
 
    except requests.exceptions.ConnectionError:
        print("  ⚠  No internet connection.")
        return None
    except requests.exceptions.Timeout:
        print("  ⚠  Places API request timed out.")
        return None
    except requests.exceptions.RequestException as exc:
        print(f"  ⚠  Places API error: {exc}")
        return None
 
    if data.get("status") != "OK" or not data.get("results"):
        print(f"  ⚠  No {place_type} found nearby.  Status: {data.get('status')}")
        return None
 
    top = data["results"][0]
    place = {
        "name":    top.get("name", "Unknown place"),
        "address": top.get("vicinity", "Address unavailable"),
        "lat":     top["geometry"]["location"]["lat"],
        "lng":     top["geometry"]["location"]["lng"],
    }
    print(f"  🏪 Nearest {place_type}: {place['name']} – {place['address']}")
    return place
 

#  6.  WALKING DIRECTIONS  (Google Directions API)

def get_directions(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
) -> list[dict] | None:
    """
    Fetch walking turn-by-turn directions between two coordinates.
 
    Returns a list of step dicts:
        [{"instruction": str, "distance": str}, …]
    or None on failure.
    """
    url = "https://maps.googleapis.com/maps/api/directions/json"
    params = {
        "origin":      f"{origin_lat},{origin_lng}",
        "destination": f"{dest_lat},{dest_lng}",
        "mode":        "walking",
        "key":         GOOGLE_API_KEY,
    }
 
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
 
    except requests.exceptions.ConnectionError:
        print("  ⚠  No internet – cannot fetch directions.")
        return None
    except requests.exceptions.Timeout:
        print("  ⚠  Directions API request timed out.")
        return None
    except requests.exceptions.RequestException as exc:
        print(f"  ⚠  Directions API error: {exc}")
        return None
 
    if data.get("status") != "OK" or not data.get("routes"):
        print(f"  ⚠  Directions unavailable.  Status: {data.get('status')}")
        return None
 
    raw_steps = data["routes"][0]["legs"][0]["steps"]
    steps = []
    for s in raw_steps:
        # Strip HTML tags that Google embeds in instructions
        instruction = re.sub(r"<[^>]+>", " ", s.get("html_instructions", ""))
        instruction = re.sub(r"\s+", " ", instruction).strip()
        distance    = s.get("distance", {}).get("text", "")
        steps.append({"instruction": instruction, "distance": distance})
 
    return steps
 
 

#  7.  NAVIGATE  (orchestrate voice guidance)

def navigate(steps, destination_name, lang_tts="en", gps=None):
    """
    Reads each step aloud.
    If gps is provided, announces live location updates between steps.
    """
    total = len(steps)

    speak(
        f"{destination_name} руу навигац эхэллээ. {total} алхам байна."
        if lang_tts == "mn"
        else f"Starting navigation to {destination_name}. {total} steps ahead.",
        language=lang_tts,
    )
    time.sleep(0.5)

    for i, step in enumerate(steps, start=1):
        # Get current live location 
        if gps:
            lat, lng = gps.get()
            print(f"  📍 Current position: lat={lat:.5f}, lng={lng:.5f}")

        instruction = step["instruction"]
        distance    = step["distance"]

        if distance:
            message = (
                f"{i}-р алхам: {instruction}, {distance}."
                if lang_tts == "mn"
                else f"Step {i} of {total}: {instruction} for {distance}."
            )
        else:
            message = (
                f"{i}-р алхам: {instruction}."
                if lang_tts == "mn"
                else f"Step {i} of {total}: {instruction}."
            )

        speak(message, language=lang_tts)
        time.sleep(0.8)

    speak(
        f"Та {destination_name}-д хүрлээ. Аяны өлзий болтугай!"
        if lang_tts == "mn"
        else f"You have arrived at {destination_name}. Have a safe journey!",
        language=lang_tts,
    )
 
 
#  8.  DEMO / FALLBACK  (no microphone / API key)

def run_demo() -> None:
    """
    Simulate a full navigation session without real speech or API calls.
    Useful for testing the audio pipeline and navigation flow.
    """
    print("\n" + "═" * 60)
    print("  DEMO MODE – simulated voice command + directions")
    print("═" * 60 + "\n")
 
    simulated_command = "find the nearest pharmacy"
    print(f"  🎤 Simulated command: \"{simulated_command}\"")
 
    speak("Welcome to SeeWay, your voice navigation assistant.")
 
    # Fake place and steps (replace with real API results when key is set)
    fake_place = {
        "name":    "City Pharmacy",
        "address": "Peace Avenue 15, Ulaanbaatar",
        "lat":     47.9195,
        "lng":     106.9190,
    }
 
    fake_steps = [
        {"instruction": "Head north on Chinggis Avenue",     "distance": "50 m"},
        {"instruction": "Turn right onto Peace Avenue",      "distance": "120 m"},
        {"instruction": "Turn left at the traffic lights",   "distance": "30 m"},
        {"instruction": "The pharmacy will be on your right","distance": ""},
    ]
 
    speak(f"Found {fake_place['name']} at {fake_place['address']}.")
    time.sleep(0.5)
    navigate(fake_steps, fake_place["name"])
 
 
def detect_language_by_voice() -> tuple[str, str]:
    """
    Speak a bilingual greeting, listen to the user's response,
    and auto-detect whether they spoke English or Mongolian.

    Returns (lang_speech, lang_tts)
      English   → ("en-US", "en")
      Mongolian → ("mn-MN", "mn")
    """
    # Greet in both languages 
    speak("Welcome to SeeWay.", language="en")
    time.sleep(0.3)
    speak("SeeWay-д тавтай морил.", language="mn")
    time.sleep(0.3)
    speak("Please say your language. Say English or say Mongolian.", language="en")
    time.sleep(0.3)
    speak("Хэлээ хэлнэ үү. Англи эсвэл Монгол гэж хэлнэ үү.", language="mn")

    print("\n🎙  Listening for language choice … (say 'English' or 'Mongolian')")

    recognizer = sr.Recognizer()
    recognizer.dynamic_energy_threshold = True

    # Try English first 
    with sr.Microphone() as source:
        recognizer.adjust_for_ambient_noise(source, duration=1)
        try:
            audio = recognizer.listen(source, timeout=8, phrase_time_limit=5)
        except sr.WaitTimeoutError:
            # Default to English if no response
            speak("No response detected. Defaulting to English.", language="en")
            return "en-US", "en"

    # Try recognizing as English 
    try:
        response_en = recognizer.recognize_google(audio, language="en-US").lower()
        print(f"  ✅ Heard (EN): \"{response_en}\"")

        if any(word in response_en for word in ["english", "inglish", "england"]):
            speak("English selected. Let's begin.", language="en")
            return "en-US", "en"

        if any(word in response_en for word in ["mongolian", "mongol", "mongolia"]):
            speak("Монгол хэл сонгогдлоо. Эхэлцгээе.", language="mn")
            return "mn-MN", "mn"    

    except sr.UnknownValueError:
        pass

    # Try recognizing as Mongolian 
    try:
        response_mn = recognizer.recognize_google(audio, language="mn-MN").lower()
        print(f"  ✅ Heard (MN): \"{response_mn}\"")

        if any(word in response_mn for word in ["монгол", "монголоор", "монголиар"]):
            speak("Монгол хэл сонгогдлоо. Эхэлцгээе.", language="mn")
            return "mn-MN", "mn"

        if any(word in response_mn for word in ["англи", "англиар"]):
            speak("English selected. Let's begin.", language="en")
            return "en-US", "en"

    except sr.UnknownValueError:
        pass

    # Could not detect — ask once more 
    speak("Sorry, I did not catch that.", language="en")
    time.sleep(0.2)
    speak("Уучлаарай, сонсогдсонгүй.", language="mn")
    time.sleep(0.2)
    speak("Please say English or Mongolian.", language="en")
    time.sleep(0.2)
    speak("Англи эсвэл Монгол гэж хэлнэ үү.", language="mn")

    with sr.Microphone() as source:
        recognizer.adjust_for_ambient_noise(source, duration=1)
        try:
            audio = recognizer.listen(source, timeout=8, phrase_time_limit=5)
            response = recognizer.recognize_google(audio, language="en-US").lower()
            print(f"  ✅ Heard (retry): \"{response}\"")

            if any(word in response for word in ["mongol", "mongolian"]):
                speak("Монгол хэл сонгогдлоо.", language="mn")
                return "mn-MN", "mn"

        except (sr.WaitTimeoutError, sr.UnknownValueError):
            pass

    # Final fallback → English
    speak("Defaulting to English.", language="en")
    return "en-US", "en"


#  MAIN EXECUTION FLOW
def main():

    # Start live GPS — change mode to "gpsd" or "serial" on Raspberry Pi
    gps = LiveGPS(mode="simulation")

    lang_speech, lang_tts = detect_language_by_voice()

    if lang_tts == "mn":
        speak("Тушаал өгнө үү. Жишээ нь: Хамгийн ойрын эмийн санг ол.", language="mn")
    else:
        speak("Please say your full command. For example: Find the nearest pharmacy.", language="en")

    command = recognize_voice(language=lang_speech)

    if not command:
        speak("Таныг сонсоогүй байна. Дахин оролдоно уу." if lang_tts == "mn"
              else "I could not hear you. Please try again.", language=lang_tts)
        gps.stop()
        return

    place_type = parse_place_type(command, lang_tts)

    if not place_type:
        speak("Уучлаарай, ойлгосонгүй." if lang_tts == "mn"
              else "Sorry, I did not recognise that location type.", language=lang_tts)
        gps.stop()
        return

    speak(f"Хамгийн ойрын {place_type} хайж байна." if lang_tts == "mn"
          else f"Searching for the nearest {place_type}.", language=lang_tts)

    # Get LIVE location ← updates every second
    lat, lng = gps.get()
    print(f"  📍 Live location: lat={lat}, lng={lng}")

    place = find_nearby_place(lat, lng, place_type)

    if not place:
        speak("Ойролцоо газар олдсонгүй." if lang_tts == "mn"
              else "Sorry, I could not find that place nearby.", language=lang_tts)
        gps.stop()
        return

    speak(f"{place['name']} олдлоо. Хаяг: {place['address']}." if lang_tts == "mn"
          else f"Found {place['name']} at {place['address']}.", language=lang_tts)

    steps = get_directions(lat, lng, place["lat"], place["lng"])

    if not steps:
        speak("Чиглэл авах боломжгүй байна." if lang_tts == "mn"
              else "Sorry, I could not retrieve directions.", language=lang_tts)
        gps.stop()
        return

    # Pass live GPS to navigate for real-time step updates
    navigate(steps, place["name"], lang_tts, gps)
    gps.stop()

#  ENTRY POINT
if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--demo":
        run_demo()
    else:
        main()