import os
import io
import time
import tempfile
import subprocess
import speech_recognition as sr
from gtts import gTTS
from config import VOICE_TIMEOUT, PHRASE_LIMIT


#  Text to speech
def speak(text: str) -> None:
    """
    Convert text to speech and play it.
    Keeps output SHORT — designed for visually impaired users.
    Uses gTTS → pygame → afplay fallback chain.
    """
    print(f"[SeeWay] {text}")

    tmp_path = None
    try:
        tts = gTTS(text=text, lang="en", slow=False)
        buf = io.BytesIO()
        tts.write_to_fp(buf)
        audio_bytes = buf.getvalue()

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as fp:
            tmp_path = fp.name
        with open(tmp_path, "wb") as f:
            f.write(audio_bytes)

        _play_audio(tmp_path)

    except Exception as exc:
        print(f"[TTS error] {exc}")
    finally:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except Exception:
                pass


def _play_audio(path: str) -> None:
    """Play audio file via pygame or system player fallback."""
    try:
        import pygame
        pygame.mixer.init()
        pygame.mixer.music.load(path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            time.sleep(0.05)
        pygame.mixer.music.unload()
        return
    except Exception:
        pass

    for player in ["afplay", "mpg123", "mpg321", "aplay"]:
        try:
            subprocess.run(
                [player, path], check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except (FileNotFoundError, subprocess.CalledProcessError):
            continue

    print("[Audio] No audio player found — text shown above.")


#  Speech to text
def listen(prompt: str = "") -> str | None:
    """
    Listen on microphone and return recognised text.
    Returns None on timeout or failure.
    """
    if prompt:
        speak(prompt)

    recognizer = sr.Recognizer()
    recognizer.energy_threshold         = 200
    recognizer.dynamic_energy_threshold = True
    recognizer.pause_threshold          = 1.2

    try:
        with sr.Microphone() as source:
            print("[SeeWay] Listening…")
            recognizer.adjust_for_ambient_noise(source, duration=0.8)
            audio = recognizer.listen(
                source,
                timeout=VOICE_TIMEOUT,
                phrase_time_limit=PHRASE_LIMIT,
            )

        text = recognizer.recognize_google(audio, language="en-US")
        print(f"[Heard] {text}")
        return text.lower().strip()

    except sr.WaitTimeoutError:
        print("[STT] No speech detected.")
        return None
    except sr.UnknownValueError:
        print("[STT] Could not understand.")
        return None
    except sr.RequestError as exc:
        print(f"[STT error] {exc}")
        return None
    except Exception as exc:
        print(f"[STT error] {exc}")
        return None


def listen_yes_no(prompt: str = "") -> bool:
    """
    Ask a yes/no question and return True for yes, False for no/timeout.
    """
    response = listen(prompt)
    if not response:
        return False
    return any(w in response for w in ["yes", "yeah", "sure", "ok", "okay", "go", "start", "continue"])
