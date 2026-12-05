"""
Jarvis - a voice assistant for VS Code (Python 3.14 friendly).

Mic capture : sounddevice (no PyAudio needed - PyAudio has no 3.14 wheels yet)
Speech-to-text : speech_recognition + Google Web Speech (free, no key)
Text-to-speech : pyttsx3 (offline)
Free APIs : Open-Meteo (weather), Wikipedia, BBC RSS (news), Official Joke API
AI fallback : xAI Grok (optional, set XAI_API_KEY in .env)
"""

import difflib
import os
import re
import sys
import webbrowser
import xml.etree.ElementTree as ET
from array import array
from datetime import datetime
from math import sqrt
from urllib.parse import quote_plus

import pyttsx3
import requests
import sounddevice as sd
import speech_recognition as sr
from dotenv import load_dotenv

try:
    from musicLibrary import music
except ImportError:
    music = {}

load_dotenv()

# ----------------------------- CONFIG ---------------------------------------
WAKE_WORDS = ("jarvis", "jarvish", "jarvi", "service")
LANGUAGE = "en-IN"
DEFAULT_CITY = os.getenv("DEFAULT_CITY", "Kolkata")

XAI_API_KEY = os.getenv("XAI_API_KEY", "")
XAI_BASE_URL = os.getenv("XAI_BASE_URL", "https://api.x.ai/v1")
XAI_MODEL = os.getenv("XAI_MODEL", "grok-4")  # check docs.x.ai for current names

SITES = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "linkedin": "https://www.linkedin.com",
    "gmail": "https://mail.google.com",
    "stackoverflow": "https://stackoverflow.com",
    "wikipedia": "https://www.wikipedia.org",
}

HEADERS = {"User-Agent": "JarvisAssistant/1.0 (personal project)"}
SAMPLE_RATE = 16000
BLOCK = 1024  # ~64 ms per block

# ----------------------------- SPEECH OUT -----------------------------------


def speak(text: str) -> None:
    """Speak and print. Engine is re-created each call to avoid the
    pyttsx3 'runAndWait hangs on second call' bug on Windows."""
    print(f"Jarvis: {text}")
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 175)
        engine.say(text)
        engine.runAndWait()
        engine.stop()
    except Exception as exc:  # keep running even if TTS fails
        print(f"[tts error] {exc}")


# ----------------------------- SPEECH IN ------------------------------------

recognizer = sr.Recognizer()
_threshold = 400.0


def _rms(chunk: bytes) -> float:
    samples = array("h")
    samples.frombytes(chunk)
    if not samples:
        return 0.0
    return sqrt(sum(s * s for s in samples) / len(samples))


def calibrate(seconds: float = 1.0) -> None:
    """Measure background noise once and set the speech threshold."""
    global _threshold
    levels = []
    with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1,
                           dtype="int16", blocksize=BLOCK) as stream:
        for _ in range(int(seconds * SAMPLE_RATE / BLOCK)):
            data, _ = stream.read(BLOCK)
            levels.append(_rms(bytes(data)))
    ambient = sum(levels) / max(len(levels), 1)
    _threshold = max(ambient * 2.5, 300.0)
    print(f"[mic] ambient={ambient:.0f}, threshold={_threshold:.0f}")


def record_phrase(timeout: float = 5.0, phrase_limit: float = 8.0):
    """Wait for speech, record until silence. Returns sr.AudioData or None."""
    pre_roll, frames = [], []
    started = False
    silent_blocks = 0
    waited_blocks = 0
    max_wait = int(timeout * SAMPLE_RATE / BLOCK)
    max_len = int(phrase_limit * SAMPLE_RATE / BLOCK)
    end_silence = int(0.9 * SAMPLE_RATE / BLOCK)

    with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1,
                           dtype="int16", blocksize=BLOCK) as stream:
        while True:
            data, _ = stream.read(BLOCK)
            chunk = bytes(data)
            loud = _rms(chunk) > _threshold

            if not started:
                pre_roll.append(chunk)
                pre_roll = pre_roll[-4:]
                if loud:
                    started = True
                    frames = list(pre_roll)
                else:
                    waited_blocks += 1
                    if waited_blocks >= max_wait:
                        return None
            else:
                frames.append(chunk)
                silent_blocks = 0 if loud else silent_blocks + 1
                if silent_blocks >= end_silence or len(frames) >= max_len:
                    break

    return sr.AudioData(b"".join(frames), SAMPLE_RATE, 2)


