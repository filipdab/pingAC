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
import csv
import argparse
import smtplib
import calendar
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from email.header import Header

# ===================== KONFIGURACJA =====================
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
USERNAME = os.environ.get("PINGAC_MAIL_FROM", "")  # adres Gmail nadawcy
PASSWORD = os.environ.get("PINGAC_MAIL_PASSWORD", "")
TO = "filipdab@gmail.com"

BASE_DIR = "/home/filip/pingAC"
OUTAGE_LOG = os.path.join(BASE_DIR, "outages.csv")
REPORTS_DIR = os.path.join(BASE_DIR, "raporty")
# ==========================================================

os.makedirs(REPORTS_DIR, exist_ok=True)

# ---- Font z polskimi znakami (Helvetica domyślnie ich nie ma) ----
# Wymaga pakietu fonts-dejavu-core: sudo apt install fonts-dejavu-core
DEJAVU_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
DEJAVU_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

if os.path.exists(DEJAVU_REGULAR) and os.path.exists(DEJAVU_BOLD):
    pdfmetrics.registerFont(TTFont("DejaVuSans", DEJAVU_REGULAR))
    pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", DEJAVU_BOLD))
    FONT_NORMAL = "DejaVuSans"
    FONT_BOLD = "DejaVuSans-Bold"
else:
    # fallback - polskie znaki mogą się nie wyświetlić poprawnie
    FONT_NORMAL = "Helvetica"
    FONT_BOLD = "Helvetica-Bold"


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


def load_outages_in_range(start, end):
    if not os.path.exists(OUTAGE_LOG):
        return []

    rows = []
    with open(OUTAGE_LOG, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not row.get("start"):
                continue
            try:
                start_dt = datetime.strptime(row["start"], "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
            if start <= start_dt <= end:
                rows.append(row)

    rows.sort(key=lambda r: r["start"])
    return rows


def build_pdf(start, end, rows, output_path):
    label = f"{start.strftime('%Y-%m-%d')} — {end.strftime('%Y-%m-%d')}"
    styles = getSampleStyleSheet()
    styles["Title"].fontName = FONT_BOLD
    styles["Normal"].fontName = FONT_NORMAL

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    story = []

    title = Paragraph(f"Raport awarii zasilania — {label}", styles["Title"])
    story.append(title)
    story.append(Spacer(1, 12))

    if not rows:
        story.append(Paragraph("W wybranym okresie nie zarejestrowano żadnych awarii zasilania.", styles["Normal"]))
        doc.build(story)
        return

    total_count = len(rows)
    total_minutes = 0.0
    ongoing_count = 0
    for r in rows:
        if r.get("status") == "ZAKONCZONA" and r.get("czas_trwania_minuty"):
            try:
                total_minutes += float(r["czas_trwania_minuty"])
            except ValueError:
                pass
        elif r.get("status") == "TRWA":
            ongoing_count += 1

    total_hours = round(total_minutes / 60, 2)

    summary_text = (
        f"Okres: <b>{label}</b><br/>"
        f"Liczba awarii: <b>{total_count}</b><br/>"
        f"Łączny czas bez zasilania: <b>{total_hours} h</b> ({round(total_minutes, 1)} min)"
    )
    if ongoing_count:
        summary_text += f"<br/><b>Uwaga:</b> {ongoing_count} awaria(-e) bez zarejestrowanego zakończenia (TRWA)."

    story.append(Paragraph(summary_text, styles["Normal"]))
    story.append(Spacer(1, 16))

    table_data = [["Start awarii", "Koniec awarii", "Status", "Czas trwania (min)"]]
    for r in rows:
        table_data.append([
            r.get("start", ""),
            r.get("koniec", "") or "—",
            r.get("status", ""),
            r.get("czas_trwania_minuty", "") or "—",
        ])

    table = Table(table_data, colWidths=[4.2 * cm, 4.2 * cm, 3 * cm, 4 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2E3440")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("FONTNAME", (0, 1), (-1, -1), FONT_NORMAL),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F2F2")]),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    story.append(table)
    doc.build(story)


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
    rows = load_outages_in_range(start, end)

    filename = f"raport_recznie_{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}.pdf"
    output_path = os.path.join(REPORTS_DIR, filename)

    build_pdf(start, end, rows, output_path)
    print(f"PDF wygenerowany: {output_path} (znalezionych awarii: {len(rows)})")

    if args.bez_mailu:
        print("Pominięto wysyłkę maila (--bez-mailu).")
        return

    send_report_mail(output_path, start, end)
    print("Raport wysłany mailem.")


if __name__ == "__main__":
    main()
