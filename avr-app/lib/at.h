/* ---------------------------------------------------------------------------------------------
 * lib/at.h - warstwa komend AT: czytanie linii odpowiedzi i szukanie wzorcow
 *
 * Reuzywalny z dowolnym modemem AT (SIM7000, SIM800, ESP z firmware AT, ...).
 * Wymaga wczesniejszego #include "lib/uart.h". Przed #include mozna nadpisac:
 *   AT_BUFFER_SIZE  - rozmiar bufora linii odpowiedzi (domyslnie 120 B;
 *                     linia +CGNSINF z SIM7000 ma ~95 znakow)
 *   AT_PATTERN_SIZE - max dlugosc wzorca kopiowanego z PROGMEM (domyslnie 24 B)
 * --------------------------------------------------------------------------------------------- */
#ifndef KMA_AT_H
#define KMA_AT_H

#include <string.h>
#include <avr/pgmspace.h>

#ifndef AT_BUFFER_SIZE
#define AT_BUFFER_SIZE 120
#endif

#ifndef AT_PATTERN_SIZE
#define AT_PATTERN_SIZE 24
#endif

static char response[AT_BUFFER_SIZE];   // ostatnia odebrana linia odpowiedzi
static uint8_t responsePos = 0;
static char buf[AT_PATTERN_SIZE];       // bufor na wzorce kopiowane z PROGMEM

// Szukanie podciagu 'sub' w buforze 'str' (odpowiednik strstr odporny na smieci w buforze)
uint8_t isInBuffer(char *str, char *sub) {
  uint8_t i, j = 0, k;
  for (i = 0; i < AT_BUFFER_SIZE; i++) {
    if (str[i] == sub[j]) {
      for (k = i, j = 0; str[k] && sub[j]; j++, k++)
        if (str[k] != sub[j]) break;
      if (j == strlen(sub)) return 1;
    }
  }
  return 0;
}

// Czy ostatnia odpowiedz zawiera wzorzec z PROGMEM?
uint8_t responseContains_P(const char *pattern, uint8_t patternSize) {
  memcpy_P(buf, pattern, patternSize);
  return isInBuffer(response, buf);
}

// Odczyt jednej niepustej linii z UART do 'response' (pomija puste CR/LF).
// Zwraca 0 gdy modem zamilkl (timeout ~5s z lib/uart.h).
uint8_t readLine(void) {
  uint8_t char1;
  responsePos = 0;
  rxOk = 1;
  while (1) {
    char1 = receiveCharUart();
    if (!rxOk) return 0;
    if (char1 != 0x0a && char1 != 0x0d) {
      if (responsePos < AT_BUFFER_SIZE - 1) {
        response[responsePos] = char1;
        responsePos++;
      }
    } else if (responsePos > 0) {
      response[responsePos] = '\0';
      return 1;
    }
  }
}

// Czytaj kolejne linie az ktoras bedzie zawierac wzorzec z PROGMEM.
// maxTimeouts ogranicza laczny czas czekania (kazdy timeout to ~5s ciszy na UART).
uint8_t waitFor_P(const char *pattern, uint8_t patternSize, uint8_t maxTimeouts) {
  uint8_t timeouts = 0;
  while (timeouts < maxTimeouts) {
    if (readLine()) {
      memcpy_P(buf, pattern, patternSize);
      if (isInBuffer(response, buf)) return 1;
    } else {
      timeouts++;
    }
  }
  return 0;
}

#endif // KMA_AT_H