def transcribe(audio) -> list:
    """Return Google's alternative transcripts (lowercase), best first."""
    try:
        result = recognizer.recognize_google(audio, language=LANGUAGE, show_all=True)
    except sr.UnknownValueError:
        return []
    except sr.RequestError as exc:
        print(f"[stt error] {exc}")
        return []
    if not result or "alternative" not in result:
        return []
    return [a["transcript"].lower() for a in result["alternative"] if "transcript" in a]


def heard_wake_word(alternatives) -> bool:
    for text in alternatives:
        for word in text.split():
            if difflib.get_close_matches(word, WAKE_WORDS, n=1, cutoff=0.75):
                return True
    return False


# ----------------------------- FREE API HELPERS -----------------------------

WMO = {
    0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast",
    45: "foggy", 48: "foggy", 51: "light drizzle", 53: "drizzle",
    55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 80: "rain showers",
    81: "rain showers", 82: "violent rain showers", 95: "a thunderstorm",
    96: "a thunderstorm with hail", 99: "a severe thunderstorm with hail",
}


def get_weather(city: str) -> str:
    try:
        geo = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1}, timeout=10).json()
        if not geo.get("results"):
            return f"I couldn't find a place called {city}."
        place = geo["results"][0]
        wx = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": place["latitude"], "longitude": place["longitude"],
                "current": "temperature_2m,weather_code,wind_speed_10m",
            }, timeout=10).json()["current"]
        sky = WMO.get(wx["weather_code"], "unsettled weather")
        return (f"In {place['name']} it is {wx['temperature_2m']} degrees Celsius "
                f"with {sky} and wind at {wx['wind_speed_10m']} kilometres per hour.")
    except Exception as exc:
        return f"Sorry, I couldn't fetch the weather. {exc}"


def wikipedia_summary(topic: str) -> str:
    try:
        search = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": topic,
                    "format": "json", "srlimit": 1},
            headers=HEADERS, timeout=10).json()
        hits = search["query"]["search"]
        if not hits:
            return f"I found nothing on Wikipedia about {topic}."
        title = hits[0]["title"]
        summary = requests.get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote_plus(title)}",
            headers=HEADERS, timeout=10).json()
        text = summary.get("extract", "")
        sentences = re.split(r"(?<=[.!?])\s+", text)
        return " ".join(sentences[:2]) or f"No summary available for {title}."
    except Exception as exc:
        return f"Sorry, Wikipedia lookup failed. {exc}"


def get_news(count: int = 5) -> str:
    try:
        xml = requests.get("https://feeds.bbci.co.uk/news/rss.xml",
                           headers=HEADERS, timeout=10).text
        titles = [i.findtext("title") for i in ET.fromstring(xml).iter("item")][:count]
        return "Top headlines. " + ". ".join(titles)
    except Exception as exc:
        return f"Sorry, I couldn't fetch the news. {exc}"


def get_joke() -> str:
    try:
        j = requests.get("https://official-joke-api.appspot.com/random_joke",
                         timeout=10).json()
        return f"{j['setup']} ... {j['punchline']}"
    except Exception:
        return "I'm out of jokes right now."


# ----------------------------- AI (xAI Grok) --------------------------------

_history = [{
    "role": "system",
    "content": ("You are Jarvis, a helpful voice assistant. Reply in at most "
                "two short spoken sentences. No markdown, no lists."),
}]


