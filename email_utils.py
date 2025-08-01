import smtplib
from email.mime.text import MIMEText
from config import EMAIL, PASSWORD

def send_absent_email(absentees, to):
    subject = "Today's Absentees"
    body = "Absent Students:\n" + "\n".join(absentees)

    msg = MIMEText(body)
    msg['Subject'] = subject
    msg['From'] = EMAIL
    msg['To'] = to

    with smtplib.SMTP('smtp.gmail.com', 587) as server:
        server.starttls()
        server.login(EMAIL, PASSWORD)
        server.sendmail(EMAIL, to, msg.as_string())
