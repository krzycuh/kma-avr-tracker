# Plan projektu: GPS tracker na ATmega328P + SIM7000E (raportowanie REST)

Cel: tracker, który co N minut pobiera pozycję z prawdziwego GNSS i wysyła ją
HTTP GET-em na własny serwer REST (token w parametrze). Bez dzwonienia i SMS-ów.
Projekt budowany z **modułów wielokrotnego użytku** — patrz sekcja „Moduły".

- Projekt układu i schematy: [SCHEMAT.md](SCHEMAT.md)
- Historia decyzji (SIM800L → SIM7000E, ATtiny2313 → ATmega328P): opisy commitów
  i sekcja „Dlaczego ta platforma" niżej.

## Automatyzacja pracy (Claude Code na macOS + SSH do RPi)

Model pracy: Claude Code działa lokalnie na Macu (repo, git, avr-gcc), a RPi jest
zdalnym programatorem i stanowiskiem testowym (`avr-build <host> ...`). Jednorazowe
usprawnienia, dzięki którym pętla „kompiluj → flash → test → popraw" działa bez
udziału człowieka:

1. **Multipleksowanie SSH** — w `~/.ssh/config` na Macu dla hosta RPi:
   ```
   Host rpi_local
       ControlMaster auto
       ControlPath ~/.ssh/cm-%r@%h:%p
       ControlPersist 10m
   ```
   Dziesiątki wywołań `ssh`/`scp` w pętli flashowania łączą się natychmiast,
   zamiast za każdym razem negocjować sesję od zera.
2. **`sudo avrdude` bez hasła** — na RPi wpis w sudoers ograniczony do samego
   avrdude (nie całego sudo): `sudo visudo -f /etc/sudoers.d/avrdude` →
   `pi ALL=(ALL) NOPASSWD: /usr/bin/avrdude`. Bez tego każdy flash wisi
   na prompt o hasło.
3. **Symulator bez terminala** — symulator uruchamiany w `tmux` na RPi, a docelowo
   (do zrobienia na początku F1) tryb skryptowy: scenariusz z pliku zamiast komend
   z klawiatury, log do pliku, kod wyjścia = wynik asercji. Wtedy
   „flash + scenariusz + werdykt" to jedno polecenie z Maca.
4. **Pętla zwrotna diody statusu** — przewód z PD3 (pin 5 ATmegi) do wolnego GPIO
   RPi (np. BCM 27): test w Pythonie sam stwierdza „po `+SHREQ: 200` dioda mrugnęła
   3×", bez patrzenia na płytkę.
5. **Automatyczny pomiar prądu (F6)** — moduł INA219 na I²C RPi, wpięty szeregowo
   w zasilanie trackera: pomiary czuwania/szczytów czytane skryptem, zamiast
   spisywania z multimetru.
6. **Zasada „jedno okablowanie na fazę"** — przepinanie kabli to jedyny krok
   wymagający człowieka, więc stanowisko każdej fazy projektujemy tak, żeby
   w obrębie fazy niczego nie przepinać.

## Zakupy uzupełniające

Braki względem posiadanego sprzętu (lutownica, multimetr podstawowy, breadboard,
przewody M-F, LED-y, rezystory, 100 nF, Li-Po 980 mAh, TP4056, FTDI — są).
Wszystko poniżej jest dostępne w **Botland** — jedno zamówienie = jedna wysyłka,
co przy tych kwotach wychodzi taniej niż rozbijanie na Kamami/Mikrobot
(asortyment akcesoriów lutowniczych i modułów jest tam węższy). Ceny orientacyjne.

