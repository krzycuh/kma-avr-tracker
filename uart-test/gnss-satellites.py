#!/usr/bin/env python3
"""
Jednorazowa lista wszystkich satelitow GNSS, ktore widzi SIM7000E: system, numer,
sila sygnalu, czy jest uzyty do wyliczenia pozycji, gdzie jest na niebie i nad jakim
miejscem na Ziemi akurat sie znajduje.

    python3 gnss-satellites.py                    # domyslnie /dev/ttyUSB2, zbiera dane ~4 s
    python3 gnss-satellites.py --lat 52.2 --lon 21.0   # gdy nie ma fixu: podaj swoje polozenie

Skad "miejsce na Ziemi": odbiornik podaje tylko kierunek do satelity (azymut i elewacje,
z dokladnoscia do 1 stopnia). Znajac polozenie odbiornika i wysokosc orbity danego systemu
da sie z tego policzyc punkt, nad ktorym satelita akurat jest. Wynik jest przyblizony (zwykle do
100-300 km, gorzej dla satelitow nisko nad horyzontem), a nazwa miejsca pochodzi z listy
wbudowanej w skrypt: najblizsze duze miasto albo akwen/region. Bez internetu i bez
dodatkowych bibliotek.

Polozenia odbiornika skrypt nie wypisuje. Nie uruchamiaj rownoczesnie z gnss-signal.py
ani modem-at.py na tym samym porcie.
"""

import argparse
import math
import sys
import time

import serial

EARTH_RADIUS_KM = 6371.0

# System -> (nazwa, promien orbity od srodka Ziemi w km)
SYSTEMS = {
    "GP": ("GPS", 26560.0),
    "GL": ("GLONASS", 25510.0),
    "GA": ("Galileo", 29600.0),
    "BD": ("BeiDou", 27906.0),   # orbita srednia; satelity geostacjonarne BeiDou sa wyzej
    "GB": ("BeiDou", 27906.0),
}

