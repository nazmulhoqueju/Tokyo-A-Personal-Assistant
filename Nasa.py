import os
import random
from datetime import datetime
import requests
import cartopy.crs as ccrs
import matplotlib.pyplot as plt
from PIL import Image
import pyttsx3

engine = pyttsx3.init('sapi5')
voices = engine.getProperty('voices')
engine.setProperty('voices', voices[5].id if len(voices) > 5 else voices[0].id)


def Speak(audio):
    print(" ")
    print(f": {audio}")
    engine.say(audio)
    engine.runAndWait()
    print(" ")


Api_Key = "nPcBlnqoQfKg31opVd7BFh23GE5PcfyfxUbpYKrZ"


def NasaNews(Date=None):
    if not Date:
        Date = datetime.now().strftime("%Y-%m-%d")

    Speak("Extracting data from NASA.")
    try:
        Url = "https://api.nasa.gov/planetary/apod"
        Params = {'api_key': Api_Key, 'date': str(Date)}
        r = requests.get(Url, params=Params, timeout=10)
        Data = r.json()

        if 'explanation' not in Data or 'title' not in Data:
            Speak("NASA data is unavailable for that date.")
            return

        Info = Data['explanation']
        Title = Data['title']
        Image_Url = Data.get('url', '')

        if Image_Url and Data.get('media_type') == 'image':
            os.makedirs("DataBase\\NasaDataBase", exist_ok=True)
            Image_r = requests.get(Image_Url, timeout=15)
            Path_2 = os.path.join("DataBase", "NasaDataBase", f"{Date}.jpg")
            with open(Path_2, 'wb') as f:
                f.write(Image_r.content)
            img = Image.open(Path_2)
            img.show()

        Speak(f"Title: {Title}")
        Speak(f"According to NASA: {Info[:500]}")
    except Exception as e:
        print(f"[NASA News Error] {e}")
        Speak("Sorry sir, I could not fetch NASA news right now.")


def Summary(Boby):
    try:
        list__ = ('2', '3', '4', '5')
        value = random.choice(list__)
        path = os.path.join("DataBase", "NasaDataBase", "Images Used", f"{value}.jpg")
        if os.path.exists(path):
            os.startfile(path)

        url = "https://hubblesite.org/api/v3/glossary/" + str(Boby)
        r = requests.get(url, timeout=10)
        Data = r.json()

        if Data and 'definition' in Data:
            Speak(f"According to NASA: {Data['definition']}")
        else:
            Speak("No data available, try again later!")
    except Exception as e:
        print(f"[NASA Summary Error] {e}")
        Speak("No data available, try again later!")


def MarsImage():
    name = 'curiosity'
    date = '2020-12-3'
    url = f"https://api.nasa.gov/mars-photos/api/v1/rovers/{name}/photos?earth_date={date}&api_key={Api_Key}"

    try:
        r = requests.get(url, timeout=10)
        Data = r.json()
        Photos = Data.get('photos', [])[:5]
        if not Photos:
            Speak("No Mars photos found right now.")
            return

        os.makedirs("DataBase\\NasaDataBase\\MarsImage", exist_ok=True)
        for index, photo in enumerate(Photos):
            full_camera_name = photo['camera']['full_name']
            date_of_photo = photo['earth_date']
            img_url = photo['img_src']

            p = requests.get(img_url, timeout=15)
            Path_2 = os.path.join("DataBase", "NasaDataBase", "MarsImage", f"{index}.jpg")
            with open(Path_2, 'wb') as file:
                file.write(p.content)

            os.startfile(Path_2)
            Speak(f"This image was captured with {full_camera_name} on {date_of_photo}.")
    except Exception as e:
        print(f"[NASA Mars Error] {e}")
        Speak("There is an error fetching Mars images.")


def IssTracker():
    try:
        url = "http://api.open-notify.org/iss-now.json"
        r = requests.get(url, timeout=10)
        Data = r.json()

        dt = Data['timestamp']
        lat = Data['iss_position']['latitude']
        lon = Data['iss_position']['longitude']

        print(f"Time And Date : {dt}")
        print(f"Latitude : {lat}")
        print(f"Longitude : {lon}")

        Speak(f"The International Space Station is currently at latitude {round(float(lat), 2)} and longitude {round(float(lon), 2)}.")

        plt.figure(figsize=(10, 8))
        ax = plt.axes(projection=ccrs.PlateCarree())
        ax.stock_img()
        plt.scatter(float(lon), float(lat), color='blue', marker='o')
        plt.title("International Space Station (ISS) Live Location")
        plt.show()
    except Exception as e:
        print(f"[ISS Tracker Error] {e}")
        Speak("Sorry sir, I could not track the space station right now.")


def Astro(start_date=None, end_date=None):
    if not start_date:
        start_date = datetime.now().strftime("%Y-%m-%d")
    if not end_date:
        end_date = start_date

    try:
        url = f"https://api.nasa.gov/neo/rest/v1/feed?start_date={start_date}&end_date={end_date}&api_key={Api_Key}"
        r = requests.get(url, timeout=10)
        Data = r.json()

        Total_Astro = Data['element_count']
        neo = Data['near_earth_objects']

        Speak(f"Total asteroids between {start_date} and {end_date} is {Total_Astro}.")
        for body in neo.get(start_date, [])[:5]:
            print(body['id'], body['name'], body['absolute_magnitude_h'])
    except Exception as e:
        print(f"[NASA Astro Error] {e}")
        Speak("Sorry sir, I could not retrieve asteroid data.")
