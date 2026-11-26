"""Envío de la postulación por correo (SMTP). Solo se llama después de tu aprobación explícita."""
import mimetypes
import os
import smtplib
from email.message import EmailMessage


def send_application(settings, to_addr, subject, body, cv_path=None, from_name=""):
    host, user, pwd = settings.get("smtp_host"), settings.get("smtp_user"), settings.get("smtp_pass")
    port = int(settings.get("smtp_port") or 587)
    if not (host and user and pwd):
        raise RuntimeError("Configura el servidor de correo (SMTP) en Ajustes.")
    msg = EmailMessage()
    msg["From"] = f"{from_name} <{user}>" if from_name else user
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)
    if cv_path and os.path.exists(cv_path):
        ctype = mimetypes.guess_type(cv_path)[0] or "application/octet-stream"
        main, sub = ctype.split("/", 1)
        with open(cv_path, "rb") as f:
            msg.add_attachment(f.read(), maintype=main, subtype=sub, filename=os.path.basename(cv_path))
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=30) as s:
            s.login(user, pwd)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls()
            s.login(user, pwd)
            s.send_message(msg)
