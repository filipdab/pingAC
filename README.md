# pingAC — monitoring zasilania (ping kamery bez UPS)

Monitoruje urządzenie w sieci lokalnej (kamerę niepodłączoną do UPS). Gdy przestaje
odpowiadać na ping, wysyła mail o zaniku zasilania. Gdy wraca — mail o powrocie i
zapis awarii do `outages.csv`. Raz w miesiącu automatycznie generowany i wysyłany
jest raport PDF z zestawieniem wszystkich awarii.

## Zawartość

| Plik | Opis |
|---|---|
| `AC.py` | główny skrypt — pinguje urządzenie w pętli, wysyła alerty, loguje awarie |
| `monthly_report.py` | generuje raport PDF za poprzedni miesiąc i wysyła go mailem |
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

Skopiuj tutaj pliki `AC.py` oraz `monthly_report.py` (np. przez `scp`, `git clone`
albo ręczne wklejenie).

## 3. Zależności Pythona

```bash
pip install reportlab --break-system-packages
```

(`AC.py` korzysta wyłącznie z biblioteki standardowej — nic więcej nie trzeba instalować).

## 4. Hasło aplikacji Gmail

Zwykłe hasło do konta Gmail nie zadziała — potrzebne jest "hasło aplikacji":

1. Włącz weryfikację dwuetapową: https://myaccount.google.com/security
2. Wygeneruj hasło aplikacji: https://myaccount.google.com/apppasswords
3. Zapisz je — będzie potrzebne w krokach 5 i 6 poniżej.

## 5. Konfiguracja skryptów

Na górze `AC.py` i `monthly_report.py` sprawdź/ustaw:

| Zmienna | Znaczenie |
|---|---|
| `USERNAME` | adres Gmail, z którego wysyłane są maile |
| `TO` | adres, na który mają przychodzić powiadomienia i raporty |
| `HOST` | IP monitorowanego urządzenia (w `AC.py`) |
| `BASE_DIR` | katalog roboczy — domyślnie `/home/filip/pingAC` |
| `FAIL_LIMIT` | ile kolejnych nieudanych pingów = awaria (domyślnie 3) |
| `SLEEP_SECONDS` | co ile sekund pingować (domyślnie 15) |

Hasło **nie** jest wpisywane w kodzie — patrz krok 6.

## 6. Uruchomienie jako usługi systemd

### 6.1. Skopiuj pliki `.service` / `.timer`

```bash
sudo cp pingac.service pingac-report.service pingac-report.timer /etc/systemd/system/
```

### 6.2. Wpisz hasło aplikacji do plików usług

Otwórz oba pliki i podmień `WSTAW_TUTAJ_HASLO_APLIKACJI` na prawdziwe hasło aplikacji:

```bash
sudo nano /etc/systemd/system/pingac.service
sudo nano /etc/systemd/system/pingac-report.service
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

### 6.4. Włącz timer do raportu miesięcznego

```bash
sudo systemctl enable --now pingac-report.timer
```

Sprawdzenie, kiedy timer odpali się następnym razem:
```bash
systemctl list-timers pingac-report.timer
```

Ręczne, natychmiastowe wygenerowanie raportu (do testów, bez czekania na timer):
```bash
sudo systemctl start pingac-report.service
journalctl -u pingac-report.service -f
```

---

## 7. Struktura plików generowanych automatycznie

```
/home/filip/pingAC/
├── AC.py
├── monthly_report.py
├── outages.csv          # historia wszystkich awarii
├── pingAC.log            # log działania monitoringu
├── internet_down         # plik stanu trwającej awarii (istnieje tylko w trakcie awarii)
└── raporty/
    └── raport_2026_08.pdf
```

## 8. Szybki test na nowym serwerze

1. Tymczasowo ustaw w `AC.py` istniejące, ale nieodpowiadające IP (np. wyłączone
   urządzenie), żeby wywołać alert i sprawdzić, czy mail przychodzi.
2. Włącz urządzenie z powrotem i sprawdź, czy przyszedł mail o powrocie zasilania
   oraz czy pojawił się wpis w `outages.csv`.
3. Uruchom ręcznie `monthly_report.py` (krok 6.4) i sprawdź, czy PDF z tabelą
   przyszedł mailem.

## 9. Przydatne komendy

| Cel | Komenda |
|---|---|
| Restart monitoringu | `sudo systemctl restart pingac.service` |
| Zatrzymanie monitoringu | `sudo systemctl stop pingac.service` |
| Podgląd logów na żywo | `journalctl -u pingac.service -f` |
| Wymuszenie raportu teraz | `sudo systemctl start pingac-report.service` |
| Lista zaplanowanych timerów | `systemctl list-timers` |