# (nazwa, kraj, szerokosc, dlugosc) - duze miasta i wyspy jako punkty odniesienia
CITIES = [
    # Europa
    ("Warszawa", "Polska", 52.2, 21.0), ("Berlin", "Niemcy", 52.5, 13.4),
    ("Paryż", "Francja", 48.9, 2.3), ("Londyn", "Wielka Brytania", 51.5, -0.1),
    ("Edynburg", "Wielka Brytania", 55.9, -3.2), ("Dublin", "Irlandia", 53.3, -6.3),
    ("Madryt", "Hiszpania", 40.4, -3.7), ("Barcelona", "Hiszpania", 41.4, 2.2),
    ("Lizbona", "Portugalia", 38.7, -9.1), ("Marsylia", "Francja", 43.3, 5.4),
    ("Rzym", "Włochy", 41.9, 12.5), ("Mediolan", "Włochy", 45.5, 9.2),
    ("Palermo", "Włochy", 38.1, 13.4), ("Valletta", "Malta", 35.9, 14.5),
    ("Ateny", "Grecja", 38.0, 23.7), ("Stambuł", "Turcja", 41.0, 29.0),
    ("Nikozja", "Cypr", 35.2, 33.4), ("Wiedeń", "Austria", 48.2, 16.4),
    ("Zurych", "Szwajcaria", 47.4, 8.5), ("Praga", "Czechy", 50.1, 14.4),
    ("Budapeszt", "Węgry", 47.5, 19.0), ("Belgrad", "Serbia", 44.8, 20.5),
    ("Bukareszt", "Rumunia", 44.4, 26.1), ("Sofia", "Bułgaria", 42.7, 23.3),
    ("Amsterdam", "Holandia", 52.4, 4.9), ("Bruksela", "Belgia", 50.8, 4.4),
    ("Kopenhaga", "Dania", 55.7, 12.6), ("Oslo", "Norwegia", 59.9, 10.8),
    ("Sztokholm", "Szwecja", 59.3, 18.1), ("Helsinki", "Finlandia", 60.2, 24.9),
    ("Tromsø", "Norwegia", 69.6, 19.0), ("Reykjavik", "Islandia", 64.1, -21.9),
    ("Tórshavn", "Wyspy Owcze", 62.0, -6.8), ("Longyearbyen", "Svalbard", 78.2, 15.6),
    ("Tallinn", "Estonia", 59.4, 24.8), ("Ryga", "Łotwa", 56.9, 24.1),
    ("Wilno", "Litwa", 54.7, 25.3), ("Mińsk", "Białoruś", 53.9, 27.6),
    ("Kijów", "Ukraina", 50.5, 30.5), ("Odessa", "Ukraina", 46.5, 30.7),
    ("Moskwa", "Rosja", 55.8, 37.6), ("Petersburg", "Rosja", 59.9, 30.3),
    ("Murmańsk", "Rosja", 69.0, 33.1), ("Archangielsk", "Rosja", 64.5, 40.5),
    ("Rostów nad Donem", "Rosja", 47.2, 39.7), ("Wołgograd", "Rosja", 48.7, 44.5),
    ("Kazań", "Rosja", 55.8, 49.1), ("Samara", "Rosja", 53.2, 50.1),
    ("Perm", "Rosja", 58.0, 56.2), ("Jekaterynburg", "Rosja", 56.8, 60.6),
    # Wyspy Atlantyku
    ("Ponta Delgada", "Azory", 37.7, -25.7), ("Funchal", "Madera", 32.7, -16.9),
    ("Las Palmas", "Wyspy Kanaryjskie", 28.1, -15.4), ("Praia", "Rep. Zielonego Przylądka", 14.9, -23.5),
    ("Nuuk", "Grenlandia", 64.2, -51.7), ("Hamilton", "Bermudy", 32.3, -64.8),
    ("Jamestown", "Wyspa Św. Heleny", -15.9, -5.7), ("Georgetown", "Wyspa Wniebowstąpienia", -7.9, -14.4),
    # Afryka
    ("Kair", "Egipt", 30.0, 31.2), ("Trypolis", "Libia", 32.9, 13.2),
    ("Tunis", "Tunezja", 36.8, 10.2), ("Algier", "Algieria", 36.8, 3.1),
    ("Tamanrasset", "Algieria (Sahara)", 22.8, 5.5), ("Casablanca", "Maroko", 33.6, -7.6),
    ("Nawakszut", "Mauretania", 18.1, -16.0), ("Dakar", "Senegal", 14.7, -17.5),
    ("Bamako", "Mali", 12.6, -8.0), ("Niamey", "Niger", 13.5, 2.1),
    ("Ndżamena", "Czad", 12.1, 15.0), ("Chartum", "Sudan", 15.6, 32.5),
    ("Addis Abeba", "Etiopia", 9.0, 38.7), ("Mogadiszu", "Somalia", 2.0, 45.3),
    ("Nairobi", "Kenia", -1.3, 36.8), ("Kampala", "Uganda", 0.3, 32.6),
    ("Lagos", "Nigeria", 6.5, 3.4), ("Akra", "Ghana", 5.6, -0.2),
    ("Abidżan", "Wybrzeże Kości Słoniowej", 5.3, -4.0), ("Duala", "Kamerun", 4.0, 9.7),
    ("Libreville", "Gabon", 0.4, 9.5), ("Kinszasa", "DR Konga", -4.3, 15.3),
    ("Luanda", "Angola", -8.8, 13.2), ("Dar es Salaam", "Tanzania", -6.8, 39.3),
    ("Lusaka", "Zambia", -15.4, 28.3), ("Harare", "Zimbabwe", -17.8, 31.0),
    ("Windhuk", "Namibia", -22.6, 17.1), ("Johannesburg", "RPA", -26.2, 28.0),
    ("Kapsztad", "RPA", -33.9, 18.4), ("Antananarywa", "Madagaskar", -18.9, 47.5),
    # Bliski Wschod i Azja
    ("Ankara", "Turcja", 39.9, 32.9), ("Tbilisi", "Gruzja", 41.7, 44.8),
    ("Baku", "Azerbejdżan", 40.4, 49.9), ("Damaszek", "Syria", 33.5, 36.3),
    ("Jerozolima", "Izrael", 31.8, 35.2), ("Bagdad", "Irak", 33.3, 44.4),
    ("Teheran", "Iran", 35.7, 51.4), ("Rijad", "Arabia Saudyjska", 24.7, 46.7),
    ("Dżudda", "Arabia Saudyjska", 21.5, 39.2), ("Sana", "Jemen", 15.4, 44.2),
    ("Maskat", "Oman", 23.6, 58.4), ("Dubaj", "ZEA", 25.2, 55.3),
    ("Aszchabad", "Turkmenistan", 37.9, 58.4), ("Taszkent", "Uzbekistan", 41.3, 69.2),
    ("Aktobe", "Kazachstan", 50.3, 57.2), ("Astana", "Kazachstan", 51.2, 71.4),
    ("Ałmaty", "Kazachstan", 43.2, 76.9), ("Kabul", "Afganistan", 34.5, 69.2),
    ("Karaczi", "Pakistan", 24.9, 67.0), ("Islamabad", "Pakistan", 33.7, 73.1),
    ("Delhi", "Indie", 28.6, 77.2), ("Mumbaj", "Indie", 19.1, 72.9),
    ("Kolkata", "Indie", 22.6, 88.4), ("Ćennaj", "Indie", 13.1, 80.3),
    ("Kolombo", "Sri Lanka", 6.9, 79.9), ("Male", "Malediwy", 4.2, 73.5),
    ("Katmandu", "Nepal", 27.7, 85.3), ("Dhaka", "Bangladesz", 23.8, 90.4),
    ("Lhasa", "Tybet", 29.7, 91.1), ("Urumczi", "Chiny", 43.8, 87.6),
    ("Chengdu", "Chiny", 30.7, 104.1), ("Pekin", "Chiny", 39.9, 116.4),
    ("Szanghaj", "Chiny", 31.2, 121.5), ("Hongkong", "Chiny", 22.3, 114.2),
    ("Ułan Bator", "Mongolia", 47.9, 106.9), ("Omsk", "Rosja", 55.0, 73.4),
    ("Nowosybirsk", "Rosja", 55.0, 82.9), ("Krasnojarsk", "Rosja", 56.0, 92.9),
    ("Norylsk", "Rosja", 69.3, 88.2), ("Irkuck", "Rosja", 52.3, 104.3),
    ("Jakuck", "Rosja", 62.0, 129.7), ("Władywostok", "Rosja", 43.1, 131.9),
    ("Seul", "Korea Południowa", 37.6, 127.0), ("Tokio", "Japonia", 35.7, 139.7),
    ("Rangun", "Mjanma", 16.8, 96.2), ("Bangkok", "Tajlandia", 13.8, 100.5),
    ("Hanoi", "Wietnam", 21.0, 105.8), ("Singapur", "Singapur", 1.35, 103.8),
    ("Dżakarta", "Indonezja", -6.2, 106.8), ("Manila", "Filipiny", 14.6, 121.0),
    # Ameryki
    ("Nowy Jork", "USA", 40.7, -74.0), ("Waszyngton", "USA", 38.9, -77.0),
    ("Miami", "USA", 25.8, -80.2), ("Chicago", "USA", 41.9, -87.6),
    ("Houston", "USA", 29.8, -95.4), ("Denver", "USA", 39.7, -105.0),
    ("Los Angeles", "USA", 34.1, -118.2), ("San Francisco", "USA", 37.8, -122.4),
    ("Seattle", "USA", 47.6, -122.3), ("Anchorage", "USA (Alaska)", 61.2, -149.9),
    ("Honolulu", "USA (Hawaje)", 21.3, -157.9), ("Toronto", "Kanada", 43.7, -79.4),
    ("Montreal", "Kanada", 45.5, -73.6), ("Halifax", "Kanada", 44.6, -63.6),
    ("St. John's", "Kanada (Nowa Fundlandia)", 47.6, -52.7), ("Winnipeg", "Kanada", 49.9, -97.1),
    ("Vancouver", "Kanada", 49.3, -123.1), ("Iqaluit", "Kanada (Nunavut)", 63.7, -68.5),
    ("Meksyk", "Meksyk", 19.4, -99.1), ("Hawana", "Kuba", 23.1, -82.4),
    ("San Juan", "Portoryko", 18.5, -66.1), ("Panama", "Panama", 9.0, -79.5),
    ("Bogota", "Kolumbia", 4.7, -74.1), ("Caracas", "Wenezuela", 10.5, -66.9),
    ("Kajenna", "Gujana Francuska", 4.9, -52.3), ("Quito", "Ekwador", -0.2, -78.5),
    ("Lima", "Peru", -12.0, -77.0), ("La Paz", "Boliwia", -16.5, -68.1),
    ("Manaus", "Brazylia (Amazonia)", -3.1, -60.0), ("Belém", "Brazylia", -1.5, -48.5),
    ("Recife", "Brazylia", -8.1, -34.9), ("Brasília", "Brazylia", -15.8, -47.9),
    ("Rio de Janeiro", "Brazylia", -22.9, -43.2), ("São Paulo", "Brazylia", -23.6, -46.6),
    ("Buenos Aires", "Argentyna", -34.6, -58.4), ("Santiago", "Chile", -33.4, -70.7),
    ("Punta Arenas", "Chile", -53.2, -70.9),
    # Australia i Oceania
    ("Sydney", "Australia", -33.9, 151.2), ("Melbourne", "Australia", -37.8, 145.0),
    ("Brisbane", "Australia", -27.5, 153.0), ("Perth", "Australia", -31.95, 115.9),
    ("Darwin", "Australia", -12.5, 130.8), ("Alice Springs", "Australia", -23.7, 133.9),
    ("Auckland", "Nowa Zelandia", -36.8, 174.8), ("Port Moresby", "Papua-Nowa Gwinea", -9.4, 147.2),
    ("Hagåtña", "Guam", 13.4, 144.8), ("Suva", "Fidżi", -18.1, 178.4),
    ("Papeete", "Tahiti", -17.5, -149.6),
]

