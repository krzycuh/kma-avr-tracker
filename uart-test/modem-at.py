#!/usr/bin/env python3
"""
Wysyla komendy AT do prawdziwego modemu (SIM7000E HAT po USB) i wypisuje odpowiedzi -
do fazy F4: przejscie "recznie" dialogu, ktory potem wykona firmware.

    python3 modem-at.py AT ATI 'AT+CPIN?'                 # kilka komend po kolei
    python3 modem-at.py --wait 3 'AT+CNACT=1,"internet"'  # po OK zbieraj URC jeszcze 3 s
    python3 modem-at.py --until '+SHREQ:' --timeout 60 'AT+SHREQ="{PATH}?token={TOKEN}&lat=1&lon=2",1'

Port: domyslnie szuka sam wsrod /dev/ttyUSB* (zaczyna od ttyUSB2 - portu AT modulu,
jedynego, na ktory przychodza komunikaty URC; probuje 115200 i 9600 bps).
Wymus: --port /dev/ttyUSB2 --baud 115200.

Sekrety: {SERVER}, {PATH} i {TOKEN} w komendach sa podstawiane z pliku --env
(domyslnie ~/avr-projects/tracker.env, linie KLUCZ=wartosc: API_SERVER, API_PATH,
API_TOKEN). Token jest maskowany na ekranie - takze w echu modemu.
"""

import argparse
import glob
import os
import sys
import time

import serial

FINAL = ("OK", "ERROR", "+CME ERROR", "+CMS ERROR", "NO CARRIER")


def load_env(path):
    values = {}
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    values[key.strip()] = value.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return values


def open_port(port, baud, timeout):
    try:
        return serial.Serial(port=port, baudrate=baud, timeout=timeout)
    except BrokenPipeError:
        # Port AT SIM7000 (ttyUSB2) odrzuca ustawianie linii DTR/RTS przy otwarciu.
        # Z dsrdtr/rtscts pyserial tych linii nie rusza i port dziala normalnie.
        return serial.Serial(port=port, baudrate=baud, timeout=timeout, dsrdtr=True, rtscts=True)


class Modem:
    def __init__(self, port, baud, secrets):
        self.ser = open_port(port, baud, 0.2)
        self.secrets = [s for s in secrets if s]
        self.start = time.time()
        self.buf = b""   # bajty odebrane, ale jeszcze nie wypisane (URC tuz za "OK")

    def mask(self, text):
        for secret in self.secrets:
            text = text.replace(secret, "<TOKEN>")
        return text

    def show(self, direction, text):
        print(f"{time.time() - self.start:7.1f}s {direction} {self.mask(text)}", flush=True)

    def read_lines(self, deadline, stop):
        """Czytaj linie do `deadline`; przerwij, gdy stop(linia) zwroci True."""
        while True:
            while b"\n" in self.buf:
                raw, self.buf = self.buf.split(b"\n", 1)
                line = raw.decode(errors="replace").strip()
                if not line:
                    continue
                self.show("<-", line)
                if stop(line):
                    return line
            if time.time() >= deadline:
                break
            self.buf += self.ser.read(256)
        rest = self.buf.decode(errors="replace").strip()
        self.buf = b""
        if rest:
            self.show("<-", rest + "   (bez konca linii)")
        return None

    def command(self, cmd, timeout, wait, until):
        self.ser.reset_input_buffer()
        self.buf = b""
        self.show("->", cmd)
        self.ser.write(cmd.encode() + b"\r\n")
        final = self.read_lines(time.time() + timeout, lambda l: l.startswith(FINAL))
        if final is None:
            self.show("!!", f"brak odpowiedzi koncowej przez {timeout:g} s")
            return False
        if until and final.startswith("OK"):
            if self.read_lines(time.time() + timeout, lambda l: until in l) is None:
                self.show("!!", f"nie doczekalem sie '{until}' przez {timeout:g} s")
                return False
        if wait:
            self.read_lines(time.time() + wait, lambda l: False)
        return final.startswith("OK")


def answers_at(port, baud):
    try:
        with open_port(port, baud, 0.3) as ser:
            for _ in range(2):          # dwie proby: pierwsze AT ustawia autobaud modulu
                ser.reset_input_buffer()
                ser.write(b"AT\r\n")
                time.sleep(0.4)
                if b"OK" in ser.read(64):
                    return True
    except (serial.SerialException, OSError):
        pass
    return False


def find_port(preferred_baud):
    bauds = [preferred_baud] + [b for b in (115200, 9600) if b != preferred_baud]
    # SIM7000 po USB wystawia 5 portow; komendy przyjmuja ttyUSB2 (port AT) i ttyUSB3
    # (port modemu), ale komunikaty URC (+APP PDP:, +SHREQ:) przychodza tylko na ttyUSB2
    ports = sorted(glob.glob("/dev/ttyUSB*"), key=lambda p: (not p.endswith("USB2"), p))
    for port in ports:
        for baud in bauds:
            if answers_at(port, baud):
                return port, baud
    return None, None


def main():
    parser = argparse.ArgumentParser(description="Komendy AT do modemu z maskowaniem tokenu")
    parser.add_argument("commands", nargs="*", help="komendy AT (bez CR/LF)")
    parser.add_argument("--port", help="port szeregowy (domyslnie: autodetekcja /dev/ttyUSB*)")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--timeout", type=float, default=10, help="czas na odpowiedz koncowa [s]")
    parser.add_argument("--wait", type=float, default=0, help="po odpowiedzi zbieraj URC jeszcze N s")
    parser.add_argument("--until", help="po OK czekaj (do --timeout) na linie zawierajaca ten tekst")
    parser.add_argument("--env", default="~/avr-projects/tracker.env")
    args = parser.parse_args()

    env = load_env(args.env)
    port, baud = args.port, args.baud
    if not port:
        port, baud = find_port(args.baud)
        if not port:
            sys.exit("Zaden /dev/ttyUSB* nie odpowiada na AT (modul wlaczony? PWRKEY, dioda NET)")
    print(f"[modem] {port} @ {baud} bps", flush=True)

    modem = Modem(port, baud, [env.get("API_TOKEN", "")])
    ok = True
    for template in args.commands:
        cmd = template
        for key, placeholder in (("API_SERVER", "{SERVER}"), ("API_PATH", "{PATH}"), ("API_TOKEN", "{TOKEN}")):
            if placeholder in cmd:
                if not env.get(key):
                    sys.exit(f"Brak {key} w {args.env} (potrzebne dla {placeholder})")
                cmd = cmd.replace(placeholder, env[key])
        ok = modem.command(cmd, args.timeout, args.wait, args.until) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
