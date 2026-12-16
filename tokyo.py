import os
import sys
import asyncio
import time
import random
import subprocess
import webbrowser
from datetime import datetime

from playsound import playsound
import edge_tts
import speech_recognition
import pywhatkit
import requests
import openai
import cv2

from Codes.faceRec import identify_user, faceRecognition, release_camera
from config import apikey
import emotion
from speech_control import play_with_barge_in

os.system("title Tokyo - A Personal Assistant")
if os.path.exists("./SoundEffects/start3.mp3"):
    try:
        playsound("./SoundEffects/start3.mp3", False)
    except Exception:
        pass


openai.api_key = apikey
VOICE = "en-US-AriaNeural"
WEATHER_API_KEY = "baecdbf7f75171e614a981fc4acba560"

emotionin = "neutral"
user = "guest"
chat_history = [{"role": "system", "content": "You are Tokyo, a helpful personal voice assistant. Keep replies concise and conversational."}]


def Speak(audio, disableBackground=True):
    try:
        if not audio or not str(audio).strip():
            return
        audio_str = str(audio).strip()
        temp_file = f"voice_{random.randint(1000, 9999)}.mp3"
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        communicate = edge_tts.Communicate(audio_str, VOICE)
        loop.run_until_complete(communicate.save(temp_file))
        loop.close()

        play_with_barge_in(temp_file, lang="en")
        try:
            if os.path.exists(temp_file):
                os.remove(temp_file)
        except Exception:
            pass
    except Exception as e:
        print(f"[Speech Error] {e}")


def takecommand():
    try:
        command = speech_recognition.Recognizer()
        with speech_recognition.Microphone() as source:
            command.energy_threshold = 3500
            command.dynamic_energy_threshold = True
            print('\033[36m' + "Listening...")
            audio = command.listen(source, phrase_time_limit=15)

            try:
                print('\033[31m' + "Recognizing...")
                query = command.recognize_google(audio, language="en-US").lower()
                print('\033[33m' + "You Said: " + '\033[37m' + f"{query}")
                return query.lower()
            except Exception:
                return ""
    except Exception as error:
        print(f"[Microphone Error] {error}")
        time.sleep(1)
        return ""


# ==========================================================
# 7. Face Recognition & 8. Emotion Detection (Startup)
# ==========================================================
def CheckSecurity():
    detected_user = 'guest'
    try:
        face_names = identify_user(max_attempts=20, show_window=True)
        print(face_names)
        known = [n for n in face_names if n != 'Unknown']
        if known:
            detected_user = " ".join(known)
    except Exception as e:
        print(f"[Security Check Error] {e}")
    finally:
        release_camera()
    return detected_user


def greeting():
    now = datetime.now()
    hour = now.hour
    time = now.strftime("%I:%M %p")

    if 5 <= hour < 12:
        greeting_text = "Good morning"
    elif 12 <= hour < 17:
        greeting_text = "Good afternoon"
    elif 17 <= hour < 21:
        greeting_text = "Good evening"
    else:
        greeting_text = "Good night"

    Speak(f"{greeting_text} {user}. The time is {time}.", True)


def emotionSpeak():
    global emotionin
    try:
        emotionin = emotion.emotion1()
    except Exception:
        emotionin = "neutral"

    responses = {
        "sad": "Dear, why are you sad?",
        "happy": "When you are happy, you look beautiful.",
        "neutral": "You are lucky, you are different from other people.",
        "disgust": "You look disgusted, is everything alright?",
        "angry": "Why are you angry? Take a deep breath.",
        "surprise": "Surprises don't always bring joy, always stay prepared.",
    }
    if emotionin in responses:
        Speak(responses[emotionin])

    Speak("I am always ready for you, what can I do for you?")


# ==========================================================
# 10. Real-Time Chat (OpenAI)
# ==========================================================
_chat_bot = None


def _get_chat_bot():
    global _chat_bot
    if _chat_bot is None:
        from ai_chat import RealTimeChat
        _chat_bot = RealTimeChat(lang="en")
    return _chat_bot


def chat(command):
    clean_cmd = command.replace("tokyo", "").strip()
    if not clean_cmd:
        Speak("Yes sir, how can I help you?")
        return ""

    try:
        reply = _get_chat_bot().ask(clean_cmd)
        if reply:
            print('\033[32m' + "Tokyo: " + '\033[37m' + f"{reply}")
            Speak(reply, True)
        return reply
    except Exception as e:
        print(f"[Real-Time Chat Error] {e}")
        Speak("Sorry sir, I cannot connect to the AI chat service right now.")
        return ""


def openAI(speech):
    return chat(speech)
# ==========================================================
# 3. Weather Forecast Helper
# ==========================================================
def get_weather(query):
    city = "Bangladesh"
    for marker in ("weather forecast in ", "weather in ", "temperature in ", "forecast in "):
        if marker in query:
            extracted = query.split(marker, 1)[1].replace("tokyo", "").strip()
            if extracted:
                city = extracted
            break

    try:
        url = f"https://api.openweathermap.org/data/2.5/weather?units=metric&q={city}&appid={WEATHER_API_KEY}"
        data = requests.get(url, timeout=10).json()
        if str(data.get("cod")) != "200":
            Speak(f"Sorry sir, I could not find weather data for {city}.")
            return

        temp = int(data["main"]["temp"])
        humidity = data["main"]["humidity"]
        description = data["weather"][0]["description"]
        print(f"{city}: {temp} degree, {humidity}%, sky {description}")
        Speak(f"The temperature in {city} is {temp} degrees Celsius, humidity is {humidity} percent, and the sky has {description}.")

        if "forecast" in query:
            f_url = f"https://api.openweathermap.org/data/2.5/forecast?units=metric&q={city}&cnt=4&appid={WEATHER_API_KEY}"
            f_data = requests.get(f_url, timeout=10).json()
            if str(f_data.get("cod")) == "200" and f_data.get("list"):
                next_slot = f_data["list"][0]
                next_temp = int(next_slot["main"]["temp"])
                next_desc = next_slot["weather"][0]["description"]
                Speak(f"The upcoming forecast expects around {next_temp} degrees with {next_desc}.")
    except Exception as e:
        print(f"[Weather Error] {e}")
        Speak("Sorry sir, I could not retrieve the weather forecast right now.")


