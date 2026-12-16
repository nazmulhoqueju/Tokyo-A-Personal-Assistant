import os
import time
import speech_recognition as sr

_OUTPUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SpeechRecognition.txt")


def listen_loop():
    recognizer = sr.Recognizer()
    recognizer.energy_threshold = 3500
    recognizer.dynamic_energy_threshold = True
    print("Background listener started (Microphone -> SpeechRecognition.txt)")

    while True:
        try:
            with sr.Microphone() as source:
                audio = recognizer.listen(source, phrase_time_limit=15)
            try:
                text = recognizer.recognize_google(audio, language="en-US").strip()
                if text:
                    print(f"[Heard] {text}")
                    with open(_OUTPUT_FILE, "w", encoding="utf-8") as f:
                        f.write(text)
            except Exception:
                pass
        except Exception as e:
            print(f"[Listen Error] {e}")
            time.sleep(1)


if __name__ == "__main__":
    listen_loop()
