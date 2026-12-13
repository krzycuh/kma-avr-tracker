# Wdrożenie serwera trackera (Raspberry Pi)

Analogicznie do [kma-larder](https://github.com/krzycuh/kma-larder): obraz buduje GitHub Actions
(`.github/workflows/deploy-production.yml`) po każdym merge'u do `main`, który zmienia `server/` (tag `main`),
po opublikowaniu release'a (tag `vX.Y.Z`) lub ręcznie (`workflow_dispatch`). Testy uruchamia CI na każdym PR.
Obraz trafia do GHCR: `ghcr.io/krzycuh/kma-avr-tracker/server:<tag>`.

Serwer to jeden kontener (Python bez zależności), dane w pliku `positions.csv` w `DATA_PATH`. Bez bazy danych.

## Pierwsze uruchomienie na Pi

1. Skopiuj do **osobnego katalogu** na Pi (np. `/opt/kma-avr-tracker`): `docker-compose.prod.yml`
   i `.env.production.template`.
2. `cp .env.production.template .env.production` i uzupełnij:
   - `API_TOKEN`: `openssl rand -hex 16` (ten sam wpiszesz w `avr-app/gps-tracker.c`),
   - `VIEW_PASSWORD`: `openssl rand -base64 24` (hasło do mapy; puste = mapa wyłączona),
   - `SERVER_PORT`, jeśli 8040 jest zajęty.
3. Utwórz katalog danych: `(source .env.production && mkdir -p "$DATA_PATH")`. Musi być zapisywalny dla
   `PUID:PGID` (domyślnie 1000:1000, czyli pierwszy użytkownik na Raspberry Pi OS).
4. Zaloguj się do GHCR: `echo $GITHUB_TOKEN | docker login ghcr.io -u $GITHUB_USER --password-stdin`.
5. `docker compose -f docker-compose.prod.yml --env-file .env.production up -d`.
6. Test na Pi:

   ```bash
   source .env.production
   curl -i "http://localhost:$SERVER_PORT/api/location?token=$API_TOKEN&lat=52.237049&lon=21.017532"   # 200 OK
   curl -i "http://localhost:$SERVER_PORT/api/location?token=zly&lat=52.2&lon=21.0"                     # 403
   tail -1 "$DATA_PATH/positions.csv"
   ```

## Wystawienie do internetu

Terminator TLS (Cloudflare Tunnel / nginx) kieruje ruch na `http://<pi>:SERVER_PORT`.

- **Mapa (`/`, `/api/positions`)**: tylko HTTPS. Serwer sam przekierowuje na `https://`, gdy proxy poda
  `X-Forwarded-Proto: http`, żeby hasło nie poszło otwartym tekstem.
- **Raport z urządzenia (`/api/location`)**: do fazy F7 modem wysyła **czysty HTTP**, więc ten jeden adres musi
  odpowiadać po `http://` kodem 200, a nie przekierowaniem (modem nie pójdzie za 301). Sprawdzenie z dowolnej
  maszyny spoza sieci domowej:

  ```bash
  curl -si "http://<domena>/api/location?token=zly&lat=1&lon=1" | head -3
  ```

  `403` = HTTP dochodzi do serwera (dobrze). `301`/`308` z `Location: https://…` = Cloudflare wymusza HTTPS.
  Wtedy w panelu Cloudflare: **SSL/TLS → Edge Certificates → Always Use HTTPS** wyłącz, a wymuszanie HTTPS dla
  reszty zrób regułą **Rules → Redirect Rules** z wyjątkiem dla ścieżki `/api/location`.
  W firmware wpisz `API_SERVER "http://<domena>"` (port 80; Cloudflare nie przepuszcza dowolnych portów).

## Aktualizacja do nowej wersji

```bash
# w .env.production ustaw VERSION=vX.Y.Z (lub main)
docker compose -f docker-compose.prod.yml --env-file .env.production pull
docker compose -f docker-compose.prod.yml --env-file .env.production up -d
```

## Logi i dane

```bash
docker logs -f --tail 100 kmatracker-server-prod
```

Log zawiera adres klienta i wynik (pozycja / odrzucono), **bez tokenu**. Uwaga: proxy przed kontenerem
(nginx, Cloudflare) loguje pełny URL razem z tokenem; ogranicz dostęp do tych logów.

Dane to jeden plik `$DATA_PATH/positions.csv` (`czas UTC;szerokość;długość`). Backup = kopia tego pliku.

## Wymiana tokenu urządzenia

Nowy `API_TOKEN` w `.env.production` → `up -d` → ten sam token w `gps-tracker.c` → wgranie firmware'u.
