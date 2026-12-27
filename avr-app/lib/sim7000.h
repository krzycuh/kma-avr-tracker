/* ---------------------------------------------------------------------------------------------
 * lib/sim7000.h - sterownik modulu SIM7000E (Waveshare NB-IoT/LTE/GPRS/GPS HAT)
 *
 * Reuzywalny w innych projektach z SIM7000. Wymaga wczesniejszego
 * #include "lib/uart.h", "lib/delay.h", "lib/at.h".
 *
 * Przed #include trzeba zdefiniowac:
 *   SIM_PIN            - kod PIN karty SIM (uzyty tylko gdy karta go wymaga), np. "1111"
 *   APN                - APN operatora, np. "internet"
 * a dla sim7000HttpGet() dodatkowo:
 *   API_SERVER         - bazowy adres serwera, np. "http://example.com:8080"
 *   API_PATH           - sciezka endpointu, np. "/api/location"
 *   API_TOKEN          - token autoryzacyjny
 * Opcjonalnie:
 *   SIM7000_PWR_BIT    - bit portu D sterujacy pinem PWR HAT-a (domyslnie PD4)
 *   GNSS_FIX_TIMEOUT_SEC - ile sekund czekac na fix GNSS (domyslnie 180)
 *   SIM7000_ATTACH_RETRY_SEC - odstep miedzy pytaniami o attach (domyslnie 15)
 *   SIM7000_ATTACH_MAX_TRIES - po ilu nieudanych probach tryb samolotowy (domyslnie 20)
 *   SIM7000_FLIGHT_MIN       - ile minut w trybie samolotowym (domyslnie 30)
 *
 * Funkcje:
 *   sim7000TogglePower()  - impuls na pin PWR (wlacza/wylacza modul)
 *   sim7000CheckAt()      - czekaj na OK, w razie ciszy wlacz modul pinem PWR; echo off
 *   sim7000CheckPin()     - obsluga PIN karty SIM
 *   sim7000CheckAttach()  - czekaj na attach do sieci (z backoffem samolotowym 30 min)
 *   sim7000GetGnssFix()   - pozycja z GNSS do buforow latitude/longtitude (1 = jest fix)
 *   sim7000HttpGet()      - raport HTTP GET: API_PATH?token=...&lat=...&lon=... (1 = HTTP 200)
 * --------------------------------------------------------------------------------------------- */
#ifndef KMA_SIM7000_H
#define KMA_SIM7000_H

#ifndef SIM7000_PWR_BIT
#define SIM7000_PWR_BIT PD4
#endif

#ifndef GNSS_FIX_TIMEOUT_SEC
#define GNSS_FIX_TIMEOUT_SEC 180
#endif

#ifndef SIM7000_ATTACH_RETRY_SEC
#define SIM7000_ATTACH_RETRY_SEC 15
#endif

#ifndef SIM7000_ATTACH_MAX_TRIES
#define SIM7000_ATTACH_MAX_TRIES 20
#endif

#ifndef SIM7000_FLIGHT_MIN
#define SIM7000_FLIGHT_MIN 30
#endif

// ---------------------------------------------------------------------------------------------
// Komendy AT i wzorce odpowiedzi SIM7000E - w pamieci FLASH (PROGMEM)
// ---------------------------------------------------------------------------------------------
const char AT[] PROGMEM       = "AT\r\n";
const char ISOK[] PROGMEM     = "OK";
const char ECHO_OFF[] PROGMEM = "ATE0\r\n";

// Utrwalenie predkosci 9600 bps (modul po starcie robi autodetekcje)
const char SET9600[] PROGMEM  = "AT+IPR=9600\r\n";
const char SAVECNF[] PROGMEM  = "AT&W\r\n";

// Karta SIM
const char SHOW_PIN[] PROGMEM            = "AT+CPIN?\r\n";
const char ISCPIN[] PROGMEM              = "+CPIN:";
const char PIN_IS_READY[] PROGMEM        = "+CPIN: READY";
const char PIN_MUST_BE_ENTERED[] PROGMEM = "+CPIN: SIM PIN";
const char ENTER_PIN[] PROGMEM           = "AT+CPIN=\"" SIM_PIN "\"\r\n";

// Wybor technologii radiowej: auto GSM/LTE + Cat-M i NB-IoT
const char SET_NETMODE[] PROGMEM = "AT+CNMP=2\r\n";   // 2 = automatycznie (LTE i GSM)
const char SET_IOTMODE[] PROGMEM = "AT+CMNB=3\r\n";   // 3 = Cat-M i NB-IoT

// Rejestracja/attach do sieci pakietowej (dziala i dla LTE-M, i dla 2G)
const char SHOW_ATTACH[] PROGMEM = "AT+CGATT?\r\n";
const char ISCGATT[] PROGMEM     = "+CGATT:";
const char ISATTACHED[] PROGMEM  = "+CGATT: 1";

// Tryb samolotowy - oszczedzanie baterii gdy brak zasiegu
const char FLIGHT_ON[] PROGMEM  = "AT+CFUN=4\r\n";
const char FLIGHT_OFF[] PROGMEM = "AT+CFUN=1\r\n";

