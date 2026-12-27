# kma-avr-tracker

GPS tracker na **ATmega328P + SIM7000E** (Waveshare NB-IoT/LTE/GPRS/GPS HAT):
cyklicznie pobiera pozycję z **prawdziwego odbiornika GNSS** modułu (`AT+CGNSINF`)
i wysyła ją **HTTP GET-em na serwer REST** (`?token=...&lat=...&lon=...`) przez
LTE Cat-M1 / NB-IoT / 2G (fallback). Bez dzwonienia i SMS-ów.

Projekt zaczynał na ATtiny2313 + SIM800L (inspiracja:
[mcore1976/gpstracker](https://github.com/mcore1976/gpstracker)) — historia migracji
w gicie; stare programy ATtiny zostały jako referencja.

- **Plan projektu: fazy F0–F7 z deliverables:** [docs/PLAN.md](docs/PLAN.md)
- **Projekt układu (schemat poglądowy, połączenia, zasilanie, BOM):**
  [docs/SCHEMAT.md](docs/SCHEMAT.md)
- Środowisko (kompilacja `avr-build` + avrdude/linuxgpio na RPi):
  [kma-avr-env](https://github.com/krzycuh/kma-avr-env) — wymaga rozszerzenia
  o `-mmcu=atmega328p` / `-p m328p`

## Moduły wielokrotnego użytku (`avr-app/lib/`)

Firmware jest złożony z nagłówkowych modułów — aplikacja ustawia `#define`-y
konfiguracyjne i włącza potrzebne nagłówki (zgodnie z jednoplikowym `avr-build`):

- `lib/uart.h` — UART0 z odbiorem z timeoutem (~5 s, flaga `rxOk`)
- `lib/delay.h` — `delaySec()` niezależny od timerów (dokładny @ 1 MHz)
- `lib/at.h` — warstwa komend AT: `readLine()`, `waitFor_P()`, szukanie wzorców
- `lib/sim7000.h` — sterownik SIM7000E: PWRKEY, PIN, attach, GNSS, klient HTTP

Tabela zależności i pomysły reużycia: [docs/PLAN.md](docs/PLAN.md) → „Moduły".

## Programy AVR (`avr-app/`)

### gps-tracker.c — docelowy firmware trackera (ATmega328P)
- Co `REPORT_INTERVAL_MIN` minut: fix GNSS (`AT+CGNSINF`, do 3 min czekania) →
  połączenie danych (`AT+CNACT`) → HTTP GET klientem „SH" modułu (`AT+SHREQ`) →
  rozłączenie; dioda PD3 miga 3× po potwierdzonym raporcie (HTTP 200).
- Odporność: timeout ~5 s na znak UART, impuls na pin PWR HAT-a gdy moduł milczy,
  pominięcie cyklu bez fixu, tryb samolotowy przy dłuższym braku sieci.
- Przed wgraniem uzupełnij sekcję **KONFIGURACJA** (PIN karty, APN, `API_SERVER`,
  `API_PATH`, `API_TOKEN`, interwał). 1984 B z 32 KB flasha.

### at-test.c — test komend AT (ATmega328P)
- Krok pośredni: cyklicznie wysyła `AT`, po rozpoznaniu `OK` miga diodą PD3.
- Do testów z symulatorem albo z prawdziwym HAT-em.

### attiny-rpi-2way-com.c / attiny-rpi-com.c — programy historyczne (ATtiny2313)
- Echo UART (przerwania + bufor pierścieniowy) i test nadawania — z pierwszego etapu
  projektu; działający punkt odniesienia dla komunikacji UART.

## Narzędzia na RPi (`uart-test/`)

### sim7000-simulator.py — symulator SIM7000E
- Udaje moduł na porcie szeregowym RPi: CPIN/CGATT/CNACT (+URC `+APP PDP: ACTIVE`),
  GNSS z symulacją łapania fixu (`AT+CGNSINF` — fix po 3 zapytaniach) i klient HTTP
  „SH" (`+SHREQ: "GET",200`).
- Gdy firmware wysyła raport, wypisuje pełny URL z rozbitym tokenem i współrzędnymi —
  test całego `gps-tracker.c` bez fizycznego HAT-a.
- Komendy interaktywne: `nofix`/`fix`, `noreg`/`reg`, `httpfail`, `quit`.

### modem-at.py — komendy AT do prawdziwego modułu
- Wysyła komendy AT do HAT-a podłączonego po USB i wypisuje odpowiedzi oraz komunikaty URC
  (faza F4: ręczne przejście dialogu firmware'u); sam znajduje port modemu.
- Adres serwera i token podstawia z pliku `~/avr-projects/tracker.env` i maskuje token na ekranie.
- Wyniki testów: [docs/NOTATKI.md](docs/NOTATKI.md).

### gnss-signal.py — siła sygnału GNSS na żywo
- Co sekundę wypisuje, ile satelitów odbiornik słyszy, poziom najsilniejszych i czy jest fix —
  do szukania najlepszego położenia anteny GPS (HAT po USB, `Ctrl+C` kończy).

### gnss-satellites.py — lista satelitów
- Jednorazowo wypisuje wszystkie satelity widziane przez odbiornik: system, siła sygnału, czy użyty
  do pozycji, kierunek na niebie i przybliżone miejsce na Ziemi, nad którym satelita akurat jest
  (najbliższe duże miasto albo akwen z listy wbudowanej w skrypt, bez internetu).

### uart-request-test.py / uart-receiver-test.py — testy UART
- Proste skrypty do testów echa i odbioru danych z AVR.

## Serwer (`server/`)

Prosty serwer REST w czystym Pythonie (stdlib), wdrażany jak kma-larder (obraz Docker z GitHub Actions
w GHCR + `docker-compose.prod.yml`) — instrukcja: [prod-deploy.md](prod-deploy.md).

- `GET /api/location?token=...&lat=...&lon=...` — raport z urządzenia: walidacja tokenu (403 przy złym)
  i współrzędnych (400), dopisanie pozycji z czasem UTC do `positions.csv`, odpowiedź `200 OK`.
- `GET /` — mapa (Leaflet + OpenStreetMap) z trasą i ostatnią pozycją, za hasłem (HTTP Basic, tylko HTTPS).
- `GET /api/positions` — ostatnie pozycje jako JSON (to samo hasło), `GET /health` — healthcheck.
- Lokalnie: `API_TOKEN=$(openssl rand -hex 16) VIEW_PASSWORD=test python3 server/app/location_server.py`,
  testy: `python3 -m unittest discover -s server/tests`.
