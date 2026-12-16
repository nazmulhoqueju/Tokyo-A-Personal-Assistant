"""Stoppable speech playback with "Ok Tokyo" barge-in support.

The assistant normally plays edge-tts MP3 files with playsound, which blocks
and cannot be interrupted.  This module plays the same MP3 through the
Windows MCI API so it can be stopped instantly, and runs a short-lived
background listener that watches for the stop phrase while audio is playing.
Pressing Esc or F9 also stops speech instantly.
"""

import ctypes
import os
import re
import threading
import time

import speech_recognition as sr

try:
    _winmm = ctypes.windll.winmm
except AttributeError:  # not on Windows
    _winmm = None

_VK_ESCAPE = 0x1B
_VK_F9 = 0x78

_EN_STOP_PHRASES = (
    "ok tokyo",
    "okay tokyo",
    "okey tokyo",
    "ok tokio",
    "okay tokio",
    "tokyo stop",
    "stop talking",
    "stop speaking",
    "stop it",
    "please stop",
    "shut up",
    "be quiet",
)

_BN_STOP_PHRASES = (
    "ওকে টোকিও",
    "ঠিক আছে টোকিও",
    "টোকিও থামো",
    "টোকিও থাম",
    "থামো",
    "থাম",
    "চুপ",
    "চুপ করো",
)

_alias_lock = threading.Lock()
_alias_counter = 0


def _next_alias():
    global _alias_counter
    with _alias_lock:
        _alias_counter += 1
        return f"tokyo_audio_{_alias_counter}"


def _mci(command):
    buf = ctypes.create_unicode_buffer(512)
    code = _winmm.mciSendStringW(command, buf, 511, 0)
    return code, buf.value


def _mci_error(code):
    buf = ctypes.create_unicode_buffer(512)
    _winmm.mciGetErrorStringW(code, buf, 511)
    return buf.value


def _stop_key_pressed():
    """Esc or F9 stops speech even when the microphone misses the phrase."""
    if os.name != "nt":
        return False
    user32 = ctypes.windll.user32
    for vk in (_VK_ESCAPE, _VK_F9):
        if user32.GetAsyncKeyState(vk) & 0x8000:
            return True
    return False


class _MciPlayer:
    """Minimal MP3 player built on Windows MCI (supports stop)."""

    def __init__(self, path):
        if _winmm is None:
            raise RuntimeError("Windows MCI is not available")
        self.alias = _next_alias()
        self._closed = False
        full_path = os.path.abspath(path)
        code, _ = _mci(f'open "{full_path}" type mpegvideo alias {self.alias}')
        if code != 0:
            raise RuntimeError(_mci_error(code))

    def play(self):
        code, _ = _mci(f"play {self.alias}")
        if code != 0:
            raise RuntimeError(_mci_error(code))

    def is_playing(self):
        code, mode = _mci(f"status {self.alias} mode")
        return code == 0 and mode.strip().lower() == "playing"

    def stop(self):
        if not self._closed:
            _mci(f"stop {self.alias}")

    def close(self):
        if not self._closed:
            _mci(f"close {self.alias}")
            self._closed = True


_TOKYO_WORDS = {
    "tokyo", "tokio", "tokiyo", "tokeyo", "toukyou", "tokia",
}
_OK_WORDS = {"ok", "okay", "okey", "oke", "oki", "okie"}
_STOP_WORDS = {
    "stop", "quiet", "shut", "enough", "cancel", "wait",
    "tham", "thamo", "thami", "thamao", "chup", "bondho", "bandho", "bandh",
}


