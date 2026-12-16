import asyncio
import os
import random
import re
import sys
import tempfile
import threading
import time

import edge_tts

import config

# Windows consoles may not be UTF-8; Bangla replies must never crash print().
try:
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
except Exception:
    pass

_ENGLISH_VOICE = "en-US-AriaNeural"
_BANGLA_VOICE = "bn-BD-NabanitaNeural"
_MULTILINGUAL_VOICE = "en-US-AvaMultilingualNeural"

try:
    from speech_control import play_with_barge_in as _default_play
except Exception:
    _default_play = None

_speak_lock = threading.Lock()


def _has_bengali(text):
    """Return True when text contains Bengali (Bangla) script."""
    return any("\u0980" <= ch <= "\u09FF" for ch in str(text or ""))


def _voices_for(text):
    if _has_bengali(text):
        return [_BANGLA_VOICE, _MULTILINGUAL_VOICE]
    return [_ENGLISH_VOICE, _MULTILINGUAL_VOICE]


def _synthesize(text, voices, attempts=2):
    """Create an MP3 for text. Retries and falls back between voices."""
    last_error = None
    for voice in voices:
        for attempt in range(attempts):
            temp_file = os.path.join(
                tempfile.gettempdir(),
                f"tokyo_voice_{random.randint(100000, 999999)}.mp3",
            )
            try:
                loop = asyncio.new_event_loop()
                try:
                    asyncio.set_event_loop(loop)
                    loop.run_until_complete(edge_tts.Communicate(text, voice).save(temp_file))
                finally:
                    loop.close()
                if os.path.exists(temp_file) and os.path.getsize(temp_file) > 0:
                    return temp_file
                raise RuntimeError("Edge TTS returned empty audio")
            except Exception as e:
                last_error = e
                try:
                    if os.path.exists(temp_file):
                        os.remove(temp_file)
                except Exception:
                    pass
                if attempt + 1 < attempts:
                    time.sleep(0.35)
    if last_error is not None:
        raise last_error
    raise RuntimeError("Speech synthesis failed")


def _split_sentences(text):
    return [p.strip() for p in re.split(r"(?<=[।.!?])\s+|\n+", str(text)) if p.strip()]


def _play_audio(path, module):
    play = getattr(module, "play_with_barge_in", None) or _default_play
    watch_file = getattr(module, "_SPEECH_FILE", None)
    try:
        if watch_file:
            play(path, lang="en", watch_file=watch_file)
        else:
            play(path, lang="en")
    except TypeError:
        play(path)


def _speak_text(text, module):
    """Speak text once, never overlapping with another Speak call."""
    audio_str = str(text or "").strip()
    if not audio_str:
        return
    voices = _voices_for(audio_str)
    with _speak_lock:
        try:
            path = _synthesize(audio_str, voices)
            try:
                _play_audio(path, module)
            finally:
                try:
                    if os.path.exists(path):
                        os.remove(path)
                except Exception:
                    pass
            return
        except Exception as first_error:
            parts = _split_sentences(audio_str)
            if len(parts) <= 1:
                print(f"[Speech Error] {first_error}")
                return
        # Last resort: sentence by sentence, so one bad segment cannot
        # silence the entire reply.
        for part in parts:
            try:
                path = _synthesize(part, voices)
            except Exception as part_error:
                print(f"[Speech Error] {part_error}")
                continue
            try:
                _play_audio(path, module)
            finally:
                try:
                    if os.path.exists(path):
                        os.remove(path)
                except Exception:
                    pass


def _install_bangla_voice_hook():
    """Replace Tokyo's Speak with a robust English/Bangla speaker.

    All speech changes stay inside ai_chat.py: text containing Bengali script
    is spoken with the Bangla voice, English with the English voice. Speech is
    serialized with a lock so two replies can never talk over each other.
    """
    for module_name in ("tokyo", "__main__", "FastTokyo"):
        module = sys.modules.get(module_name)
        if module is None:
            continue
        basename = os.path.basename(str(getattr(module, "__file__", "") or "")).lower()
        if basename not in ("tokyo.py", "fasttokyo.py"):
            continue
        speak = getattr(module, "Speak", None)
        if not callable(speak) or not hasattr(module, "VOICE"):
            continue
        if getattr(speak, "_bangla_voice_hook", False):
            continue

        def speak_with_language(audio, *args, __module=module, **kwargs):
            previous = getattr(__module, "VOICE", _ENGLISH_VOICE)
            __module.VOICE = _BANGLA_VOICE if _has_bengali(audio) else _ENGLISH_VOICE
            try:
                _speak_text(audio, __module)
            finally:
                __module.VOICE = previous

        speak_with_language._bangla_voice_hook = True
        module.Speak = speak_with_language


