# pingAC — monitoring zasilania (ping MikroTika bez UPS)

Monitoruje urządzenie w sieci lokalnej (MikroTik w salonie, 192.168.1.93, niepodłączony do UPS). Gdy przestaje
odpowiadać na ping, wysyła mail o zaniku zasilania. Gdy wraca — mail o powrocie i
zapis awarii do `outages.csv`. Raz w miesiącu automatycznie generowany i wysyłany
jest raport PDF z zestawieniem wszystkich awarii. Raport można też wygenerować
i wysłać ręcznie w dowolnym momencie.

## Zawartość

| Plik | Opis |
|---|---|
| `AC.py` | główny skrypt — pinguje urządzenie w pętli, wysyła alerty, loguje awarie |
| `monthly_report.py` | generuje raport PDF za **poprzedni miesiąc** i wysyła go mailem (uruchamiany automatycznie przez timer) |
| `send_report_now.py` | generuje i wysyła raport PDF **na żądanie**, za dowolny okres (patrz punkt 7) |
| `raport_pdf.py` | wspólny kod raportów PDF (wczytanie awarii, podsumowanie, tabela) — importowany przez oba skrypty raportów |
| `pingac.service` | usługa systemd uruchamiająca `AC.py` w tle, na stałe |
| `pingac-report.service` | usługa systemd uruchamiająca `monthly_report.py` (jednorazowo, na żądanie timera) |
| `pingac-report.timer` | timer systemd — odpala `pingac-report.service` 1. dnia każdego miesiąca |

Wszystkie dane robocze (log, CSV z awariami, raporty PDF) tworzą się automatycznie
w katalogu `/home/filip/pingAC/`.

---

## 1. Wymagania wstępne

- Raspberry Pi / Linux z Pythonem 3
- Konto Gmail z włączoną weryfikacją dwuetapową (do wysyłki maili)
- Dostęp `sudo` na serwerze

## 2. Instalacja plików

```bash
mkdir -p /home/filip/pingAC
cd /home/filip/pingAC
```

Skopiuj tutaj pliki `AC.py`, `monthly_report.py`, `send_report_now.py` oraz `raport_pdf.py`
(np. przez `scp`, `git clone` albo ręczne wklejenie).

## 3. Zależności

Jeśli serwer nie ma jeszcze `pip`:
```bash
sudo apt update
sudo apt install -y python3-pip
```

Biblioteka do generowania PDF:
```bash
pip3 install reportlab --break-system-packages
```
(jeśli flaga `--break-system-packages` powoduje błąd na starszym `pip`, pomiń ją)

Font z polskimi znakami (Helvetica domyślna w PDF-ach ich nie ma — bez tego pakietu
w raportach będą krzaczki zamiast "ą, ć, ę, ł..."):
```bash
sudo apt install -y fonts-dejavu-core
```

(`AC.py` korzysta wyłącznie z biblioteki standardowej Pythona — nic więcej nie potrzebuje).

## 4. Hasło aplikacji Gmail

Zwykłe hasło do konta Gmail nie zadziała — potrzebne jest "hasło aplikacji":

1. Włącz weryfikację dwuetapową: https://myaccount.google.com/security
2. Wygeneruj hasło aplikacji: https://myaccount.google.com/apppasswords
3. Skopiuj je **bez spacji** (Google czasem wyświetla je w formacie `abcd efgh ijkl mnop`
   — spacje trzeba usunąć przy wklejaniu, inaczej logowanie SMTP się nie powiedzie).

## 5. Konfiguracja skryptów

Na górze `AC.py`, `monthly_report.py` i `send_report_now.py` sprawdź/ustaw:

