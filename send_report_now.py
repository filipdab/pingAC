#!/usr/bin/env python3
"""
send_report_now.py

Generuje i wysyła raport PDF z awariami zasilania NA ŻĄDANIE, w dowolnym
momencie - w odróżnieniu od monthly_report.py (który zawsze bierze
POPRZEDNI miesiąc i jest uruchamiany automatycznie przez timer/cron).

Użycie:
  # domyślnie: od 1. dnia bieżącego miesiąca do teraz
  python3 send_report_now.py

  # konkretny zakres dat (włącznie)
  python3 send_report_now.py --od 2026-08-01 --do 2026-08-15

  # cały wskazany miesiąc
  python3 send_report_now.py --miesiac 2026-07

  # wygeneruj PDF, ale NIE wysyłaj maila (tylko podgląd lokalny)
  python3 send_report_now.py --bez-mailu
"""

import os
import argparse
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

def parse_args():
    parser = argparse.ArgumentParser(description="Ręczne wysłanie raportu PDF z awariami zasilania.")
    parser.add_argument("--od", help="Data początkowa YYYY-MM-DD (domyślnie: 1. dzień bieżącego miesiąca)")
    parser.add_argument("--do", help="Data końcowa YYYY-MM-DD, włącznie (domyślnie: dzisiaj)")
    parser.add_argument("--miesiac", help="Skrót: cały miesiąc w formacie YYYY-MM, np. 2026-07")
    parser.add_argument("--bez-mailu", action="store_true", help="Tylko wygeneruj PDF, nie wysyłaj maila")
    return parser.parse_args()


def resolve_date_range(args):
    if args.miesiac:
        year, month = map(int, args.miesiac.split("-"))
        start = datetime(year, month, 1)
        last_day = calendar.monthrange(year, month)[1]
        end = datetime(year, month, last_day, 23, 59, 59)
        return start, end

    today = datetime.now()

    if args.od:
        start = datetime.strptime(args.od, "%Y-%m-%d")
    else:
        start = datetime(today.year, today.month, 1)

    if args.do:
        end = datetime.strptime(args.do, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
    else:
        end = today

    return start, end


def send_report_mail(pdf_path, start, end):
    label = f"{start.strftime('%Y-%m-%d')} — {end.strftime('%Y-%m-%d')}"

    msg = MIMEMultipart()
    msg["Subject"] = Header(f"Raport zasilania (na żądanie) — {label}", "utf-8")
    msg["From"] = USERNAME
    msg["To"] = TO

    body = MIMEText(
        f"W załączniku raport PDF z awariami zasilania za okres {label}.\n\n"
        f"Wygenerowano ręcznie (send_report_now.py).\n\n"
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
    args = parse_args()
    start, end = resolve_date_range(args)
    rows = load_outages(start, end)

    filename = f"raport_recznie_{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}.pdf"
    output_path = os.path.join(REPORTS_DIR, filename)

    build_pdf(
        "Raport awarii zasilania",
        f"Okres: {start.strftime('%d.%m.%Y')} — {end.strftime('%d.%m.%Y')}",
        rows,
        output_path,
        "W wybranym okresie nie zarejestrowano żadnych awarii zasilania.",
    )
    print(f"PDF wygenerowany: {output_path} (znalezionych awarii: {len(rows)})")

    if args.bez_mailu:
        print("Pominięto wysyłkę maila (--bez-mailu).")
        return

    send_report_mail(output_path, start, end)
    print("Raport wysłany mailem.")


if __name__ == "__main__":
    main()