def _normalize(text):
    cleaned = re.sub(r"[^\w\s]", " ", str(text).lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean_for_match(text):
    """Normalize and repair common recognizer splits/accent spellings."""
    cleaned = _normalize(text)
    if not cleaned:
        return ""
    cleaned = re.sub(r"\bto\s+kyo\b", "tokyo", cleaned)
    cleaned = re.sub(r"\bto\s+ki\s+yo\b", "tokyo", cleaned)
    cleaned = re.sub(r"\btok\s+yo\b", "tokyo", cleaned)
    cleaned = re.sub(r"\btokiyo\b|\btokeyo\b|\btokio\b|\btoukyou\b|\btokia\b", "tokyo", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _matches_stop_phrase(text, lang="en"):
    cleaned = _clean_for_match(text)
    if not cleaned:
        return False
    compact = cleaned.replace(" ", "")

    # Exact phrases in both languages (also match when words are split).
    for phrase in _EN_STOP_PHRASES + _BN_STOP_PHRASES:
        p = _normalize(phrase)
        if not p:
            continue
        if p in cleaned or p.replace(" ", "") in compact:
            return True

    words = cleaned.split()
    has_tokyo = (
        any(w in _TOKYO_WORDS for w in words)
        or "tokyo" in compact
        or "tokio" in compact
    )
    if has_tokyo:
        # Adjacent in either order: "okay tokyo", "tokyo stop", "tokyo thamo".
        for w in tuple(_OK_WORDS) + tuple(_STOP_WORDS):
            if (w + "tokyo") in compact or ("tokyo" + w) in compact:
                return True
        # Short interjections: "okay, Tokyo", "Tokyo please stop".
        if len(words) <= 3 and any(w in (_OK_WORDS | _STOP_WORDS) for w in words):
            return True

    # Bare short stop words: "stop", "thamo", "chup koro".
    # Kept to very short transcripts so Tokyo's own sentence containing
    # "stop" cannot stop itself.
    if len(words) <= 2 and any(w in _STOP_WORDS for w in words):
        return True
    return False


def _read_text_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def _watch_file_for_stop(stop_event, path, lang):
    """FastTokyo already runs Listen.pyw; watch its output file instead of
    opening a second microphone stream."""
    path = os.path.abspath(path)
    last = _read_text_file(path)
    while not stop_event.is_set():
        current = _read_text_file(path)
        if current and current != last:
            last = current
            if _matches_stop_phrase(current, lang):
                print(f"[Barge-in] Stop phrase detected: {current}")
                stop_event.set()
                return
        time.sleep(0.1)


def _looks_like_stop_candidate(text):
    cleaned = _clean_for_match(text)
    compact = cleaned.replace(" ", "")
    return (
        any(w in _TOKYO_WORDS for w in cleaned.split())
        or "tokyo" in compact
        or any(w in _STOP_WORDS for w in cleaned.split())
        or any(w in _OK_WORDS for w in cleaned.split())
    )


def _listen_for_stop(stop_event, lang, ready_event=None):
    """Listen while audio plays and set stop_event on the stop phrase."""
    recognizer = sr.Recognizer()
    # A fixed, lower threshold hears the user over Tokyo's own voice. The old
    # dynamic threshold climbed with the TTS output and could miss "ok tokyo".
    recognizer.energy_threshold = 1200
    recognizer.dynamic_energy_threshold = False
    recognizer.pause_threshold = 0.5
    recognizer.operation_timeout = 4
    language = "bn-BD" if lang == "bn" else "en-US"
    reported_error = False

    while not stop_event.is_set():
        try:
            mic = sr.Microphone()
            with mic as source:
                if ready_event is not None:
                    ready_event.set()
                while not stop_event.is_set():
                    try:
                        audio = recognizer.listen(source, timeout=0.25, phrase_time_limit=2.0)
                    except sr.WaitTimeoutError:
                        continue
                    except Exception:
                        time.sleep(0.1)
                        break  # reopen the microphone and keep listening
                    try:
                        text = recognizer.recognize_google(audio, language=language)
                    except Exception:
                        continue
                    if _matches_stop_phrase(text, lang):
                        print(f"[Barge-in] Stop phrase detected: {text}")
                        stop_event.set()
                        return
                    if _looks_like_stop_candidate(text):
                        print(f"[Barge-in] Heard: {text}")
        except Exception as e:
            if not reported_error:
                print(f"[Barge-in listener error] {e}")
                reported_error = True
            time.sleep(0.25)


def play_with_barge_in(path, lang="en", watch_file=None):
    """Play an MP3 and stop early when the user says "Ok Tokyo".

    watch_file: read recognized text from this file (FastTokyo/Listen.pyw)
    instead of opening a second microphone stream.
    """
    try:
        player = _MciPlayer(path)
    except Exception as e:
        print(f"[Audio Player] MCI unavailable ({e}); using playsound.")
        from playsound import playsound
        playsound(path, True)
        return

    stop_event = threading.Event()
    ready_event = threading.Event()
    if watch_file:
        listener = threading.Thread(
            target=_watch_file_for_stop,
            args=(stop_event, watch_file, lang),
            daemon=True,
        )
    else:
        listener = threading.Thread(
            target=_listen_for_stop,
            args=(stop_event, lang, ready_event),
            daemon=True,
        )

    listener.start()
    if not watch_file:
        # Let the microphone open before speech starts so the first words
        # ("ok tokyo") are not missed while the listener is still starting.
        ready_event.wait(timeout=0.8)
    try:
        player.play()
        while player.is_playing():
            key_stop = _stop_key_pressed()
            if stop_event.is_set() or key_stop:
                if key_stop:
                    print("[Barge-in] Stop key pressed")
                player.stop()
                break
            time.sleep(0.05)
    finally:
        stop_event.set()
        player.close()
        listener.join(timeout=4.0)
