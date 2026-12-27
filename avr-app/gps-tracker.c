/* ---------------------------------------------------------------------------------------------
 * GPS tracker na ATmega328P + SIM7000E (Waveshare NB-IoT/LTE/GPRS/GNSS HAT)
 * Wersja z raportowaniem HTTP (REST) i prawdziwym GPS.
 *
 * Aplikacja sklada sie z reuzywalnych modulow (avr-app/lib/):
 *   lib/uart.h    - UART0 z timeoutem odbioru
 *   lib/delay.h   - opoznienia sekundowe
 *   lib/at.h      - czytanie linii odpowiedzi AT i szukanie wzorcow
 *   lib/sim7000.h - sterownik SIM7000E (zasilanie, PIN, siec, GNSS, HTTP)
 *
 * Zasada dzialania:
 *  1. Po starcie budzi modul (impuls na PWRKEY jesli milczy), konfiguruje go
 *     (stala predkosc 9600, echo off, PIN, tryb sieci LTE-M/NB-IoT/GSM auto),
 *     wlacza odbiornik GNSS i czeka na zalogowanie do sieci (AT+CGATT?).
 *  2. Co REPORT_INTERVAL_MIN minut:
 *     - sprawdza, ze modem odpowiada, i (ponownie) wlacza GNSS - odpornosc na restart modemu,
 *     - pyta GNSS o pozycje (AT+CGNSINF) az bedzie fix (do ~3 min),
 *     - wysyla HTTP GET: API_SERVER API_PATH?token=API_TOKEN&lat=<szer>&lon=<dlug>
 *     - po odpowiedzi HTTP 200 miga dioda na PD3,
 *     - czeka do nastepnego raportu.
 *  3. Przy braku sieci: tryb samolotowy na 30 min (oszczedzanie baterii w garazu).
 *
 * UWAGA bezpieczenstwo: raport idzie czystym HTTP - token jest widoczny w sieci.
 * Uzywaj dedykowanego losowego tokenu (nie hasla!). HTTPS - patrz docs/PLAN.md.
 *
 * Wymagania sprzetowe (szczegoly w docs/SCHEMAT.md):
 *  - ATmega328P na wewnetrznym RC 8 MHz z dzielnikiem /8 = 1 MHz (fabryczne fuse bity)
 *  - UART: PD0(RXD) <- HAT TXD, PD1(TXD) -> HAT RXD (logika 3,3V - zasilaj AVR z 3,3V!)
 *  - PD4 -> pin PWR HAT-a (przelaczanie zasilania modulu impulsem)
 *  - PD3: opcjonalna dioda LED statusu (miga po udanym raporcie)
 * --------------------------------------------------------------------------------------------- */

#ifndef F_CPU
#define F_CPU 1000000UL   // 8MHz z dzielnikiem /8 = 1MHz (fabryczne fuses ATmega328P)
#endif

#include <avr/io.h>
#include <util/delay.h>

// *********************************************************************************************
// KONFIGURACJA
// Prawdziwe wartosci (adres serwera, token, PIN) trzymaj w avr-app/config.local.h - ten plik
// jest w .gitignore, wiec token nie trafi do repozytorium. Wzor: config.local.h.example.
// Ponizej sa tylko wartosci domyslne dla tego, czego config.local.h nie ustawi.
// *********************************************************************************************
#if defined(__has_include)
#if __has_include("config.local.h")
#include "config.local.h"
#endif
#endif

#ifndef SIM_PIN
#define SIM_PIN   "1111"       // kod PIN karty SIM (uzywany tylko gdy karta go wymaga)
#endif
#ifndef APN
#define APN       "internet"   // APN operatora (np. "internet" dla Orange PL)
#endif

// Serwer REST - MUSI byc http:// (HTTPS to osobny etap - patrz docs/PLAN.md)
#ifndef API_SERVER
#define API_SERVER "http://example.com:8080"   // bazowy adres: protokol + host (+ port)
#endif
#ifndef API_PATH
#define API_PATH   "/api/location"             // sciezka endpointu
#endif
#ifndef API_TOKEN
#define API_TOKEN  "twoj-tajny-token"
#endif

