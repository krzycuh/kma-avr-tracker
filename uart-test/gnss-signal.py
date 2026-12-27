#!/usr/bin/env python3
"""
Podglad sily sygnalu GNSS z SIM7000E w czasie rzeczywistym - do szukania najlepszego
polozenia anteny. Co sekunde wypisuje jedna linie:

    12:31:05  sat z sygnalem: 9 (>=30: 5)  max 38  top4 35.2  ########################  FIX

  sat z sygnalem - ile satelitow odbiornik faktycznie slyszy (GPS + GLONASS + Galileo + BeiDou)
  >=30           - ile z nich ma poziom wystarczajacy do pewnego wyliczenia pozycji
  max / top4     - najsilniejszy satelita i srednia z czterech najsilniejszych [dB-Hz]
  pasek          - top4 graficznie; FIX / brak fixu - czy odbiornik ma pozycje

Dobry sygnal nie daje fixu od razu: odbiornik musi najpierw odebrac od co najmniej
czterech satelitow ich dane orbit, co przy nieprzerwanym sygnale trwa 30-60 s.

Orientacyjnie: top4 ponizej 25 = fixu nie bedzie, 25-30 = moze po dlugim czasie,
powyzej 30 = dobrze, powyzej 38 = bardzo dobrze (otwarte niebo).

Uruchomienie na RPi z HAT-em po USB (Ctrl+C konczy i wylacza strumien NMEA):

    python3 gnss-signal.py                 # domyslnie /dev/ttyUSB2
    python3 gnss-signal.py --port /dev/ttyUSB3

Skrypt wlacza odbiornik (AT+CGNSPWR=1) i strumien NMEA na porcie AT (AT+CGNSTST=1).
Wspolrzednych nie wypisuje. W tym czasie nie uzywaj modem-at.py na tym samym porcie.
"""

import argparse
import sys
import time

import serial

CONSTELLATIONS = {"GP": "GPS", "GL": "GLONASS", "GA": "Galileo", "BD": "BeiDou", "GB": "BeiDou"}


def open_port(port, baud, timeout):
    try:
        return serial.Serial(port=port, baudrate=baud, timeout=timeout)
    except BrokenPipeError:
        # port AT SIM7000 (ttyUSB2) odrzuca ustawianie linii DTR/RTS przy otwarciu
        return serial.Serial(port=port, baudrate=baud, timeout=timeout, dsrdtr=True, rtscts=True)


def checksum_ok(sentence):
    """Zdanie NMEA: $<tresc>*<XOR tresci jako 2 cyfry hex>."""
    if not sentence.startswith("$") or "*" not in sentence:
        return False
    body, _, given = sentence[1:].partition("*")
    value = 0
    for ch in body:
        value ^= ord(ch)
    try:
        return value == int(given[:2], 16)
    except ValueError:
        return False


class SignalState:
    def __init__(self):
        self.levels = {}        # konstelacja -> lista poziomow z ostatniego pelnego zestawu GSV
        self.partial = {}       # konstelacja -> poziomy zbierane z biezacego zestawu
        self.has_fix = False

    def feed(self, sentence):
        fields = sentence[1:].partition("*")[0].split(",")
        talker, kind = fields[0][:2], fields[0][2:]
        if kind == "GSV" and len(fields) >= 4:
            if fields[2] == "1":
                self.partial[talker] = []
            # po naglowku (3 pola) ida czworki: numer satelity, elewacja, azymut, poziom
            for i in range(4, len(fields), 4):
                snr = fields[i + 3] if i + 3 < len(fields) else ""
                if snr.isdigit() and int(snr) > 0:
                    self.partial.setdefault(talker, []).append(int(snr))
            if fields[1] == fields[2]:              # ostatnie zdanie zestawu
                self.levels[talker] = self.partial.pop(talker, [])
        elif kind == "GGA" and len(fields) > 6:
            self.has_fix = fields[6] not in ("", "0")

    def line(self):
        levels = sorted((s for group in self.levels.values() for s in group), reverse=True)
        stamp = time.strftime("%H:%M:%S")
        fix = "FIX" if self.has_fix else "brak fixu"
        if not levels:
            return f"{stamp}  sat z sygnalem: 0  -- brak sygnalu (antena podlaczona?)  {fix}"
        top = levels[:4]
        top4 = sum(top) / len(top)
        good = sum(1 for s in levels if s >= 30)
        if not self.has_fix and good >= 4:
            # dobry sygnal to dopiero warunek: odbiornik musi jeszcze odebrac od kazdego
            # satelity dane orbity (nadawane w 30-sekundowym cyklu), zanim policzy pozycje
            fix = "brak fixu (sygnal OK - czekaj 30-60 s bez ruszania)"
        bar = "#" * int(round(top4 * 0.7))
        return (f"{stamp}  sat z sygnalem: {len(levels):2d} (>=30: {good:2d})  "
                f"max {levels[0]:2d}  top4 {top4:4.1f}  {bar:<30} {fix}")


def send(ser, cmd):
    ser.write(cmd.encode() + b"\r\n")
    time.sleep(0.3)


def main():
    parser = argparse.ArgumentParser(description="Sila sygnalu GNSS z SIM7000E co sekunde")
    parser.add_argument("--port", default="/dev/ttyUSB2")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--seconds", type=int, default=0, help="zakoncz po N sekundach (0 = do Ctrl+C)")
    args = parser.parse_args()

    try:
        ser = open_port(args.port, args.baud, 0.2)
    except (serial.SerialException, OSError) as e:
        sys.exit(f"Nie moge otworzyc {args.port}: {e}")

    state = SignalState()
    buf = b""
    print(f"[gnss] {args.port}: sila sygnalu co 1 s, Ctrl+C konczy", flush=True)
    try:
        send(ser, "AT+CGNSPWR=1")
        send(ser, "AT+CGNSTST=1")
        started = time.time()
        next_print = started + 2
        while not args.seconds or time.time() - started < args.seconds:
            buf += ser.read(512)
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                sentence = raw.decode(errors="replace").strip()
                if checksum_ok(sentence):
                    state.feed(sentence)
            if time.time() >= next_print:
                print(state.line(), flush=True)
                next_print += 1
    except KeyboardInterrupt:
        print()
    finally:
        send(ser, "AT+CGNSTST=0")     # bez tego NMEA zalewaloby port AT przy kolejnych komendach
        ser.close()
        print("[gnss] strumien NMEA wylaczony", flush=True)


if __name__ == "__main__":
    main()
