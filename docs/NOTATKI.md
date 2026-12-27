# Notatki z testów na prawdziwym module (F4)

## 2026-12-18: SIM7000E HAT po USB, karta Orange, bez AVR

Stanowisko: HAT (Waveshare SIM7000E NB-IoT HAT) kablem USB do RPi, komendy AT skryptem
`uart-test/modem-at.py`. Zasilanie tylko z USB RPi; RPi nie zgłosiło spadków napięcia
(`vcgencmd get_throttled` = `0x0`), także podczas transmisji w LTE-M.

### Moduł

| Co | Wartość |
|---|---|
| Model / firmware | `SIM7000E R1529`, `1529B06SIM7000E` |
| USB | `1e0e:9001`, pięć portów `/dev/ttyUSB0`–`4` (sterownik `option`) |
| Porty przyjmujące AT | `ttyUSB2` (port AT) i `ttyUSB3` (port modemu); URC przychodzą na oba |
| Prędkość UART (`AT+IPR?`) | `0` = autodetekcja (firmware ustawi 9600 i zapisze `AT&W`) |
| Włączanie | ten egzemplarz HAT-a nie ma przycisku PWRKEY; moduł startuje sam po podaniu zasilania |

`ttyUSB2` nie pozwala ustawiać linii DTR/RTS przy otwarciu (pyserial: `BrokenPipeError`);
obejście jest w `modem-at.py` (`dsrdtr=True, rtscts=True`).

### Karta SIM i sieć (Orange PL, zwykła karta)

| Co | Wynik |
|---|---|
| PIN | wyłączony (`+CPIN: READY`) |
| APN | `internet` (sieć sama go podaje: `+CGNAPN: 1,"internet"`) |
| Stan zastany | `AT+CNMP=13` (tylko GSM): zarejestrowany w 2G, EGSM 900, −58 dBm |
| **LTE-M** (`AT+CNMP=38`, `AT+CMNB=1`) | **działa**: `LTE CAT-M1`, pasmo 20, rejestracja i attach w < 25 s |
| Tryb firmware'u (`AT+CNMP=2`, `AT+CMNB=3`) | modem zostaje na LTE Cat-M1; 2G pozostaje jako fallback |
| Siła sygnału | `+CSQ: 27–28` |

Ustawienia `CNMP`/`CMNB` są trwałe; moduł został w trybie `2`/`3`.

### Połączenie danych i HTTP