// Co ile minut wysylac raport pozycji
#ifndef REPORT_INTERVAL_MIN
#define REPORT_INTERVAL_MIN 10
#endif

// Szybki test na symulatorze (uart-test/sim7000-simulator.py): odkomentuj, zeby skrocic
// wszystkie czasy oczekiwania i przejsc scenariusze bledow w ok. 5 minut.
// NIE zostawiaj wlaczonego w wersji na prawdziwy modul!
// #define FAST_TEST

#ifdef FAST_TEST
#define REPORT_PAUSE_SEC         20   // przerwa miedzy raportami zamiast REPORT_INTERVAL_MIN
#define GNSS_FIX_TIMEOUT_SEC     30   // zamiast 180 s czekania na fix
#define SIM7000_ATTACH_RETRY_SEC  5   // zamiast 15 s miedzy pytaniami o siec
#define SIM7000_ATTACH_MAX_TRIES  4   // zamiast 20 prob przed trybem samolotowym
#define SIM7000_FLIGHT_MIN        1   // zamiast 30 min w trybie samolotowym
#endif

// Moduly reuzywalne (kolejnosc wazna: uart -> delay -> at -> sim7000)
#include "lib/uart.h"
#include "lib/delay.h"
#include "lib/at.h"
#include "lib/sim7000.h"

// *********************************************************************************************
// Dioda statusu na PD3 - 3 szybkie mignieciea po udanym raporcie
// *********************************************************************************************
void blinkStatus(void) {
  uint8_t i;
  for (i = 0; i < 3; i++) {
    PORTD |= (1 << PD3);
    _delay_ms(150);
    PORTD &= ~(1 << PD3);
    _delay_ms(150);
  }
}

// *********************************************************************************************
//
//                                     PROGRAM GLOWNY
//
// *********************************************************************************************
int main(void) {

  uint8_t m;

  initUart();

  // PD3: dioda statusu, PD4: sterowanie pinem PWR HAT-a (spoczynkowo stan niski)
  DDRD |= (1 << PD3) | (1 << PD4);
  PORTD &= ~((1 << PD3) | (1 << PD4));

  // czas na start HAT-a po podaniu zasilania
  delaySec(5);

  // nawiaz komunikacje AT (w razie potrzeby wlaczy modul pinem PWR)
  sim7000CheckAt();

  // utrwal predkosc 9600 bps
  sendStringPgm(SET9600);
  delaySec(1);
  sendStringPgm(SAVECNF);
  delaySec(2);

  // PIN karty, tryb sieci (auto LTE-M/NB-IoT/GSM), GNSS wlaczony na stale
  sim7000CheckPin();
  sendStringPgm(SET_NETMODE);
  delaySec(2);
  sendStringPgm(SET_IOTMODE);
  delaySec(2);
  sendStringPgm(GNSS_ON);
  delaySec(2);

  // czekaj na zalogowanie do sieci pakietowej
  sim7000CheckAttach();

  // petla glowna: raport pozycji co REPORT_INTERVAL_MIN minut
  while (1) {

    // Modem mogl sie w miedzyczasie zrestartowac (np. spadek zasilania) - wtedy ma z powrotem
    // wlaczone echo i WYLACZONY odbiornik GNSS. Dlatego na poczatku kazdego cyklu sprawdzamy,
    // ze odpowiada (w razie ciszy: impuls PWR), i ponownie wlaczamy GNSS; gdy GNSS juz dziala,
    // komenda niczego nie zmienia.
    sim7000CheckAt();
    sendStringPgm(GNSS_ON);
    delaySec(1);

    if (sim7000GetGnssFix()) {
      // jest pozycja - upewnij sie ze siec jest, wyslij raport
      sim7000CheckAttach();
      if (sim7000HttpGet()) {
        blinkStatus();     // serwer potwierdzil (HTTP 200)
      }
    }
    // brak fixu = pomin ten cykl (sprobujemy za REPORT_INTERVAL_MIN minut)

#ifdef REPORT_PAUSE_SEC
    (void)m;
    delaySec(REPORT_PAUSE_SEC);
#else
    for (m = 0; m < REPORT_INTERVAL_MIN; m++) {
      delaySec(60);
    }
#endif
  }
}
