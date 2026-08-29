import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List

def sendMail(senderEmail: str, receiverEmail: List[str], subject: str, body: str, smtpServer: str, smtpPort: int, password: str) -> None:
    message = MIMEMultipart()
    message["From"] = senderEmail
    message["To"] = ", ".join(receiverEmail)
    message["Subject"] = subject
    message.attach(MIMEText(body, "plain"))

    try:
        server = smtplib.SMTP(smtpServer, smtpPort)
        server.starttls()
        server.login(senderEmail, password)
        server.sendmail(senderEmail, receiverEmail, message.as_string())
    except Exception as e:
        print(f"Error: {e}")
    finally:
        server.quit()

if __name__ == "__main__":
    mailDetails = {
        "senderEmail": "chiranjeevikumarbattula@gmail.com",
        "receiverEmail": ["chiranjeevi.battula@eizen.ai"],
        "smtpServer": "smtp.gmail.com",
        "smtpPort": 587,
        "password": "hsax uesq qvfd qkht"
    }

    sendMail(
        senderEmail=mailDetails["senderEmail"],
        receiverEmail=mailDetails["receiverEmail"],
        subject="Test Email",
        body="This is a test email sent using Python.",
        smtpServer=mailDetails["smtpServer"],
        smtpPort=mailDetails["smtpPort"],
        password=mailDetails["password"]
    )