class RealTimeChat:
    """Real-time conversational AI for Tokyo.

    Primary model : Google Gemini 3.5 Flash-Lite (low latency, good for voice chat)
    Fallback      : OpenAI gpt-4o-mini (works with openai 0.28.x and 1.x)

    The class keeps a short rolling history so follow-up questions work
    naturally, while staying cheap and fast enough for spoken conversation.
    """

    _MAX_HISTORY = 16  # user + model messages kept for context

    def __init__(self, lang="en"):
        self.lang = "bn" if lang == "bn" else "en"
        self.history = []
        self._gemini_client = None
        self._openai_client = None

        if self.lang == "bn":
            self.system_instruction = (
                "You are Tokyo, a helpful personal voice assistant. "
                "Reply concisely and naturally in Bengali (Bangla)."
            )
        else:
            self.system_instruction = (
                "You are Tokyo, a helpful personal voice assistant. "
                "You can understand and reply in English and Bangla (Bengali). "
                "Reply in the same language the user uses. "
                "If the user asks you to speak or reply in Bangla, reply in Bengali script "
                "(not romanized). Keep replies concise and conversational."
            )

    # ------------------------------------------------------------------
    # Keys / model
    # ------------------------------------------------------------------
    def _get_gemini_key(self):
        return (
            str(getattr(config, "gemini_api_key", "") or "").strip()
            or os.environ.get("GEMINI_API_KEY", "").strip()
        )

    def _get_openai_key(self):
        key = (
            str(getattr(config, "apikey", "") or "").strip()
            or os.environ.get("OPENAI_API_KEY", "").strip()
        )
        # Only accept real OpenAI keys; a Gemini key in config.apikey is ignored.
        return key if key.startswith("sk-") else ""

    def _get_gemini_model(self):
        model = str(getattr(config, "gemini_model", "") or "").strip()
        return model or "gemini-3.5-flash-lite"

    def _gemini_model_candidates(self):
        """Configured model first, then known-working fallbacks."""
        primary = self._get_gemini_model()
        candidates = [primary]
        for fallback in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
            if fallback not in candidates:
                candidates.append(fallback)
        return candidates

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def reset(self):
        """Forget the current conversation."""
        self.history = []

    def ask(self, prompt_text):
        """Return the assistant reply for prompt_text (empty string if blank)."""
        _install_bangla_voice_hook()
        text = str(prompt_text).strip()
        if not text:
            return ""

        gemini_key = self._get_gemini_key()
        if gemini_key:
            try:
                reply = self._ask_gemini(text, gemini_key)
                if reply:
                    self._remember(text, reply)
                    return reply
            except Exception as e:
                print(f"[Gemini API Error] {e}")

        openai_key = self._get_openai_key()
        if openai_key:
            try:
                reply = self._ask_openai(text, openai_key)
                if reply:
                    self._remember(text, reply)
                    return reply
            except Exception as e:
                print(f"[OpenAI Fallback Error] {e}")

        if not gemini_key and not openai_key:
            return self._msg(
                "Please set your Gemini API key in config.py to use real-time AI chat, sir.",
                "অনুগ্রহ করে config.py ফাইলে আপনার জেমিনি এপিআই কী সেট করুন।",
            )
        return self._msg(
            "Sorry sir, I cannot connect to the AI chat service right now.",
            "দুঃখিত স্যার, এই মুহূর্তে এআই চ্যাট সার্ভিসে সংযোগ করা যাচ্ছে না।",
        )

    # ------------------------------------------------------------------
    # Gemini 3.5 Flash-Lite
    # ------------------------------------------------------------------
    def _ask_gemini(self, text, key):
        from google import genai
        from google.genai import types

        if self._gemini_client is None:
            self._gemini_client = genai.Client(api_key=key)

        contents = []
        for turn in self.history[-8:]:
            contents.append(
                types.Content(
                    role=turn["role"],
                    parts=[types.Part.from_text(text=turn["text"])],
                )
            )
        contents.append(
            types.Content(role="user", parts=[types.Part.from_text(text=text)])
        )

        last_error = None
        for model in self._gemini_model_candidates():
            try:
                response = self._gemini_client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=self.system_instruction,
                        temperature=0.7,
                        max_output_tokens=300,
                    ),
                )
                reply = (response.text or "").strip()
                if reply:
                    return reply
            except Exception as e:
                last_error = e
                message = str(e).lower()
                retryable = any(
                    token in message
                    for token in ("503", "unavailable", "high demand", "404", "not_found", "no longer available")
                )
                if not retryable:
                    raise

        if last_error is not None:
            raise last_error
        return ""

    # ------------------------------------------------------------------
    # OpenAI fallback
    # ------------------------------------------------------------------
    def _ask_openai(self, text, key):
        import openai

        messages = [{"role": "system", "content": self.system_instruction}]
        for turn in self.history[-8:]:
            role = "assistant" if turn["role"] == "model" else "user"
            messages.append({"role": role, "content": turn["text"]})
        messages.append({"role": "user", "content": text})

        model = "gpt-4o-mini"

        if hasattr(openai, "OpenAI"):  # openai >= 1.0
            if self._openai_client is None:
                self._openai_client = openai.OpenAI(api_key=key)
            response = self._openai_client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.7,
                max_tokens=300,
            )
            return (response.choices[0].message.content or "").strip()

        # openai 0.28.x (the version pinned in requirements.txt)
        openai.api_key = key
        response = openai.ChatCompletion.create(
            model=model,
            messages=messages,
            temperature=0.7,
            max_tokens=300,
        )
        return (response.choices[0].message.content or "").strip()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _remember(self, user_text, reply):
        self.history.append({"role": "user", "text": user_text})
        self.history.append({"role": "model", "text": reply})
        if len(self.history) > self._MAX_HISTORY:
            self.history = self.history[-self._MAX_HISTORY:]

    def _msg(self, en, bn):
        return bn if self.lang == "bn" else en


_install_bangla_voice_hook()


if __name__ == "__main__":
    bot = RealTimeChat()
    print("Tokyo real-time chat ready. Type 'exit' to quit.")
    while True:
        try:
            query = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if query.lower() in ("exit", "quit", "bye"):
            break
        if query:
            print("Tokyo:", bot.ask(query))
