/* ---------------------------------------------------------------------------------------------
 * Test komunikacji AT: ATmega328P <-> SIM7000E (albo symulator uart-test/sim7000-simulator.py)
 *
 * Pierwsza aplikacja zbudowana z modulow avr-app/lib/ (uart + at).
 * Program cyklicznie wysyla "AT" i czeka na odpowiedz "OK":
 *  - dioda na PD2 ("info"): swieci podczas wysylania/oczekiwania
 *  - dioda na PD3 ("write"): 3 szybkie mignieciea = odebrano poprawne "OK"
 *
 * To krok posredni miedzy echem UART a pelnym trackerem (gps-tracker.c):
 * sprawdza programowanie ATmegi, wysylanie komend AT i odbior linii odpowiedzi.
 * --------------------------------------------------------------------------------------------- */

#ifndef F_CPU
#define F_CPU 1000000UL   // 8MHz z dzielnikiem /8 = 1MHz (fabryczne fuses ATmega328P)
#endif

#include <avr/io.h>
#include <avr/pgmspace.h>
#include <string.h>
#include <util/delay.h>

// Moduly reuzywalne
#include "lib/uart.h"
#include "lib/at.h"

const char CMD_AT[] PROGMEM = "AT\r\n";
const char OK[] PROGMEM     = "OK";

// ---------------------------------------------------------------------------------------------
// Diody LED - PD2 "info" i PD3 "write"
// ---------------------------------------------------------------------------------------------
void setupDiode(void) {
  DDRD |= (1 << PD2) | (1 << PD3);
  PORTD &= ~((1 << PD2) | (1 << PD3));
}

// 3 szybkie mignieciea dioda PD3 - sygnalizacja odebranego "OK"
void blinkOkDiode(void) {
  for (uint8_t i = 0; i < 3; i++) {
    PORTD |= (1 << PD3);
    _delay_ms(120);
    PORTD &= ~(1 << PD3);
    _delay_ms(120);
  }
}

int main(void) {
  initUart();
  setupDiode();

  while (1) {
    PORTD |= (1 << PD2);    // dioda info: wysylamy AT i czekamy
    sendStringPgm(CMD_AT);

    // waitFor_P zamiast pojedynczego readLine(): modem (i symulator) ma domyslnie
    // wlaczone echo, wiec pierwsza linia odpowiedzi to powtorzone "AT", a "OK" jest druga
    if (waitFor_P(OK, sizeof(OK), 1)) {
      blinkOkDiode();       // "OK" odebrane - sukces
    }
    PORTD &= ~(1 << PD2);

    _delay_ms(2000);        // odczekaj i powtorz test
  }
}
