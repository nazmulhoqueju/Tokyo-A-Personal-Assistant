"""ai_control.py - PC / laptop control engine for Tokyo.

Tokyo calls the single public function::

    from ai_control import handle_command
    result = handle_command("increase the volume", speak=Speak, listen=takecommand)

``handle_command`` returns a dict::

    {"handled": bool, "ok": bool, "reply": str}

``handled`` is False when the sentence is not a computer command, which lets
Tokyo fall through to normal conversation. Destructive actions (shutdown,
restart, sleep, sign out, closing apps, deleting files) ask for confirmation
through the ``listen`` callback first and are cancelled when it cannot confirm.

The module only uses packages Tokyo already depends on (pyautogui, Pillow,
pyperclip). Everything else is the Windows API or built-in modules.
"""

import ctypes
import glob
import os
import re
import shutil
import socket
import subprocess
import time
import webbrowser
from ctypes import wintypes

try:
    import pyautogui
except Exception:
    pyautogui = None

try:
    import pyperclip
except Exception:
    pyperclip = None

try:
    from PIL import ImageGrab
except Exception:
    ImageGrab = None

HOME = os.path.expanduser("~")
DESKTOP = os.path.join(HOME, "Desktop")
DOCUMENTS = os.path.join(HOME, "Documents")
DOWNLOADS = os.path.join(HOME, "Downloads")
PICTURES = os.path.join(HOME, "Pictures")
MUSIC = os.path.join(HOME, "Music")
VIDEOS = os.path.join(HOME, "Videos")

FOLDERS = {
    "home": HOME,
    "user folder": HOME,
    "user profile": HOME,
    "desktop": DESKTOP,
    "documents": DOCUMENTS,
    "document": DOCUMENTS,
    "downloads": DOWNLOADS,
    "download": DOWNLOADS,
    "pictures": PICTURES,
    "photos": PICTURES,
    "music": MUSIC,
    "videos": VIDEOS,
}

SETTINGS_PAGES = (
    ("date and time", "ms-settings:dateandtime"),
    ("default apps", "ms-settings:defaultapps"),
    ("windows update", "ms-settings:windowsupdate"),
    ("personalization", "ms-settings:personalization"),
    ("notifications", "ms-settings:notifications"),
    ("bluetooth", "ms-settings:bluetooth"),
    ("microphone", "ms-settings:privacy-microphone"),
    ("camera", "ms-settings:privacy-webcam"),
    ("keyboard", "ms-settings:keyboard"),
    ("display", "ms-settings:display"),
    ("network", "ms-settings:network"),
    ("storage", "ms-settings:storagesense"),
    ("battery", "ms-settings:batterysaver"),
    ("wifi", "ms-settings:network-wifi"),
    ("sound", "ms-settings:sound"),
    ("apps", "ms-settings:appsfeatures"),
    ("privacy", "ms-settings:privacy"),
    ("about", "ms-settings:about"),
)

# executables / shell targets used by "open <app>"
APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "wordpad": "write.exe",
    "command prompt": "cmd.exe",
    "cmd": "cmd.exe",
    "terminal": "wt.exe",
    "powershell": "powershell.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "task manager": "taskmgr.exe",
    "control panel": "control.exe",
    "registry editor": "regedit.exe",
    "snipping tool": "snippingtool.exe",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "firefox": "firefox.exe",
    "word": "winword.exe",
    "microsoft word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "outlook": "outlook.exe",
    "spotify": "spotify.exe",
    "vlc": "vlc.exe",
    "code": "code.cmd",
    "vs code": "code.cmd",
    "vscode": "code.cmd",
    "microsoft teams": "ms-teams:",
    "teams": "ms-teams:",
    "microsoft store": "ms-windows-store:",
    "store": "ms-windows-store:",
    "photos": "ms-photos:",
    "clock": "ms-clock:",
    "onenote": "onenote.exe",
    "zoom": "zoom.exe",
    "steam": "steam:",
    "whatsapp": "whatsapp.exe",
    "telegram": "telegram.exe",
    "discord": "discord.exe",
    "camera": "microsoft.windows.camera:",
}

