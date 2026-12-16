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
import pywhatkit
import requests
import openai
import cv2

from Codes.faceRec import identify_user, faceRecognition, release_camera
from config import apikey
import emotion
from speech_control import play_with_barge_in

os.system("title Tokyo - Fast Response Mode")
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
chat_history = [{"role": "system", "content": "You are Tokyo, a fast, helpful personal voice assistant. Keep replies concise and conversational."}]

_SPEECH_FILE = "SpeechRecognition.txt"
_HISTORY_FILE = "HistoryChat.txt"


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

        play_with_barge_in(temp_file, lang="en", watch_file=_SPEECH_FILE)
        try:
            if os.path.exists(temp_file):
                os.remove(temp_file)
        except Exception:
            pass
    except Exception as e:
        print(f"[Speech Error] {e}")


def update():
    with open(_SPEECH_FILE, "w", encoding="utf-8") as f:
        f.write("nothing")
    with open(_HISTORY_FILE, "w", encoding="utf-8") as f:
        f.write("nothing")


def takecommand():
    while True:
        try:
            with open(_SPEECH_FILE, "r", encoding="utf-8") as f:
                data = f.read().strip().lower()
            with open(_HISTORY_FILE, "r", encoding="utf-8") as f:
                history = f.read().strip().lower()

            if data and data != "nothing" and data != history:
                with open(_HISTORY_FILE, "w", encoding="utf-8") as f:
                    f.write(data)
                print(f": Your Command : {data}\n")
                return data
        except Exception:
            pass
        time.sleep(0.15)


# ==========================================================
# 7. Face Recognition & 8. Emotion Detection (Startup)
# ==========================================================
def CheckSecurity():
    detected_user = "guest"
    try:
        face_names = identify_user(max_attempts=20, show_window=True)
        print(face_names)
        known = [n for n in face_names if n != "Unknown"]
        if known:
            detected_user = " ".join(known)
    except Exception as e:
        print(f"[Security Check Error] {e}")
    finally:
        release_camera()
    return detected_user


def greeting():
    hour = datetime.now().hour
    if 6 <= hour < 12:
        Speak("Good morning " + user, True)
    elif 12 <= hour < 18:
        Speak("Good afternoon " + user, True)
    else:
        Speak("Good evening " + user, True)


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


def respond(query):
    global chat_history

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

    elif "change to bangla language" in query:
        Speak("Ok sir, switching to Bangla mode")
        update()
        subprocess.Popen([sys.executable, "BanglaMain.py"])
        raise SystemExit(0)

    elif "open normal response mode" in query:
        Speak("Ok sir, normal response mode opening")
        update()
        subprocess.Popen([sys.executable, "tokyo.py"])
        raise SystemExit(0)

    # --- 8. Emotion Detection ---
    elif "emotion" in query or "how do i look" in query or "my mood" in query:
        try:
            Speak("Checking your emotion, wait sir")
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
            if face_names:
                known = [n for n in face_names if n != "Unknown"]
                if not known:
                    Speak("I don't know you sir")
                elif len(known) == 1:
                    Speak(f"Your name is {known[0]} sir")
                else:
                    Speak("Come one by one")
            else:
                Speak("I can't see you sir, please stand in front of the camera")
        except Exception as e:
            print(f"[Face Error] {e}")
            Speak("Resources are busy now, please try again later")
        finally:
            release_camera()

    elif "open face recognition camera" in query or "face recognition" in query:
        try:
            Speak("Opening face recognition camera. Press Q or Escape on the camera window to close.")
            while True:
                faceRecognition(show_window=True)
                key = cv2.waitKey(1) & 0xFF
                if key == 27 or key == ord("q"):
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
            update()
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
        try:
            if query.strip() == "search on youtube":
                Speak("What do you want me to search sir?")
                update()
                search = takecommand()
            else:
                search = query.replace("on youtube", "").replace("search", "").strip()
            if search:
                webbrowser.open("https://www.youtube.com/results?search_query=" + search)
                Speak("Searching " + search)
        except Exception:
            Speak("I don't understand sir")
    elif "open" in query and "on youtube" in query:
        try:
            if query.strip() == "open on youtube":
                Speak("What do you want me to open sir?")
                update()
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
        try:
            if query.strip() == "search on google":
                Speak("What do you want me to search sir?")
                update()
                search = takecommand()
            else:
                search = query.replace("on google", "").replace("search", "").strip()
            if search:
                webbrowser.open("https://www.google.com/search?q=" + search)
                Speak("Searching " + search)
        except Exception:
            Speak("I don't understand sir")
    elif "open google" in query:
        webbrowser.open("https://www.google.com")
        Speak("Opening Google")

    # --- 9. WhatsApp Automation ---
    elif "whatsapp message" in query:
        name = query.replace("whatsapp message", "").replace("send ", "").replace("to ", "").strip()
        if not name:
            Speak("Whom do you want to send the message to, sir?")
            update()
            name = takecommand()
        Speak(f"What's the message for {name}?")
        update()
        msg = takecommand()
        if name and msg:
            from Automations import WhatsappMsg
            WhatsappMsg(name, msg)
    elif "whatsapp call" in query or query.startswith("call "):
        name = query.replace("whatsapp call", "").replace("call ", "").replace("tokyo ", "").strip()
        if not name:
            Speak("Whom would you like to call, sir?")
            update()
            name = takecommand()
        if name:
            from Automations import WhatsappCall
            WhatsappCall(name)
    elif "whatsapp chat" in query or "chat on whatsapp" in query:
        Speak("With whom?")
        update()
        name = takecommand()
        if name:
            from Automations import WhatsappChat
            WhatsappChat(name)

    # --- 10. Real-Time Chat ---
    elif "reset chat" in query:
        _get_chat_bot().reset()
        Speak("Chat history cleared, sir.")
    elif "tokyo" in query:
        chat(query)
    else:
        chat(query)

    update()


if __name__ == "__main__":
    update()
    listener_proc = None
    if os.path.exists("Listen.pyw"):
        listener_proc = subprocess.Popen([sys.executable, "Listen.pyw"])

    if os.path.exists(r".\Required\Rainmeter\Rainmeter.exe"):
        try:
            os.startfile(r".\Required\Rainmeter\Rainmeter.exe")
        except Exception:
            pass

    user = CheckSecurity()
    greeting()
    time.sleep(1)
    emotionSpeak()
    Speak("Fast response mode is ready, sir.")

    try:
        while True:
            try:
                query = takecommand()
                if not query or query == "nothing":
                    continue

                if query in ("you can sleep", "tokyo sleep", "goodbye tokyo", "bye tokyo", "sleep tokyo"):
                    Speak("Ok sir, you can call me if you need me", True)
                    update()
                    try:
                        os.system("taskkill /f /im Rainmeter.exe")
                    except Exception:
                        pass
                    break

                if query in ("switch to ai", "real time chat", "start chat", "start real time chat"):
                    Speak("Real-time AI chat activated. Say exit to return.", True)
                    update()
                    while True:
                        ai_query = takecommand()
                        if ai_query and ai_query != "nothing":
                            if ai_query in ("exit", "stop chat", "exit chat"):
                                Speak("Exiting real-time chat, sir", True)
                                update()
                                break
                            openAI(ai_query)
                            update()
                    continue

                respond(query)
            except SystemExit:
                raise
            except Exception as loop_err:
                print(f"[FastTokyo Error] {loop_err}")
                Speak("I encountered an issue executing that command, sir.")
                update()
    finally:
        if listener_proc is not None:
            try:
                listener_proc.terminate()
            except Exception:
                pass