# ==========================================================
# 11. Local Computer Automation
# ==========================================================
def computerAutomation(query):
    """Perform safe local Windows automation from a voice command.

    Supported actions: lock the computer, take a screenshot, volume up/down,
    mute/unmute, battery status, show desktop, minimize all windows, and open
    Task Manager, Calculator, Notepad, File Explorer, Control Panel, or Settings.
    """
    q = str(query or "").lower().strip()
    if not q:
        return False

    try:
        import ctypes

        # Lock the workstation.
        if any(phrase in q for phrase in (
            "lock computer", "lock the computer", "lock my computer",
            "lock pc", "lock my pc", "lock screen", "lock windows",
        )):
            if ctypes.windll.user32.LockWorkStation():
                Speak("Locking your computer, sir.")
            else:
                Speak("Sorry sir, I could not lock the computer.")
            return True

        # Save a screenshot to Pictures\Tokyo_Screenshots.
        if any(phrase in q for phrase in ("screenshot", "screen shot", "capture screen")):
            from PIL import ImageGrab
            folder = os.path.join(os.path.expanduser("~"), "Pictures", "Tokyo_Screenshots")
            os.makedirs(folder, exist_ok=True)
            filename = os.path.join(folder, f"Tokyo_{datetime.now():%Y%m%d_%H%M%S}.png")
            ImageGrab.grab(all_screens=True).save(filename)
            print(f"[Screenshot] {filename}")
            Speak("Screenshot taken and saved in the Pictures folder, sir.")
            return True

        # Volume and mute keys.
        if "volume" in q or "mute" in q or "louder" in q or "quieter" in q:
            user32 = ctypes.windll.user32
            vk_mute, vk_down, vk_up = 0xAD, 0xAE, 0xAF
            times = 1
            if "unmute" in q or "mute" in q:
                vk = vk_mute
                message = "Mute toggled, sir."
            elif "down" in q or "decrease" in q or "lower" in q or "quieter" in q:
                vk = vk_down
                times = 5
                message = "Volume decreased, sir."
            elif "up" in q or "increase" in q or "raise" in q or "louder" in q:
                vk = vk_up
                times = 5
                message = "Volume increased, sir."
            else:
                Speak("Please say volume up, volume down, mute, or unmute, sir.")
                return True
            for _ in range(times):
                user32.keybd_event(vk, 0, 0, 0)
                user32.keybd_event(vk, 0, 2, 0)
                time.sleep(0.05)
            Speak(message)
            return True

        # Battery / AC power status.
        if any(phrase in q for phrase in (
            "battery status", "battery level", "check battery", "power status",
        )):
            class SYSTEM_POWER_STATUS(ctypes.Structure):
                _fields_ = [
                    ("ACLineStatus", ctypes.c_byte),
                    ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte),
                    ("Reserved1", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong),
                    ("BatteryFullLifeTime", ctypes.c_ulong),
                ]

            status = SYSTEM_POWER_STATUS()
            if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
                Speak("Sorry sir, I could not read the battery status.")
            elif status.BatteryLifePercent == 255:
                Speak("This device does not report a battery, sir.")
            elif status.ACLineStatus == 1:
                Speak(f"Battery is at {int(status.BatteryLifePercent)} percent and the charger is connected, sir.")
            else:
                Speak(f"Battery is at {int(status.BatteryLifePercent)} percent and running on battery, sir.")
            return True

        # Show the desktop or minimize all windows.
        if "show desktop" in q or "minimize all" in q:
            user32 = ctypes.windll.user32
            key = 0x44 if "show desktop" in q else 0x4D
            user32.keybd_event(0x5B, 0, 0, 0)
            user32.keybd_event(key, 0, 0, 0)
            user32.keybd_event(key, 0, 2, 0)
            user32.keybd_event(0x5B, 0, 2, 0)
            Speak("Showing the desktop, sir." if "show desktop" in q else "Minimizing all windows, sir.")
            return True

        # Open common Windows tools.
        apps = (
            ("task manager", ["taskmgr.exe"], "Task Manager"),
            ("calculator", ["calc.exe"], "Calculator"),
            ("notepad", ["notepad.exe"], "Notepad"),
            ("file explorer", ["explorer.exe"], "File Explorer"),
            ("control panel", ["control.exe"], "Control Panel"),
        )
        for phrase, command, name in apps:
            if phrase in q:
                subprocess.Popen(command)
                Speak(f"Opening {name}, sir.")
                return True

        if "settings" in q:
            os.startfile("ms-settings:")
            Speak("Opening Windows Settings, sir.")
            return True

        Speak("I can lock the computer, take a screenshot, control volume, check the battery, "
              "show the desktop, minimize all windows, or open Task Manager, Calculator, Notepad, "
              "File Explorer, Control Panel, and Settings, sir.")
        return False

    except Exception as e:
        print(f"[Computer Automation Error] {e}")
        Speak("Sorry sir, I could not complete that computer task.")
        return False


