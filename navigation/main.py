#!/usr/bin/env python3
# main.py — SeeWay Entry Point
#
# Usage:
#   python main.py          ← voice input
#   python main.py --text   ← keyboard input (testing)
#   python main.py --demo   ← demo without API

GPS_MODE  = "fixed"        
IPHONE_PORT = 11123

import sys
import time

from speech     import speak, listen
from places     import detect_intent, find_nearest_places, find_specific_place, valid_coords
from navigation import (
    get_current_location,
    get_directions,
    confirm_start,
    navigate,
    choose_from_list,
    init_gps,
)
from config import DEFAULT_LAT, DEFAULT_LNG


#  Comand handler
def handle(command: str) -> None:
    """Full pipeline: intent → place → confirm → navigate."""

    # Step 1: Detect intent
    intent, query = detect_intent(command)
    print(f"[Intent] {intent} → {query}")

    # Step 2: Current location
    lat, lng = get_current_location()

    # Step 3: Find place
    place = None

    if intent == "nearest":
        places = find_nearest_places(lat, lng, query, count=3)

        if not places:
            speak(f"No {query.replace('_', ' ')} found.")
            return

        # Filter out any with bad coordinates
        places = [p for p in places if valid_coords(p)]
        if not places:
            speak("Location data unavailable.")
            return

        place = choose_from_list(places) if len(places) > 1 else places[0]

    else:
        place = find_specific_place(query, lat, lng)
        if not place:
            speak(f"{query} not found.")
            return
        if not valid_coords(place):
            speak("Location data unavailable.")
            return

    if not place:
        speak("Cancelled.")
        return

    speak(f"{place['name']}.")

    # Step 4: Get directions
    steps, total_m = get_directions(lat, lng, place["lat"], place["lng"])
    if not steps:
        speak("No route available.")
        return

    # Step 5: Always confirm before starting
    if not confirm_start(steps, total_m, place["name"]):
        return

    # Step 6: Navigate
    navigate(steps, place["name"])


#  Main loop
def main_loop(text_mode: bool = False) -> None:

    IPHONE_IP   = "192.168.1.2"   
    IPHONE_PORT = 11123

    try:
        import socket
        socket.create_connection((IPHONE_IP, IPHONE_PORT), timeout=3).close()
        # GPS2IP is reachable — use real GPS
        print("[GPS] GPS2IP detected. Using real location.")
        init_gps(ip=IPHONE_IP, port=IPHONE_PORT)
    except Exception:
        # GPS2IP not available — use KAIST default
        print(f"[GPS] GPS2IP not found. Using KAIST default: {DEFAULT_LAT}, {DEFAULT_LNG}")

    speak("Seeway ready.")
    first = True  

    while True:
        try:
            if text_mode:
                print("\n> ", end="", flush=True)
                command = input().strip().lower()
                if not command:
                    continue
                if command in ("quit", "exit", "q"):
                    speak("Goodbye.")
                    break
            else:
                if first:
                    # Only say full prompt on first listen
                    command = listen("Say destination. For example, nearest hospital, or Starbucks.")
                    first = False
                else:
                    # After navigation — only say short follow-up
                    command = listen()

                if not command:
                    speak("Try again.")
                    continue
                if any(w in command for w in ["quit", "exit", "stop", "bye"]):
                    speak("Goodbye.")
                    break

            handle(command)

            # After navigation completes — short follow-up only
            speak("Done. Say another place, or say stop to exit.")

        except KeyboardInterrupt:
            speak("Goodbye.")
            break
        except Exception as e:
            print(f"[Error] {e}")
            speak("Error. Try again.")


#  Demo
def run_demo() -> None:
    print("\n" + "═" * 45)
    print("  SeeWay — Demo Mode (no API calls)")
    print("═" * 45)

    tests = [
        "nearest pharmacy",
        "nearest cafe",
        "take me to Starbucks",
        "KAIST library",
        "nearest hospital",
    ]

    for cmd in tests:
        intent, query = detect_intent(cmd)
        print(f"  '{cmd}' → {intent}: {query}")

    print("═" * 45)
    print("  Run live:  python main.py")
    print("  Run text:  python main.py --text")
    print("═" * 45 + "\n")


#  Entry point
if __name__ == "__main__":
    args = sys.argv[1:]
    if "--demo" in args:
        run_demo()
    elif "--text" in args:
        main_loop(text_mode=True)
    else:
        main_loop(text_mode=False)
