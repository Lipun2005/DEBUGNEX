"""SMTP email delivery for DEBUGNEX account security messages.

Configure SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD and
SMTP_FROM_EMAIL in the backend environment. Gmail users can use an
App Password; never put mailbox credentials in source control.
"""
import os
import smtplib
from email.message import EmailMessage


def send_password_reset_otp(recipient: str, otp: str) -> None:
    host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    port = int(os.getenv("SMTP_PORT", "587"))
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    sender = os.getenv("SMTP_FROM_EMAIL", username).strip()

    if not username or not password or not sender:
        raise RuntimeError(
            "Email delivery is not configured. Set SMTP_USERNAME, "
            "SMTP_PASSWORD and SMTP_FROM_EMAIL."
        )

    message = EmailMessage()
    message["Subject"] = "Your DEBUGNEX password reset code"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        "A password reset was requested for your DEBUGNEX account.\n\n"
        f"Your one-time verification code is: {otp}\n\n"
        "This code expires in 10 minutes and can be used only once. "
        "If you did not request this, you can ignore this email.\n\n"
        "DEBUGNEX Security"
    )

    with smtplib.SMTP(host, port, timeout=15) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(username, password)
        server.send_message(message)
