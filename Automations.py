import os
import webbrowser as web
from time import sleep
import pyttsx3
from pyautogui import click
from keyboard import press, press_and_release, write
from geopy.distance import great_circle
from geopy.geocoders import Nominatim
import geocoder

engine = pyttsx3.init('sapi5')
voices = engine.getProperty('voices')
engine.setProperty('voices', voices[5].id if len(voices) > 5 else voices[0].id)


def Speak(audio):
    print(" ")
    print(f": {audio}")
    try:
        engine.say(str(audio))
        engine.runAndWait()
    except Exception as e:
        print(f"[TTS Error] {e}")
    print(" ")


def _open_whatsapp():
    """Launch desktop WhatsApp via local path, Windows URI protocol, or WhatsApp Web fallback."""
    local_app = os.path.expandvars(r"%LOCALAPPDATA%\WhatsApp\WhatsApp.exe")
    if os.path.exists(local_app):
        os.startfile(local_app)
        return True
    try:
        os.startfile("whatsapp:")
        return True
    except Exception:
        web.open("https://web.whatsapp.com")
        return True


def WhatsappMsg(name, message):
    try:
        Speak(f"Opening WhatsApp to send message to {name}")
        _open_whatsapp()
        sleep(8)
        click(x=195, y=115)
        sleep(1)
        write(name)
        sleep(0.5)
        click(x=188, y=249)
        sleep(0.5)
        click(x=571, y=690)
        sleep(0.5)
        write(message)
        press('enter')
        Speak(f"Message sent to {name}, sir.")
    except Exception as e:
        Speak("Sorry sir, I could not send the WhatsApp message.")
        print(f"[WhatsApp Error] {e}")


def WhatsappCall(name):
    try:
        Speak(f"Calling {name} on WhatsApp, sir.")
        _open_whatsapp()
        sleep(8)
        click(x=195, y=115)
        sleep(1)
        write(name)
        sleep(1)
        click(x=188, y=249)
        sleep(1)
        click(x=571, y=690)
        sleep(1)
        click(x=1198, y=63)
    except Exception as e:
        Speak("Sorry sir, I could not place the WhatsApp call.")
        print(f"[WhatsApp Call Error] {e}")


def WhatsappChat(name):
    try:
        Speak(f"Opening WhatsApp chat with {name}, sir.")
        _open_whatsapp()
        sleep(8)
        click(x=195, y=115)
        sleep(1)
        write(name)
        sleep(1)
        click(x=188, y=249)
        sleep(1)
        click(x=571, y=690)
        sleep(1)
    except Exception as e:
        Speak("Sorry sir, I could not open WhatsApp chat.")
        print(f"[WhatsApp Chat Error] {e}")


def ChromeAuto(command):
    query = str(command).lower()

    if 'new tab' in query:
        press_and_release('ctrl + t')
        Speak("Opening new tab, sir.")
    elif 'close tab' in query:
        press_and_release('ctrl + w')
        Speak("Closing tab, sir.")
    elif 'new window' in query:
        press_and_release('ctrl + n')
        Speak("Opening new Chrome window, sir.")
    elif 'history' in query:
        press_and_release('ctrl + h')
        Speak("Opening Chrome history, sir.")
    elif 'download' in query:
        press_and_release('ctrl + j')
        Speak("Opening Chrome downloads, sir.")
    elif 'bookmark' in query:
        press_and_release('ctrl + d')
        press('enter')
        Speak("Page bookmarked, sir.")
    elif 'incognito' in query:
        press_and_release('ctrl + shift + n')
        Speak("Opening incognito window, sir.")
    elif 'switch tab' in query:
        tab = query.replace("in chrome", "").replace("switch tab", "").replace("to", "").strip()
        if tab.isdigit():
            press_and_release(f'ctrl + {tab}')
            Speak(f"Switched to tab {tab}, sir.")
        else:
            Speak("Please specify a valid tab number, sir.")
    elif 'open' in query:
        name = query.replace("in chrome", "").replace("open", "").strip()
        if 'youtube' in name:
            web.open("https://www.youtube.com/")
            Speak("Opening YouTube in Chrome, sir.")
        elif 'google' in name:
            web.open("https://www.google.com/")
            Speak("Opening Google in Chrome, sir.")
        elif name:
            domain = name.replace(" ", "")
            if "." not in domain:
                domain = f"https://www.{domain}.com"
            elif not domain.startswith("http"):
                domain = f"https://{domain}"
            web.open(domain)
            Speak(f"Opening {name} in Chrome, sir.")
        else:
            Speak("Please tell me which website to open, sir.")
    else:
        Speak("No Chrome command found!")


def YouTubeAuto(command):
    query = str(command).lower()

    if 'pause' in query:
        press('space')
        Speak("Video paused, sir.")
    elif 'resume' in query or 'play' in query:
        press('space')
        Speak("Video resumed, sir.")
    elif 'full screen' in query:
        press('f')
        Speak("Toggling full screen, sir.")
    elif 'film screen' in query or 'theater' in query:
        press('t')
        Speak("Toggling theater mode, sir.")
    elif 'skip' in query or 'forward' in query:
        press('l')
        Speak("Skipping forward, sir.")
    elif 'back' in query or 'rewind' in query:
        press('j')
        Speak("Rewinding video, sir.")
    elif 'increase' in query:
        press_and_release('page up')
        Speak("Increasing volume, sir.")
    elif 'decrease' in query:
        press_and_release('page down')
        Speak("Decreasing volume, sir.")
    elif 'previous' in query:
        press_and_release('shift + p')
        Speak("Playing previous video, sir.")
    elif 'next' in query:
        press_and_release('shift + n')
        Speak("Playing next video, sir.")
    elif 'unmute' in query:
        press('m')
        Speak("Video unmuted, sir.")
    elif 'mute' in query:
        press('m')
        Speak("Video muted, sir.")
    else:
        Speak("No YouTube command found!")


def GoogleMaps(Place):
    Place = str(Place).strip()
    if not Place:
        Speak("Please tell me the place name, sir.")
        return

    Url_Place = "https://www.google.com/maps/place/" + Place.replace(" ", "+")
    web.open(url=Url_Place)

    try:
        geolocator = Nominatim(user_agent="tokyo_assistant_geocoder")
        location = geolocator.geocode(Place, addressdetails=True, timeout=10)
        if not location:
            Speak(f"Opened Google Maps for {Place}, sir.")
            return

        target_latlon = (location.latitude, location.longitude)
        address = location.raw.get('address', {})
        city = address.get('city') or address.get('town') or address.get('village') or ''
        state = address.get('state', '')
        country = address.get('country', '')
        loc_parts = [p for p in (city, state, country) if p]
        if loc_parts:
            Speak(f"{Place} is in {', '.join(loc_parts)}.")

        current_loca = geocoder.ip('me')
        current_latlon = current_loca.latlng
        if current_latlon:
            distance = great_circle(current_latlon, target_latlon).kilometers
            Speak(f"Sir, {Place} is {round(distance, 2)} kilometres away from your location.")
    except Exception as e:
        print(f"[Maps Error] {e}")
        Speak(f"Opened Google Maps for {Place}, sir.")
