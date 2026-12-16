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
from gtts import gTTS
import speech_recognition
import pywhatkit
import requests
import openai
import cv2

from Codes.faceRec import identify_user, faceRecognition, release_camera
from config import apikey
import emotion
from speech_control import play_with_barge_in

os.system("title Tokyo - Bangla Personal Assistant")
if os.path.exists("./SoundEffects/start3.mp3"):
    try:
        playsound("./SoundEffects/start3.mp3", False)
    except Exception:
        pass

openai.api_key = apikey
VOICE_BN = "bn-BD-NabanitaNeural"
WEATHER_API_KEY = "baecdbf7f75171e614a981fc4acba560"

emotionin = "neutral"
user = "অতিথি"
chat_history = [
    {"role": "system", "content": "You are Tokyo, a helpful personal voice assistant. Reply concisely in natural Bengali (Bangla)."}
]


def Speak(text, lang="bn", disableBackground=True):
    """Speak Bangla/English text reliably using Edge TTS with gTTS fallback."""
    if not text or not str(text).strip():
        return
    # Handle legacy calls where a boolean was mistakenly passed as 2nd positional arg
    if isinstance(lang, bool):
        lang = "bn"
    text_str = str(text).strip()
    temp_file = f"audio_bn_{random.randint(1000, 9999)}.mp3"

    try:
        voice = VOICE_BN if lang == "bn" else "en-US-AriaNeural"
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        communicate = edge_tts.Communicate(text_str, voice)
        loop.run_until_complete(communicate.save(temp_file))
        loop.close()
    except Exception:
        try:
            tts = gTTS(text=text_str, lang=lang if lang in ("bn", "en") else "bn")
            tts.save(temp_file)
        except Exception as e:
            print(f"[Bangla Speech Error] {e}")
            return

    try:
        play_with_barge_in(temp_file, lang="bn" if lang == "bn" else "en")
    except Exception as e:
        print(f"[Audio Playback Error] {e}")
    finally:
        try:
            if os.path.exists(temp_file):
                os.remove(temp_file)
        except Exception:
            pass


def takecommand():
    try:
        command = speech_recognition.Recognizer()
        with speech_recognition.Microphone() as source:
            command.energy_threshold = 3500
            command.dynamic_energy_threshold = True
            print('\033[36m' + "Listening (Bangla)...")
            audio = command.listen(source, phrase_time_limit=15)

            try:
                print('\033[31m' + "Recognizing...")
                query = command.recognize_google(audio, language="bn-BD")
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
    detected_user = ""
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


def wishMe():
    hour = int(datetime.now().hour)
    suffix = f" {user}" if user else ""
    if 0 <= hour < 12:
        Speak("শুভ সকাল" + suffix)
    elif 12 <= hour < 18:
        Speak("শুভ অপরাহ্ণ" + suffix)
    else:
        Speak("শুভ সন্ধ্যা" + suffix)


def emotionSpeak():
    global emotionin
    try:
        emotionin = emotion.emotion1()
    except Exception:
        emotionin = "neutral"

    responses = {
        "sad": "আপনার কি হয়েছে? আপনাকে এমন মন খারাপ দেখাচ্ছে কেনো?",
        "happy": "যখন আপনি খুশি থাকেন, আপনাকে তখন অনেক সুন্দর লাগে",
        "neutral": "আপনি ভাগ্যবান, আপনি সবার থেকে আলাদা",
        "disgust": "আপনি এরকম বিরক্ত হয়ে আছেন কেনো?",
        "angry": "আপনি রাগান্বিত কেনো? কোনো কিছু কি হয়েছে?",
        "surprise": "সারপ্রাইজ সব সময় আনন্দ নিয়ে আসে না, সব সময় প্রস্তুত থাকুন",
    }
    if emotionin in responses:
        Speak(responses[emotionin])
    Speak("আমি আপনার জন্য সব সময় প্রস্তুত। আপনার জন্য কি করতে পারি?")