| Zmienna | Znaczenie |
|---|---|
| `USERNAME` | adres Gmail nadawcy — czytany ze zmiennej `PINGAC_MAIL_FROM` (krok 6.2) |
| `TO` | adres, na który mają przychodzić powiadomienia i raporty |
| `HOST` | IP monitorowanego urządzenia (tylko w `AC.py`) |
| `HOST_NAME` | nazwa monitorowanego urządzenia widoczna w powiadomieniach (tylko w `AC.py`) |
| `BASE_DIR` | katalog roboczy — domyślnie `/home/filip/pingAC` |
| `FAIL_LIMIT` | ile kolejnych nieudanych pingów = awaria (domyślnie 3) |
| `SLEEP_SECONDS` | co ile sekund pingować (domyślnie 15) |

Adres nadawcy i hasło **nie** są wpisywane w kodzie — patrz krok 6.2.

## 6. Uruchomienie jako usługi systemd

### 6.1. Skopiuj pliki `.service` / `.timer`

```bash
sudo cp pingac.service pingac-report.service pingac-report.timer /etc/systemd/system/
```

### 6.2. Wpisz adres nadawcy i hasło aplikacji do plików usług

Otwórz oba pliki i podmień `WSTAW_TUTAJ_ADRES_NADAWCY@gmail.com` na adres Gmail nadawcy
oraz `WSTAW_TUTAJ_HASLO_APLIKACJI` na prawdziwe hasło aplikacji:

```bash
sudo nano /etc/systemd/system/pingac.service
sudo nano /etc/systemd/system/pingac-report.service
```

Linia musi wyglądać dokładnie tak (bez spacji w haśle, bez cudzysłowów wewnątrz,
w jednej linii):
```ini
Environment=PINGAC_MAIL_FROM=twoj.adres@gmail.com
Environment=PINGAC_MAIL_PASSWORD=abcdefghijklmnop
```

Jeśli serwer ma innego użytkownika niż `filip`, zamień też linię `User=filip` oraz
ścieżki `/home/filip/pingAC/...` na właściwe.

### 6.3. Przeładuj systemd i włącz usługę monitorującą

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now pingac.service
```

Sprawdzenie statusu i logów:
```bash
sudo systemctl status pingac.service
journalctl -u pingac.service -f
```

Weryfikacja, że hasło faktycznie dotarło do procesu (bez wyświetlania go w pełni):
```bash
sudo systemctl show pingac.service -p Environment
```

### 6.4. Włącz timer do raportu miesięcznego

```bash
sudo systemctl enable --now pingac-report.timer
```

Sprawdzenie, kiedy timer odpali się następnym razem:
```bash
systemctl list-timers pingac-report.timer
```

---

## 7. Ręczne wyzwolenie raportu

Są dwa sposoby, w zależności od tego, czy chcesz raport za **cały miniony miesiąc**,
czy za **dowolny, wybrany okres**.

### 7.1. Wymuszenie standardowego raportu miesięcznego (za poprzedni miesiąc)

Uruchamia dokładnie to samo, co robi automatycznie timer 1. dnia miesiąca —
przydatne do testów albo gdy coś nie wysłało się automatycznie:

```bash
sudo systemctl start pingac-report.service
journalctl -u pingac-report.service -f
```

Wygenerowany PDF trafi do `/home/filip/pingAC/raporty/raport_ROK_MIESIAC.pdf`
i zostanie wysłany mailem.

### 7.2. Raport za dowolny okres — `send_report_now.py`

Uruchamiany bezpośrednio z linii poleceń (musi mieć dostęp do hasła aplikacji
w zmiennej środowiskowej):

```bash
cd /home/filip/pingAC

# domyślnie: od 1. dnia bieżącego miesiąca do teraz
PINGAC_MAIL_FROM="twoj.adres@gmail.com" PINGAC_MAIL_PASSWORD="twoje_haslo_aplikacji" python3 send_report_now.py

# konkretny zakres dat (włącznie)
PINGAC_MAIL_FROM="twoj.adres@gmail.com" PINGAC_MAIL_PASSWORD="twoje_haslo_aplikacji" python3 send_report_now.py --od 2026-08-01 --do 2026-08-15