# (nazwa, szerokosc, dlugosc) - akweny i puste regiony, gdzie do miasta jest daleko
AREAS = [
    ("Atlantyk Północny", 47.0, -32.0), ("Atlantyk Północny", 33.0, -45.0),
    ("Atlantyk Północny", 22.0, -40.0), ("Atlantyk równikowy", 2.0, -25.0),
    ("Atlantyk Południowy", -20.0, -20.0), ("Atlantyk Południowy", -40.0, -15.0),
    ("Zatoka Gwinejska", -1.0, 3.0), ("Morze Labradorskie", 58.0, -55.0),
    ("Zatoka Hudsona", 60.0, -85.0), ("północna Kanada", 66.0, -105.0),
    ("lądolód Grenlandii", 72.0, -40.0), ("Morze Grenlandzkie", 76.0, -5.0),
    ("Morze Norweskie", 67.0, 2.0), ("Morze Północne", 56.0, 3.0),
    ("Morze Barentsa", 74.0, 40.0), ("Morze Karskie", 75.0, 70.0),
    ("Morze Łaptiewów", 76.0, 125.0), ("Ocean Arktyczny", 85.0, 0.0),
    ("Ocean Arktyczny", 82.0, 120.0), ("Ocean Arktyczny", 80.0, -140.0),
    ("Morze Śródziemne", 34.5, 19.0), ("Morze Czarne", 43.3, 34.0),
    ("Morze Kaspijskie", 41.5, 51.0), ("Morze Czerwone", 20.0, 38.5),
    ("Zatoka Perska", 27.0, 51.5), ("pustynia Ar-Rub al-Chali", 20.0, 50.0),
    ("środkowa Syberia", 64.0, 100.0), ("zachodnia Syberia", 62.0, 72.0),
    ("wschodnia Syberia", 66.0, 150.0), ("pustynia Gobi", 43.0, 104.0),
    ("Morze Arabskie", 15.0, 62.0), ("Zatoka Bengalska", 13.0, 88.0),
    ("Ocean Indyjski", -5.0, 60.0), ("Ocean Indyjski", -15.0, 78.0),
    ("Ocean Indyjski", -35.0, 80.0), ("Ocean Indyjski", -30.0, 55.0),
    ("Morze Południowochińskie", 12.0, 114.0), ("Morze Filipińskie", 18.0, 132.0),
    ("Morze Ochockie", 53.0, 150.0), ("Morze Beringa", 58.0, -178.0),
    ("Pacyfik Północny", 40.0, 165.0), ("Pacyfik Północny", 40.0, -160.0),
    ("Pacyfik Północny", 22.0, -135.0), ("Pacyfik Północny", 25.0, 170.0),
    ("Pacyfik równikowy", 0.0, -140.0), ("Pacyfik równikowy", 0.0, -105.0),
    ("Pacyfik równikowy", 0.0, 170.0), ("Pacyfik Południowy", -30.0, -120.0),
    ("Pacyfik Południowy", -40.0, -150.0), ("Pacyfik Południowy", -35.0, -95.0),
    ("Morze Tasmana", -40.0, 160.0), ("Morze Karaibskie", 15.0, -75.0),
    ("Zatoka Meksykańska", 25.0, -90.0), ("Ocean Południowy", -60.0, 0.0),
    ("Ocean Południowy", -60.0, 90.0), ("Ocean Południowy", -60.0, -150.0),
    ("Ocean Południowy", -60.0, -60.0),
]