| Co | Ilość | Po co (faza) | ~Cena |
|---|---|---|---|
| Moduł INA219 (pomiar prądu/napięcia, I²C) | 1 | automatyczne pomiary poboru (F6). **Uwaga:** w Botland tylko drogi oryginał Adafruit (~62 zł) — zamiennik kup w Mikrobot (~9 zł), sklep.msalamon.pl (~11 zł) albo na Allegro (~9–10 zł) | 9–11 zł |
| Przetwornica step-up XL6009 lub dedykowany boost 5 V ≥2 A | 1–2 | Li-Po 3,7 V → 5 V dla HAT-a (F8); MT3608 to minimum — XL6009 ma większy zapas prądowy | 8–15 zł |
| Moduł stabilizatora AMS1117-3.3 | 2 | zasilanie AVR poza RPi (F5/F6) | 4–8 zł |
| Podstawka DIP-28 wąska (300 mil) | 2 | ATmega na płytce uniwersalnej i PCB (F7/F9) | 2–4 zł |
| Płytka uniwersalna ~70×90 mm | 2–3 | montaż prototypu (F7) | 10–20 zł |
| Listwy goldpin męskie + żeńskie 2,54 mm | po 2 | złącza na płytce uniwersalnej/PCB | 5–10 zł |
| Przewody dupont F-F 20 cm | 1 kpl | goldpiny HAT-a ↔ goldpiny RPi/INA219 | 6–10 zł |
| Kondensator elektrolityczny 470 µF/10 V | 2 | wejście 5 V HAT-a przy zasilaniu z przetwornicy (F8) | 2–4 zł |
| **Lutowanie:** cyna Sn60Pb40 z topnikiem, 0,56–0,8 mm, 100 g | 1 | ołowiowa — łatwiejsza dla hobbysty niż bezołowiowa | 25–35 zł |
| Trzecia ręka (z lupą) albo imadełko PCB | 1 | trzymanie płytki/przewodów (F7+) | 20–45 zł |
| Plecionka rozlutowująca 2–2,5 mm | 1 | poprawki lutów | 6–10 zł |
| Odsysacz cyny | 1 | demontaż elementów | 10–20 zł |
| Topnik no-clean (pisak lub strzykawka) | 1 | trudniejsze luty, poprawki | 10–20 zł |
| Czyścik mosiężny do grotów | 1 | o ile stacja go nie ma | 10–15 zł |
| Rurki termokurczliwe (zestaw) | 1 | izolacja połączeń zasilania (F8/F10) | 10–15 zł |
| Mata silikonowa lutownicza | 1 | opcjonalnie — chroni biurko, porządek na stanowisku | 20–30 zł |

Razem rząd **160–250 zł** (większość to jednorazowe wyposażenie warsztatu, nie
części projektu). Osobno, poza sklepem elektronicznym: **karta SIM z pakietem
danych** (salon/kiosk operatora — jedyny zakup blokujący F4).

## Fazy projektu

Każda faza kończy się **konkretnym deliverable** — czymś, co działa i co da się
pokazać/przetestować. Fazy F1–F3 nie wymagają żadnego nowego sprzętu.

| Faza | Deliverable | Sprzęt | Status |
|---|---|---|---|
| F0 | środowisko: `avr-build` + programowanie z RPi, echo UART na ATtiny | RPi + ATtiny2313 | ✅ |
| F1 | moduły `lib/uart.h`+`lib/at.h` działające na ATmega328P (`at-test.c` miga po OK z symulatora) | + ATmega328P | 🔶 (soft gotowy: `avr-build --mcu=`, czeka test na sprzęcie) |
| F2 | pełny cykl trackera widoczny w symulatorze (raport z tokenem i pozycją) | jw. | ⬜ |
| F3 | serwer REST przyjmujący raporty (curl → 200/403 + wpis CSV) | — (VPS/hosting) | ⬜ |
| F4 | ręczny raport z prawdziwego modułu do serwera (minicom, bez AVR) | + SIM7000E HAT, karta SIM | ⬜ |
| F5 | tracker end-to-end: AVR+HAT raportuje cyklicznie na serwer | jw. | ⬜ |
| F6 | ≥24 h pracy na zasilaniu bateryjnym, zmierzony pobór prądu | + zasilanie | ⬜ |
| F7 | HTTPS + montaż na płytce uniwersalnej + poprawna trasa z jazdy testowej | + płytka uniwersalna | ⬜ |
| F8 | zasilanie z akumulatora Li-Po, ładowanie USB bez rozbierania | + step-up 5 V, (TP4056 i Li-Po są) | ⬜ |
| F9 | docelowa płytka PCB z produkcji przechodząca testy prototypu | + produkcja PCB (JLCPCB/PCBWay) | ⬜ |
| F10 | obudowa (druk 3D) + urządzenie zainstalowane docelowo | + druk 3D | ⬜ |

### F1. Moduły bazowe na ATmega328P

*Wymagania: ATmega328P; zmergowany branch `claude/atmega328p-support` w kma-avr-env;
stanowisko RPi jak przy ATtiny (ISP + UART + 3,3 V).*