# ==========================================================
# 12. Open Software (opening only, never closes anything)
# ==========================================================
def openSoftware(query):
    """Open an installed Windows application by name.

    This function only launches software. It never terminates, kills, or
    closes any running program.
    """
    q = str(query or "").lower().strip()
    if not q:
        return False

    # Remove the leading action word and any polite filler.
    name = q
    for prefix in ("please ", "tokyo "):
        if name.startswith(prefix):
            name = name[len(prefix):].strip()
    for prefix in ("open ", "launch ", "run ", "start "):
        if name.startswith(prefix):
            name = name[len(prefix):].strip()
            break
    for fill in ("the ", "app ", "application ", "software ", "program "):
        if name.startswith(fill):
            name = name[len(fill):].strip()
    name = name.replace(" for me", "").replace(" please", "").strip()
    for suffix in (" app", " application", " software", " program"):
        if name.endswith(suffix):
            name = name[: -len(suffix)].strip()

    if not name or name in ("open", "launch", "run", "start"):
        Speak("Which application would you like me to open, sir?")
        return False

    aliases = {
        "google chrome": "chrome",
        "chrome": "chrome",
        "microsoft edge": "msedge",
        "edge": "msedge",
        "firefox": "firefox",
        "microsoft word": "winword",
        "word": "winword",
        "microsoft excel": "excel",
        "excel": "excel",
        "microsoft powerpoint": "powerpnt",
        "powerpoint": "powerpnt",
        "microsoft outlook": "outlook",
        "outlook": "outlook",
        "onenote": "onenote",
        "microsoft teams": "ms-teams:",
        "teams": "ms-teams:",
        "visual studio code": "code",
        "vs code": "code",
        "vscode": "code",
        "spotify": "spotify",
        "vlc": "vlc",
        "whatsapp desktop": "whatsapp",
        "whatsapp": "whatsapp",
        "telegram": "telegram",
        "discord": "discord",
        "zoom": "zoom",
        "steam": "steam:",
        "paint": "mspaint",
        "wordpad": "write",
        "calculator": "calc",
        "calc": "calc",
        "notepad": "notepad",
        "command prompt": "cmd",
        "cmd": "cmd",
        "powershell": "powershell",
        "file explorer": "explorer",
        "explorer": "explorer",
        "task manager": "taskmgr",
        "taskmgr": "taskmgr",
        "control panel": "control",
        "snipping tool": "snippingtool",
        "settings": "ms-settings:",
        "microsoft store": "ms-windows-store:",
        "store": "ms-windows-store:",
        "camera": "microsoft.windows.camera:",
        "photos": "ms-photos:",
        "clock": "ms-clock:",
    }
    target = aliases.get(name, name)

    try:
        import shutil

        # 1. Look for the executable on PATH.
        exe = shutil.which(target) or shutil.which(target + ".exe")
        if exe:
            subprocess.Popen([exe])
            Speak(f"Opening {name}, sir.")
            return True

        # 2. Let Windows resolve registered applications (App Paths, protocols).
        for candidate in (target, target + ".exe"):
            try:
                os.startfile(candidate)
                Speak(f"Opening {name}, sir.")
                return True
            except OSError:
                continue

        # 3. Final fallback: use the Start menu search, then press Enter.
        import pyautogui
        pyautogui.press("win")
        time.sleep(0.6)
        pyautogui.write(target, interval=0.03)
        time.sleep(0.8)
        pyautogui.press("enter")
        Speak(f"Searching for {name} and opening it, sir.")
        return True

    except Exception as e:
        print(f"[Open Software Error] {e}")
        Speak(f"Sorry sir, I could not find an application called {name}.")
        return False


# ==========================================================
# 13. Reminders & Alarms
# ==========================================================
_scheduled_reminders = []


def setReminder(query):
    """Set a spoken reminder or alarm for a future time."""
    q = str(query or "").lower().strip()
    if not q:
        return False

    try:
        import re
        import threading
        from datetime import timedelta, time as clock_time

        now = datetime.now()
        seconds = None
        due = None

        delay = re.search(r"\bin\s+(\d+)\s*(second|minute|hour)s?\b", q)
        if delay:
            amount = int(delay.group(1))
            factor = {"second": 1, "minute": 60, "hour": 3600}[delay.group(2)]
            seconds = amount * factor
            due = now + timedelta(seconds=seconds)
        else:
            relaxed = {
                "in half an hour": 1800,
                "in a minute": 60, "in one minute": 60,
                "in an hour": 3600, "in one hour": 3600,
            }
            for phrase, value in relaxed.items():
                if phrase in q:
                    seconds = value
                    due = now + timedelta(seconds=value)
                    break

        if due is None:
            when = re.search(r"\b(?:at|for)\s+(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\b", q)
            if not when:
                Speak("Please tell me when to remind you, sir. For example, remind me to call mom in ten minutes.")
                return False
            hour = int(when.group(1))
            minute = int(when.group(2) or 0)
            meridian = (when.group(3) or "").replace(".", "")
            if meridian == "pm" and hour < 12:
                hour += 12
            if meridian == "am" and hour == 12:
                hour = 0
            due = datetime.combine(now.date(), clock_time(hour % 24, minute))
            if "tomorrow" in q:
                due += timedelta(days=1)
            elif due <= now:
                due += timedelta(days=1)
            seconds = max(1, int((due - now).total_seconds()))

        task = q
        for lead in (
            "set a reminder to ", "set a reminder for ", "set a reminder ",
            "set reminder to ", "set reminder for ", "set reminder ",
            "remind me to ", "remind me ", "reminder to ",
            "set an alarm for ", "set an alarm to ", "set an alarm ",
            "set alarm for ", "set alarm to ", "set alarm ",
            "wake me up at ", "wake me up ", "alarm at ", "alarm for ", "alarm ",
        ):
            if task.startswith(lead):
                task = task[len(lead):].strip()
                break

        task = re.sub(r"\bin\s+(?:\d+|a|an|one|half\s+an)\s*(?:second|minute|hour)s?\b", "", task)
        task = re.sub(r"\b(?:at|for)\s+\d{1,2}(?:[:.]\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?\b", "", task)
        task = re.sub(r"\b(?:today|tomorrow)\b", "", task)
        task = re.sub(r"\s+", " ", task).strip(" ,.-")

        is_alarm = "alarm" in q or "wake me up" in q
        if not task:
            task = "your alarm" if is_alarm else "your reminder"

        def _fire():
            Speak(f"Alarm, sir: {task}" if is_alarm else f"Reminder, sir: {task}")
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, task, "Tokyo Reminder", 0x40 | 0x10000 | 0x40000)
            except Exception:
                pass

        timer = threading.Timer(seconds, _fire)
        timer.daemon = True
        timer.start()
        _scheduled_reminders.append(timer)

        if is_alarm:
            Speak(f"Alarm set for {due.strftime('%I:%M %p')}, sir.")
        else:
            Speak(f"Okay sir, I will remind you to {task} at {due.strftime('%I:%M %p')}.")
        return True

    except Exception as e:
        print(f"[Reminder Error] {e}")
        Speak("Sorry sir, I could not set that reminder.")
        return False