_VK_VOLUME_UP = 0xAF
_VK_VOLUME_DOWN = 0xAE
_VK_VOLUME_MUTE = 0xAD
_VK_MEDIA_PLAY = 0xB3
_VK_MEDIA_NEXT = 0xB0
_VK_MEDIA_PREV = 0xB1
_VK_MEDIA_STOP = 0xB2


# ---------------------------------------------------------------- helpers ---
def _say(speak, text):
    if speak:
        try:
            speak(text)
        except Exception:
            pass


def _ask(listen, question):
    """Ask a yes/no question; returns True only for a clear yes."""
    if not listen:
        return False
    try:
        answer = listen()
    except Exception:
        return False
    answer = (answer or "").lower()
    if any(word in answer for word in ("no", "not", "don't", "dont", "cancel",
                                       "stop", "wait", "nope", "nah")):
        return False
    return any(word in answer for word in ("yes", "yeah", "yep", "sure", "ok", "okay",
                                           "go ahead", "do it", "confirm", "haan"))


def _confirm(speak, listen, action, question):
    _say(speak, question)
    return bool(_ask(listen, question))


def _result(handled=True, ok=True, reply=""):
    return {"handled": handled, "ok": ok, "reply": reply}


def _press_key(vk, times=1):
    user32 = ctypes.windll.user32
    for _ in range(max(1, int(times))):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.03)


def _hotkey(*keys):
    if pyautogui is None:
        return False
    try:
        pyautogui.hotkey(*keys)
        return True
    except Exception:
        return False


def _type_text(text):
    if pyautogui is None:
        return False
    try:
        pyautogui.write(text, interval=0.01)
        return True
    except Exception:
        try:
            pyautogui.typewrite(text, interval=0.01)
            return True
        except Exception:
            return False


def _start(target, args=None, shell=False):
    """Start a program/shell target; returns True when something launched."""
    args = list(args or [])
    attempts = []
    if isinstance(target, (list, tuple)):
        attempts.append(list(target) + args)
    elif shell:
        attempts.append(" ".join([target] + args))
    else:
        attempts.append([target] + args)
        attempts.append(" ".join([target] + args))
    for attempt in attempts:
        try:
            subprocess.Popen(attempt, shell=shell or isinstance(attempt, str),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception:
            continue
    return False


def _shell(command, timeout=25):
    """Run a hidden PowerShell command and return stdout (never raises)."""
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, timeout=timeout,
        )
        return (completed.stdout or "").strip()
    except Exception:
        return ""


def _open_path(path):
    if not path:
        return False
    is_uri = (re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", path) is not None
              and re.match(r"^[a-zA-Z]:[\\/]", path) is None)
    if not is_uri and not os.path.exists(path):
        return False
    try:
        os.startfile(path)
        return True
    except Exception:
        return False


def _clean_name(value):
    value = value.strip(" .?!,")
    value = re.sub(r"\s+", " ", value)
    return value


# ------------------------------------------------------- volume and media ---
def _volume(q):
    """Handle volume, mute and media playback keys."""
    if "unmute" in q or "turn on the sound" in q:
        _press_key(_VK_VOLUME_MUTE)
        return "Sound unmuted, sir."

    if "mute" in q:
        _press_key(_VK_VOLUME_MUTE)
        return "Sound muted, sir."

    if "next" in q and ("song" in q or "track" in q or "music" in q or "video" in q):
        _press_key(_VK_MEDIA_NEXT)
        return "Playing the next track, sir."

    if "previous" in q and ("song" in q or "track" in q or "music" in q or "video" in q):
        _press_key(_VK_MEDIA_PREV)
        return "Playing the previous track, sir."

    if ("play" in q or "pause" in q or "resume" in q) and ("music" in q or "song" in q
                                                           or "video" in q or "media" in q):
        _press_key(_VK_MEDIA_PLAY)
        return "Toggled media playback, sir."

    if "volume" in q or "louder" in q or "quieter" in q or "sound" in q:
        if "down" in q or "decrease" in q or "lower" in q or "reduce" in q or "quieter" in q:
            _press_key(_VK_VOLUME_DOWN, 5)
            return "Volume decreased, sir."
        if "up" in q or "increase" in q or "raise" in q or "louder" in q or "turn up" in q:
            _press_key(_VK_VOLUME_UP, 5)
            return "Volume increased, sir."
        if "max" in q or "full" in q:
            _press_key(_VK_VOLUME_UP, 18)
            return "Volume set to maximum, sir."
    return None


