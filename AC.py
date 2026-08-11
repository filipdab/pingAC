#!/usr/bin/env python3

import os
import time
import subprocess
import smtplib
from datetime import datetime
from email.mime.text import MIMEText

SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
USERNAME = "nadawca@gmail.com"
PASSWORD = ""

TO = "filipdab@gmail.com"

HOST = "192.168.1.112"
STATE = "/tmp/internet_down"

FAIL_LIMIT = 3
failed_checks = 0


def send_mail(subject, body):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    body = f"""
{body}

-------------------------
Data i czas zdarzenia:
{timestamp}
-------------------------
Monitoring Raspberry Pi
"""

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = USERNAME
    msg["To"] = TO

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=10) as server:
        server.starttls()
        server.login(USERNAME, PASSWORD)
        server.send_message(msg)


while True:

    ping = subprocess.run(
        ["ping", "-c", "3", "-W", "2", HOST],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )

    now = datetime.now()

    if ping.returncode == 0:

        # Urządzenie odpowiada - zerujemy licznik błędów
        failed_checks = 0

        if os.path.exists(STATE):

            with open(STATE, "r") as f:
                outage_start = f.read().strip()

            if outage_start:
                outage_time = datetime.strptime(
                    outage_start,
                    "%Y-%m-%d %H:%M:%S"
                )

                duration = now - outage_time

                try:
                    send_mail(
                        "INFO - prąd wrócił",
                        f"""
Zasilanie zostało przywrócone.

Początek awarii:
{outage_start}

Powrót zasilania:
{now.strftime("%Y-%m-%d %H:%M:%S")}

Czas trwania awarii:
{duration}
"""
                    )

                except Exception as e:
                    print(f"Błąd wysyłania e-maila: {e}")

            os.remove(STATE)

    else:

        # Brak odpowiedzi - zwiększamy licznik
        failed_checks += 1

        print(
            f"[{now.strftime('%Y-%m-%d %H:%M:%S')}] "
            f"Brak odpowiedzi ({failed_checks}/{FAIL_LIMIT})"
        )

        # Alarm dopiero po 3 kolejnych nieudanych testach
        if failed_checks >= FAIL_LIMIT and not os.path.exists(STATE):

            outage_start = now.strftime("%Y-%m-%d %H:%M:%S")

            try:
                send_mail(
                    "ALERT - Brak prądu",
                    f"""
Brak odpowiedzi z {HOST}.

Prawdopodobny zanik zasilania.

Zasilanie nie odpowiadało przez
co najmniej {FAIL_LIMIT * 15} sekund.

Czas rozpoczęcia:
{outage_start}
"""
                )

            except Exception as e:
                print(f"Błąd wysyłania e-maila: {e}")

            with open(STATE, "w") as f:
                f.write(outage_start)

    time.sleep(15)