# ==========================================================
# 14a. Reliable WhatsApp desktop automation
# ==========================================================
def _whatsapp_windows():
    """Return visible windows whose title mentions WhatsApp as (hwnd, title)."""
    import ctypes
    from ctypes import wintypes

    found = []
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value
        if "whatsapp" in title.lower():
            found.append((hwnd, title))
        return True

    try:
        user32.EnumWindows(callback_type(_callback), 0)
    except Exception as e:
        print(f"[WhatsApp Window Error] {e}")
    return found


def _whatsapp_window_title(hwnd):
    try:
        import ctypes
        user32 = ctypes.windll.user32
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value
    except Exception:
        return ""


def _whatsapp_is_web(title):
    title = str(title or "").lower()
    return any(name in title for name in ("chrome", "edge", "firefox", "opera", "brave", " web"))


def _launch_whatsapp():
    """Launch the WhatsApp desktop app, then fall back to the whatsapp: protocol."""
    import glob

    candidates = [
        os.path.expandvars(r"%LOCALAPPDATA%\WhatsApp\WhatsApp.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\WhatsApp\WhatsApp.exe"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\WhatsApp\WhatsApp.exe"),
    ]
    candidates += glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\WhatsApp\app-*\WhatsApp.exe"))

    for path in candidates:
        if path and os.path.exists(path):
            try:
                os.startfile(path)
                return True
            except Exception:
                continue

    try:
        os.startfile("whatsapp:")
        return True
    except Exception:
        pass

    try:
        webbrowser.open("https://web.whatsapp.com")
    except Exception:
        pass
    return False


def _whatsapp_ensure_open(timeout=35):
    """Wait for WhatsApp, bring it to the foreground, and report (hwnd, title, is_web)."""
    import ctypes

    user32 = ctypes.windll.user32
    deadline = time.time() + timeout
    launched = False

    while time.time() < deadline:
        windows = _whatsapp_windows()
        if windows:
            desktop = [item for item in windows if not _whatsapp_is_web(item[1])]
            hwnd, title = (desktop or windows)[0]
            is_web = not desktop

            try:
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
            time.sleep(0.6)

            if user32.GetForegroundWindow() != hwnd:
                # Windows sometimes refuses foreground changes; the ALT tap unlocks it.
                try:
                    user32.keybd_event(0x12, 0, 0, 0)
                    user32.keybd_event(0x12, 0, 2, 0)
                    user32.SetForegroundWindow(hwnd)
                except Exception:
                    pass
                time.sleep(0.5)

            if user32.GetForegroundWindow() == hwnd:
                return hwnd, title, is_web

        if not launched:
            _launch_whatsapp()
            launched = True

        time.sleep(1.0)

    return None, None, False


def _whatsapp_is_foreground(hwnd):
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def _whatsapp_window_rect(hwnd):
    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG),
            ]

        rect = RECT()
        if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return rect
    except Exception:
        pass
    return None


def _whatsapp_open_chat(name):
    """Search for a contact and open the first matching chat. Returns (hwnd, ok)."""
    import pyautogui

    hwnd, title, is_web = _whatsapp_ensure_open()
    if not hwnd:
        Speak("Sorry sir, I could not open WhatsApp.")
        return None, False
    if is_web:
        Speak("Sir, please open the WhatsApp desktop app. Browser automation is not reliable.")
        return hwnd, False
    if not _whatsapp_is_foreground(hwnd):
        Speak("Sorry sir, WhatsApp is not in the foreground, so I stopped.")
        return hwnd, False

    try:
        pyautogui.hotkey("ctrl", "f")  # WhatsApp desktop search
        time.sleep(0.6)
        if not _whatsapp_is_foreground(hwnd):
            Speak("Sorry sir, WhatsApp lost focus while searching.")
            return hwnd, False
        if not _whatsapp_paste(name):
            pyautogui.write(str(name), interval=0.03)
        time.sleep(1.6)
        pyautogui.press("enter")
        time.sleep(1.4)
    except Exception as e:
        print(f"[WhatsApp Search Error] {e}")
        Speak("Sorry sir, I could not search for that contact.")
        return hwnd, False

    if not _whatsapp_is_foreground(hwnd):
        Speak("Sorry sir, WhatsApp lost focus, so I stopped before typing the message.")
        return hwnd, False
    return hwnd, True


def _whatsapp_click_message_box(hwnd):
    """Click the message input using the live window size, never fixed pixels."""
    import pyautogui

    rect = _whatsapp_window_rect(hwnd)
    if rect is None:
        return False
    width = rect.right - rect.left
    x = rect.left + int(width * 0.55)
    y = rect.bottom - 45
    try:
        pyautogui.click(x=x, y=y)
        time.sleep(0.4)
        return True
    except Exception as e:
        print(f"[WhatsApp Click Error] {e}")
        return False


