#!/usr/bin/env python3
"""
monthly_report.py

Generuje raport PDF z awariami zasilania za POPRZEDNI miesiąc
(na podstawie outages.csv zapisywanego przez AC.py) i wysyła go mailem.

Uruchamiany raz w miesiącu przez cron (patrz opis konfiguracji w rozmowie).
"""

import os
import smtplib
import calendar
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.header import Header

from raport_pdf import REPORTS_DIR, load_outages, build_pdf

# ===================== KONFIGURACJA =====================
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
USERNAME = os.environ.get("PINGAC_MAIL_FROM", "")  # adres Gmail nadawcy
PASSWORD = os.environ.get("PINGAC_MAIL_PASSWORD", "")
TO = "filipdab@gmail.com"

# ==========================================================

os.makedirs(REPORTS_DIR, exist_ok=True)

MIESIACE_PL = {
    1: "Styczeń", 2: "Luty", 3: "Marzec", 4: "Kwiecień",
    5: "Maj", 6: "Czerwiec", 7: "Lipiec", 8: "Sierpień",
    9: "Wrzesień", 10: "Październik", 11: "Listopad", 12: "Grudzień",
}


def get_previous_month_range(today=None):
    """Zwraca (rok, miesiąc) poprzedniego miesiąca względem dzisiaj."""
    today = today or datetime.now()
    year = today.year
    month = today.month - 1
    if month == 0:
        month = 12
        year -= 1
    return year, month


def month_bounds(year, month):
    last_day = calendar.monthrange(year, month)[1]
    return datetime(year, month, 1), datetime(year, month, last_day, 23, 59, 59)


def send_report_mail(pdf_path, year, month):
    month_name_pl = MIESIACE_PL[month]

    msg = MIMEMultipart()
    msg["Subject"] = Header(f"Raport zasilania — {month_name_pl} {year}", "utf-8")
    msg["From"] = USERNAME
    msg["To"] = TO

    body = MIMEText(
        f"W załączniku raport PDF z awariami zasilania za {month_name_pl} {year}.\n\n"
        f"Monitoring Raspberry Pi",
        _charset="utf-8",
    )
    msg.attach(body)

    with open(pdf_path, "rb") as f:
        attachment = MIMEApplication(f.read(), _subtype="pdf")
        attachment.add_header(
            "Content-Disposition", "attachment", filename=os.path.basename(pdf_path)
        )
        msg.attach(attachment)

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=15) as server:
        server.starttls()
        server.login(USERNAME, PASSWORD)
        server.send_message(msg)


def main():
    year, month = get_previous_month_range()
    rows = load_outages(*month_bounds(year, month))

    filename = f"raport_{year}_{month:02d}.pdf"
    output_path = os.path.join(REPORTS_DIR, filename)

    build_pdf(
        f"Raport awarii zasilania — {MIESIACE_PL[month]} {year}",
        None,
        rows,
        output_path,
        "W tym miesiącu nie zarejestrowano żadnych awarii zasilania.",
    )
    send_report_mail(output_path, year, month)

    print(f"Raport wygenerowany i wysłany: {output_path}")


if __name__ == "__main__":
    main()
