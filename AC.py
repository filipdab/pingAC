#!/usr/bin/env python3

import os
import csv
import time
import subprocess
import smtplib
import logging
from datetime import datetime
from email.mime.text import MIMEText

# ===================== KONFIGURACJA =====================
# Dane logowania do maila (Gmail wymaga "hasła aplikacji", nie zwykłego hasła)
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
USERNAME = os.environ.get("PINGAC_MAIL_FROM", "")  # adres Gmail nadawcy
PASSWORD = os.environ.get("PINGAC_MAIL_PASSWORD", "")  # patrz opis konfiguracji poniżej
TO = "filipdab@gmail.com"

# Adres IP urządzenia pingowanego (MikroTik nie będący pod UPS)
HOST = "192.168.1.93"
HOST_NAME = "MikroTik w Salonie"   # nazwa urządzenia widoczna w powiadomieniach

# Katalog roboczy skryptu
BASE_DIR = "/home/filip/pingAC"

STATE = os.path.join(BASE_DIR, "internet_down")        # plik ze stanem trwającej awarii
OUTAGE_LOG = os.path.join(BASE_DIR, "outages.csv")      # historia awarii (CSV)
LOG_FILE = os.path.join(BASE_DIR, "pingAC.log")         # log działania skryptu

FAIL_LIMIT = 3           # ile kolejnych nieudanych pingów zanim uznamy awarię
SLEEP_SECONDS = 15       # co ile sekund pingujemy
# ==========================================================

failed_checks = 0

os.makedirs(BASE_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_FILE),
    ],
)

CSV_HEADER = ["start", "koniec", "status", "czas_trwania_minuty"]


def send_mail(subject, body):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    body = f"""
{body}
-------------------------
Monitorowane urządzenie:
{HOST_NAME}, IP {HOST}
-------------------------
Data i czas zdarzenia:
{timestamp}
-------------------------
Monitoring Raspberry Pi
"""
    msg = MIMEText(body)
    msg["Subject"] = f"{subject} - {HOST_NAME} ({HOST})"
    msg["From"] = USERNAME
    msg["To"] = TO

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=10) as server:
        server.starttls()
        server.login(USERNAME, PASSWORD)
        server.send_message(msg)


def ensure_csv_header():
    if not os.path.exists(OUTAGE_LOG):
        with open(OUTAGE_LOG, "w", newline="") as f:
            csv.writer(f).writerow(CSV_HEADER)


def log_outage_start(start_str):
    """Dopisuje wiersz 'wstępny' - awaria wykryta, jeszcze trwa."""
    ensure_csv_header()
    with open(OUTAGE_LOG, "a", newline="") as f:
        csv.writer(f).writerow([start_str, "", "TRWA", ""])


def _write_atomic(path, write_fn):
    """Zapis przez plik tymczasowy + fsync + rename, żeby reset Pi w trakcie
    zapisu (zanik prądu) nie zostawił uciętego/pustego pliku."""
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as f:
        write_fn(f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    _fsync_dir(os.path.dirname(path))


def _fsync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def clear_state():
    if os.path.exists(STATE):
        os.remove(STATE)
        _fsync_dir(BASE_DIR)


def log_outage_end(start_str, end_str, duration):
    """Znajduje wstępny wiersz tej awarii (po start_str, status TRWA) i uzupełnia go."""
    ensure_csv_header()

    with open(OUTAGE_LOG, "r", newline="") as f:
        rows = list(csv.reader(f))

    duration_minutes = round(duration.total_seconds() / 60, 2)
    updated = False

    for row in rows:
        if len(row) >= 3 and row[0] == start_str and row[2] == "TRWA":
            row[1] = end_str
            row[2] = "ZAKONCZONA"
            if len(row) >= 4:
                row[3] = duration_minutes
            else:
                row.append(duration_minutes)
            updated = True
            break

    if not updated:
        if any(len(row) >= 3 and row[0] == start_str and row[2] == "ZAKONCZONA" for row in rows):
            # Awaria już zamknięta - plik stanu przetrwał reset Pi. Nie dublujemy wpisu.
            logging.warning(f"Awaria {start_str} jest już zamknięta w CSV - pomijam ponowny zapis.")
            return
        # awaryjnie, gdyby wiersza TRWA nie było wcale - dopisz nowy pełny wiersz
        rows.append([start_str, end_str, "ZAKONCZONA", duration_minutes])

    _write_atomic(OUTAGE_LOG, lambda f: csv.writer(f).writerows(rows))


def check_once():
    global failed_checks

    ping = subprocess.run(
        ["ping", "-c", "3", "-W", "2", HOST],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    now = datetime.now()

    if ping.returncode == 0:
        # Urządzenie odpowiada - zerujemy licznik błędów
        failed_checks = 0

        if os.path.exists(STATE):
            with open(STATE, "r") as f:
                outage_start = f.read().strip()

            if outage_start:
                outage_time = datetime.strptime(outage_start, "%Y-%m-%d %H:%M:%S")
                duration = now - outage_time
                now_str = now.strftime("%Y-%m-%d %H:%M:%S")

                # uzupełnienie wpisu w CSV (koniec + czas trwania)
                try:
                    log_outage_end(outage_start, now_str, duration)
                except Exception as e:
                    logging.error(f"Błąd aktualizacji pliku awarii: {e}")

                # stan czyścimy PRZED mailem: wysyłka bez internetu wisi do timeoutu,
                # a reset Pi w tym oknie zostawiał plik stanu -> zdublowana awaria
                clear_state()

                # mail informujący o powrocie zasilania
                try:
                    send_mail(
                        "INFO - prąd wrócił",
                        f"""
Zasilanie zostało przywrócone.

Początek awarii:
{outage_start}

Powrót zasilania:
{now_str}

Czas trwania awarii:
{duration}
""",
                    )
                except Exception as e:
                    logging.error(f"Błąd wysyłania e-maila: {e}")

                logging.info(f"Zasilanie wróciło. Awaria trwała {duration}.")

            clear_state()
    else:
        # Brak odpowiedzi - zwiększamy licznik
        failed_checks += 1
        logging.warning(f"Brak odpowiedzi ({failed_checks}/{FAIL_LIMIT})")

        # Alarm dopiero po kilku kolejnych nieudanych testach
        if failed_checks >= FAIL_LIMIT and not os.path.exists(STATE):
            outage_start = now.strftime("%Y-%m-%d %H:%M:%S")

            # wpis wstępny do CSV - awaria wykryta, jeszcze trwa
            try:
                log_outage_start(outage_start)
            except Exception as e:
                logging.error(f"Błąd zapisu wstępnego wpisu awarii: {e}")

            _write_atomic(STATE, lambda f: f.write(outage_start))

            try:
                send_mail(
                    "ALERT - Brak prądu",
                    f"""
Brak odpowiedzi z {HOST_NAME} ({HOST}).
Prawdopodobny zanik zasilania.

Zasilanie nie odpowiadało przez
co najmniej {FAIL_LIMIT * SLEEP_SECONDS} sekund.

Czas rozpoczęcia:
{outage_start}
""",
                )
            except Exception as e:
                logging.error(f"Błąd wysyłania e-maila: {e}")

            logging.info(f"Zarejestrowano początek awarii: {outage_start}")


def main():
    logging.info("Start monitoringu zasilania (ping AC.py)")
    while True:
        try:
            check_once()
        except Exception as e:
            # żeby jeden nieoczekiwany błąd nie ubił całej pętli monitorującej
            logging.error(f"Nieoczekiwany błąd w pętli głównej: {e}")
        time.sleep(SLEEP_SECONDS)


if __name__ == "__main__":
    main()
