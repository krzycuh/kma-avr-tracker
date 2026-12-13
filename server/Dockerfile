FROM python:3.12-alpine

ARG VERSION=dev
ARG BUILD_DATE
LABEL org.opencontainers.image.title="kma-avr-tracker server" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.created="${BUILD_DATE}"

ENV APP_VERSION=${VERSION} \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATA_DIR=/data \
    PORT=8080

WORKDIR /srv
COPY app/ ./app/
COPY static/ ./static/

# Bez roota; uid 1000 = domyslny uzytkownik na Raspberry Pi OS, wiec katalog danych
# podmontowany z hosta jest zapisywalny bez chown (uid zmienisz przez `user:` w compose)
RUN mkdir /data && chown 1000:1000 /data
USER 1000:1000

EXPOSE 8080
CMD ["python", "app/location_server.py"]
