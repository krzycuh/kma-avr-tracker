# Plan projektu: GPS tracker na ATmega328P + SIM7000E (raportowanie REST)

Cel: tracker, który co N minut pobiera pozycję z prawdziwego GNSS i wysyła ją
HTTP GET-em na własny serwer REST (token w parametrze). Bez dzwonienia i SMS-ów.
Projekt budowany z **modułów wielokrotnego użytku** — patrz sekcja „Moduły".

- Projekt układu i schematy: [SCHEMAT.md](SCHEMAT.md)
- Historia decyzji (SIM800L → SIM7000E, ATtiny2313 → ATmega328P): opisy commitów
  i sekcja „Dlaczego ta platforma" niżej.

## Fazy projektu

Każda faza kończy się **konkretnym deliverable** — czymś, co działa i co da się
pokazać/przetestować. Fazy F1–F3 nie wymagają żadnego nowego sprzętu.

| Faza | Deliverable | Sprzęt | Status |
|---|---|---|---|
| F0 | środowisko: `avr-build` + programowanie z RPi, echo UART na ATtiny | RPi + ATtiny2313 | ✅ |
| F1 | moduły `lib/uart.h`+`lib/at.h` działające na ATmega328P (`at-test.c` miga po OK z symulatora) | + ATmega328P | ⬜ |
| F2 | pełny cykl trackera widoczny w symulatorze (raport z tokenem i pozycją) | jw. | ⬜ |
| F3 | serwer REST przyjmujący raporty (curl → 200/403 + wpis CSV) | — (VPS/hosting) | ⬜ |
| F4 | ręczny raport z prawdziwego modułu do serwera (minicom, bez AVR) | + SIM7000E HAT, karta SIM | ⬜ |
| F5 | tracker end-to-end: AVR+HAT raportuje cyklicznie na serwer | jw. | ⬜ |
| F6 | ≥24 h pracy na zasilaniu bateryjnym, zmierzony pobór prądu | + zasilanie | ⬜ |
| F7 | HTTPS + montaż na płytce uniwersalnej + poprawna trasa z jazdy testowej | + płytka uniwersalna | ⬜ |

### F1. Moduły bazowe na ATmega328P