def _whatsapp_paste(text):
    """Paste text through the clipboard so accents, emoji and newlines survive."""
    import pyautogui

    text = str(text)
    root = None
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.4)
        return True
    except Exception as e:
        print(f"[WhatsApp Clipboard Error] {e}")
        try:
            pyautogui.write(text, interval=0.02)
            return True
        except Exception:
            return False
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass


def _whatsapp_send(name, message):
    """Send a WhatsApp message to a contact by name."""
    try:
        hwnd, ok = _whatsapp_open_chat(name)
        if not ok or not hwnd:
            return False
        if not _whatsapp_click_message_box(hwnd):
            Speak("Sorry sir, I could not find the message box.")
            return False
        if not _whatsapp_is_foreground(hwnd):
            Speak("Sorry sir, WhatsApp lost focus, so I did not send the message.")
            return False
        if not _whatsapp_paste(message):
            Speak("Sorry sir, I could not type the message.")
            return False

        import pyautogui
        pyautogui.press("enter")
        time.sleep(0.9)
        Speak(f"Message sent to {name}, sir.")
        return True

    except Exception as e:
        print(f"[WhatsApp Send Error] {e}")
        Speak("Sorry sir, I could not send the WhatsApp message.")
        return False


def _whatsapp_open_chat_only(name):
    """Open a contact's chat and leave the cursor in the message box."""
    try:
        hwnd, ok = _whatsapp_open_chat(name)
        if not ok or not hwnd:
            return False
        _whatsapp_click_message_box(hwnd)
        Speak(f"Opened the WhatsApp chat with {name}, sir.")
        return True
    except Exception as e:
        print(f"[WhatsApp Chat Error] {e}")
        Speak("Sorry sir, I could not open that WhatsApp chat.")
        return False


def _whatsapp_call(name):
    """Open a contact's chat and click the voice call button using live geometry."""
    try:
        import pyautogui

        hwnd, ok = _whatsapp_open_chat(name)
        if not ok or not hwnd:
            return False

        rect = _whatsapp_window_rect(hwnd)
        if rect is None:
            Speak("Sorry sir, I could not locate the WhatsApp window.")
            return False

        # Header buttons sit proportionally below the title bar, near the right edge.
        x = rect.right - 120
        y = rect.top + 55
        pyautogui.click(x=x, y=y)
        time.sleep(1.0)
        Speak(f"Starting a WhatsApp call with {name}, sir.")
        return True

    except Exception as e:
        print(f"[WhatsApp Call Error] {e}")
        Speak("Sorry sir, I could not place the WhatsApp call.")
        return False


# ==========================================================
# 14. Sending & Receiving Messages
# ==========================================================
def messageAutomation(query):
    """Send a WhatsApp message or check for received messages."""
    q = str(query or "").lower().strip()
    if not q:
        return False

    try:
        import re

        receive_triggers = (
            "check messages", "check my messages", "read my messages", "read messages",
            "unread messages", "any new messages", "any messages", "receive messages",
            "new messages", "check whatsapp", "whatsapp messages",
        )
        is_send = q.startswith((
            "send ", "text ", "message ", "whatsapp message ", "whatsapp text ",
        ))

        # --- Receiving / checking messages ---
        if not is_send and any(phrase in q for phrase in receive_triggers):
            hwnd, title, _is_web = _whatsapp_ensure_open(timeout=20)
            if not hwnd:
                Speak("Sorry sir, I could not open WhatsApp to check your messages.")
                return False

            unread = re.search(r"\((\d+)\)", title or "")
            if unread and int(unread.group(1)) > 0:
                Speak(f"You have {unread.group(1)} unread WhatsApp messages, sir.")
            else:
                Speak("WhatsApp is open, sir. I do not see an unread count, so please check the chat list.")
            return True

        # --- Sending a message ---
        contact = ""
        message = ""

        saying = re.search(r"\b(?:saying|that says|with the message)\s+(.+)$", q)
        head = q
        if saying:
            message = saying.group(1).strip()
            head = q[:saying.start()].strip()

        for pattern in (
            r"(?:send\s+)?(?:a\s+|an\s+)?(?:whatsapp\s+)?(?:message|text)\s+to\s+(.+)",
            r"send\s+(.+?)\s+a\s+(?:whatsapp\s+)?(?:message|text)",
            r"(?:message|text)\s+(.+)",
        ):
            match = re.search(pattern, head)
            if match:
                contact = match.group(1).strip()
                break

        if not contact:
            match = re.search(r"send\s+(.+?)\s+to\s+(.+)", head)
            if match:
                if not message:
                    message = match.group(1).strip()
                contact = match.group(2).strip()

        contact = re.sub(r"\b(?:on|via)\s+whatsapp\b", "", contact).strip(" ,.?!")
        message = re.sub(r"\s+", " ", message).strip(" ,")

        if not contact:
            Speak("Whom should I send the message to, sir?")
            contact = (takecommand() or "").strip()
        if not contact:
            Speak("Sorry sir, I did not catch the contact name.")
            return False

        if not message:
            Speak(f"What message should I send to {contact}?")
            message = (takecommand() or "").strip()
        if not message:
            Speak("Sorry sir, I did not catch the message.")
            return False

        return _whatsapp_send(contact, message)

    except Exception as e:
        print(f"[Message Automation Error] {e}")
        Speak("Sorry sir, I could not complete the messaging task.")
        return False


