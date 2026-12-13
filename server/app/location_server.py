#!/usr/bin/env python3
"""
Serwer REST trackera: odbiera raporty pozycji z firmware'u (avr-app/gps-tracker.c),
zapisuje je do pliku CSV i pokazuje na mapie.

Endpointy:
    GET /api/location?token=<API_TOKEN>&lat=<szer>&lon=<dlug>
        Raport z urzadzenia. 200 "OK" = zapisano (na te odpowiedz czeka firmware:
        +SHREQ: "GET",200), 403 = zly token, 400 = zle wspolrzedne.
        Token pozwala WYLACZNIE dopisac pozycje - niczego nie odczytuje.
    GET /api/positions?limit=N     ostatnie pozycje jako JSON   (Basic auth)
    GET /  oraz  /app.js           mapa z trasa                 (Basic auth)
    GET /health                    healthcheck kontenera

Konfiguracja przez zmienne srodowiskowe:
    API_TOKEN      token urzadzenia (wymagany, ten sam co API_TOKEN w gps-tracker.c)
    VIEW_USER      login do podgladu (domyslnie "tracker")
    VIEW_PASSWORD  haslo do podgladu; puste = podglad wylaczony (404)
    DATA_DIR       katalog na positions.csv (domyslnie ./data)
    PORT           port nasluchu (domyslnie 8080)

Tylko standardowa biblioteka Pythona. Lokalnie:
    API_TOKEN=$(openssl rand -hex 16) VIEW_PASSWORD=test python3 server/app/location_server.py
"""

import base64
import hmac
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
CSV_NAME = "positions.csv"

# Wspolrzedne w zapisie dziesietnym, tak jak podaje je AT+CGNSINF (np. 52.237049).
# Scisly wzorzec = do CSV nie trafi nic poza liczba.
COORD_RE = re.compile(r"-?\d{1,3}(\.\d{1,8})?")

DEFAULT_LIMIT = 500
MAX_LIMIT = 5000

PLACEHOLDER_TOKENS = {"", "twoj-tajny-token", "change-me"}


class Config:
    def __init__(self, api_token, data_dir, view_user="tracker", view_password=""):
        if api_token in PLACEHOLDER_TOKENS:
            raise ValueError("API_TOKEN nie jest ustawiony (wygeneruj: openssl rand -hex 16)")
        self.api_token = api_token
        self.view_user = view_user
        self.view_password = view_password
        self.data_dir = Path(data_dir)
        self.csv_path = self.data_dir / CSV_NAME
        self.write_lock = threading.Lock()


