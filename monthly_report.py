#!/usr/bin/env python3
"""
monthly_report.py

Generuje raport PDF z awariami zasilania za POPRZEDNI miesiąc
(na podstawie outages.csv zapisywanego przez AC.py) i wysyła go mailem.

Uruchamiany raz w miesiącu przez cron (patrz opis konfiguracji w rozmowie).
"""

import os
import csv
import smtplib
import calendar
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.header import Header

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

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


def load_outages_for_month(year, month):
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
            if start_dt.year == year and start_dt.month == month:
                rows.append(row)

    rows.sort(key=lambda r: r["start"])
    return rows


def build_pdf(year, month, rows, output_path):
    month_name_pl = MIESIACE_PL[month]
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

    title = Paragraph(f"Raport awarii zasilania — {month_name_pl} {year}", styles["Title"])
    story.append(title)
    story.append(Spacer(1, 12))

    if not rows:
        story.append(Paragraph("W tym miesiącu nie zarejestrowano żadnych awarii zasilania.", styles["Normal"]))
        doc.build(story)
        return

    # Podsumowanie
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
        f"Liczba awarii: <b>{total_count}</b><br/>"
        f"Łączny czas bez zasilania: <b>{total_hours} h</b> ({round(total_minutes, 1)} min)"
    )
    if ongoing_count:
        summary_text += f"<br/><b>Uwaga:</b> {ongoing_count} awaria(-e) bez zarejestrowanego zakończenia (TRWA)."

    story.append(Paragraph(summary_text, styles["Normal"]))
    story.append(Spacer(1, 16))

    # Tabela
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
    rows = load_outages_for_month(year, month)

    filename = f"raport_{year}_{month:02d}.pdf"
    output_path = os.path.join(REPORTS_DIR, filename)

    build_pdf(year, month, rows, output_path)
    send_report_mail(output_path, year, month)

    print(f"Raport wygenerowany i wysłany: {output_path}")


if __name__ == "__main__":
    main()