# ------------------------------------------------------------- brightness ---
def _set_brightness(level):
    level = max(0, min(100, int(level)))
    script = ("$m = Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods;"
              f" if ($m) {{ $m.WmiSetBrightness(1,{level}) ; 'ok' }} else {{ 'no' }}")
    return _shell(script).strip().lower() == "ok"


def _get_brightness():
    script = ("$b = Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness;"
              " if ($b) { $b.CurrentBrightness }")
    value = _shell(script).strip()
    return value


def _brightness(q):
    if "brightness" not in q and "screen light" not in q:
        return None

    number = re.search(r"(\d{1,3})\s*(?:%|percent)?", q)
    target = None
    if "max" in q or "full" in q or "highest" in q:
        target = 100
    elif "min" in q or "lowest" in q or "dim" in q:
        target = 20
    elif number:
        target = int(number.group(1))

    if target is None:
        if "up" in q or "increase" in q or "raise" in q:
            current = _get_brightness()
            target = min(100, int(current or 50) + 20)
        elif "down" in q or "decrease" in q or "lower" in q or "reduce" in q:
            current = _get_brightness()
            target = max(0, int(current or 50) - 20)
        else:
            target = 70

    if _set_brightness(target):
        return f"Brightness set to {target} percent, sir."
    return "I could not change the brightness on this screen, sir."


# --------------------------------------------------- power and system state ---
def _battery_status():
    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", wintypes.BYTE),
            ("BatteryFlag", wintypes.BYTE),
            ("BatteryLifePercent", wintypes.BYTE),
            ("Reserved1", wintypes.BYTE),
            ("BatteryLifeTime", wintypes.DWORD),
            ("BatteryFullLifeTime", wintypes.DWORD),
        ]

    status = SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return "I could not read the battery status, sir."

    if status.BatteryLifePercent == 255:
        return "This computer has no battery, sir."

    percent = status.BatteryLifePercent
    if status.ACLineStatus == 1:
        return f"The battery is {percent} percent and the charger is connected, sir."
    return f"The battery is {percent} percent and the computer is on battery power, sir."


def _system_info():
    try:
        total, used, free = shutil.disk_usage(HOME)
        disk = f"{free // (1024 ** 3)} gigabytes free of {total // (1024 ** 3)}"
    except Exception:
        disk = "unknown"

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD),
            ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    memory = MEMORYSTATUSEX()
    memory.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ram = "unknown"
    load = "unknown"
    try:
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            ram = f"{memory.ullTotalPhys // (1024 ** 3)} gigabytes"
            load = f"{memory.dwMemoryLoad} percent"
    except Exception:
        pass

    host = socket.gethostname()
    return (f"Computer name {host}. About {ram} of memory with {load} in use. "
            f"Storage has {disk}. There are {os.cpu_count()} processor cores, sir.")


# ---------------------------------------------------------- screen actions ---
def _screenshot():
    if ImageGrab is None:
        return "Screenshot support is not installed, sir."
    folder = os.path.join(PICTURES, "Tokyo_Screenshots")
    os.makedirs(folder, exist_ok=True)
    filename = os.path.join(folder, time.strftime("tokyo_%Y%m%d_%H%M%S.png"))
    try:
        image = ImageGrab.grab(all_screens=True)
        image.save(filename)
        return f"Screenshot saved as {os.path.basename(filename)} in Pictures, sir."
    except Exception:
        return "I could not take a screenshot, sir."


def _lock_screen():
    try:
        return bool(ctypes.windll.user32.LockWorkStation())
    except Exception:
        return False


def _show_desktop():
    if _hotkey("win", "d"):
        return True
    _shell("(New-Object -ComObject Shell.Application).ToggleDesktop()")
    return True


# --------------------------------------------------------------- clipboard ---
def _copy_to_clipboard(text):
    try:
        if pyperclip is not None:
            pyperclip.copy(text)
            return True
    except Exception:
        pass
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True
    except Exception:
        return False


