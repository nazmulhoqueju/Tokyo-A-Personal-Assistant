import pyttsx3
import requests

engine = pyttsx3.init('sapi5')
voices = engine.getProperty('voices')
engine.setProperty('voices', voices[5].id if len(voices) > 5 else voices[0].id)


def Speak(audio):
    print(" ")
    print(f": {audio}")
    engine.say(audio)
    engine.runAndWait()
    print(" ")


def My_Location():
    Speak("Checking your location...")
    try:
        ip_add = requests.get('https://api.ipify.org', timeout=8).text.strip()
        url = f'https://get.geojs.io/v1/ip/geo/{ip_add}.json'
        geo_d = requests.get(url, timeout=8).json()

        city = geo_d.get('city', '')
        region = geo_d.get('region', '')
        country = geo_d.get('country', '')

        parts = [p for p in (city, region, country) if p]
        if parts:
            Speak(f"Sir, you are now in {', '.join(parts)}.")
        else:
            Speak("Sorry sir, I could not determine your exact location.")
    except Exception as e:
        print(f"[Location Error] {e}")
        Speak("Sorry sir, I could not fetch your location due to a network error.")
