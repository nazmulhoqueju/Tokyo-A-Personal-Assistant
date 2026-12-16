import os
import sys
import time
import traceback
import threading
import subprocess
import tkinter as tk

import PIL.Image
import pystray
import pyttsx3
import speech_recognition as sr
from playsound import playsound

try:
    from mode_manager import stop_other_modes as _stop_other_modes
except Exception:
    _stop_other_modes = None

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_LOG_FILE = os.path.join(_BASE_DIR, "launcher.log")
_LAUNCHER_MUTEX = None
_ASSISTANT_MODE_SCRIPTS = {"tokyo.py", "fasttokyo.py", "banglamain.py", "listen.pyw"}


def _log(message):
    """Write to launcher.log and the console so failures are never silent."""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
    try:
        with open(_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except Exception:
        pass
    try:
        print(f"[Launcher] {message}", flush=True)
    except Exception:
        pass


def _acquire_single_instance():
    """Return False if another Tokyo launcher is already running."""
    global _LAUNCHER_MUTEX
    if os.name != "nt":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        _LAUNCHER_MUTEX = kernel32.CreateMutexW(None, False, "Local\\TokyoAssistantLauncherMutex")
        return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS
    except Exception as e:
        _log(f"Single-instance check failed: {e}")
        return True


def _stop_old_launchers():
    """Close older Tokyo launcher/tray processes from this folder."""
    if os.name != "nt":
        return
    current_pid = os.getpid()
    base = os.path.normcase(os.path.abspath(_BASE_DIR))
    try:
        ps_cmd = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -match 'python' } | "
            "ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        for line in out.splitlines():
            pid_str, _, cmd = line.partition("|")
            if not pid_str.strip().isdigit():
                continue
            pid = int(pid_str.strip())
            if pid == current_pid:
                continue
            cmd_norm = os.path.normcase(cmd or "")
            if "start.pyw" in cmd_norm and base in cmd_norm:
                subprocess.call(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
    except Exception as e:
        _log(f"Old launcher cleanup error: {e}")


def _get_python_exe(gui=False):
    venv_dir = os.path.join(_BASE_DIR, "myenv", "Scripts")
    candidate = os.path.join(venv_dir, "pythonw.exe" if gui else "python.exe")
    if os.path.exists(candidate):
        return candidate
    fallback = os.path.join(venv_dir, "python.exe")
    if os.path.exists(fallback):
        return fallback
    return sys.executable


def _launch_script(relative_path, gui=False):
    full_path = os.path.join(_BASE_DIR, relative_path)
    if not os.path.exists(full_path):
        _log(f"File not found: {full_path}")
        return None
    py_exe = _get_python_exe(gui=gui)
    if os.path.basename(relative_path).lower() in _ASSISTANT_MODE_SCRIPTS:
        # Never leave an older Tokyo/Fast/Bangla/Listen process running:
        # two assistants listening at once cause double speech.
        _stop_tokyo_modes()
    _log(f"Launching {relative_path}")
    try:
        return subprocess.Popen([py_exe, full_path], cwd=_BASE_DIR)
    except Exception as e:
        _log(f"Could not launch {relative_path}: {e}")
        return None


def Speak(text):
    _log(f"Speaking: {text}")
    try:
        engine = pyttsx3.init("sapi5")
        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        _log(f"Speech error: {e}")


def _stop_tokyo_modes():
    """Stop Tokyo mode scripts without killing unrelated Python programs."""
    if _stop_other_modes is not None:
        try:
            _stop_other_modes()
            return
        except Exception as e:
            _log(f"Mode stop error: {e}")

    # Last-resort fallback for this project's GUI helper processes.
    subprocess.call(
        ["taskkill", "/F", "/IM", "pythonw.exe"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _tray_image():
    """Prefer a real PNG; animated GIFs can render as a blank tray icon."""
    for filename in ("microphone (1).png", "microphone.gif", "small.png"):
        path = os.path.join(_BASE_DIR, "img", filename)
        if not os.path.exists(path):
            continue
        try:
            image = PIL.Image.open(path)
            image.load()
            return image.convert("RGBA")
        except Exception as e:
            _log(f"Could not load tray image {filename}: {e}")

    _log("No tray image could be loaded; using a solid fallback icon")
    try:
        return PIL.Image.new("RGBA", (64, 64), (30, 144, 255, 255))
    except Exception:
        return None


def _show_about():
    """Open the About window without blocking the tray menu."""
    def build():
        try:
            dev = tk.Tk()
            dev.title("Tokyo - Developer")
            image_path = os.path.join(_BASE_DIR, "img", "small.png")
            if os.path.exists(image_path):
                photo = tk.PhotoImage(file=image_path)
                label = tk.Label(dev, bg="white", image=photo)
                label.image = photo  # keep a reference
                label.pack()
            else:
                tk.Label(
                    dev, bg="white", text="Tokyo - Personal Assistant",
                    font=("Segoe UI", 16),
                ).pack(padx=30, pady=30)
            dev.eval("tk::PlaceWindow . Center")
            dev.mainloop()
        except Exception as e:
            _log(f"About window error: {e}")

    threading.Thread(target=build, daemon=True).start()


def TrayIcon():
    image = _tray_image()
    if image is None:
        _log("Tray icon not started because no image is available")
        return

    def on_clicked(icon, item):
        label = str(item)
        _log(f"Tray menu clicked: {label}")

        if label == "About":
            _show_about()

        elif label in ("Custom Command (Fast Tokyo)", "Custom Command(Only For Fast Tokyo)"):
            Speak("Opening custom command console")
            _launch_script("command.py")

        elif label == "Open Manually":
            Speak("Opening Tokyo assistant")
            _launch_script("tokyo.py")

        elif label == "Add User":
            Speak("Opening add user camera")
            _launch_script(os.path.join("Codes", "face.py"))

        elif label == "Clear Cache":
            Speak("Clearing cache and background processes")
            os.system("taskkill /f /im Rainmeter.exe >nul 2>&1")
            os.system("taskkill /f /im wallpaper64.exe >nul 2>&1")
            _stop_tokyo_modes()

        elif label == "Exit":
            Speak("Goodbye sir")
            os.system("taskkill /f /im Rainmeter.exe >nul 2>&1")
            subprocess.call(["taskkill", "/F", "/IM", "Rainmeter.exe"])
            subprocess.call(["taskkill", "/F", "/IM", "Start.pyw"])
            os.system("taskkill /f /im wallpaper64.exe >nul 2>&1")
            _stop_tokyo_modes()
            icon.stop()

    # Flat menu: every command is visible on the first right-click.
    menu = pystray.Menu(
        pystray.MenuItem("About", on_clicked),
        pystray.MenuItem("Add User", on_clicked),
        pystray.MenuItem("Open Manually", on_clicked),
        pystray.MenuItem("Custom Command (Fast Tokyo)", on_clicked),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Clear Cache", on_clicked),
        pystray.MenuItem("Exit", on_clicked),
    )

    icon = pystray.Icon(
        "Tokyo",
        image,
        "Tokyo - Personal Assistant (right-click for menu)",
        menu,
    )

    _log("Starting tray icon on the main thread (right-click the tray icon for the menu)")
    try:
        # pystray requires run() on the main thread for a reliable Windows tray.
        icon.run()
    except Exception:
        _log("Tray icon crashed:\n" + traceback.format_exc())
        raise
    finally:
        _log("Tray icon stopped")


def takecommand():
    try:
        command = sr.Recognizer()
        with sr.Microphone() as source:
            command.energy_threshold = 3500
            command.dynamic_energy_threshold = True
            audio = command.listen(source, phrase_time_limit=15)
            try:
                query = command.recognize_google(audio, language="en-us")
                return query.lower()
            except Exception:
                return ""
    except Exception as e:
        _log(f"Microphone error: {e}")
        time.sleep(1)
        return ""


def VoiceLoop():
    """Wake-word loop; runs in the background while the tray owns the main thread."""
    sound_path = os.path.join(_BASE_DIR, "SoundEffects", "open2.mp3")
    if os.path.exists(sound_path):
        try:
            playsound(sound_path)
        except Exception as e:
            _log(f"Startup sound error: {e}")

    Speak("Tokyo launcher is active. Right-click the tray icon for the menu. "
          "Say wake up tokyo, hey tokyo, or fast response.")

    while True:
        try:
            start = takecommand()
            if not start:
                continue

            if start in ("utho tokyo", "tokyo utho", "hey tokyo"):
                Speak("Starting Bangla mode")
                _launch_script("BanglaMain.py")
                break
            elif start in ("wake up", "wake up tokyo"):
                Speak("Waking up Tokyo")
                _launch_script("tokyo.py")
                break
            elif start in ("need fast response", "need fast response tokyo", "fast response"):
                Speak("Starting fast response mode")
                _launch_script("FastTokyo.py")
                break
        except Exception as e:
            _log(f"Voice loop error: {e}")
            time.sleep(1)


def main():
    _log("=== Tokyo launcher starting ===")

    _stop_old_launchers()
    if not _acquire_single_instance():
        _log("Another Tokyo launcher is already running; exiting to avoid double speech")
        return
    _stop_tokyo_modes()

    if os.path.exists(os.path.join(_BASE_DIR, "Splash.pyw")):
        _launch_script("Splash.pyw", gui=True)

    listener = threading.Thread(target=VoiceLoop, daemon=True, name="TokyoVoiceLoop")
    listener.start()

    try:
        TrayIcon()
    except Exception:
        _log("Tray icon failed; keeping the voice loop alive")
        while True:
            time.sleep(1)

    _log("=== Tokyo launcher exited ===")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        _log("Fatal launcher error:\n" + traceback.format_exc())
        raise
