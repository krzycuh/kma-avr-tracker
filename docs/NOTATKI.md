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