# ==========================================================
# 10. Real-Time Chat (OpenAI in Bangla)
# ==========================================================
_chat_bot = None


def _get_chat_bot():
    global _chat_bot
    if _chat_bot is None:
        from ai_chat import RealTimeChat
        _chat_bot = RealTimeChat(lang="bn")
    return _chat_bot


def chat(command):
    clean_cmd = command.replace("টোকিও", "").replace("tokyo", "").strip()
    if not clean_cmd:
        Speak("জি বলুন, আমি কিভাবে সাহায্য করতে পারি?")
        return ""

    try:
        reply = _get_chat_bot().ask(clean_cmd)
        if reply:
            try:
                print('\033[32m' + "Tokyo: " + '\033[37m' + f"{reply}")
            except UnicodeEncodeError:
                # Windows consoles using a legacy code page cannot print Bangla.
                print("Tokyo:", reply.encode("ascii", "replace").decode("ascii"))
            Speak(reply)
        return reply
    except Exception as e:
        print(f"[Real-Time Chat Error] {e}")
        Speak("দুঃখিত স্যার, এই মুহূর্তে এআই চ্যাট সার্ভিসে সংযোগ করা যাচ্ছে না।")
        return ""


def openAI(speech):
    return chat(speech)


# ==========================================================
# 3. Weather Forecast Helper (Bangla)
# ==========================================================
def get_weather(query):
    city = "Bangladesh"
    try:
        url = f"https://api.openweathermap.org/data/2.5/weather?units=metric&q={city}&appid={WEATHER_API_KEY}"
        data = requests.get(url, timeout=10).json()
        if str(data.get("cod")) != "200":
            Speak("দুঃখিত স্যার, আবহাওয়ার তথ্য পাওয়া যায়নি।")
            return

        temp = int(data["main"]["temp"])
        humidity = data["main"]["humidity"]
        description = data["weather"][0]["description"]
        print(f"{city}: {temp}°C, {humidity}%, {description}")
        Speak(f"বাংলাদেশের তাপমাত্রা {temp} ডিগ্রি সেলসিয়াস, আর্দ্রতা {humidity} শতাংশ এবং আকাশ {description}।")

        if "ফোরকাস্ট" in query or "পূর্বাভাস" in query:
            f_url = f"https://api.openweathermap.org/data/2.5/forecast?units=metric&q={city}&cnt=4&appid={WEATHER_API_KEY}"
            f_data = requests.get(f_url, timeout=10).json()
            if str(f_data.get("cod")) == "200" and f_data.get("list"):
                next_temp = int(f_data["list"][0]["main"]["temp"])
                Speak(f"আগামী কয়েক ঘণ্টায় তাপমাত্রা প্রায় {next_temp} ডিগ্রি থাকতে পারে।")
    except Exception as e:
        print(f"[Weather Error] {e}")
        Speak("দুঃখিত স্যার, এই মুহূর্তে আবহাওয়ার তথ্য আনা সম্ভব হচ্ছে না।")


def _map_chrome_command(query):
    mapping = {
        "নতুন ট্যাব": "new tab",
        "ট্যাব বন্ধ": "close tab",
        "নতুন উইন্ডো": "new window",
        "হিস্ট্রি": "history",
        "ডাউনলোড": "download",
        "বুকমার্ক": "bookmark",
        "ইনকগনিটো": "incognito",
    }
    for bn, en in mapping.items():
        if bn in query:
            return en + " in chrome"
    return query


def _map_youtube_command(query):
    mapping = {
        "বিরতি": "pause",
        "পজ": "pause",
        "চালু": "resume",
        "রিজিউম": "resume",
        "ফুল স্ক্রিন": "full screen",
        "স্কিপ": "skip",
        "পিছনে": "back",
        "পরবর্তী": "next",
        "আগের": "previous",
        "মিউট": "mute",
        "আনমিউট": "unmute",
    }
    for bn, en in mapping.items():
        if bn in query:
            return en + " in youtube"
    return query