WINDS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def open_port(port, baud, timeout):
    try:
        return serial.Serial(port=port, baudrate=baud, timeout=timeout)
    except BrokenPipeError:
        # port AT SIM7000 (ttyUSB2) odrzuca ustawianie linii DTR/RTS przy otwarciu
        return serial.Serial(port=port, baudrate=baud, timeout=timeout, dsrdtr=True, rtscts=True)


def checksum_ok(sentence):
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


# ---------------------------------------------------------------------- geometria
def distance_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return math.degrees(math.atan2(y, x)) % 360


def wind(degrees):
    return WINDS[int((degrees % 360) / 45.0 + 0.5) % 8]


def ground_point(obs_lat, obs_lon, elevation, azimuth, orbit_radius_km):
    """Punkt na Ziemi, nad ktorym jest satelita widziany pod danym katem z (obs_lat, obs_lon)."""
    el = math.radians(elevation)
    # kat srodkowy (z srodka Ziemi) miedzy odbiornikiem a punktem pod satelita
    psi = math.acos(EARTH_RADIUS_KM / orbit_radius_km * math.cos(el)) - el
    lat1, lon1, az = math.radians(obs_lat), math.radians(obs_lon), math.radians(azimuth)
    lat2 = math.asin(math.sin(lat1) * math.cos(psi) + math.cos(lat1) * math.sin(psi) * math.cos(az))
    lon2 = lon1 + math.atan2(math.sin(az) * math.sin(psi) * math.cos(lat1),
                             math.cos(psi) - math.sin(lat1) * math.sin(lat2))
    return math.degrees(lat2), (math.degrees(lon2) + 180) % 360 - 180


