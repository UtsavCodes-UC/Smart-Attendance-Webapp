from flask import Flask, render_template, request, redirect, jsonify
import sqlite3
from datetime import datetime
import threading
import time
import schedule
from face_logic import recognize_faces
import pytz
import smtplib
from email.message import EmailMessage
from datetime import timedelta
from werkzeug.utils import secure_filename
import os
import face_recognition

app = Flask(__name__)

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
TIME_SLOTS = ["09:00", "10:00", "11:00", "12:00", "12:51", "14:00", "15:00", "16:12"]  # You can customize this
IST = pytz.timezone('Asia/Kolkata')

def get_current_ist_time():
    return datetime.now(IST)

def init_schedule_jobs():
    conn = sqlite3.connect('database.db')
    cur = conn.cursor()
    cur.execute("SELECT subject, start_time, day FROM timetable")
    rows = cur.fetchall()
    conn.close()

    schedule.clear()

    for subject, start_time, day in rows:
        day_lower = day.lower()
        if hasattr(schedule.every(), day_lower):
            getattr(schedule.every(), day_lower).at(start_time).do(record_attendance, subject=subject)
            print(f"[📅] Scheduled '{subject}' on {day} at {start_time}")
        else:
            print(f"[⚠️] Invalid day in DB: {day}")

def record_attendance(subject):
    present = recognize_faces()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    date_str = datetime.now().strftime("%Y-%m-%d, %A")

    conn = sqlite3.connect('database.db')
    cur = conn.cursor()

    # Insert present students
    for name in present:
        cur.execute("INSERT INTO attendance (student_name, subject, timestamp) VALUES (?, ?, ?)",
                    (name, subject, timestamp))

    # Get all students from DB
    cur.execute("SELECT name FROM students")
    all_students = [row[0] for row in cur.fetchall()]
    absentees = [s for s in all_students if s not in present]

    # Get teacher's email
    cur.execute("SELECT teacher_email FROM timetable WHERE subject = ?", (subject,))
    row = cur.fetchone()
    teacher_email = row[0] if row else None

    # Moved: Get parent emails while DB is still open
    for student in absentees:
        cur.execute("SELECT parent_email FROM students WHERE name = ?", (student,))
        row = cur.fetchone()
        if row and row[0]:
            parent_email = row[0]
            send_parent_absent_email(student, parent_email, subject, date_str)

    conn.commit()
    conn.close()

    # Send teacher email after DB is closed
    if teacher_email:
        send_absentees_email(teacher_email, subject, date_str, absentees)

    print(f"✅ Attendance recorded for {subject}. Present: {present} | Absent: {absentees}")


@app.route('/')
def home():
    return render_template('index.html')

@app.route('/timetable', methods=['GET', 'POST'])
def timetable():
    if request.method == 'POST':
        conn = sqlite3.connect('database.db')
        cur = conn.cursor()
        cur.execute("DELETE FROM timetable")  # Overwrite old schedule

        for day in DAYS:
            for slot in TIME_SLOTS:
                subject = request.form.get(f"{day}_{slot}_subject")
                email = request.form.get(f"{day}_{slot}_email")
                if subject and email:
                    cur.execute("""
                        INSERT INTO timetable (subject, teacher_email, start_time, end_time, day)
                        VALUES (?, ?, ?, ?, ?)""",
                        (subject, email, slot, "", day))  # end_time left empty for now

        conn.commit()
        conn.close()
        init_schedule_jobs()  # Refresh the jobs after update
        return redirect('/')

    # Fetch existing timetable to pre-fill form
    conn = sqlite3.connect('database.db')
    cur = conn.cursor()
    cur.execute("SELECT subject, teacher_email, start_time, day FROM timetable")
    entries = cur.fetchall()
    conn.close()

    prefilled = {}
    for subject, email, slot, day in entries:
        prefilled[(day, slot)] = {'subject': subject, 'email': email}

    return render_template('timetable.html', days=DAYS, slots=TIME_SLOTS, prefilled=prefilled)