def respond(query):
    global chat_history

    # --- Basic Conversation ---
    if query in ("টোকিও", "tokyo"):
        Speak("জি বলুন")
    elif query in ("ওকে টোকিও", "ঠিক আছে টোকিও", "থামো", "চুপ", "চুপ করো"):
        Speak("ঠিক আছে স্যার")
    elif "হেলো" in query or "হ্যালো" in query or "hello" in query:
        Speak("হেলো স্যার")
    elif "কেমন আছো" in query or "তুমি ঠিক আছো" in query:
        Speak("আমি ভালো আছি, আপনি কেমন আছেন?")
    elif "তোমার নাম কি" in query or "কে তুমি" in query or "তুমি কে" in query:
        Speak("আমার নাম টোকিও")
    elif "ধন্যবাদ" in query:
        Speak("স্বাগতম স্যার")

    elif "ইংরেজি ভাষার মোড" in query or "ইংরেজি মোড" in query:
        Speak("ওকে স্যার, ইংরেজি মোডে সুইচ করা হচ্ছে")
        subprocess.Popen([sys.executable, "tokyo.py"])
        raise SystemExit(0)

    elif "ফাস্ট রেস্পন্স" in query:
        Speak("ওকে স্যার, ফাস্ট রেস্পন্স মোড ওপেন করছি")
        subprocess.Popen([sys.executable, "FastTokyo.py"])
        raise SystemExit(0)

    # --- 8. Emotion Detection ---
    elif "ইমোশন" in query or "মুড" in query or "emotion" in query:
        try:
            Speak("একটু অপেক্ষা করুন")
            a = emotion.emotionO()
            bn_emotions = {
                "angry": "রাগান্বিত",
                "disgust": "বিরক্ত",
                "fear": "ভীত",
                "happy": "খুশি",
                "neutral": "স্বাভাবিক",
                "sad": "দুঃখিত",
                "surprise": "বিস্মিত",
            }
            Speak("আপনাকে দেখে মনে হচ্ছে আপনি " + bn_emotions.get(a, a))
        except Exception as e:
            print(f"[Emotion Error] {e}")
            Speak("ক্যামেরা বা রিসোর্স এখন ব্যস্ত, পরে আবার চেষ্টা করুন")

    # --- 7. Face Recognition ---
    elif "আমার নাম কি" in query or "আমাকে কি তুমি চিনো" in query or "আমাকে চিনো" in query:
        try:
            Speak("আপনার চেহারা যাচাই করছি স্যার")
            face_names = identify_user(max_attempts=15, show_window=True)
            print(face_names)
            if face_names:
                known = [n for n in face_names if n != "Unknown"]
                if not known:
                    Speak("আমি আপনাকে চিনতে পারছি না স্যার")
                elif len(known) == 1:
                    Speak(f"আপনার নাম {known[0]} স্যার")
                else:
                    Speak("দয়া করে একজন একজন করে ক্যামেরার সামনে আসুন")
            else:
                Speak("আমি আপনাকে দেখতে পারছি না, দয়া করে ক্যামেরার সামনে আসুন")
        except Exception as e:
            print(f"[Face Recognition Error] {e}")
            Speak("ক্যামেরা এখন ব্যস্ত, পরে আবার চেষ্টা করুন")
        finally:
            release_camera()

    elif "ফেস রিকোগনাইশেন" in query or "ফেস ক্যামেরা" in query:
        try:
            Speak("ফেস রিকগনিশন ক্যামেরা চালু করা হচ্ছে। বন্ধ করতে কিউ অথবা এস্কেপ চাপুন।")
            while True:
                faceRecognition(show_window=True)
                key = cv2.waitKey(1) & 0xFF
                if key == 27 or key == ord('q'):
                    break
            Speak("ফেস রিকগনিশন ক্যামেরা বন্ধ করা হয়েছে")
        except Exception as e:
            print(f"[Face Camera Error] {e}")
            Speak("ক্যামেরা চালু করতে সমস্যা হয়েছে")
        finally:
            release_camera()

    # --- 3. Weather Forecast ---
    elif "তাপমাত্রা" in query or "আবহাওয়া" in query or "ফোরকাস্ট" in query or "পূর্বাভাস" in query:
        get_weather(query)

    # --- 4. Location Information ---
    elif "আমার লোকেশন" in query or "আমি কোথায়" in query or "লোকেশন" in query:
        from Features import My_Location
        My_Location()

    # --- 5. Maps ---
    elif "কোথায়" in query or "ম্যাপ" in query:
        from Automations import GoogleMaps
        place = query.replace("কোথায়", "").replace("ম্যাপ", "").replace("টোকিও", "").strip()
        if not place:
            Speak("কোন জায়গাটি ম্যাপে দেখতে চান?")
            place = takecommand()
        GoogleMaps(place)

    # --- 6. NASA Information ---
    elif "স্পেস স্টেশন" in query or "আইএসএস" in query:
        from Nasa import IssTracker
        IssTracker()
    elif "মঙ্গল" in query or "মার্স" in query:
        from Nasa import MarsImage
        MarsImage()
    elif "গ্রহাণু" in query or "অ্যাস্টেরয়েড" in query:
        from Nasa import Astro
        Astro()
    elif "নাসা" in query or "nasa" in query:
        from Nasa import NasaNews
        NasaNews()

    # --- 1. YouTube Automation ---
    elif "ইউটিউবে" in query and "সার্চ" in query:
        try:
            search = query.replace("ইউটিউবে", "").replace("সার্চ", "").replace("করো", "").strip()
            if not search:
                Speak("আপনি ইউটিউবে কি সার্চ করতে চান?")
                search = takecommand()
            if search:
                webbrowser.open("https://www.youtube.com/results?search_query=" + search)
                Speak("ইউটিউবে অনুসন্ধান করা হচ্ছে " + search)
        except Exception:
            Speak("কি বলেছেন আমি বুঝতে পারি নাই")

    elif "ইউটিউব ওপেন" in query or "ইউটিউব চালু" in query:
        webbrowser.open("https://www.youtube.com")
        Speak("ইউটিউব ওপেন করা হচ্ছে")

    elif "গানটি শুনাও" in query or "গান শোনাও" in query:
        song = query.replace("গানটি শুনাও", "").replace("গান শোনাও", "").strip()
        if song:
            Speak("শুরু হচ্ছে " + song)
            pywhatkit.playonyt(song)

    elif "ইউটিউব" in query:
        from Automations import YouTubeAuto
        YouTubeAuto(_map_youtube_command(query))

    # --- 2. Chrome Automation ---
    elif "ক্রোম ওপেন" in query:
        Speak("ওকে স্যার")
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
            Speak("ক্রোম ওপেন করা হয়েছে")
        else:
            webbrowser.open("https://www.google.com")
            Speak("ব্রাউজার ওপেন করা হয়েছে")

    elif "ক্রোম বন্ধ" in query:
        subprocess.call(["taskkill", "/F", "/IM", "chrome.exe"])
        Speak("ক্রোম বন্ধ করা হয়েছে")

    elif "ক্রোমে" in query:
        from Automations import ChromeAuto
        ChromeAuto(_map_chrome_command(query))

    elif "গুগলে" in query and "সার্চ" in query:
        try:
            search = query.replace("গুগলে", "").replace("সার্চ", "").replace("করো", "").strip()
            if not search:
                Speak("আপনি গুগলে কি সার্চ করতে চান?")
                search = takecommand()
            if search:
                webbrowser.open("https://www.google.com/search?q=" + search)
                Speak("গুগলে অনুসন্ধান করা হচ্ছে " + search)
        except Exception:
            Speak("কি বলেছেন আমি বুঝতে পারি নাই")

    elif "গুগল ওপেন" in query:
        webbrowser.open("https://www.google.com")
        Speak("গুগল ওপেন করা হচ্ছে")

    # --- 9. WhatsApp Automation ---
    elif "হোয়াটসঅ্যাপে মেসেজ" in query or "হোয়াটসঅ্যাপ মেসেজ" in query:
        name = query.replace("হোয়াটসঅ্যাপে ", "").replace("হোয়াটসঅ্যাপ ", "").replace("মেসেজ", "").replace("কে ", "").strip()
        if not name:
            Speak("কাকে মেসেজ পাঠাতে চান?")
            name = takecommand()
        Speak(f"কি মেসেজ করতে হবে {name} কে?")
        msg = takecommand()
        if name and msg:
            from Automations import WhatsappMsg
            WhatsappMsg(name, msg)

    elif "হোয়াটসঅ্যাপে কল" in query or "হোয়াটসঅ্যাপ কল" in query:
        name = query.replace("হোয়াটসঅ্যাপে কল", "").replace("হোয়াটসঅ্যাপ কল", "").replace("করো", "").replace("টোকিও", "").strip()
        if not name:
            Speak("কাকে কল করতে চান?")
            name = takecommand()
        if name:
            from Automations import WhatsappCall
            WhatsappCall(name)

    elif "হোয়াটসঅ্যাপ চ্যাট" in query:
        Speak("কার সাথে?")
        name = takecommand()
        if name:
            from Automations import WhatsappChat
            WhatsappChat(name)

    # --- 10. Real-Time Chat ---
    elif "চ্যাট রিসেট" in query:
        _get_chat_bot().reset()
        Speak("চ্যাট হিস্ট্রি মুছে ফেলা হয়েছে স্যার।")

    elif "টোকিও" in query:
        chat(query)

    else:
        chat(query)


