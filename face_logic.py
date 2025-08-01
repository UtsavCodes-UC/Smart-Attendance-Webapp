import face_recognition
import cv2
import sqlite3
import numpy as np
import time

def load_known_faces():
    conn = sqlite3.connect('database.db')
    cur = conn.cursor()
    cur.execute("SELECT name, encoding FROM students")
    rows = cur.fetchall()
    conn.close()

    names = []
    encodings = []

    for name, blob in rows:
        encoding = np.frombuffer(blob, dtype=np.float64)
        names.append(name)
        encodings.append(encoding)

    return names, encodings

def recognize_faces(duration=60):  # duration in seconds (15 minutes)
    known_names, known_encodings = load_known_faces()
    present = set()

    cap = cv2.VideoCapture(0)
    start_time = time.time()

    while time.time() - start_time < duration:
        ret, frame = cap.read()
        if not ret:
            continue

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        face_locations = face_recognition.face_locations(rgb)
        face_encodings = face_recognition.face_encodings(rgb, face_locations)

        for encoding in face_encodings:
            matches = face_recognition.compare_faces(known_encodings, encoding)
            if True in matches:
                index = matches.index(True)
                present.add(known_names[index])

        # Optional: display frame (comment out if headless)
        cv2.imshow("Scanning for Attendance...", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

        time.sleep(1)  # slight delay to avoid CPU overuse

    cap.release()
    cv2.destroyAllWindows()
    return list(present)