def describe_place(lat, lon):
    city = min(CITIES, key=lambda c: distance_km(lat, lon, c[2], c[3]))
    city_km = distance_km(lat, lon, city[2], city[3])
    area = min(AREAS, key=lambda a: distance_km(lat, lon, a[1], a[2]))
    area_km = distance_km(lat, lon, area[1], area[2])
    city_text = f"{city[0]}, {city[1]}"
    if city_km < 150:
        return f"nad: {city_text}"
    direction = wind(bearing_deg(city[2], city[3], lat, lon))
    offset = f"{round(city_km, -1):.0f} km na {direction} od: {city_text}"
    if city_km > 500 and area_km < city_km:
        return f"{area[0]} ({offset})"
    return offset


def format_coord(lat, lon):
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    return f"{abs(lat):4.1f}°{ns} {abs(lon):5.1f}°{ew}"


# ---------------------------------------------------------------------- NMEA
def nmea_to_degrees(value, hemisphere):
    """ddmm.mmmm / dddmm.mmmm + N/S/E/W -> stopnie dziesietne."""
    dot = value.index(".")
    degrees = float(value[:dot - 2]) + float(value[dot - 2:]) / 60.0
    return -degrees if hemisphere in ("S", "W") else degrees


class Snapshot:
    def __init__(self):
        self.sats = {}          # (system, numer) -> dict(el, az, snr)
        self.used = set()       # (system, numer) uzyte w fixie (z GSA)
        self.complete = set()   # systemy, dla ktorych przyszedl pelny zestaw GSV
        self.position = None    # (lat, lon) z GGA, gdy jest fix
        self.utc = ""

    def feed(self, sentence):
        fields = sentence[1:].partition("*")[0].split(",")
        talker, kind = fields[0][:2], fields[0][2:]
        if kind == "GSV" and len(fields) >= 4:
            for i in range(4, len(fields) - 3, 4):
                prn, el, az, snr = fields[i:i + 4]
                if not prn.isdigit():
                    continue
                self.sats[(talker, int(prn))] = {
                    "el": int(el) if el.isdigit() else None,
                    "az": int(az) if az.isdigit() else None,
                    "snr": int(snr) if snr.isdigit() else 0,
                }
            if fields[1] == fields[2]:
                self.complete.add(talker)
        elif kind == "GSA" and len(fields) >= 15:
            for prn in fields[3:15]:
                if prn.isdigit():
                    self.used.add((talker, int(prn)))
        elif kind == "GGA" and len(fields) > 6:
            self.utc = fields[1][:6]
            if fields[6] not in ("", "0") and fields[2] and fields[4]:
                try:
                    self.position = (nmea_to_degrees(fields[2], fields[3]),
                                     nmea_to_degrees(fields[4], fields[5]))
                except ValueError:
                    pass


