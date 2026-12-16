import ctypes
import json
import os
import subprocess
import sys
import time

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_STATE_FILE = os.path.join(_BASE_DIR, ".tokyo_active_mode.json")
_MODE_SCRIPTS = ("tokyo.py", "FastTokyo.py", "BanglaMain.py", "Listen.pyw")


def get_python_exe(gui=False):
    venv_dir = os.path.join(_BASE_DIR, "myenv", "Scripts")
    candidate = os.path.join(venv_dir, "pythonw.exe" if gui else "python.exe")
    if os.path.exists(candidate):
        return candidate
    fallback = os.path.join(venv_dir, "python.exe")
    if os.path.exists(fallback):
        return fallback
    return sys.executable


def is_pid_running(pid):
    if not pid or int(pid) <= 0:
        return False
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        return bool(ok and code.value == STILL_ACTIVE)
    finally:
        kernel32.CloseHandle(handle)


def _kill_pid(pid):
    if not pid or int(pid) == os.getpid():
        return
    if is_pid_running(pid):
        subprocess.call(
            ["taskkill", "/F", "/T", "/PID", str(int(pid))],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def _read_state():
    if not os.path.exists(_STATE_FILE):
        return None
    try:
        with open(_STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_state(data):
    try:
        with open(_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass


def is_mode_running():
    state = _read_state()
    if not state:
        return False
    pid = state.get("pid")
    if is_pid_running(pid):
        return True
    # Clean stale state file if process died
    try:
        if os.path.exists(_STATE_FILE):
            os.remove(_STATE_FILE)
    except Exception:
        pass
    return False


def stop_other_modes():
    """Terminate any running assistant mode or stray Listen.pyw process other than current PID."""
    current_pid = os.getpid()
    state = _read_state()
    if state:
        for key in ("listener_pid", "pid"):
            p = state.get(key)
            if p and int(p) != current_pid:
                _kill_pid(p)

    # Also catch any stray mode processes started outside state tracking
    try:
        ps_cmd = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.ProcessId -ne " + str(current_pid) + " -and $_.CommandLine -match 'tokyo\\.py|FastTokyo\\.py|BanglaMain\\.py|Listen\\.pyw' } | "
            "Select-Object -ExpandProperty ProcessId"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in out.splitlines():
            line = line.strip()
            if line.isdigit():
                _kill_pid(int(line))
    except Exception:
        pass

    time.sleep(0.3)


def register_current_mode(script_name, listener_pid=None):
    """Stop any conflicting mode and register current process as the sole active mode."""
    stop_other_modes()
    _write_state({
        "pid": os.getpid(),
        "script": script_name,
        "listener_pid": listener_pid,
    })


def update_listener_pid(listener_pid):
    state = _read_state() or {"pid": os.getpid()}
    if state.get("pid") == os.getpid():
        state["listener_pid"] = listener_pid
        _write_state(state)


def unregister_current_mode():
    state = _read_state()
    if state and state.get("pid") == os.getpid():
        listener_pid = state.get("listener_pid")
        if listener_pid:
            _kill_pid(listener_pid)
        try:
            if os.path.exists(_STATE_FILE):
                os.remove(_STATE_FILE)
        except Exception:
            pass


def switch_to_mode(target_script, exit_current=False, listener_proc=None):
    """Cleanly close any other running mode and start target_script."""
    target_path = os.path.join(_BASE_DIR, target_script)
    if not os.path.exists(target_path):
        print(f"[ModeManager] Target script not found: {target_path}")
        return None

    if exit_current:
        try:
            from Codes.faceRec import release_camera
            release_camera()
        except Exception:
            pass
        if listener_proc is not None:
            _kill_pid(listener_proc.pid)
        unregister_current_mode()
    else:
        stop_other_modes()

    py_exe = get_python_exe(gui=False)
    proc = subprocess.Popen([py_exe, target_path], cwd=_BASE_DIR)
    _write_state({"pid": proc.pid, "script": target_script, "listener_pid": None})

    if exit_current:
        raise SystemExit(0)
    return proc