def same(a, b):
    """Porownanie w stalym czasie (nie zdradza, ile znaków tokenu sie zgadza)."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def valid_coord(text, limit):
    if not COORD_RE.fullmatch(text):   # fullmatch: "$" przepuscilby koncowy znak nowej linii
        return False
    return -limit <= float(text) <= limit


def read_positions(csv_path, limit):
    """Ostatnie `limit` pozycji z CSV, od najstarszej do najnowszej."""
    try:
        lines = csv_path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    positions = []
    for line in lines[-limit:]:
        parts = line.split(";")
        if len(parts) != 3:
            continue
        try:
            positions.append({"t": parts[0], "lat": float(parts[1]), "lon": float(parts[2])})
        except ValueError:
            continue
    return positions


class TrackerHandler(BaseHTTPRequestHandler):
    server_version = "kma-tracker"
    sys_version = ""
    timeout = 15   # nie trzymaj watku na polaczeniu, ktore nic nie wysyla

    # ------------------------------------------------------------------ routing
    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        path = parsed.path

        if path == "/health":
            self.reply(200, b"healthy\n")
        elif path == "/api/location":
            self.handle_report(params)
        elif path in ("/", "/index.html"):
            if self.viewer_allowed():
                self.reply(200, (STATIC_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path == "/app.js":
            if self.viewer_allowed():
                self.reply(200, (STATIC_DIR / "app.js").read_bytes(), "text/javascript; charset=utf-8")
        elif path == "/api/positions":
            if self.viewer_allowed():
                self.handle_positions(params)
        else:
            self.reply(404, b"NOT FOUND")

    # ------------------------------------------------------------------ raport z urzadzenia
    def handle_report(self, params):
        cfg = self.server.config
        token = params.get("token", [""])[0]
        if not same(token, cfg.api_token):
            self.log("ODRZUCONO raport: zly token")
            self.reply(403, b"FORBIDDEN")
            return

        lat = params.get("lat", [""])[0]
        lon = params.get("lon", [""])[0]
        if not (valid_coord(lat, 90) and valid_coord(lon, 180)):
            self.log("ODRZUCONO raport: zle wspolrzedne")
            self.reply(400, b"BAD REQUEST")
            return

        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with cfg.write_lock:
            with open(cfg.csv_path, "a", encoding="utf-8") as f:
                f.write(f"{stamp};{lat};{lon}\n")
        self.log(f"pozycja {lat},{lon}")
        self.reply(200, b"OK")

    # ------------------------------------------------------------------ podglad
    def viewer_allowed(self):
        """Podglad pozycji: tylko po HTTPS (gdy stoimy za proxy) i z haslem."""
        cfg = self.server.config
        if not cfg.view_password:
            self.reply(404, b"NOT FOUND")
            return False

        # Za terminatorem TLS (Cloudflare, nginx) haslo nie moze isc otwartym HTTP.
        # Brak naglowka = polaczenie bezposrednie (lokalne testy) - przepuszczamy.
        if self.headers.get("X-Forwarded-Proto", "").lower() == "http":
            host = self.headers.get("Host", "")
            self.send_response(301)
            self.send_header("Location", f"https://{host}{self.path}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False

        header = self.headers.get("Authorization", "")
        if header.startswith("Basic "):
            try:
                user, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
            except (ValueError, UnicodeDecodeError):
                user, password = "", ""
            # oba porownania zawsze sie wykonuja (bez skracania przy zlym loginie)
            user_ok = same(user, cfg.view_user)
            password_ok = same(password, cfg.view_password)
            if user_ok and password_ok:
                return True
            self.log("ODRZUCONO podglad: zly login lub haslo")

        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="kma-tracker", charset="UTF-8"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def handle_positions(self, params):
        try:
            limit = int(params.get("limit", [str(DEFAULT_LIMIT)])[0])
        except ValueError:
            limit = DEFAULT_LIMIT
        limit = max(1, min(limit, MAX_LIMIT))
        body = json.dumps(read_positions(self.server.config.csv_path, limit)).encode("utf-8")
        self.reply(200, body, "application/json")

    # ------------------------------------------------------------------ pomocnicze
    def reply(self, code, body, content_type="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if content_type.startswith("text/html"):
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' https://unpkg.com; "
                "style-src 'self' 'unsafe-inline' https://unpkg.com; "
                "img-src 'self' data: https://unpkg.com https://*.tile.openstreetmap.org; "
                "connect-src 'self'",
            )
        self.end_headers()
        self.wfile.write(body)

    def client_ip(self):
        return (self.headers.get("CF-Connecting-IP")
                or self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
                or self.client_address[0])

    def log(self, message):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[srv] {stamp} {self.client_ip()} {message}", flush=True)

    def log_message(self, format, *args):
        pass  # domyslny log zawiera caly URL, czyli token - logujemy sami, bez niego


def make_server(config, port, host="0.0.0.0"):
    config.data_dir.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), TrackerHandler)
    server.daemon_threads = True
    server.config = config
    return server


def main():
    try:
        config = Config(
            api_token=os.environ.get("API_TOKEN", ""),
            data_dir=os.environ.get("DATA_DIR", "data"),
            view_user=os.environ.get("VIEW_USER", "tracker"),
            view_password=os.environ.get("VIEW_PASSWORD", ""),
        )
    except ValueError as e:
        sys.exit(f"[srv] BLAD: {e}")
    port = int(os.environ.get("PORT", "8080"))
    server = make_server(config, port)
    viewer = "wlaczony" if config.view_password else "WYLACZONY (brak VIEW_PASSWORD)"
    print(f"[srv] kma-tracker {os.environ.get('APP_VERSION', 'dev')}: port {port}, "
          f"dane: {config.csv_path}, podglad: {viewer}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[srv] Koniec")


if __name__ == "__main__":
    main()