@app.route('/absentees', methods=['GET', 'POST'])
def show_absentees():
    absentees = []
    subject = ""
    slot = ""
    date = ""
    show_results = False

    if request.method == 'POST':
        date = request.form['date']
        subject = request.form['subject']
        slot = request.form['slot']
        show_results = True

        # Parse date and slot to datetime
        try:
            from datetime import timedelta

            start_dt = datetime.strptime(f"{date} {slot}", "%Y-%m-%d %H:%M")
            end_dt = start_dt + timedelta(minutes=1)
        except ValueError:
            return "Invalid date or time format", 400

        conn = sqlite3.connect('database.db')
        cur = conn.cursor()

        # Get all students
        cur.execute("SELECT name FROM students")
        all_students = set(row[0] for row in cur.fetchall())

        # Get present students within 10 min window
        cur.execute("""
            SELECT DISTINCT student_name FROM attendance
            WHERE subject = ?
              AND timestamp BETWEEN ? AND ?
        """, (subject, start_dt.strftime("%Y-%m-%d %H:%M:%S"), end_dt.strftime("%Y-%m-%d %H:%M:%S")))
        present_students = set(row[0] for row in cur.fetchall())

        absentees = list(all_students - present_students)
        conn.close()

    return render_template('absentees.html', absentees=absentees, subject=subject, slot=slot, date=date, show_results=show_results)


@app.route('/get_subjects_slots', methods=['POST'])
def get_subjects_slots():
    data = request.get_json()
    selected_date = data.get('date')

    if not selected_date:
        return jsonify({'subjects': [], 'slots': [], 'subject_slot_map': {}})

    day_name = datetime.strptime(selected_date, '%Y-%m-%d').strftime('%A')

    conn = sqlite3.connect('database.db')
    cur = conn.cursor()
    cur.execute("SELECT subject, start_time FROM timetable WHERE day = ?", (day_name,))
    rows = cur.fetchall()
    conn.close()

    subject_slot_map = {}
    for subject, slot in rows:
        subject_slot_map.setdefault(subject, []).append(slot)

    return jsonify({
        'subject_slot_map': subject_slot_map
    })

UPLOAD_FOLDER = 'face_data'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        parent_email = request.form['parent_email']
        file = request.files['photo']
        

        if file and allowed_file(file.filename):
            filename = secure_filename(f"{file.filename}") #REMEBER TO CHANGE SOMETHING HERE
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
            file.save(filepath)

            # Process image to extract face encoding
            image = face_recognition.load_image_file(filepath)
            face_locations = face_recognition.face_locations(image)
            face_encodings = face_recognition.face_encodings(image, face_locations)

            if not face_encodings:
                os.remove(filepath)  # Cleanup
                return "❌ No face detected in the uploaded image.", 400

            encoding = face_encodings[0]

            # Save to DB
            conn = sqlite3.connect('database.db')
            cur = conn.cursor()
            cur.execute("INSERT INTO students (name, email, parent_email, encoding) VALUES (?, ?, ?, ?)",
                        (name, email, parent_email, encoding.tobytes()))
            conn.commit()
            conn.close()

            return redirect('/')
        else:
            return "❌ Invalid file format. Only JPG, JPEG, PNG allowed.", 400

    return render_template('register.html')

def send_parent_absent_email(student_name, parent_email, subject, date_str):
    msg = EmailMessage()
    msg['Subject'] = f"{student_name} was absent for {subject} class"
    msg['From'] = "upatel2107.up@gmail.com"
    msg['To'] = parent_email

    body = f"Dear Parent,\n\nThis is to inform you that your child, {student_name}, was absent for the {subject} class on {date_str}.\n\nRegards,\nSmart Attendance System"
    msg.set_content(body)

    with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
        smtp.login('upatel2107.up@gmail.com', 'royfoaebtcbotgcu')  # Using app password
        smtp.send_message(msg)

def send_absentees_email(teacher_email, subject, date_str, absentees):

    msg = EmailMessage()
    msg['Subject'] = f"Absentees for {subject} class on {date_str}"
    msg['From'] = "upatel2107.up@gmail.com"  # Replace with your sending email
    msg['To'] = teacher_email

    if absentees:
        body = f"📅 Absentees for {subject} class on {date_str}:\n\n"
        body += "\n".join(f"• {student}" for student in absentees)
    else:
        body = f"✅ No absentees for {subject} class on {date_str}. All students were present."

    msg.set_content(body)

    # Use your SMTP server credentials here
    with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
        smtp.login('upatel2107.up@gmail.com', 'royfoaebtcbotgcu')  # Use app password if Gmail
        smtp.send_message(msg)



def run_scheduler():
    while True:
        schedule.run_pending()
        time.sleep(1)

if __name__ == '__main__':
    init_schedule_jobs()
    t = threading.Thread(target=run_scheduler)
    t.daemon = True
    t.start()
    app.run(debug=True)