# ------------------------------------------------------------ power control ---
def _power(q, speak, listen):
    if not any(word in q for word in ("shutdown", "shut down", "restart", "reboot",
                                       "sleep", "hibernate", "sign out", "log off",
                                       "log out", "turn off the computer",
                                       "turn off the laptop", "power off")):
        return None

    if "cancel" in q or "abort" in q:
        subprocess.call(["shutdown", "/a"], stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
        return "Pending shutdown cancelled, sir."

    if "restart" in q or "reboot" in q:
        if not _confirm(speak, listen, "Restart", "Should I restart the computer now, sir?"):
            return "Restart cancelled, sir."
        subprocess.Popen(["shutdown", "/r", "/t", "3"])
        return "Restarting the computer in three seconds, sir."

    if "hibernate" in q:
        if not _confirm(speak, listen, "Hibernate", "Should I hibernate the computer, sir?"):
            return "Hibernate cancelled, sir."
        subprocess.Popen(["shutdown", "/h"])
        return "Hibernating now, sir."

    if "sleep" in q:
        if not any(word in q for word in ("computer", "pc", "laptop", "system",
                                          "sleep mode", "go to sleep")):
            return None
        if not _confirm(speak, listen, "Sleep", "Should I put the computer to sleep, sir?"):
            return "Sleep cancelled, sir."
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return "Putting the computer to sleep, sir."

    if "sign out" in q or "log off" in q or "log out" in q:
        if not _confirm(speak, listen, "Sign out",
                        "Should I sign out of Windows now, sir?"):
            return "Sign out cancelled, sir."
        subprocess.Popen(["shutdown", "/l"])
        return "Signing out now, sir."

    if not _confirm(speak, listen, "Shutdown",
                    "Are you sure you want to shut down the computer, sir?"):
        return "Shutdown cancelled, sir."
    subprocess.Popen(["shutdown", "/s", "/t", "3"])
    return "Shutting down the computer in three seconds, sir."


# ------------------------------------------------------------- open things ---
WEBSITES = {
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://twitter.com",
    "x": "https://x.com",
    "github": "https://github.com",
    "chatgpt": "https://chat.openai.com",
    "netflix": "https://www.netflix.com",
    "linkedin": "https://www.linkedin.com",
    "stackoverflow": "https://stackoverflow.com",
    "stack overflow": "https://stackoverflow.com",
    "whatsapp web": "https://web.whatsapp.com",
    "google maps": "https://maps.google.com",
    "amazon": "https://www.amazon.com",
}


def _open_url(target):
    target = target.strip()
    if not target:
        return False
    if target in WEBSITES:
        webbrowser.open(WEBSITES[target])
        return True
    if not re.match(r"^https?://", target):
        target = "https://" + target
    try:
        webbrowser.open(target)
        return True
    except Exception:
        return False


def _start_menu_shortcut(name):
    """Find a Start Menu shortcut whose name matches `name`."""
    roots = [
        os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                     "Microsoft", "Windows", "Start Menu", "Programs"),
        os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                     "Start Menu", "Programs"),
    ]
    wanted = name.lower()
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for pattern in (f"**/{name}.lnk", f"**/*{name}*.lnk"):
            try:
                matches = glob.glob(os.path.join(root, "**", pattern), recursive=True)
            except Exception:
                matches = []
            for match in matches:
                if wanted in os.path.basename(match).lower() and _open_path(match):
                    return True
    return False


def _launch_app(name):
    name = _clean_name(name)
    if not name:
        return False

    target = APPS.get(name)
    if target:
        if target.endswith(":"):
            return _open_path(target)
        if _start(target):
            return True
        if _start(target, shell=True):
            return True
        if _open_path(target):
            return True

    candidates = [name, name.replace(" ", "") + ".exe", name + ".exe"]
    for candidate in candidates:
        if _start(candidate):
            return True
        if _start(candidate, shell=True):
            return True

    if _start_menu_shortcut(name):
        return True
    try:
        os.startfile(name)
        return True
    except Exception:
        return False


def _open_folder(name):
    name = _clean_name(name)
    path = FOLDERS.get(name)
    if path is None:
        for key, value in FOLDERS.items():
            if key in name:
                path = value
                break
    if path and _open_path(path):
        return True
    candidate = os.path.join(HOME, name)
    return _open_path(candidate)