| Krok | Wynik |
|---|---|
| `AT+CNACT=1,"internet"` | `OK`, a zaraz po nim (w tej samej chwili) `+APP PDP: ACTIVE` |
| `AT+SHCONF="URL","http://…"`, `BODYLEN`, `HEADERLEN` | `OK` (komendy „SH" są w tym firmware) |
| `AT+SHCONN` | `OK` po ~1 s, `+SHSTATE: 1` |
| `AT+SHREQ="/api/location?token=…&lat=…&lon=…",1` | `OK`, po ~0,2 s `+SHREQ: "GET",200,2` |
| `AT+SHDISC`, `AT+CNACT=0` | `OK`, `+APP PDP: DEACTIVE` |

Raport przeszedł czystym HTTP przez Cloudflare do serwera (bez dodatkowych nagłówków).
Pierwszy raport miał współrzędne testowe (`52.237049, 21.017532`); drugi, po fixie, prawdziwe.

### GNSS

Antena GPS (aktywna, wtyk SMA) wymaga przejściówki u.FL (IPEX) → SMA na pin `GNSS`;
jedyne gwintowane gniazdo płytki to LTE.

| Co | Wynik |
|---|---|
| `AT+CGNSPWR=1` | `OK`; `AT+CGNSINF` → `+CGNSINF: 1,0,,,…` do czasu fixu |
| Antena w głębi pokoju | satelity widoczne, ale poziom 18–28 dB-Hz: **brak fixu przez ponad 9 min** |
| Antena na parapecie | poziom 31–36 dB-Hz, **fix po ok. 50 s** od pojawienia się sygnału |
| Linia z fixem | `+CGNSINF: 1,1,<UTC>,<szer>,<dług>,<wys>,,,1,,3.2,3.4,1.0,,19,2,2,,36,,` |
| Raport z prawdziwą pozycją | `+SHREQ: "GET",200,2` |

- Odbiornik był włączony od kilkunastu minut, więc 50 s to nie jest w pełni zimny start.
- Próg praktyczny: poniżej ok. 30 dB-Hz odbiornik „widzi" satelity, ale nie wylicza pozycji.
- Podgląd poziomów sygnału: `AT+CGNSTST=1` (zdania NMEA `GSV` na porcie AT), wyłączenie `AT+CGNSTST=0`.
- Po przeniesieniu anteny pola poziomu w `GSV` były przez ok. 4 min puste (zero sygnału), potem
  sygnał wrócił. Przyczyna niepotwierdzona; podejrzane złącze u.FL albo ułożenie anteny.
- GNSS działa równolegle z zalogowaniem do LTE-M; fix przyszedł przy aktywnej rejestracji w sieci.

### Wnioski dla firmware'u (F5)

- Sekwencja z `lib/sim7000.h` zgadza się z zachowaniem modułu; nic nie trzeba zmieniać.
- `+APP PDP: ACTIVE` i `+SHREQ:` przychodzą bardzo szybko po `OK`; firmware czyta linie
  w sposób ciągły (`waitFor_P`), więc ich nie zgubi.
- `AT+SHCONN` trwa ~1 s (firmware czeka 5 s).

## 2026-12-27: F5, ATmega328P + HAT (integracja)

### Połączenie

HAT zasilany z USB (RPi albo ładowarka), ATmega z 3,3 V RPi. UART przez gniazdo 40-pin HAT-a:

| HAT (gniazdo 40-pin) | ATmega328P |
|---|---|
| pin 10 (TXD modułu) | pin 2 (PD0/RXD) |
| pin 8 (RXD modułu) | pin 3 (PD1/TXD) |
| pin 6 (GND) | GND |

- Piny 2 i 4 gniazda to 5 V. Kontrola multimetrem przed podłączeniem: kolejno 5 V, 5 V, 0 V, 3,3 V, 3,3 V
  (piny 2, 4, 6, 8, 10).
- Te same sygnały są na polach lutowniczych `5V GND RXD TXD DTR PWR`.
- HAT ma własny stabilizator 3,3 V dla linii UART (konwerter na tranzystorach), nie trzeba mu podawać 3,3 V.
- Moduł startuje sam po podaniu zasilania (linia PWR jest na płytce podciągnięta), więc PD4 → PWR
  nie jest podłączone.
- Podsłuch: RXD RPi (GPIO15) na linii TXD ATmegi pokazuje komendy wysyłane do modemu. TXD RPi (GPIO14)
  musi być odłączone od pinu 2 ATmegi.
- UART modułu ustawiony na stałe 9600 bps (`AT+IPR=9600`).

### Wyniki

- Raporty cykliczne: przy `REPORT_INTERVAL_MIN 2` nowy wpis co ok. 2 min 10 s; dioda PD3 miga po każdym.
- Sama wysyłka (od `AT+CGATT?` do `AT+CNACT=0`) trwa ok. 6–7 s.

### Testy odporności (modem psuty przez USB, ATmega podsłuchiwana)

| Scenariusz | Wynik |
|---|---|
| Restart modemu w czasie przerwy (`AT+CFUN=1,1`), 2 próby | raport w pierwszym cyklu po restarcie, bez resetu ATmegi |
| Brak fixu (GNSS wyłączony na starcie cyklu) | 36 pytań `AT+CGNSINF`, cykl pominięty (bez `CNACT`/`SHREQ`); w następnym cyklu raport po 11 s |
| Brak sieci (`AT+CFUN=4`), potem powrót | `AT+CGATT?` co 15 s bez raportu; raport 24 s po przywróceniu sieci |

Przy wyłączonym odbiorniku GNSS okno 36 pytań trwało ok. 5 min zamiast 3 (modem odpowiada wtedy wolniej).

### Poprawki firmware'u z tej fazy

- Na początku każdego cyklu: sprawdzenie, że modem odpowiada, `ATE0` i ponowne `AT+CGNSPWR=1`.
  Po restarcie modem ma wyłączony GNSS; bez tego raporty ustawały do resetu ATmegi.
- Po `AT+SHCONN` firmware czeka na wynik komendy (do ok. 30 s) zamiast stałych 5 s. Wcześniej w jednej z dwóch
  prób pierwszy cykl po restarcie modemu łapał fix, ale nie wysyłał raportu (połączenie z serwerem nie było
  gotowe w chwili pytania o stan). Przyczyna nie została potwierdzona od strony modemu; po zmianie 2/2 próby
  przeszły w pierwszym cyklu.
- Adres serwera i token są w `avr-app/config.local.h` (poza gitem).

### Do zrobienia ręcznie

- Fizyczne odłączenie anteny GPS i zatrzymanie serwera na kilka minut (kryterium F5).
