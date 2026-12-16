import os
import time
import cv2
import pyttsx3


def _speak(text):
    print(text)
    try:
        engine = pyttsx3.init('sapi5')
        engine.say(text)
        engine.runAndWait()
    except Exception:
        pass


def capture_rgb_photo(file_name, save_directory=None):
    if save_directory is None:
        save_directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Faces")

    cap = None
    for backend in (cv2.CAP_DSHOW, None):
        temp = cv2.VideoCapture(0) if backend is None else cv2.VideoCapture(0, backend)
        if temp.isOpened():
            cap = temp
            break
        temp.release()

    if cap is None:
        _speak("Error: Could not open camera.")
        return

    _speak("Please look at the camera. Capturing your photo in 2 seconds.")
    try:
        # Warm up camera sensor and show preview briefly
        for _ in range(15):
            ret, frame = cap.read()
            if ret and frame is not None:
                cv2.imshow("Add User - Look at Camera", frame)
                cv2.waitKey(30)

        ret, frame = cap.read()
        if not ret or frame is None:
            _speak("Error: Could not read frame from camera.")
            return

        os.makedirs(save_directory, exist_ok=True)
        save_path = os.path.join(save_directory, f"{file_name}.jpg")
        cv2.imwrite(save_path, frame)

        # Remove encoding cache so the newly added user is indexed on next run
        cache_file = os.path.join(save_directory, "encodings_cache.pkl")
        if os.path.exists(cache_file):
            try:
                os.remove(cache_file)
            except Exception:
                pass

        _speak(f"User {file_name} added successfully.")
        time.sleep(1)
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    _speak("Please enter your name in the terminal.")
    name = input("Enter your name: ").strip()
    if name:
        capture_rgb_photo(name)
    else:
        _speak("No name entered. Cancelled.")
