#!/usr/bin/env python3
"""
raport_pdf.py

Wspólny kod raportów PDF z awariami zasilania, używany przez
monthly_report.py (automat, poprzedni miesiąc) i send_report_now.py (na żądanie).
"""

import os
import csv
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

BASE_DIR = "/home/filip/pingAC"
OUTAGE_LOG = os.path.join(BASE_DIR, "outages.csv")
REPORTS_DIR = os.path.join(BASE_DIR, "raporty")

TS_FORMAT = "%Y-%m-%d %H:%M:%S"
DLUGA_AWARIA_MIN = 15   # od tylu minut wiersz jest wyróżniony w tabeli
MIGNIECIE_MIN = 1       # krótsze awarie liczone jako "mignięcia"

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

DNI_TYGODNIA_PL = ["pon", "wt", "śr", "czw", "pt", "sob", "nd"]


def _parse_ts(value):
    try:
        return datetime.strptime(value, TS_FORMAT)
    except (TypeError, ValueError):
        return None


def format_duration(seconds):
    """Czas trwania w czytelnej postaci: '37 s', '18 min 24 s', '6 h 41 min', '2 d 3 h'."""
    if seconds is None:
        return "—"
    s = int(round(seconds))
    if s < 60:
        return f"{s} s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m} min {s} s" if s else f"{m} min"
    h, m = divmod(m, 60)
    if h < 24:
        return f"{h} h {m} min" if m else f"{h} h"
    d, h = divmod(h, 24)
    return f"{d} d {h} h" if h else f"{d} d"


def load_outages(start, end):
    """
    Awarie, które zaczęły się w [start, end]. Każdy wiersz dostaje:
    start_dt, end_dt, seconds (None gdy trwa / brak danych), ongoing.
    Wpisy z identycznym startem (zdublowane przez AC.py) są scalane do najdłuższego,
    żeby nie liczyć tej samej awarii dwa razy.
    """
    if not os.path.exists(OUTAGE_LOG):
        return []

    by_start = {}
    with open(OUTAGE_LOG, "r", newline="") as f:
        for row in csv.DictReader(f):
            start_dt = _parse_ts(row.get("start"))
            if not start_dt or not (start <= start_dt <= end):
                continue
            end_dt = _parse_ts(row.get("koniec"))
            ongoing = row.get("status") == "TRWA"

            seconds = None
            if end_dt:
                seconds = (end_dt - start_dt).total_seconds()
            elif row.get("czas_trwania_minuty"):
                try:
                    seconds = float(row["czas_trwania_minuty"]) * 60
                except ValueError:
                    pass

            item = {"start_dt": start_dt, "end_dt": end_dt,
                    "seconds": seconds, "ongoing": ongoing}
            prev = by_start.get(start_dt)
            if prev is None or (item["seconds"] or 0) > (prev["seconds"] or 0):
                by_start[start_dt] = item

    return [by_start[k] for k in sorted(by_start)]


def _styles():
    styles = getSampleStyleSheet()
    styles["Title"].fontName = FONT_BOLD
    styles["Normal"].fontName = FONT_NORMAL
    styles.add(ParagraphStyle("Podtytul", parent=styles["Normal"], fontSize=10,
                              textColor=colors.HexColor("#555555"), alignment=1))
    styles.add(ParagraphStyle("Stopka", parent=styles["Normal"], fontSize=8,
                              textColor=colors.HexColor("#888888")))
    styles.add(ParagraphStyle("Kafel", parent=styles["Normal"], fontSize=8,
                              textColor=colors.HexColor("#555555"), alignment=1, leading=10))
    styles.add(ParagraphStyle("KafelWartosc", parent=styles["Normal"], fontName=FONT_BOLD,
                              fontSize=14, alignment=1, leading=18))
    return styles