1. Rozszerz `avr-build` (repo [kma-avr-env](https://github.com/krzycuh/kma-avr-env))
   o wybór MCU: `-mmcu=atmega328p` (avr-gcc) i `-p m328p` (avrdude).
2. Podłącz ATmegę do RPi wg [SCHEMAT.md](SCHEMAT.md) §3 (ISP + UART + zasilanie 3,3 V;
   **AVCC połączone z VCC!**).
3. Wgraj `avr-app/at-test.c`; na RPi uruchom `python3 uart-test/sim7000-simulator.py`.
4. ✔ **Kryterium:** dioda PD3 miga 3× co ~2 s; symulator wypisuje odbierane `AT`.

Produkt uboczny fazy: przetestowane moduły `lib/uart.h`, `lib/at.h` — baza pod
każdy przyszły projekt AVR⇄modem.

### F2. Pełny firmware na symulatorze

*Wymagania: F1.*

1. Wgraj `avr-app/gps-tracker.c` (do szybkich testów skróć `REPORT_INTERVAL_MIN` do 1).
2. Obserwuj sekwencję startową (AT → ATE0 → IPR → CPIN? → CNMP/CMNB → CGNSPWR → CGATT?),
   potem odpytywanie `AT+CGNSINF` (symulator daje fix po 3 zapytaniach) i raport.
3. ✔ **Kryterium:** blok „RAPORT HTTP GET" z tokenem i `lat=52.237049 lon=21.017532`
   w konsoli symulatora + dioda PD3 miga po `+SHREQ: "GET",200`.
   Scenariusze błędów: `nofix` (cykl pominięty), `httpfail` (bez mignięcia),
   `noreg` (backoff samolotowy).

### F3. Serwer REST

*Wymagania: maszyna osiągalna z publicznego internetu (niezależna od F1–F2,
można robić równolegle).*

1. Uruchom `server-test/location-server.py` na maszynie z publicznym adresem
   (VPS, darmowy tier chmury, domowy serwer z przekierowaniem portu; do pierwszych
   prób wystarczy [webhook.site](https://webhook.site)).
2. Token: `openssl rand -hex 16` → do serwera (`--token`) i do `gps-tracker.c`
   (`API_TOKEN`); ustaw `API_SERVER`/`API_PATH`.
3. ✔ **Kryterium:** `curl` z dobrym tokenem → `200 OK` + wpis w `pozycje.csv`;
   zły token → `403`.

### F4. Prawdziwy moduł bez AVR

*Wymagania: F3; karta SIM z pakietem danych (PIN wyłączony); HAT z antenami,
antena GPS przy oknie; minicom po USB albo przez FTDI (zworka 3,3 V!).*

1. Karta SIM (PIN wyłączony!) do HAT-a, obie anteny przykręcone, antena GPS przy oknie.
2. HAT po USB do RPi/laptopa → `minicom` na porcie AT modemu.
3. Przejdź ręcznie cały dialog firmware'u (sekwencja wyżej, F2 pkt 2) aż do
   `AT+SHREQ=...` — czyli zrób „ręcznie" dokładnie to, co zrobi AVR.
4. Sprawdź LTE-M na karcie Orange: `AT+CNMP=38` + `AT+CMNB=1` → `AT+CEREG?`/`AT+COPS?`;
   wróć do `AT+CNMP=2` (auto — w razie czego moduł zejdzie na 2G).
5. ✔ **Kryterium:** wpis z prawdziwymi współrzędnymi w `pozycje.csv` + notatka
   (APN, tryb sieci, czas do fixu) — zapisz ją w `docs/NOTATKI.md`.

### F5. Integracja

*Wymagania: F2 + F4 (działający firmware + sprawdzony moduł; APN/URL/token
wpisane do gps-tracker.c).*

1. ATmega ↔ goldpiny HAT-a wg [SCHEMAT.md](SCHEMAT.md) §2 (UART na krzyż, PD4→PWR,
   wspólna masa; HAT z 5 V, AVR z 3,3 V).
2. Wgraj `gps-tracker.c` z docelowym APN/URL-em/tokenem.
3. ✔ **Kryterium:** nowy wpis w `pozycje.csv` co `REPORT_INTERVAL_MIN` minut.
   Testy odporności: odłącz antenę GPS (cykle pomijane), zatrzymaj serwer (brak
   mignięć), przywróć — samo wraca bez restartu.

### F6. Zasilanie

*Wymagania: F5; zasilacz/powerbank 5 V ≥2 A; stabilizator 3,3 V (AMS1117);
multimetr.*

1. Całość z powerbanka/akumulatora: HAT z 5 V ≥2 A, AVR przez stabilizator 3,3 V.
   (Li-Pol 3,7 V wymaga przetwornicy step-up do 5 V — patrz lista braków w zakupach.)
2. Pomiar poboru prądu; oszczędzanie: `AT+CGNSPWR=0` między raportami, docelowo
   PSM/eDRX (`AT+CPSMS`). Dobierz `REPORT_INTERVAL_MIN`.
3. ✔ **Kryterium:** ≥24 h pracy, równe odstępy wpisów w CSV (bez dziur = bez restartów).

### F7. HTTPS, montaż prototypu, teren

*Wymagania: F5 (F6 może iść równolegle); reverse proxy z certyfikatem na serwerze;
płytka uniwersalna + podstawka DIP-28.*

1. TLS: `AT+CSSLCFG="sslversion",1,3` + `AT+SHSSL` (start bez weryfikacji certyfikatu,
   docelowo CA przez `AT+CFSWFILE`); serwer za reverse proxy z Let's Encrypt.
2. Przeniesienie układu na płytkę uniwersalną, anteny z dala od elektroniki.
3. ✔ **Kryterium:** raporty przychodzą po HTTPS + poprawna trasa z przejazdu
   po mieście na mapie z `pozycje.csv`.

### F8. Akumulator Li-Po

*Wymagania: F6 (znany realny pobór prądu); Li-Po + TP4056 (są);
do dokupienia: przetwornica step-up 3,7→5 V min. 2 A (np. MT3608 albo moduł 5 V/2 A).*

1. Tor zasilania: ogniwo → TP4056 (ładowanie micro-USB) → step-up 5 V → HAT;
   odczep 3,3 V (AMS1117) → AVR.
2. Sprawdź zabezpieczenie ogniwa (przeładowanie/głębokie rozładowanie) — jeśli ogniwo
   go nie ma, użyj modułu TP4056 w wersji z protection (DW01).
3. Test szczytów transmisji: czy 5 V nie siada przy nadawaniu (kondensator przy
   wejściu HAT-a).
4. ✔ **Kryterium:** urządzenie pracuje przewidywalną liczbę dni na ogniwie
   (policz z pomiarów F6; przy 980 mAh i raporcie co 10 min licz dni, nie tygodnie),
   ładowanie przez USB bez rozbierania układu.
5. **Decyzja przed F9:** czy czas pracy wystarcza? Jeśli nie — większe ogniwo
   (2000–3000 mAh) albo rzadszy raport; to zmienia wymiary PCB i obudowy.

### F9. Docelowa płytka drukowana (PCB)

*Wymagania: F7+F8 ustabilizowane — schemat „zamrożony" (na PCB nie trafia nic,
co nie przeżyło tygodnia na płytce uniwersalnej); KiCad; konto JLCPCB/PCBWay/Aisler.*

1. **Decyzja architektoniczna:** zalecany wariant to **carrier board** — własna płytka
   z ATmegą (DIP na podstawce albo TQFP), złączem goldpin pod cały HAT, sekcją
   TP4056 + step-up + AMS1117, złączami baterii i ISP. Wariant z gołym modułem
   SIM7000 na własnym PCB = projektowanie toru RF i zasilania 2 A — nie w pierwszej
   iteracji.
2. Schemat w KiCad 1:1 z działającym prototypem → layout (grube ścieżki 5 V/GND,
   strefy masy) → DRC → gerbery.
3. Zamówienie (min. 5 szt., 2 warstwy — rząd 30–60 zł z wysyłką) → montaż →
   **testy regresji**: powtórz kryteria F5 i F6 na nowej płytce.
4. ✔ **Kryterium:** katalog `pcb/` w repo (projekt KiCad + gerbery + BOM) i zmontowana
   płytka z produkcji przechodząca te same testy co prototyp.

### F10. Obudowa i wdrożenie

*Wymagania: F9 (finalne wymiary płytki, baterii, anten); dostęp do drukarki 3D
(własna/usługa).*

1. Projekt w FreeCAD/Fusion/OpenSCAD: mocowanie płytki, komora baterii, prowadzenie
   anten (GPS „widzi niebo" przez plastik — byle nie przez metal), dostęp do USB
   ładowania, światłowód/otwór na diodę statusu.
2. Wydruk → pasowanie → iteracja (zwykle 2–3 podejścia).
3. Instalacja docelowa w aucie/rowerze.
4. ✔ **Kryterium:** pliki STL/STEP w repo (`case/`) + zamknięte urządzenie po tygodniu
   raportowania z normalnej eksploatacji.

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