def _open_settings(name):
    name = _clean_name(name)
    uri = None
    for key, value in SETTINGS_PAGES:
        if key in name:
            uri = value
            break
    if uri is None:
        uri = "ms-settings:"
    return _open_path(uri)


# ------------------------------------------------------------ keyboard/focus ---
KEYS = {
    "enter": "enter", "return": "enter", "escape": "esc", "esc": "esc",
    "tab": "tab", "space": "space", "spacebar": "space", "backspace": "backspace",
    "delete": "delete", "del": "delete", "insert": "insert", "home": "home",
    "end": "end", "page up": "pageup", "page down": "pagedown",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "print screen": "printscreen", "caps lock": "capslock",
}

HOTKEYS = (
    (("select all",), ("ctrl", "a"), "Everything selected, sir."),
    (("copy",), ("ctrl", "c"), "Copied, sir."),
    (("paste",), ("ctrl", "v"), "Pasted, sir."),
    (("cut",), ("ctrl", "x"), "Cut, sir."),
    (("undo",), ("ctrl", "z"), "Undone, sir."),
    (("redo",), ("ctrl", "y"), "Redone, sir."),
    (("save",), ("ctrl", "s"), "Saved, sir."),
    (("print",), ("ctrl", "p"), "Print dialog opened, sir."),
    (("find",), ("ctrl", "f"), "Find opened, sir."),
    (("new tab",), ("ctrl", "t"), "New tab opened, sir."),
    (("close tab",), ("ctrl", "w"), "Tab closed, sir."),
    (("reopen tab", "restore tab"), ("ctrl", "shift", "t"), "Tab restored, sir."),
    (("refresh", "reload"), ("f5",), "Page refreshed, sir."),
    (("zoom in",), ("ctrl", "+"), "Zoomed in, sir."),
    (("zoom out",), ("ctrl", "-"), "Zoomed out, sir."),
    (("reset zoom", "normal zoom"), ("ctrl", "0"), "Zoom reset, sir."),
    (("full screen",), ("f11",), "Full screen toggled, sir."),
    (("switch window", "switch app", "alt tab"), ("alt", "tab"), "Switched window, sir."),
    (("close window", "close this window"), ("alt", "f4"), "Window closed, sir."),
    (("go back",), ("alt", "left"), "Went back, sir."),
    (("go forward",), ("alt", "right"), "Went forward, sir."),
)


def _keyboard(q):
    if q.startswith("type "):
        text = q[5:].strip()
        if text:
            return ("Typed, sir." if _type_text(text) else "I could not type that, sir.")
        return None

    if q.startswith(("press ", "hit ", "tap ")):
        key = q.split(" ", 1)[1].strip()
        key = KEYS.get(key, key)
        if pyautogui is not None:
            try:
                pyautogui.press(key)
                return f"Pressed {key}, sir."
            except Exception:
                return f"I could not press {key}, sir."
        return None

    if "scroll up" in q:
        if pyautogui is not None:
            pyautogui.scroll(600)
            return "Scrolled up, sir."
    if "scroll down" in q:
        if pyautogui is not None:
            pyautogui.scroll(-600)
            return "Scrolled down, sir."

    # Keep editing shortcuts from hijacking file/folder sentences.
    if len(q.split()) <= 5 and not any(word in q for word in ("file", "folder", "document")):
        for triggers, keys, reply in HOTKEYS:
            if any(trigger in q for trigger in triggers):
                if _hotkey(*keys):
                    return reply
    return None


# ------------------------------------------------------------ file handling ---
def _search_roots():
    roots = [DESKTOP, DOCUMENTS, DOWNLOADS, PICTURES, MUSIC, VIDEOS]
    return [root for root in roots if os.path.isdir(root)]


def _search_files(name, limit=8):
    name = _clean_name(name)
    if not name:
        return []
    matches = []
    wanted = name.lower()

    for root in _search_roots():
        base_depth = root.rstrip("\\").count("\\")
        for current, dirs, files in os.walk(root):
            if current.count("\\") - base_depth > 4:
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if not d.startswith((".", "$"))]
            for filename in files:
                if wanted in filename.lower():
                    matches.append(os.path.join(current, filename))
                    if len(matches) >= limit:
                        return matches
    return matches


