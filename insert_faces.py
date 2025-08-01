import sqlite3
import face_recognition
import os
import numpy as np

conn = sqlite3.connect('database.db')
cur = conn.cursor()

face_dir = 'face_data'

for filename in os.listdir(face_dir):
    if filename.endswith('.jpg') or filename.endswith('.png'):
        path = os.path.join(face_dir, filename)
        image = face_recognition.load_image_file(path)
        encoding = face_recognition.face_encodings(image)
        if encoding:
            enc = encoding[0].tobytes()  # Convert to bytes for BLOB
            name = filename.split('.')[0]
            email = f"{name}@example.com"
            cur.execute("INSERT INTO students (name, email, parent_email, encoding) VALUES (?, ?, ?, ?)", (name, email, parent_email, enc))

conn.commit()
conn.close()