// GNSS (prawdziwy GPS wbudowany w SIM7000E)
const char GNSS_ON[] PROGMEM   = "AT+CGNSPWR=1\r\n";
const char GNSS_INFO[] PROGMEM = "AT+CGNSINF\r\n";
const char ISGNSINF[] PROGMEM  = "+CGNSINF:";

// Polaczenie danych warstwy aplikacyjnej (odpowiednik SAPBR z SIM800L)
const char NET_ON[] PROGMEM    = "AT+CNACT=1,\"" APN "\"\r\n";
const char NET_OFF[] PROGMEM   = "AT+CNACT=0\r\n";
const char ISPDPACT[] PROGMEM  = "+APP PDP: ACTIVE";

#ifdef API_SERVER
// Klient HTTP SIM7000E (aplikacja "SH")
const char SHCONF_URL[] PROGMEM  = "AT+SHCONF=\"URL\",\"" API_SERVER "\"\r\n";
const char SHCONF_BL[] PROGMEM   = "AT+SHCONF=\"BODYLEN\",1024\r\n";
const char SHCONF_HL[] PROGMEM   = "AT+SHCONF=\"HEADERLEN\",350\r\n";
const char SHCONN[] PROGMEM      = "AT+SHCONN\r\n";
const char SHSTATE[] PROGMEM     = "AT+SHSTATE?\r\n";
const char ISCONNECTED[] PROGMEM = "+SHSTATE: 1";
// poczatek komendy GET - dalej doklejane sa wspolrzedne z buforow
const char SHREQ_START[] PROGMEM = "AT+SHREQ=\"" API_PATH "?token=" API_TOKEN "&lat=";
const char SHREQ_LON[] PROGMEM   = "&lon=";
const char SHREQ_END[] PROGMEM   = "\",1\r\n";        // 1 = metoda GET
const char ISSHREQ[] PROGMEM     = "+SHREQ:";
const char ISHTTP200[] PROGMEM   = "+SHREQ: \"GET\",200";
const char SHDISC[] PROGMEM      = "AT+SHDISC\r\n";
#endif

// Bufory na wspolrzedne z GNSS
static char latitude[12];
static char longtitude[12];

// ---------------------------------------------------------------------------------------------
// Zarzadzanie zasilaniem modulu przez pin PWR HAT-a
// Impuls WYSOKI ~2s przelacza zasilanie modulu (wlacza wylaczony / wylacza wlaczony)
// ---------------------------------------------------------------------------------------------
void sim7000TogglePower(void) {
  PORTD |= (1 << SIM7000_PWR_BIT);
  delaySec(2);
  PORTD &= ~(1 << SIM7000_PWR_BIT);
  delaySec(15);   // czas na start modulu
}

// Czekaj az modul odpowie OK na AT; jesli dlugo milczy - sprobuj wlaczyc go pinem PWR
uint8_t sim7000CheckAt(void) {
  uint8_t silent = 0;
  while (1) {
    sendStringPgm(AT);
    if (waitFor_P(ISOK, sizeof(ISOK), 1)) break;
    silent++;
    if (silent >= 4) {       // ~20s ciszy: modul pewnie wylaczony - impuls PWRKEY
      sim7000TogglePower();
      silent = 0;
    }
  }
  delaySec(1);
  sendStringPgm(ECHO_OFF);   // wylacz echo komend - upraszcza parsowanie odpowiedzi
  delaySec(1);
  return 1;
}

// Sprawdz status PIN karty SIM, w razie potrzeby podaj kod PIN
uint8_t sim7000CheckPin(void) {
  while (1) {
    sendStringPgm(SHOW_PIN);
    // waitFor_P a nie readLine(): pierwsza linia bywa resztka nieodebranej odpowiedzi
    // na poprzednia komende (np. echo ATE0), wlasciwa linia +CPIN: przychodzi po niej
    if (waitFor_P(ISCPIN, sizeof(ISCPIN), 1)) {
      if (responseContains_P(PIN_IS_READY, sizeof(PIN_IS_READY))) return 1;
      if (responseContains_P(PIN_MUST_BE_ENTERED, sizeof(PIN_MUST_BE_ENTERED))) {
        sendStringPgm(ENTER_PIN);
        delaySec(5);
      }
    }
    delaySec(2);
  }
}

// Czekaj na attach do sieci pakietowej; po ~5 minutach bez sieci: tryb samolotowy
// i sen na 30 minut (nie drenuj baterii np. w podziemnym garazu)
uint8_t sim7000CheckAttach(void) {
  uint8_t attempts = 0, m;
  while (1) {
    sendStringPgm(SHOW_ATTACH);
    if (waitFor_P(ISCGATT, sizeof(ISCGATT), 1)) {   // pomin ewentualne resztki/URC przed +CGATT:
      if (responseContains_P(ISATTACHED, sizeof(ISATTACHED))) return 1;
    }
    delaySec(SIM7000_ATTACH_RETRY_SEC);
    attempts++;
    if (attempts >= SIM7000_ATTACH_MAX_TRIES) {
      sendStringPgm(FLIGHT_ON);
      for (m = 0; m < SIM7000_FLIGHT_MIN; m++) {
        delaySec(60);
      }
      sendStringPgm(FLIGHT_OFF);
      delaySec(10);
      attempts = 0;
    }
  }
}