def _create_folder(q):
    match = re.search(r"(?:folder|directory)\s+(?:called|named)\s+(.+)$", q)
    if not match:
        match = re.search(r"(?:create|make|new)\s+(?:a\s+)?(?:new\s+)?folder\s+(.+)$", q)
    if not match:
        return None
    name = _clean_name(match.group(1).replace(" on the desktop", "").replace(" in documents", ""))
    parent = DESKTOP if "desktop" in q else DOCUMENTS if "document" in q else HOME
    path = os.path.join(parent, name)
    try:
        os.makedirs(path, exist_ok=True)
        return f"Folder {name} created in {os.path.basename(parent) or parent}, sir."
    except Exception:
        return f"I could not create the folder {name}, sir."


def _create_file(q):
    match = re.search(r"file\s+(?:called|named)\s+(.+)$", q)
    if not match:
        match = re.search(r"(?:create|make|new)\s+(?:a\s+)?(?:new\s+)?file\s+(.+)$", q)
    if not match:
        return None
    name = _clean_name(match.group(1).replace(" on the desktop", "").replace(" in documents", ""))
    if "." not in os.path.basename(name):
        name += ".txt"
    parent = DESKTOP if "desktop" in q else DOCUMENTS if "document" in q else HOME
    path = os.path.join(parent, name)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8"):
            pass
        return f"File {name} created in {os.path.basename(parent) or parent}, sir."
    except Exception:
        return f"I could not create the file {name}, sir."


def _list_files(q):
    match = re.search(r"(?:files|contents)\s+(?:in|inside|of)\s+(.+)$", q)
    if not match:
        return None
    name = _clean_name(match.group(1))
    path = FOLDERS.get(name)
    if path is None:
        path = os.path.join(HOME, name)
    if not os.path.isdir(path):
        return f"I could not find the folder {name}, sir."
    try:
        entries = sorted(os.listdir(path))[:10]
    except Exception:
        return f"I could not read the folder {name}, sir."
    if not entries:
        return f"The folder {name} is empty, sir."
    return f"In {name} I found: " + ", ".join(entries) + ", sir."


def _delete_file(q, speak, listen):
    match = re.search(r"(?:delete|remove)\s+(?:the\s+)?file\s+(?:called\s+|named\s+)?(.+)$", q)
    if not match:
        return None
    name = _clean_name(match.group(1))
    direct = os.path.expandvars(os.path.expanduser(name))
    if os.path.isfile(direct):
        target = direct
    else:
        found = _search_files(name, limit=1)
        target = found[0] if found else None
    if not target:
        return f"I could not find the file {name}, sir."
    if not _confirm(speak, listen, "Delete",
                    f"Should I delete {os.path.basename(target)}, sir?"):
        return "Delete cancelled, sir."
    try:
        escaped = target.replace("'", "''")
        script = ("Add-Type -AssemblyName Microsoft.VisualBasic;"
                  "[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile("
                  f"'{escaped}','OnlyErrorDialogs','SendToRecycleBin')")
        _shell(script)
        if os.path.exists(target):
            return f"I could not delete {os.path.basename(target)}, sir."
        return f"Deleted {os.path.basename(target)} to the Recycle Bin, sir."
    except Exception:
        return f"I could not delete {os.path.basename(target)}, sir."


def _open_file(q):
    match = re.search(r"(?:open|launch|start)\s+(?:the\s+)?file\s+(?:called\s+|named\s+)?(.+)$", q)
    if not match:
        return None
    name = _clean_name(match.group(1))
    direct = os.path.expandvars(os.path.expanduser(name))
    if os.path.exists(direct):
        return "File opened, sir." if _open_path(direct) else "I could not open that file, sir."
    found = _search_files(name, limit=1)
    if found and _open_path(found[0]):
        return f"Opened {os.path.basename(found[0])}, sir."
    return f"I could not find the file {name}, sir."