1. Rozszerz `avr-build` (repo [kma-avr-env](https://github.com/krzycuh/kma-avr-env))
   o wybór MCU: `-mmcu=atmega328p` (avr-gcc) i `-p m328p` (avrdude).
2. Podłącz ATmegę do RPi wg [SCHEMAT.md](SCHEMAT.md) §3 (ISP + UART + zasilanie 3,3 V;
   **AVCC połączone z VCC!**).
3. Wgraj `avr-app/at-test.c`; na RPi uruchom `python3 uart-test/sim7000-simulator.py`.
4. ✔ **Kryterium:** dioda PD3 miga 3× co ~2 s; symulator wypisuje odbierane `AT`.

Produkt uboczny fazy: przetestowane moduły `lib/uart.h`, `lib/at.h` — baza pod
każdy przyszły projekt AVR⇄modem.

### F2. Pełny firmware na symulatorze

1. Wgraj `avr-app/gps-tracker.c` (do szybkich testów skróć `REPORT_INTERVAL_MIN` do 1).
2. Obserwuj sekwencję startową (AT → ATE0 → IPR → CPIN? → CNMP/CMNB → CGNSPWR → CGATT?),
   potem odpytywanie `AT+CGNSINF` (symulator daje fix po 3 zapytaniach) i raport.
3. ✔ **Kryterium:** blok „RAPORT HTTP GET" z tokenem i `lat=52.237049 lon=21.017532`
   w konsoli symulatora + dioda PD3 miga po `+SHREQ: "GET",200`.
   Scenariusze błędów: `nofix` (cykl pominięty), `httpfail` (bez mignięcia),
   `noreg` (backoff samolotowy).

### F3. Serwer REST

1. Uruchom `server-test/location-server.py` na maszynie z publicznym adresem
   (VPS, darmowy tier chmury, domowy serwer z przekierowaniem portu; do pierwszych
   prób wystarczy [webhook.site](https://webhook.site)).
2. Token: `openssl rand -hex 16` → do serwera (`--token`) i do `gps-tracker.c`
   (`API_TOKEN`); ustaw `API_SERVER`/`API_PATH`.
3. ✔ **Kryterium:** `curl` z dobrym tokenem → `200 OK` + wpis w `pozycje.csv`;
   zły token → `403`.

### F4. Prawdziwy moduł bez AVR

1. Karta SIM (PIN wyłączony!) do HAT-a, obie anteny przykręcone, antena GPS przy oknie.
2. HAT po USB do RPi/laptopa → `minicom` na porcie AT modemu.
3. Przejdź ręcznie cały dialog firmware'u (sekwencja wyżej, F2 pkt 2) aż do
   `AT+SHREQ=...` — czyli zrób „ręcznie" dokładnie to, co zrobi AVR.
4. Sprawdź LTE-M na karcie Orange: `AT+CNMP=38` + `AT+CMNB=1` → `AT+CEREG?`/`AT+COPS?`;
   wróć do `AT+CNMP=2` (auto — w razie czego moduł zejdzie na 2G).
5. ✔ **Kryterium:** wpis z prawdziwymi współrzędnymi w `pozycje.csv` + notatka
   (APN, tryb sieci, czas do fixu) — zapisz ją w `docs/NOTATKI.md`.

### F5. Integracja

1. ATmega ↔ goldpiny HAT-a wg [SCHEMAT.md](SCHEMAT.md) §2 (UART na krzyż, PD4→PWR,
   wspólna masa; HAT z 5 V, AVR z 3,3 V).
2. Wgraj `gps-tracker.c` z docelowym APN/URL-em/tokenem.
3. ✔ **Kryterium:** nowy wpis w `pozycje.csv` co `REPORT_INTERVAL_MIN` minut.
   Testy odporności: odłącz antenę GPS (cykle pomijane), zatrzymaj serwer (brak
   mignięć), przywróć — samo wraca bez restartu.

### F6. Zasilanie

1. Całość z powerbanka/akumulatora: HAT z 5 V ≥2 A, AVR przez stabilizator 3,3 V.
   (Li-Pol 3,7 V wymaga przetwornicy step-up do 5 V — patrz lista braków w zakupach.)
2. Pomiar poboru prądu; oszczędzanie: `AT+CGNSPWR=0` między raportami, docelowo
   PSM/eDRX (`AT+CPSMS`). Dobierz `REPORT_INTERVAL_MIN`.
3. ✔ **Kryterium:** ≥24 h pracy, równe odstępy wpisów w CSV (bez dziur = bez restartów).

### F7. HTTPS, montaż, teren

1. TLS: `AT+CSSLCFG="sslversion",1,3` + `AT+SHSSL` (start bez weryfikacji certyfikatu,
   docelowo CA przez `AT+CFSWFILE`); serwer za reverse proxy z Let's Encrypt.
2. Płytka uniwersalna, obudowa, anteny z dala od elektroniki.
3. ✔ **Kryterium:** poprawna trasa z przejazdu po mieście na mapie z `pozycje.csv`.

## Moduły (do reużycia w przyszłych projektach)

Firmware jest złożony z nagłówkowych modułów w `avr-app/lib/` — aplikacja
definiuje `#define`-y konfiguracyjne i włącza tylko to, czego potrzebuje
(konwencja zgodna z jednoplikowym `avr-build`):

| Moduł | Co daje | Zależy od | Reużycie |
|---|---|---|---|
| `lib/uart.h` | UART0 9600/8N1, odbiór z timeoutem ~5 s (`rxOk`) | — | każdy projekt AVR z portem szeregowym |
| `lib/delay.h` | `delaySec()` niezależny od timerów | — | każdy projekt @ 1 MHz |
| `lib/at.h` | `readLine()`, `waitFor_P()`, szukanie wzorców | uart | dowolny modem AT (SIM7000/SIM800/ESP-AT) |
| `lib/sim7000.h` | sterownik SIM7000: PWRKEY, PIN, attach, GNSS, HTTP | uart+delay+at | projekty z SIM7000/7070 |
| `uart-test/sim7000-simulator.py` | atrapa modułu na porcie RPi | pyserial | testy każdego firmware'u AT bez sprzętu |
| `server-test/location-server.py` | endpoint REST z tokenem i logiem CSV | stdlib | dowolny mały logger IoT |

Aplikacje: `at-test.c` (uart+at) i `gps-tracker.c` (wszystkie moduły) — wzorzec,
jak składać kolejne.

## Dlaczego ta platforma (skrót decyzji)

- **SIM800L odpadł**: pozycja tylko ze stacji BTS (±200 m–km), martwiejące API
  `CIPGSMLOC`, brak współczesnego TLS, wygaszane 2G.
- **SIM7000E**: prawdziwy GNSS na pokładzie (pozycja jedną komendą, bez sieci),
  LTE Cat-M1/NB-IoT z fallbackiem do 2G, TLS 1.2, HAT Waveshare załatwia zasilanie
  modułu/SIM/anteny/poziomy logiczne.
- **ATmega328P zamiast ATtiny2313**: 32 KB flasha (ATtiny: 2 KB zapełnione w 87%),
  ten sam toolchain i styl kodu (rejestry z sufiksem `0`), fabryczne fuse bity.
- **LTE-M w Orange**: oficjalnie oferty M2M/IoT; zwykła karta może (nie musi) się
  zalogować — test w F4; fallback 2G ratuje w każdym wypadku.
- **GET zamiast POST**: parametry w URL = najprostszy klient; POST z JSON-em łatwy
  do dodania później (`AT+SHBOD`).

## Pomysły na później

- wysyłka ostatniej znanej pozycji przy braku fixu (flaga „stale"),
- buforowanie pozycji przy braku sieci, dosyłanie paczką,
- watchdog sprzętowy ATmegi,
- strona z mapą nad `pozycje.csv` (Leaflet + OpenStreetMap),
- miniaturyzacja: goły moduł SIM7000 na własnym PCB (wymaga projektu RF i zasilania).