def collect(port, baud, seconds):
    ser = open_port(port, baud, 0.2)
    snap = Snapshot()
    buf = b""
    try:
        for cmd in ("AT+CGNSPWR=1", "AT+CGNSTST=1"):
            ser.write(cmd.encode() + b"\r\n")
            time.sleep(0.3)
        end = time.time() + seconds
        while time.time() < end:
            buf += ser.read(512)
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                sentence = raw.decode(errors="replace").strip()
                if checksum_ok(sentence):
                    snap.feed(sentence)
    finally:
        ser.write(b"AT+CGNSTST=0\r\n")   # bez tego NMEA zalewaloby port AT
        time.sleep(0.3)
        ser.close()
    return snap


# ---------------------------------------------------------------------- wydruk
def main():
    parser = argparse.ArgumentParser(description="Lista satelitow GNSS widzianych przez SIM7000E")
    parser.add_argument("--port", default="/dev/ttyUSB2")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--seconds", type=float, default=4, help="czas zbierania danych (domyslnie 4 s)")
    parser.add_argument("--lat", type=float, help="szerokosc odbiornika, gdy nie ma fixu")
    parser.add_argument("--lon", type=float, help="dlugosc odbiornika, gdy nie ma fixu")
    args = parser.parse_args()

    try:
        snap = collect(args.port, args.baud, args.seconds)
    except (serial.SerialException, OSError) as e:
        sys.exit(f"Nie moge otworzyc {args.port}: {e}")

    if not snap.sats:
        sys.exit("Odbiornik nie podal zadnych satelitow (GNSS dopiero wystartowal? sprobuj za chwile)")

    observer = snap.position
    source = "z fixu GPS"
    if observer is None and args.lat is not None and args.lon is not None:
        observer, source = (args.lat, args.lon), "podane recznie (--lat/--lon)"

    heard = sum(1 for s in snap.sats.values() if s["snr"] > 0)
    utc = f"{snap.utc[:2]}:{snap.utc[2:4]}:{snap.utc[4:6]} UTC" if len(snap.utc) == 6 else "czas nieznany"
    print(f"Satelity GNSS, {utc}: {len(snap.sats)} na liście odbiornika, {heard} z sygnałem, "
          f"{len(snap.used)} użytych do pozycji. Fix: {'TAK' if snap.position else 'NIE'}.")
    if observer:
        print(f"Położenie odbiornika do obliczeń: {source} (nie jest wypisywane).")
    else:
        print("Brak fixu i nie podano --lat/--lon: nie da się policzyć, nad czym są satelity.")
    print()

    header = f"{'System':<8} {'Nr':>3}  {'Sygnał':>6}  {'W fixie':<7}  {'Na niebie':<22}  {'Punkt pod satelitą':<15}  Nad Ziemią"
    print(header)
    print("-" * len(header))

    def sort_key(item):
        (talker, prn), sat = item
        sbas = talker == "GP" and 33 <= prn <= 64
        return ("SBAS" if sbas else SYSTEMS.get(talker, (talker, 0))[0], -sat["snr"], prn)

    for (talker, prn), sat in sorted(snap.sats.items(), key=sort_key):
        name, orbit = SYSTEMS.get(talker, (talker, 26560.0))
        sbas = talker == "GP" and 33 <= prn <= 64
        if sbas:
            # w zdaniach GPS numery 33-64 to satelity wspomagajace (w Europie EGNOS),
            # geostacjonarne: wisza nad rownikiem na wysokosci ok. 35 800 km
            name, orbit = "SBAS", 42164.0
        signal = f"{sat['snr']:2d} dB" if sat["snr"] else "  —  "
        used = "tak" if (talker, prn) in snap.used else "nie"
        if sat["el"] is None or sat["az"] is None:
            sky, point = "kierunek nieznany", ""
            place = "satelita wspomagający (EGNOS), geostacjonarny nad równikiem" if sbas else ""
        else:
            sky = f"{sat['el']:2d}° nad horyz., {wind(sat['az']):<2} {sat['az']:3d}°"
            if observer:
                lat, lon = ground_point(observer[0], observer[1], sat["el"], sat["az"], orbit)
                point, place = format_coord(lat, lon), describe_place(lat, lon)
            else:
                point, place = "", ""
        print(f"{name:<8} {prn:>3}  {signal:>6}  {used:<7}  {sky:<22}  {point:<15}  {place}")

    print()
    print("Sygnał w dB-Hz (— = satelita znany, ale niesłyszany). Na niebie: wysokość nad horyzontem")
    print("i kierunek świata. Punkt pod satelitą i miejsce są przybliżone (kąty z dokładnością do 1°).")


if __name__ == "__main__":
    main()