# ==========================================================
# 15. Calendar Entries
# ==========================================================
def createCalendarEntry(query):
    """Create a local calendar entry (.ics) and open it in the default calendar app."""
    q = str(query or "").lower().strip()
    if not q:
        return False

    try:
        import re
        from datetime import timedelta, time as clock_time

        now = datetime.now()
        event_date = now.date()

        weekdays = {
            "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6,
        }
        months = {
            "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
            "june": 6, "july": 7, "august": 8, "september": 9,
            "october": 10, "november": 11, "december": 12,
        }

        date_found = False
        if "day after tomorrow" in q:
            event_date = now.date() + timedelta(days=2)
            date_found = True
        elif "tomorrow" in q:
            event_date = now.date() + timedelta(days=1)
            date_found = True
        elif "today" in q:
            date_found = True
        else:
            for name, index in weekdays.items():
                if re.search(r"\b" + name + r"\b", q):
                    days_ahead = (index - now.weekday()) % 7 or 7
                    event_date = now.date() + timedelta(days=days_ahead)
                    date_found = True
                    break

            if not date_found:
                match = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", q)
                if match:
                    event_date = datetime(int(match.group(1)), int(match.group(2)), int(match.group(3))).date()
                    date_found = True

            if not date_found:
                match = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", q)
                if match:
                    month, day = int(match.group(1)), int(match.group(2))
                    year = int(match.group(3)) if match.group(3) else now.year
                    if year < 100:
                        year += 2000
                    event_date = datetime(year, month, day).date()
                    if not match.group(3) and event_date < now.date():
                        event_date = datetime(year + 1, month, day).date()
                    date_found = True

            if not date_found:
                month_names = "|".join(months)
                match = re.search(
                    r"\b(" + month_names + r")\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?", q
                )
                if match:
                    month, day = months[match.group(1)], int(match.group(2))
                    year = int(match.group(3)) if match.group(3) else now.year
                    event_date = datetime(year, month, day).date()
                    if not match.group(3) and event_date < now.date():
                        event_date = datetime(year + 1, month, day).date()
                    date_found = True
                else:
                    match = re.search(
                        r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + month_names + r")\b", q
                    )
                    if match:
                        day, month = int(match.group(1)), months[match.group(2)]
                        event_date = datetime(now.year, month, day).date()
                        if event_date < now.date():
                            event_date = datetime(now.year + 1, month, day).date()
                        date_found = True

        hour, minute = (9, 0) if event_date != now.date() else ((now.hour + 1) % 24, 0)

        when = re.search(r"\b(?:at|from)\s+(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\b", q)
        if not when:
            when = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b", q)
        if when:
            hour = int(when.group(1))
            minute = int(when.group(2) or 0)
            meridian = (when.group(3) or "").replace(".", "")
            if meridian == "pm" and hour < 12:
                hour += 12
            if meridian == "am" and hour == 12:
                hour = 0

        start = datetime.combine(event_date, clock_time(hour % 24, minute))
        if start <= now:
            start += timedelta(days=1)

        duration = timedelta(hours=1)
        length = re.search(r"\bfor\s+(\d+)\s*(minute|hour)s?\b", q)
        if length:
            amount = int(length.group(1))
            duration = timedelta(minutes=amount) if length.group(2) == "minute" else timedelta(hours=amount)
        end = start + duration

        title = q
        for lead in (
            "create a calendar entry ", "create a calendar event ",
            "add a calendar entry ", "add a calendar event ",
            "create calendar entry ", "create calendar event ",
            "add this to my calendar ", "add to my calendar ", "add to calendar ",
            "schedule a meeting called ", "schedule a meeting ", "schedule an event ",
            "create an event ", "add an event ", "new calendar entry ",
            "new event ", "add event ", "appointment ",
        ):
            if title.startswith(lead):
                title = title[len(lead):].strip()
                break

        title = re.sub(r"^(?:called|titled|named)\s+", "", title)
        title = re.split(r"\b(?:on|at|from|tomorrow|today|next)\b", title)[0].strip(" ,.-")

        if not title:
            Speak("What should I call the calendar entry, sir?")
            title = (takecommand() or "Tokyo calendar entry").strip()

        folder = os.path.join(os.path.expanduser("~"), "Documents", "Tokyo_Calendar")
        os.makedirs(folder, exist_ok=True)
        ics_path = os.path.join(folder, "Tokyo_" + start.strftime("%Y%m%d_%H%M%S") + ".ics")

        def _escape(value):
            return (str(value).replace("\\", "\\\\").replace(";", "\\;")
                    .replace(",", "\\,").replace("\n", "\\n"))

        stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        ics = "\r\n".join([
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Tokyo Personal Assistant//EN",
            "CALSCALE:GREGORIAN",
            "BEGIN:VEVENT",
            f"UID:tokyo-{start.strftime('%Y%m%d%H%M%S')}@tokyo.local",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{start.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND:{end.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{_escape(title)}",
            "DESCRIPTION:Created by Tokyo",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ])

        with open(ics_path, "w", encoding="utf-8", newline="") as file_handle:
            file_handle.write(ics)

        try:
            os.startfile(ics_path)
        except Exception:
            pass

        Speak(
            f"Creating the calendar entry {title} on {start.strftime('%A, %B %d')} "
            f"at {start.strftime('%I:%M %p')}, sir."
        )
        return True

    except Exception as e:
        print(f"[Calendar Error] {e}")
        Speak("Sorry sir, I could not create that calendar entry.")
        return False


def aiControl(query):
    """Control the PC through ai_control.py (volume, power, files, apps, keys).

    Returns True when the command was handled, False so the caller can fall
    back to normal conversation.
    """
    try:
        from ai_control import handle_command
        result = handle_command(query, speak=Speak, listen=takecommand)
        return bool(result.get("handled"))
    except Exception as e:
        print(f"[AI Control Error] {e}")
        return False


# ==========================================================
# Command Dispatcher
# ==========================================================
def respond(query):
    global chat_history

    # --- Basic Conversation ---
    if query == "tokyo":
        Speak("Yes sir")
    elif query in ("ok tokyo", "okay tokyo", "ok tokyo stop", "stop talking", "stop speaking"):
        Speak("Okay sir")
    elif query in ("hello", "hi", "hello tokyo", "hi tokyo"):
        Speak("Hello sir")
    elif "how are you" in query or "are you ok" in query:
        Speak("I am fine sir, what about you?")
    elif "what is your name" in query or "what's your name" in query or "who are you" in query:
        Speak("My name is Tokyo sir")
    elif "thanks" in query or "thank you" in query:
        Speak("Anytime sir")

    elif "change to bangla language" in query or "change to language bangla" in query or "change bangla language" in query:
        Speak("Ok sir, changing language to Bangla")
        subprocess.Popen([sys.executable, "BanglaMain.py"])
        raise SystemExit(0)
    elif "change to Bangla language" in query or "change to language Bangla" in query or "change Bangla language" in query:
        Speak("Ok sir, changing language to Bangla")
        subprocess.Popen([sys.executable, "BanglaMain.py"])
        raise SystemExit(0)

    elif "open fast response mode" in query:
        Speak("Ok sir, opening fast response mode")
        subprocess.Popen([sys.executable, "FastTokyo.py"])
        raise SystemExit(0)

    # --- 8. Emotion Detection ---
    elif "emotion" in query or "how do i look" in query or "my mood" in query:
        try:
            Speak("Ok sir")
            a = emotion.emotionO()
            Speak("You look " + a)
        except Exception as e:
            print(f"[Emotion Error] {e}")
            Speak("Resources are busy now, please try again later")

    # --- 7. Face Recognition ---
    elif "what is my name" in query or "what's my name" in query or "who am i" in query or "recognize me" in query:
        try:
            Speak("Checking your face, sir.")
            face_names = identify_user(max_attempts=15, show_window=True)
            print(face_names)

            if face_names:
                known = [n for n in face_names if n != "Unknown"]
                if not known:
                    Speak("I don't know you sir")
                elif len(known) == 1:
                    Speak(f"Your name is {known[0]} sir")
                else:
                    Speak("Come one by one")
            else:
                Speak("I can't see you sir, can you stand in front of the camera?")
        except Exception as e:
            print(f"[Face Recognition Error] {e}")
            Speak("Resources are busy now, please try again later")
        finally:
            release_camera()

    elif "open face recognition camera" in query or "face recognition" in query:
        try:
            Speak("Opening face recognition camera. Press Q or Escape on the camera window to close.")
            while True:
                faceRecognition(show_window=True)
                key = cv2.waitKey(1) & 0xFF
                if key == 27 or key == ord('q'):
                    break
            Speak("Face recognition camera closed, sir.")
        except Exception as e:
            print(f"[Face Camera Error] {e}")
            Speak("Resources are busy now, please try again later")
        finally:
            release_camera()

    # --- 3. Weather Forecast ---
    elif "weather" in query or "temperature" in query or "forecast" in query:
        get_weather(query)

    # --- 4. Location Information ---
    elif "my location" in query or "where am i" in query or "current location" in query:
        from Features import My_Location
        My_Location()

    # --- 5. Maps ---
    elif "where is " in query or "map of " in query or "google maps" in query or "open map" in query:
        from Automations import GoogleMaps
        place = query
        for prefix in ("where is ", "map of ", "google maps ", "open map "):
            place = place.replace(prefix, "")
        place = place.replace("tokyo", "").strip()
        if not place or place in ("google maps", "open map"):
            Speak("Which place would you like to see on the map, sir?")
            place = takecommand()
        GoogleMaps(place)

    # --- 6. NASA Information ---
    elif "space station" in query or "iss" in query:
        from Nasa import IssTracker
        IssTracker()

    elif "mars image" in query or "mars photo" in query or "mars rover" in query:
        from Nasa import MarsImage
        MarsImage()

    elif "asteroid" in query or "near earth object" in query:
        from Nasa import Astro
        Astro()

    elif "nasa" in query or "astronomy picture" in query:
        from Nasa import NasaNews
        NasaNews()

    # --- 1. YouTube Automation ---
    elif "in youtube" in query:
        from Automations import YouTubeAuto
        YouTubeAuto(query)

    elif "search" in query and "on youtube" in query:
        youtube_search_url = "https://www.youtube.com/results?search_query="
        try:
            if query.strip() == "search on youtube":
                Speak("What do you want me to search sir?")
                search = takecommand()
            else:
                search = query.replace("on youtube", "").replace("search", "").strip()
            if search:
                webbrowser.open(youtube_search_url + search)
                Speak("Searching " + search)
        except Exception:
            Speak("I don't understand sir")

    elif "open" in query and "on youtube" in query:
        try:
            if query.strip() == "open on youtube":
                Speak("What do you want me to open sir?")
                search = takecommand()
            else:
                search = query.replace("on youtube", "").replace("open", "").strip()
            if search:
                pywhatkit.playonyt(search)
                Speak("Opening " + search)
        except Exception:
            Speak("I don't understand sir")

    elif "open youtube" in query:
        webbrowser.open("https://www.youtube.com")
        Speak("Opening YouTube")

    elif query.startswith("play "):
        song = query.replace("play ", "", 1).strip()
        if song:
            Speak("Playing " + song)
            pywhatkit.playonyt(song)

    # --- 2. Chrome Automation ---
    elif "open chrome" in query:
        Speak("Ok sir")
        chrome_paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]
        launched = False
        for path in chrome_paths:
            if os.path.exists(path):
                subprocess.Popen([path])
                launched = True
                break
        if launched:
            Speak("Opening Chrome successfully")
        else:
            webbrowser.open("https://www.google.com")
            Speak("Opening browser")

    elif "close chrome" in query:
        subprocess.call(["taskkill", "/F", "/IM", "chrome.exe"])
        Speak("Chrome successfully closed")

    elif "in chrome" in query:
        from Automations import ChromeAuto
        ChromeAuto(query)

    elif "search" in query and "on google" in query:
        google_search_url = "https://www.google.com/search?q="
        try:
            if query.strip() == "search on google":
                Speak("What do you want me to search sir?")
                search = takecommand()
            else:
                search = query.replace("on google", "").replace("search", "").strip()
            if search:
                webbrowser.open(google_search_url + search)
                Speak("Searching " + search)
        except Exception:
            Speak("I don't understand sir")

    elif "open google" in query:
        webbrowser.open("https://www.google.com")
        Speak("Opening Google")

    elif "what the time" in query or"what's time" in query or "what time" in query or "current time" in query or "time now" in query:
        import datetime

        now = datetime.datetime.now()
        current_time = now.strftime("%I:%M %p")



        Speak(f"The current time is {current_time}")

    elif "what the date" in query or"what's date" in query or "what date" in query or "current dat" in query or "date now" in query:
        import datetime
        now = datetime.datetime.now()
        current_date = now.strftime("%A, %B %d, %Y")
        Speak(f"Today is {current_date}")

    # --- 9. WhatsApp Automation ---
    elif "whatsapp message" in query:
        messageAutomation(query)

    elif "whatsapp call" in query or query.startswith("call "):
        name = query.replace("whatsapp call", "").replace("call ", "").replace("tokyo ", "").strip()
        if not name:
            Speak("Whom would you like to call, sir?")
            name = takecommand()
        if name:
            _whatsapp_call(name)

    elif "whatsapp chat" in query or "chat on whatsapp" in query:
        Speak("With whom?")
        name = takecommand()
        if name:
            _whatsapp_open_chat_only(name)

    # --- 13. Reminders & Alarms ---
    elif any(phrase in query for phrase in (
        "remind me", "set a reminder", "set reminder", "reminder",
        "set an alarm", "set alarm", "wake me up", "alarm",
    )):
        setReminder(query)

    # --- 14. Sending & Receiving Messages ---
    elif (
        query.startswith((
            "send a message", "send message", "send a text", "send whatsapp message",
            "text ", "message ",
        ))
        or (query.startswith("send ") and " to " in query)
        or any(phrase in query for phrase in (
            "check messages", "check my messages", "read my messages", "read messages",
            "unread messages", "any new messages", "receive messages", "new messages",
            "check whatsapp",
        ))
    ):
        messageAutomation(query)

    # --- 15. Calendar Entries ---
    elif any(phrase in query for phrase in (
        "calendar entry", "calendar event", "add to calendar", "add to my calendar",
        "create an event", "add an event", "schedule a meeting", "schedule an event",
        "new calendar entry", "new event", "appointment",
    )):
        createCalendarEntry(query)

    # --- 11. Computer Automation ---
    elif any(phrase in query for phrase in (
        "lock computer", "lock the computer", "lock my computer",
        "lock pc", "lock my pc", "lock screen", "lock windows",
        "screenshot", "screen shot", "capture screen",
        "volume up", "volume down", "increase volume", "decrease volume",
        "lower volume", "raise volume", "turn up the volume", "turn down the volume",
        "mute", "unmute", "louder", "quieter",
        "battery status", "battery level", "check battery", "power status",
        "show desktop", "minimize all", "task manager",
        "open calculator", "open the calculator", "open notepad", "open the notepad",
        "open file explorer", "open the file explorer", "open control panel",
        "open the control panel", "open settings", "open the settings",
        "windows settings",
    )):
        computerAutomation(query)

    # --- 12a. AI PC Control for websites, folders, settings and files ---
    elif (
        any(token in query for token in (
            ".com", ".org", ".net", ".io", "www.", "website",
            "folder", "settings",
        ))
        or "file" in query.split()
    ) and aiControl(query):
        pass

    # --- 12. Open Software (opening only) ---
    elif query.startswith(("open ", "launch ", "run ")):
        openSoftware(query)

    # --- 12b. AI PC Control (all other computer commands) ---
    elif aiControl(query):
        pass

    # --- 10. Real-Time Chat ---
    elif "reset chat" in query:
        _get_chat_bot().reset()
        Speak("Chat history cleared, sir.")

    elif "tokyo" in query:
        print("Chatting...")
        chat(query)
    else:
         chat(query)

    #else:
       # print("Real-time chat...")
       # chat(query)


# ==========================================================
# Main Execution Loop
# ==========================================================
if __name__ == "__main__":
    if os.path.exists(r".\Required\Rainmeter\Rainmeter.exe"):
        try:
            os.startfile(r".\Required\Rainmeter\Rainmeter.exe")
        except Exception:
            pass

    user = CheckSecurity()
    greeting()
    time.sleep(1)
    emotionSpeak()

    while True:
        try:
            query = takecommand()
            if not query:
                continue

            if query in ("you can sleep", "tokyo sleep", "goodbye tokyo", "bye tokyo", "sleep tokyo"):
                Speak("Ok sir, you can call me if you need me", True)
                try:
                    os.system("taskkill /f /im Rainmeter.exe")
                except Exception:
                    pass
                break

            if query in ("switch to ai", "real time chat", "start chat", "start real time chat"):
                Speak("Real-time AI chat activated. Say exit to return.", True)
                while True:
                    try:
                        ai_query = takecommand()
                        if ai_query:
                            if ai_query in ("exit", "stop chat", "exit chat"):
                                Speak("Exiting real-time chat, sir", True)
                                break
                            openAI(ai_query)
                    except Exception as ai_err:
                        print(f"[AI Error] {ai_err}")
                continue

            try:
                respond(query)
            except Exception as resp_err:
                print(f"[Command Error] {resp_err}")
                Speak("I encountered an issue executing that command, sir")

        except Exception as loop_err:
            print(f"[Main Loop Error] {loop_err}")
            time.sleep(1)