def _summary_tiles(rows, styles):
    finished = [r for r in rows if r["seconds"] is not None]
    total = sum(r["seconds"] for r in finished)
    longest = max(finished, key=lambda r: r["seconds"]) if finished else None
    blips = sum(1 for r in finished if r["seconds"] < MIGNIECIE_MIN * 60)

    tiles = [
        ("Liczba awarii", str(len(rows))),
        ("Łączny czas bez zasilania", format_duration(total)),
        ("Najdłuższa awaria",
         format_duration(longest["seconds"]) if longest else "—"),
        (f"Krótsze niż {MIGNIECIE_MIN} min", str(blips)),
    ]
    cells = [[Paragraph(v, styles["KafelWartosc"]) for _, v in tiles],
             [Paragraph(k, styles["Kafel"]) for k, _ in tiles]]
    t = Table(cells, colWidths=[4 * cm] * 4)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F6F8")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D0D5DB")),
        ("LINEAFTER", (0, 0), (-2, -1), 0.5, colors.HexColor("#D0D5DB")),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
    ]))

    out = [t]
    if longest:
        out.append(Spacer(1, 4))
        out.append(Paragraph(
            f"Najdłuższa awaria: {longest['start_dt'].strftime('%d.%m.%Y %H:%M')}",
            styles["Stopka"]))
    return out


def _outage_table(rows):
    header = ["Data", "Dzień", "Od", "Do", "Czas trwania"]
    data = [header]
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2E3440")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("FONTNAME", (0, 1), (-1, -1), FONT_NORMAL),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D0D5DB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F7F7")]),
        ("ALIGN", (0, 0), (3, -1), "CENTER"),
        ("ALIGN", (4, 0), (4, -1), "RIGHT"),
        ("RIGHTPADDING", (4, 0), (4, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]

    for i, r in enumerate(rows, start=1):
        s, e = r["start_dt"], r["end_dt"]
        if e is None:
            koniec = "trwa" if r["ongoing"] else "—"
        elif e.date() == s.date():
            koniec = e.strftime("%H:%M:%S")
        else:
            koniec = e.strftime("%d.%m %H:%M:%S")
        dur = "trwa" if r["ongoing"] and r["seconds"] is None else format_duration(r["seconds"])

        data.append([s.strftime("%d.%m.%Y"), DNI_TYGODNIA_PL[s.weekday()],
                     s.strftime("%H:%M:%S"), koniec, dur])

        if r["seconds"] is not None and r["seconds"] >= DLUGA_AWARIA_MIN * 60:
            style += [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FDECEA")),
                      ("FONTNAME", (4, i), (4, i), FONT_BOLD),
                      ("TEXTCOLOR", (4, i), (4, i), colors.HexColor("#B3261E"))]
        elif r["ongoing"]:
            style += [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FFF4D6"))]

    t = Table(data, colWidths=[3 * cm, 2 * cm, 3.2 * cm, 3.9 * cm, 3.9 * cm], repeatRows=1)
    t.setStyle(TableStyle(style))
    return t


def build_pdf(title, subtitle, rows, output_path, empty_text):
    styles = _styles()
    doc = SimpleDocTemplate(output_path, pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
    story = [Paragraph(title, styles["Title"])]
    if subtitle:
        story += [Paragraph(subtitle, styles["Podtytul"])]
    story.append(Spacer(1, 16))

    if not rows:
        story.append(Paragraph(empty_text, styles["Normal"]))
    else:
        story += _summary_tiles(rows, styles)
        ongoing = sum(1 for r in rows if r["ongoing"])
        if ongoing:
            story.append(Spacer(1, 6))
            story.append(Paragraph(
                f"<b>Uwaga:</b> {ongoing} awaria(-e) bez zarejestrowanego zakończenia (trwa).",
                styles["Normal"]))
        story.append(Spacer(1, 16))
        story.append(_outage_table(rows))
        story.append(Spacer(1, 8))
        story.append(Paragraph(
            f"Na czerwono: awarie od {DLUGA_AWARIA_MIN} min wzwyż.", styles["Stopka"]))

    story.append(Spacer(1, 12))
    story.append(Paragraph(
        f"Wygenerowano {datetime.now().strftime('%d.%m.%Y %H:%M')} · Monitoring Raspberry Pi",
        styles["Stopka"]))
    doc.build(story)
