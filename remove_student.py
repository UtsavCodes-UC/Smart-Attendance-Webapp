import sqlite3

def remove_student(student_name):
    conn = sqlite3.connect('database.db')
    cur = conn.cursor()

    cur.execute("DELETE FROM students WHERE name = ?", (student_name,))
    conn.commit()
    conn.close()
    print(f"✅ Student '{student_name}' removed successfully.")

# Change name here
remove_student("Utsav")