if __name__ == "__main__":
    if os.path.exists(r".\Required\Rainmeter\Rainmeter.exe"):
        try:
            os.startfile(r".\Required\Rainmeter\Rainmeter.exe")
        except Exception:
            pass

    user = CheckSecurity()
    wishMe()
    time.sleep(1)
    emotionSpeak()

    while True:
        try:
            query = takecommand()
            if not query:
                continue

            if query in ("তুমি এখন ঘুমাতে পারো", "ঘুমাও", "বাই", "গুড বাই", "টোকিও ঘুমাও"):
                Speak("ওকে স্যার, আপনার যখন দরকার হবে আমাকে ডাক দিবেন")
                try:
                    os.system("taskkill /f /im Rainmeter.exe")
                except Exception:
                    pass
                break

            if query in ("ওপেন এ আই", "রিয়েল টাইম চ্যাট", "চ্যাট শুরু"):
                Speak("রিয়েল টাইম এআই চ্যাট চালু হয়েছে। বন্ধ করতে বের বলুন।")
                while True:
                    try:
                        ai_query = takecommand()
                        if ai_query:
                            if ai_query in ("বের", "exit", "চ্যাট বন্ধ"):
                                Speak("ওকে স্যার, চ্যাট থেকে বের হয়ে আসলাম")
                                break
                            openAI(ai_query)
                    except Exception as ai_err:
                        print(f"[AI Error] {ai_err}")
                continue

            try:
                respond(query)
            except SystemExit:
                raise
            except Exception as resp_err:
                print(f"[Bangla Command Error] {resp_err}")
                Speak("দুঃখিত স্যার, কমান্ডটি চালাতে সমস্যা হয়েছে।")
        except SystemExit:
            raise
        except Exception as loop_err:
            print(f"[Main Loop Error] {loop_err}")
            time.sleep(1)