def ask_ai(question: str) -> str:
    if not XAI_API_KEY:
        return wikipedia_summary(question)
    _history.append({"role": "user", "content": question})
    try:
        resp = requests.post(
            f"{XAI_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {XAI_API_KEY}",
                     "Content-Type": "application/json"},
            json={"model": XAI_MODEL, "messages": _history[-11:], "max_tokens": 200},
            timeout=30)
        resp.raise_for_status()
        answer = resp.json()["choices"][0]["message"]["content"].strip()
        _history.append({"role": "assistant", "content": answer})
        return answer
    except Exception as exc:
        _history.pop()
        print(f"[ai error] {exc}")
        return wikipedia_summary(question)


# ----------------------------- COMMANDS -------------------------------------

EXIT_WORDS = {"exit", "quit", "goodbye", "bye", "shutdown", "stop"}


def best_match(text: str, choices, cutoff: float = 0.6):
    m = difflib.get_close_matches(text, list(choices), n=1, cutoff=cutoff)
    return m[0] if m else None


def process_command(cmd: str) -> bool:
    """Handle one command. Returns False when Jarvis should shut down."""
    cmd = cmd.strip().lower()
    if not cmd:
        speak("I didn't catch that.")
        return True

    words = set(cmd.split())

    if words & EXIT_WORDS:
        speak("Goodbye.")
        return False

    if "time" in words:
        speak(datetime.now().strftime("It is %I:%M %p."))
    elif "date" in words or "day" in words:
        speak(datetime.now().strftime("Today is %A, %d %B %Y."))

    elif cmd.startswith("open "):
        name = cmd[5:].replace(" dot com", "").replace(" ", "")
        match = best_match(name, SITES)
        if match:
            speak(f"Opening {match}.")
            webbrowser.open(SITES[match])
        else:
            speak(f"Opening {name}.")
            webbrowser.open(f"https://www.{name}.com")

    elif cmd.startswith(("search ", "google ")):
        query = cmd.split(" ", 1)[1].replace("for ", "", 1) if " " in cmd else ""
        speak(f"Searching Google for {query}.")
        webbrowser.open(f"https://www.google.com/search?q={quote_plus(query)}")

    elif cmd.startswith("play "):
        song = cmd[5:].replace(" on youtube", "").strip()
        match = best_match(song, music) if music else None
        if match:
            speak(f"Playing {match}.")
            webbrowser.open(music[match])
        else:
            speak(f"Searching YouTube for {song}.")
            webbrowser.open(
                f"https://www.youtube.com/results?search_query={quote_plus(song)}")

    elif "weather" in words:
        m = re.search(r"weather(?:\s+(?:in|for|at))?\s+(.+)", cmd)
        speak(get_weather(m.group(1) if m else DEFAULT_CITY))

    elif "news" in words or "headlines" in words:
        speak(get_news())

    elif "joke" in words:
        speak(get_joke())

    elif cmd.startswith("wikipedia "):
        speak(wikipedia_summary(cmd[10:]))

    else:
        speak(ask_ai(cmd))

    return True


# ----------------------------- MAIN LOOP ------------------------------------


def main() -> None:
    print("Calibrating microphone - stay quiet for a second...")
    try:
        calibrate()
    except Exception as exc:
        print(f"Microphone error: {exc}\nCheck your input device and permissions.")
        sys.exit(1)

    speak("Jarvis online.")
    if not XAI_API_KEY:
        print("[info] No XAI_API_KEY set - unknown questions fall back to Wikipedia.")

    running = True
    while running:
        try:
            print("\nWaiting for wake word...")
            audio = record_phrase(timeout=5, phrase_limit=4)
            if audio is None:
                continue
            if not heard_wake_word(transcribe(audio)):
                continue

            speak("Ya")
            audio = record_phrase(timeout=6, phrase_limit=10)
            if audio is None:
                speak("I didn't hear anything.")
                continue
            alternatives = transcribe(audio)
            if not alternatives:
                speak("Sorry, I couldn't understand that.")
                continue
            print(f"You: {alternatives[0]}")
            running = process_command(alternatives[0])

        except KeyboardInterrupt:
            speak("Shutting down.")
            break
        except Exception as exc:
            print(f"[error] {exc}")


if __name__ == "__main__":
    main()
