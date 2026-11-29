/* ---------------------------------------------------------------------------------------------
 * lib/uart.h - modul UART0 dla ATmega328P (polling, bez przerwan)
 *
 * Reuzywalny w innych projektach. Przed #include mozna nadpisac:
 *   F_CPU                  - zegar (domyslnie 1 MHz, fabryczne fuses)
 *   BAUD                   - predkosc (domyslnie 9600)
 *   UART_RX_TIMEOUT_LOOPS  - limit czekania na znak (domyslnie ~5 s przy 1 MHz)
 *
 * Odbior blokujacy z timeoutem: receiveCharUart() czeka na znak, a gdy przez
 * UART_RX_TIMEOUT_LOOPS obiegow petli nic nie przyjdzie, ustawia rxOk=0 i zwraca 0.
 * Dzieki temu program rozmawiajacy z modemem nigdy nie zawiesza sie na stale.
 * --------------------------------------------------------------------------------------------- */
#ifndef KMA_UART_H
#define KMA_UART_H

#include <avr/io.h>
#include <avr/pgmspace.h>

#ifndef F_CPU
#define F_CPU 1000000UL
#endif

#ifndef BAUD
#define BAUD 9600
#endif

// FCPU = 1MHz, bit U2X0 daje blad tylko 0.2% przy 9600 bps
#define MYUBBR ((F_CPU / (BAUD * 8L)) - 1)

#ifndef UART_RX_TIMEOUT_LOOPS
#define UART_RX_TIMEOUT_LOOPS 500000UL   // ~5 s przy 1 MHz
#endif

// 0 = ostatni odbior znaku zakonczyl sie timeoutem
static uint8_t rxOk = 1;

void initUart(void) {
  UCSR0A = (1 << U2X0);                    // podwojna predkosc - mniejszy blad baud rate
  UBRR0H = (uint8_t)(MYUBBR >> 8);
  UBRR0L = (uint8_t)(MYUBBR);
  UCSR0B = (1 << RXEN0) | (1 << TXEN0);    // RX i TX wlaczone, BEZ przerwan
  UCSR0C = (0 << USBS0) | (3 << UCSZ00);   // ramka 8N1
}

// Wyslanie pojedynczego znaku (czeka az rejestr nadawczy bedzie wolny)
void sendCharUart(uint8_t charToSend) {
  while (!(UCSR0A & (1 << UDRE0)));
  UDR0 = charToSend;
}

// Odbior pojedynczego znaku; przy braku danych ustawia rxOk=0 i zwraca 0
uint8_t receiveCharUart(void) {
  uint32_t i = 0;
  while (!(UCSR0A & (1 << RXC0))) {
    if (++i > UART_RX_TIMEOUT_LOOPS) {
      rxOk = 0;
      return 0;
    }
  }
  return UDR0;
}

// Wyslanie lancucha znakow z RAM
void sendStringUart(const char *stringToSend) {
  while (*stringToSend) {
    sendCharUart(*stringToSend);
    stringToSend++;
  }
}

// Wyslanie lancucha znakow z pamieci FLASH (PROGMEM)
void sendStringPgm(const char *stringToSend) {
  char c;
  while ((c = pgm_read_byte(stringToSend++)) != 0x00) {
    sendCharUart(c);
  }
}

#endif // KMA_UART_H