# ----------------------------------------------------------------- network ---
def _network_info(q):
    if "ip address" in q or "my ip" in q or "network address" in q:
        try:
            host = socket.gethostname()
            addresses = socket.gethostbyname_ex(host)[2]
            addresses = [a for a in addresses if not a.startswith("127.")]
            if addresses:
                return f"This computer's IP address is {addresses[0]}, sir."
        except Exception:
            pass
        return "I could not read the IP address, sir."

    if "ping" in q:
        target = q.split("ping", 1)[1].strip() or "google.com"
        target = target.replace("google dot com", "google.com").replace(" ", "")
        output = _shell(f"Test-Connection -Count 2 -Quiet -ComputerName {target}")
        if output.strip().lower() == "true":
            return f"{target} is reachable, sir."
        return f"{target} did not respond, sir."
    return None


# ------------------------------------------------------------ recycle bin ---
def _empty_recycle_bin(speak, listen):
    if not _confirm(speak, listen, "Empty recycle bin",
                    "Should I permanently empty the recycle bin, sir?"):
        return "Recycle bin was not emptied, sir."
    _shell("Clear-RecycleBin -Force -ErrorAction SilentlyContinue")
    return "Recycle bin emptied, sir."


# ------------------------------------------------------------- dispatcher ---
def handle_command(query, speak=None, listen=None):
    """Run one PC-control command.

    Parameters
    ----------
    query : str
        Natural-language command, usually lowercase from speech recognition.
    speak : callable, optional
        Tokyo's Speak function.
    listen : callable, optional
        Tokyo's takecommand function; used for confirmations.

    Returns
    -------
    dict
        {"handled": bool, "ok": bool, "reply": str}
    """
    q = (query or "").lower().strip()
    if not q:
        return _result(handled=False, ok=False)

    def done(reply, ok=True):
        _say(speak, reply)
        return _result(True, ok, reply)

    try:
        # power first: shutdown/restart/sleep must not be mistaken for chat
        reply = _power(q, speak, listen)
        if reply:
            return done(reply, "cancelled" not in reply.lower())

        reply = _brightness(q)
        if reply:
            return done(reply, "could not" not in reply.lower())

        reply = _volume(q)
        if reply:
            return done(reply)

        if any(word in q for word in ("screenshot", "screen shot", "capture screen")):
            reply = _screenshot()
            return done(reply, "could not" not in reply.lower())

        if "lock" in q and any(word in q for word in ("computer", "pc", "screen", "windows")):
            if _lock_screen():
                return done("Locking the computer, sir.")
            return done("I could not lock the computer, sir.", ok=False)

        if "battery" in q or "power status" in q:
            return done(_battery_status())

        if any(phrase in q for phrase in ("system information", "system status", "system info",
                                          "ram usage", "memory usage", "disk space",
                                          "cpu usage", "processor usage")):
            return done(_system_info())

        reply = _network_info(q)
        if reply:
            return done(reply, "could not" not in reply.lower())

        if "clipboard" in q:
            match = re.search(r"copy\s+(.+?)\s+to\s+(?:the\s+)?clipboard", q)
            if match:
                start, end = match.span(1)
                text = query[start:end].strip()
                if _copy_to_clipboard(text):
                    return done("Copied to the clipboard, sir.")
                return done("I could not access the clipboard, sir.", ok=False)

        if "empty recycle bin" in q or "recycle bin" in q and "empty" in q:
            return done(_empty_recycle_bin(speak, listen))

        reply = _keyboard(q)
        if reply:
            return done(reply, "could not" not in reply.lower())

        if "show desktop" in q or "minimize all" in q:
            _show_desktop()
            return done("Showing the desktop, sir.")

        if "task manager" in q and q.startswith(("open", "launch", "start", "show")):
            if _launch_app("task manager"):
                return done("Opening Task Manager, sir.")
            return done("I could not open Task Manager, sir.", ok=False)

        if "settings" in q and q.startswith(("open", "launch", "show")):
            name = q.replace("open", "").replace("launch", "").replace("show", "")
            name = name.replace("settings", "").replace("windows", "").strip()
            if _open_settings(name or "settings"):
                return done("Opening Windows settings, sir.")
            return done("I could not open settings, sir.", ok=False)

        reply = _open_file(q)
        if reply:
            return done(reply, "could not" not in reply.lower())

        reply = _create_folder(q)
        if reply:
            return done(reply, "could not" not in reply.lower())

        reply = _create_file(q)
        if reply:
            return done(reply, "could not" not in reply.lower())

        reply = _list_files(q)
        if reply:
            return done(reply, "could not" not in reply.lower())

        reply = _delete_file(q, speak, listen)
        if reply:
            return done(reply, "cancelled" not in reply.lower()
                        and "could not" not in reply.lower())

        if any(phrase in q for phrase in ("find file", "find a file", "search for file",
                                          "search for a file", "locate file", "where is")):
            match = re.search(r"(?:find|search for|locate|where is)\s+(?:the\s+)?(?:file\s+)?(.+)$", q)
            if match:
                name = _clean_name(match.group(1).replace("file", ""))
                found = _search_files(name)
                if found:
                    names = ", ".join(os.path.basename(f) for f in found[:5])
                    return done(f"I found {len(found)} matches: {names}, sir.")
                return done(f"I could not find a file named {name}, sir.")

        if q.startswith(("open ", "launch ", "start ", "run ")):
            target = q.split(" ", 1)[1].strip()
            target = re.sub(r"^the\s+", "", target)
            target = target.replace(" dot com", ".com").replace(" dot org", ".org")
            target = target.replace(" dot net", ".net")

            if "website" in target:
                target = target.replace("website", "").strip()
                if _open_url(target):
                    return done(f"Opening {target}, sir.")
                return done("I could not open that website, sir.", ok=False)

            if any(token in target for token in (".com", ".org", ".net", ".io", "www.")):
                if _open_url(target):
                    return done(f"Opening {target}, sir.")
                return done("I could not open that website, sir.", ok=False)

            folder_words = ("folder", "documents", "downloads", "desktop", "pictures",
                            "photos", "music", "videos", "home")
            if any(word in target for word in folder_words):
                folder = target.replace("folder", "").replace("the", "").strip()
                if _open_folder(folder or target):
                    return done(f"Opening {folder or target}, sir.")
                return done("I could not open that folder, sir.", ok=False)

            if "settings" in target:
                if _open_settings(target):
                    return done("Opening Windows settings, sir.")
                return done("I could not open settings, sir.", ok=False)

            if target in WEBSITES:
                if _open_url(target):
                    return done(f"Opening {target}, sir.")

            if _launch_app(target):
                return done(f"Opening {target}, sir.")
            return done(f"I could not open {target}, sir.", ok=False)

        if q.startswith(("close ", "kill ", "quit ", "exit ")):
            target = q.split(" ", 1)[1]
            target = re.sub(r"\b(?:the|app|application|program|window)\b", "", target)
            target = _clean_name(target)
            if not target:
                return _result(handled=False, ok=False)
            process = APPS.get(target)
            if process and process.endswith(":"):
                process = None
            if not process:
                process = target if target.endswith(".exe") else target.replace(" ", "") + ".exe"
            if not _confirm(speak, listen, "Close",
                            f"Should I close {target}, sir?"):
                return done("Close cancelled, sir.", ok=False)
            completed = subprocess.run(["taskkill", "/F", "/IM", process],
                                       capture_output=True, text=True)
            if completed.returncode == 0:
                return done(f"Closed {target}, sir.")
            return done(f"I could not close {target}, sir.", ok=False)

        if any(phrase in q for phrase in ("time now", "what time", "current time",
                                          "today's date", "what is the date", "what date")):
            now = time.localtime()
            return done(time.strftime("It is %I:%M %p on %A, %B %d, %Y, sir.", now))

        if "bluetooth" in q and ("on" in q or "off" in q or "open" in q):
            if _open_path("ms-settings:bluetooth"):
                return done("Opening Bluetooth settings, sir.")
            return done("I could not open Bluetooth settings, sir.", ok=False)

        if q.startswith(("turn on wifi", "turn off wifi", "enable wifi", "disable wifi",
                          "wifi settings", "wi-fi settings")):
            if _open_path("ms-settings:network-wifi"):
                return done("Opening Wi-Fi settings so you can change it, sir.")
            return done("I could not open Wi-Fi settings, sir.", ok=False)

        if "empty trash" in q:
            return done(_empty_recycle_bin(speak, listen))

    except Exception as error:
        _say(speak, "Something went wrong while controlling the computer, sir.")
        return _result(True, False, f"error: {error}")

    return _result(handled=False, ok=False)
