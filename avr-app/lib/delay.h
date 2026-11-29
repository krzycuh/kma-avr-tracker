/* ---------------------------------------------------------------------------------------------
 * lib/delay.h - opoznienia sekundowe dla AVR @ 1 MHz
 *
 * delaySec() oparty o petle ASM (dokladny przy 1 MHz, nie zajmuje timerow,
 * nie zalezy od _delay_ms i jego limitow). Reuzywalny w innych projektach.
 * --------------------------------------------------------------------------------------------- */
#ifndef KMA_DELAY_H
#define KMA_DELAY_H

#include <stdint.h>

// Opoznienie w sekundach (max 255)
void delaySec(uint8_t seconds) {
  while (seconds > 0) {
    // 1 000 000 cykli = 1s przy 1MHz (kalkulator petli opozniajacych)
    // __asm__ zamiast asm: avr-build kompiluje z -std=c11 (scisle ISO C)
    __asm__ __volatile__ (
      "    ldi  r18, 6"   "\n"
      "    ldi  r19, 19"  "\n"
      "    ldi  r20, 174" "\n"
      "1:  dec  r20"      "\n"
      "    brne 1b"       "\n"
      "    dec  r19"      "\n"
      "    brne 1b"       "\n"
      "    dec  r18"      "\n"
      "    brne 1b"       "\n"
      ::: "r18", "r19", "r20"
    );
    seconds--;
  }
}

#endif // KMA_DELAY_H
