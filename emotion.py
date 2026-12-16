import cv2
import numpy as np
from keras.models import load_model

_cached_model = None
_cached_cascade = None


def _get_emotion_model():
    global _cached_model, _cached_cascade
    if _cached_model is None:
        _cached_model = load_model('model/model_file_30epochs.h5')
    if _cached_cascade is None:
        _cached_cascade = cv2.CascadeClassifier('haarcascades/haarcascade_frontalface_default.xml')
    return _cached_model, _cached_cascade


def _open_camera():
    for backend in (cv2.CAP_DSHOW, None):
        cap = cv2.VideoCapture(0) if backend is None else cv2.VideoCapture(0, backend)
        if cap.isOpened():
            for _ in range(3):
                cap.read()
            return cap
        cap.release()
    return None


def emotionO():
    model, faceDetect = _get_emotion_model()
    video = _open_camera()
    if video is None:
        print("[Emotion Error] Could not open camera.")
        return "neutral"

    labels_dict = {0: 'Angry', 1: 'Disgust', 2: 'Fear', 3: 'Happy', 4: 'Neutral', 5: 'Sad', 6: 'Surprise'}
    label = 4
    detected_count = 0
    attempts = 0

    try:
        while attempts < 100:
            ret, frame = video.read()
            attempts += 1
            if not ret or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = faceDetect.detectMultiScale(gray, 1.3, 3)
            for x, y, w, h in faces:
                sub_face_img = gray[y:y + h, x:x + w]
                resized = cv2.resize(sub_face_img, (48, 48))
                normalize = resized / 255.0
                reshaped = np.reshape(normalize, (1, 48, 48, 1))
                result = model.predict(reshaped, verbose=0)
                label = np.argmax(result, axis=1)[0]
                print(label)
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 0, 255), 1)
                cv2.rectangle(frame, (x, y), (x + w, y + h), (50, 50, 255), 2)
                cv2.rectangle(frame, (x, y - 40), (x + w, y), (50, 50, 255), -1)
                cv2.putText(frame, labels_dict[label], (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
                detected_count += 1
                break

            cv2.imshow("Emotion Detection", frame)
            k = cv2.waitKey(1) & 0xFF
            if k == ord('q') or k == 27 or detected_count >= 5:
                break
    finally:
        video.release()
        cv2.destroyAllWindows()

    emotion = labels_dict.get(label, 'neutral').lower()
    print(emotion)
    return emotion


def emotion1():
    model, faceDetect = _get_emotion_model()
    video = _open_camera()
    if video is None:
        print("[Emotion Error] Could not open camera.")
        return "neutral"

    labels_dict = {0: 'Angry', 1: 'Disgust', 2: 'Fear', 3: 'Happy', 4: 'Neutral', 5: 'Sad', 6: 'Surprise'}
    label = 4
    a = 1
    attempts = 0

    try:
        while a <= 2 and attempts < 20:
            ret, frame = video.read()
            attempts += 1
            if not ret or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = faceDetect.detectMultiScale(gray, 1.3, 3)
            for x, y, w, h in faces:
                sub_face_img = gray[y:y + h, x:x + w]
                resized = cv2.resize(sub_face_img, (48, 48))
                normalize = resized / 255.0
                reshaped = np.reshape(normalize, (1, 48, 48, 1))
                result = model.predict(reshaped, verbose=0)
                label = np.argmax(result, axis=1)[0]
                a += 1
                break
            k = cv2.waitKey(1) & 0xFF
            if k == ord('q') or k == 27:
                break
    finally:
        video.release()
        cv2.destroyAllWindows()

    emotion = labels_dict.get(label, 'neutral').lower()
    print(emotion)
    return emotion