// ---------------------------------------------------------------------------------------------
// Parsowanie linii +CGNSINF: <run>,<fix>,<utc>,<szerokosc>,<dlugosc>,<wysokosc>,...
// (uwaga: kolejnosc szerokosc-dlugosc, odwrotnie niz w CIPGSMLOC z SIM800L)
// Zwraca 1 i wypelnia latitude/longtitude tylko gdy jest fix.
// ---------------------------------------------------------------------------------------------
uint8_t sim7000ParseGnsInf(void) {
  char *p = strchr(response, ':');
  uint8_t field = 0;    // 0=run, 1=fix, 2=utc, 3=szerokosc, 4=dlugosc
  uint8_t pos = 0;
  uint8_t fix = 0;

  if (p == 0) return 0;
  p++;
  while (*p == ' ') p++;

  latitude[0] = '\0';
  longtitude[0] = '\0';

  for (; *p; p++) {
    if (*p == ',') {
      if (field == 3) latitude[pos] = '\0';
      if (field == 4) { longtitude[pos] = '\0'; break; }   // mamy wszystko
      field++;
      pos = 0;
      continue;
    }
    if (field == 1 && *p == '1') fix = 1;
    if (field == 3 && pos < sizeof(latitude) - 1)   latitude[pos++] = *p;
    if (field == 4 && pos < sizeof(longtitude) - 1) longtitude[pos++] = *p;
  }

  return (fix && latitude[0] != '\0' && longtitude[0] != '\0');
}

// Pobranie pozycji z GNSS: odpytuj AT+CGNSINF co 5s az bedzie fix
uint8_t sim7000GetGnssFix(void) {
  uint8_t tries = GNSS_FIX_TIMEOUT_SEC / 5;
  while (tries > 0) {
    sendStringPgm(GNSS_INFO);
    if (waitFor_P(ISGNSINF, sizeof(ISGNSINF), 1)) {
      if (sim7000ParseGnsInf()) return 1;   // jest fix - wspolrzedne w buforach
    }
    delaySec(5);
    tries--;
  }
  return 0;   // brak fixu w tym cyklu (np. auto w garazu podziemnym)
}

#ifdef API_SERVER
// Wyslanie raportu HTTP GET klientem "SH" modulu. Zwraca 1 gdy serwer odpowiedzial 200.
uint8_t sim7000HttpGet(void) {
  uint8_t ok = 0;

  // aktywuj polaczenie danych i czekaj na potwierdzenie PDP
  sendStringPgm(NET_ON);
  if (waitFor_P(ISPDPACT, sizeof(ISPDPACT), 4) == 0) {
    sendStringPgm(NET_OFF);
    delaySec(2);
    return 0;
  }
  delaySec(1);

  // konfiguracja klienta HTTP i polaczenie z serwerem
  sendStringPgm(SHCONF_URL);
  delaySec(1);
  sendStringPgm(SHCONF_BL);
  delaySec(1);
  sendStringPgm(SHCONF_HL);
  delaySec(1);
  // Nawiazanie polaczenia TCP: zwykle ~1 s, ale po restarcie modemu albo przy slabym zasiegu
  // bywa dluzej. Czekamy na wynik komendy (do ~30 s) zamiast odliczac stale 5 s - wczesniej
  // pytanie o stan potrafilo pasc, zanim polaczenie bylo gotowe, i caly raport przepadal.
  sendStringPgm(SHCONN);
  waitFor_P(ISOK, sizeof(ISOK), 6);
  sendStringPgm(SHSTATE);
  if (waitFor_P(ISCONNECTED, sizeof(ISCONNECTED), 2)) {
    // GET API_PATH?token=...&lat=<szer>&lon=<dlug>
    sendStringPgm(SHREQ_START);
    sendStringUart(latitude);
    sendStringPgm(SHREQ_LON);
    sendStringUart(longtitude);
    sendStringPgm(SHREQ_END);
    // czekaj na URC +SHREQ: "GET",<kod>,<dlugosc> - do ~40s; kazdy kod HTTP konczy
    // czekanie (przy bledzie serwera nie ma po co trzymac polaczenia), sukces to tylko 200
    if (waitFor_P(ISSHREQ, sizeof(ISSHREQ), 8)) {
      ok = responseContains_P(ISHTTP200, sizeof(ISHTTP200));
    }
    sendStringPgm(SHDISC);     // rozlacz klienta HTTP
    delaySec(1);
  }

  // dezaktywuj polaczenie danych
  sendStringPgm(NET_OFF);
  delaySec(2);
  return ok;
}
#endif // API_SERVER

#endif // KMA_SIM7000_H
