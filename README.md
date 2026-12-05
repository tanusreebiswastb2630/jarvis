# Jarvis Voice Assistant

A simple voice assistant written in Python. Say the wake word, give a command, and Jarvis answers out loud. It can open websites, search Google, play music, report the weather and news, tell jokes, and answer questions with an optional AI fallback.

## Features

- Wake word detection ("Jarvis"), with tolerance for common mishearings
- Automatic microphone calibration to background noise
- Speech recognition with Google's free service (set to Indian English, `en-IN`)
- Offline text-to-speech with `pyttsx3`
- Open websites, Google search, YouTube music search
- Weather (Open-Meteo), Wikipedia summaries, BBC headlines, jokes. No API keys needed.
- Optional AI answers through the xAI Grok API, with short conversation memory

## Requirements

- Python 3.14 (also expected to work on 3.12 and 3.13)
- A working microphone and speakers
- Internet connection (for speech recognition and the web features)
- VS Code with the Python extension (recommended)

The microphone uses `sounddevice`, so PyAudio is not needed. PyAudio has no prebuilt Python 3.14 wheels.

## Setup

1. Clone the repo and open the folder in VS Code.

   ```
   git clone https://github.com/tanusreebiswastb2630/jarvis.git
   cd jarvis
   ```

2. Create a virtual environment and install the packages.

   ```
   py -3.14 -m venv .venv
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
   ```

   On macOS or Linux:

   ```
   python3.14 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

3. In VS Code, press Ctrl+Shift+P, choose **Python: Select Interpreter**, and pick the one inside `.venv`.

4. Create your settings file by copying `.env.example` to `.env`, then edit it:

   ```
   XAI_API_KEY=your_key_here
   XAI_MODEL=grok-4
   DEFAULT_CITY=Kolkata
   ```

   The API key is optional. Without it, unknown questions fall back to Wikipedia. Never commit `.env`; it is already listed in `.gitignore`.

## Run

Press F5 in VS Code (the "Run Jarvis" configuration), or run:

```
python jarvis.py
```

Stay quiet for a second while the microphone calibrates. When you see "Waiting for wake word...", say **"Jarvis"**. After it replies "Ya", say a command.

## Example commands

| Say | What happens |
| --- | --- |
| "what time is it" / "what's the date" | Speaks the time or date |
| "open youtube" / "open github" | Opens the site in your browser |
| "search for python tutorials" | Google search |
| "play lofi" | Opens a matching link from `musicLibrary.py`, or searches YouTube |
| "weather" / "weather in Delhi" | Current weather |
| "news" | Top five BBC headlines |
| "tell me a joke" | Random joke |
| "wikipedia black holes" | Short Wikipedia summary |
| anything else | Sent to the AI (or Wikipedia if no key is set) |
| "goodbye" | Exits (Ctrl+C also works) |

Add your own songs by editing the `music` dictionary in `musicLibrary.py`.

## Project files

| File | Purpose |
| --- | --- |
| `jarvis.py` | Main program |
| `musicLibrary.py` | Your song names and links |
| `requirements.txt` | Python packages |
| `.env.example` | Template for your settings |
| `.vscode/` | Recommended extensions and the F5 launch config |
| `.github/workflows/check.yml` | Automatic syntax and error check on every push |

## Troubleshooting

- **`pip.exe` blocked by an Application Control policy:** run `python -m pip install -r requirements.txt` instead of `pip install`.
- **Microphone error on start:** allow microphone access for desktop apps (Windows: Settings > Privacy & security > Microphone) and check your default input device.
- **`ModuleNotFoundError`:** activate the virtual environment and select it as the VS Code interpreter.
- **Wake word is missed or triggered by noise:** change the `2.5` multiplier in `calibrate()` in `jarvis.py`.
- **No speech on Linux:** install `espeak-ng` (`sudo apt install espeak-ng`).
- **AI replies fail:** check the model name at docs.x.ai and update `XAI_MODEL` in `.env`.

## Known limitations

- Commands are matched by keywords, so a sentence containing words like "time" or "stop" may trigger the wrong command.
- No reminders, timers, or volume control yet.
- The voice loop needs a real microphone, so it cannot run on GitHub Actions. The automated check only verifies syntax and basic errors.
