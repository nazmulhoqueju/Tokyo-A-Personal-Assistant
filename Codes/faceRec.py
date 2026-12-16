import face_recognition
import cv2
import os
import glob
import pickle
import numpy as np


class SimpleFacerec:
    def __init__(self):
        self.known_face_encodings = []
        self.known_face_names = []
        self.frame_resizing = 0.5

    def load_encoding_images(self, images_path):
        cache_dir = images_path if os.path.isdir(images_path) else os.path.dirname(images_path)
        cache_file = os.path.join(cache_dir, "encodings_cache.pkl")
        valid_exts = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
        image_files = sorted([
            f for f in glob.glob(os.path.join(images_path, "*.*"))
            if os.path.splitext(f)[1].lower() in valid_exts
        ])
        signature = [(os.path.basename(f), os.path.getmtime(f)) for f in image_files]

        if os.path.exists(cache_file):
            try:
                with open(cache_file, "rb") as f:
                    cache_data = pickle.load(f)
                if cache_data.get("signature") == signature:
                    self.known_face_encodings = cache_data["encodings"]
                    self.known_face_names = cache_data["names"]
                    print(f"Loaded {len(self.known_face_names)} encoding images from cache (instant).")
                    return
            except Exception:
                pass

        print(f"{len(image_files)} encoding images found. Computing encodings...")
        self.known_face_encodings = []
        self.known_face_names = []
        for img_path in image_files:
            img = cv2.imread(img_path)
            if img is None:
                continue
            rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            basename = os.path.basename(img_path)
            filename, _ = os.path.splitext(basename)
            encs = face_recognition.face_encodings(rgb_img)
            if encs:
                self.known_face_encodings.append(encs[0])
                self.known_face_names.append(filename)

        try:
            with open(cache_file, "wb") as f:
                pickle.dump({
                    "signature": signature,
                    "encodings": self.known_face_encodings,
                    "names": self.known_face_names,
                }, f)
        except Exception:
            pass
        print("Encoding images loaded and cached.")

    def detect_known_faces(self, frame):
        small_frame = cv2.resize(frame, (0, 0), fx=self.frame_resizing, fy=self.frame_resizing)
        rgb_small_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
        face_locations = face_recognition.face_locations(rgb_small_frame)
        face_encodings = face_recognition.face_encodings(rgb_small_frame, face_locations)

        face_names = []
        for face_encoding in face_encodings:
            name = "Unknown"
            if self.known_face_encodings:
                matches = face_recognition.compare_faces(self.known_face_encodings, face_encoding)
                face_distances = face_recognition.face_distance(self.known_face_encodings, face_encoding)
                best_match_index = np.argmin(face_distances)
                if matches[best_match_index]:
                    name = self.known_face_names[best_match_index]
            face_names.append(name)

        face_locations = np.array(face_locations)
        if face_locations.size > 0:
            face_locations = (face_locations / self.frame_resizing).astype(int)
        return face_locations, face_names


face = SimpleFacerec()
_FACES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Faces")
face.load_encoding_images(_FACES_DIR)
cam = None


def _open_camera():
    global cam
    if cam is not None and cam.isOpened():
        return cam
    for backend in (cv2.CAP_DSHOW, None):
        cap = cv2.VideoCapture(0) if backend is None else cv2.VideoCapture(0, backend)
        if cap.isOpened():
            # Discard initial warmup frames so exposure settles and frame isn't dark
            for _ in range(3):
                cap.read()
            cam = cap
            return cam
        cap.release()
    return None


def release_camera():
    global cam
    if cam is not None:
        try:
            cam.release()
        except Exception:
            pass
        cam = None
    try:
        cv2.destroyAllWindows()
    except Exception:
        pass


def faceRecognition(show_window=True):
    cap = _open_camera()
    if cap is None:
        print("[Camera Error] Could not open camera 0.")
        return []

    success, img = cap.read()
    if not success or img is None:
        return []

    face_locations, face_names = face.detect_known_faces(img)
    for face_loc, name in zip(face_locations, face_names):
        y1, x2, y2, x1 = face_loc[0], face_loc[1], face_loc[2], face_loc[3]
        cv2.rectangle(img, (x1, y1), (x2, y2), (255, 128, 0), 4)
        cv2.putText(img, name.upper(), (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 128, 0), 2)

    if show_window:
        cv2.imshow("Cam", img)
        cv2.waitKey(1)
    return face_names


def identify_user(max_attempts=20, show_window=True):
    """Run face recognition for up to max_attempts frames and always release the camera."""
    face.load_encoding_images(_FACES_DIR)
    last_names = []
    try:
        for _ in range(max_attempts):
            names = faceRecognition(show_window=show_window)
            if names:
                last_names = names
                known = [n for n in names if n != "Unknown"]
                if known:
                    return known
    finally:
        release_camera()
    return last_names