# cały wskazany miesiąc, np. lipiec
PINGAC_MAIL_FROM="twoj.adres@gmail.com" PINGAC_MAIL_PASSWORD="twoje_haslo_aplikacji" python3 send_report_now.py --miesiac 2026-07

# tylko wygeneruj PDF, bez wysyłki maila (podgląd lokalny)
PINGAC_MAIL_FROM="twoj.adres@gmail.com" PINGAC_MAIL_PASSWORD="twoje_haslo_aplikacji" python3 send_report_now.py --bez-mailu
```

PDF trafia do tego samego katalogu `raporty/`, z nazwą
`raport_recznie_OD_DO.pdf` — nie nadpisuje automatycznych raportów miesięcznych.

Jeśli zmienne są już ustawione globalnie (np. masz `export PINGAC_MAIL_FROM=...` i
`export PINGAC_MAIL_PASSWORD=...` w `~/.bashrc`), możesz je pominąć przed komendą.

---

## 8. Struktura plików generowanych automatycznie

```
/home/filip/pingAC/
├── AC.py
├── monthly_report.py
├── send_report_now.py
├── raport_pdf.py
├── outages.csv            # historia wszystkich awarii
├── pingAC.log              # log działania monitoringu
├── internet_down           # plik stanu trwającej awarii (istnieje tylko w trakcie awarii)
└── raporty/
    ├── raport_2026_08.pdf              # raport automatyczny (miesięczny)
    └── raport_recznie_20260801_20260815.pdf   # raport wygenerowany ręcznie
```

## 9. Szybki test na nowym serwerze

1. Tymczasowo ustaw w `AC.py` istniejące, ale nieodpowiadające IP (np. wyłączone
   urządzenie), żeby wywołać alert i sprawdzić, czy mail przychodzi.
2. Włącz urządzenie z powrotem i sprawdź, czy przyszedł mail o powrocie zasilania
   oraz czy pojawił się wpis w `outages.csv`.
3. Uruchom ręcznie raport (punkt 7.1 lub 7.2) i sprawdź, czy PDF z tabelą
   przyszedł mailem oraz czy polskie znaki wyświetlają się poprawnie.

## 10. Rozwiązywanie problemów

**Błąd w logu: `Invalid environment assignment, ignoring: ...`**
Linia `Environment=` w pliku `.service` jest źle sformatowana — systemd ją ignoruje,
przez co hasło nigdy nie trafia do skryptu. Sprawdź, czy hasło nie zawiera spacji
i czy cała linia jest w jednym wierszu (patrz krok 6.2), potem:
```bash
sudo systemctl daemon-reload
sudo systemctl restart pingac.service
```

**Błąd w logu: `535, b'5.7.8 Username and Password not accepted...'`**
Gmail odrzuca dane logowania. Sprawdź:
- czy to na pewno hasło aplikacji (16 znaków), a nie zwykłe hasło do konta Gmail,
- czy konto ma włączoną weryfikację dwuetapową,
- czy zmienna `PINGAC_MAIL_PASSWORD` faktycznie dotarła do procesu (punkt 6.3).

**W PDF-ie są krzaczki zamiast polskich znaków**
Brakuje pakietu fontów — zainstaluj `sudo apt install fonts-dejavu-core` (punkt 3)
i wygeneruj raport ponownie.

## 11. Przydatne komendy

| Cel | Komenda |
|---|---|
| Restart monitoringu | `sudo systemctl restart pingac.service` |
| Zatrzymanie monitoringu | `sudo systemctl stop pingac.service` |
| Podgląd logów na żywo | `journalctl -u pingac.service -f` |
| Wymuszenie raportu za poprzedni miesiąc | `sudo systemctl start pingac-report.service` |
| Raport za dowolny okres | `python3 send_report_now.py --od ... --do ...` |
| Lista zaplanowanych timerów | `systemctl list-timers` |
