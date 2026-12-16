# AgroSmart

## Project Information

- Project Name: IoT Based Smart Irrigation System
- Type: Diploma ICT Minor Project
- College: Government Polytechnic Gandhinagar
- Department: Information & Communication Technology (ICT)
- Project Team: Pal Patel; Tushar Sagar; Heliba Jadeja
- Dashboard Development: Heliba Jadeja
- Current Status: Online Software Demo; Real ESP32 Integration Pending

The status text should be updated once real ESP32 integration is completed.

Cheap, local-first smart irrigation: an ESP32 polls a FastAPI + SQLite server, and the browser reads the same API through a static site.

```text
ESP32 sensors/relay ──poll──> FastAPI ──> SQLite
                         ▲       ▲
                 Vercel static UI ── same-origin /api proxy
```

## Run locally

```bash
cd server
python -m pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` and log in with `ADMIN_PASSWORD` (default `admin123`). Set the admin password before production. Docker automatically generates the session secret and device token.

## Deploy with Docker

Docker Compose builds and runs the FastAPI server and static dashboard. SQLite data is kept in a named Docker volume so container updates do not erase it.

```bash
TZ='Asia/Kolkata' \
docker compose up -d --build
```

By default, the admin password is `admin123`. The container automatically generates and persists a random session secret and device token in the Docker volume.

To use a different admin password, set `ADMIN_PASSWORD` before running Compose.

On PowerShell:

```powershell
$env:ADMIN_PASSWORD = 'your-password'
$env:TZ = 'Asia/Kolkata'
docker compose up -d --build
```

After startup, retrieve the generated ESP32 token with:

```bash
docker compose exec agrosmart cat /app/data/device_token
```

Open `http://localhost:8000`. Check the container with `docker compose ps` and view logs with `docker compose logs -f agrosmart`.

To deploy without Compose:

```bash
docker build -t agrosmart:latest .
docker run -d --name agrosmart --restart unless-stopped -p 8000:8000 \
  -e TZ='Asia/Kolkata' \
  -v agrosmart-data:/app/data \
  agrosmart:latest
```

For production, change the default admin password by injecting `ADMIN_PASSWORD` from your hosting platform's secret manager. Never commit secrets to the repository.

## Production releases

Every push to `main` runs the GitHub Actions release pipeline. It validates the Python source, builds and smoke-tests the production container, pushes it to GitHub Container Registry, and creates a GitHub Release.

Release versions use `v0.1.<GitHub run number>`. Each release has immutable image tags:

```text
ghcr.io/helibajadeja821/agrosmart-dashboard:v0.1.12
ghcr.io/helibajadeja821/agrosmart-dashboard:sha-<commit-sha>
```

Deploy a specific release for rollback with:

```bash
docker pull ghcr.io/helibajadeja821/agrosmart-dashboard:v0.1.12
docker run -d --name agrosmart --restart unless-stopped -p 8000:8000 \
  -v agrosmart-data:/app/data \
  ghcr.io/helibajadeja821/agrosmart-dashboard:v0.1.12
```

The workflow runs only for `main` pushes, so feature-branch pushes do not create production releases. GitHub Actions must have package write permission enabled for the repository.

For Vercel, the server must have a publicly reachable URL. For a home/local server without one, expose it with a free tunnel such as Cloudflare Tunnel, then replace `SERVER_URL_PLACEHOLDER` in `vercel.json` with that URL and run `vercel --prod`. Vercel hosts only `/public`; it does not run Python.

## Firmware

Edit `WIFI_SSID`, `WIFI_PASS`, `SERVER_URL`, and `DEVICE_TOKEN` at the top of `firmware/agrosmart.ino`. Use board **ESP32 Dev Module** and install the WiFi/HTTPClient/WiFiClientSecure/ArduinoJson v7/DHT sensor/Preferences/esp_task_wdt libraries. The SERVER_URL may be HTTP on a LAN or HTTPS at Vercel.

| Part | Pin |
|---|---|
| Soil sensor ADC | GPIO 35 |
| DHT22 data | GPIO 4 (10k pull-up) |
| Relay IN | GPIO 26 |

Pump note: common ground, separate pump supply, flyback diode.

Test a device sync after login/server setup:

```bash
curl -X POST http://localhost:8000/api/device/sync -H "X-Device-Token: change-me" -H "Content-Type: application/json" -d "{\"soil_raw\":2400,\"soil_pct\":40,\"temp_c\":27,\"humidity\":60,\"pump_on\":false,\"mode\":\"auto\",\"rssi\":-55,\"uptime_s\":20,\"fw\":\"1.0.0\",\"fault\":null,\"reason\":\"soil is good\"}"
```

Limits: commands take up to about 5 seconds because the device polls; Vercel requires a reachable server URL; browser notifications work only while the site is open.

## Six-step check

1. Set the four firmware config values.
2. Set the three server secrets.
3. Start the server and log in.
4. Flash the ESP32 and confirm the device page is online.
5. Confirm AUTO thresholds and a schedule.
6. Test manual start, STOP, alert read, history and CSV download.
