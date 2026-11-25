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

Open `http://localhost:8000` and log in with `ADMIN_PASSWORD` (default `admin123`). Set `ADMIN_PASSWORD`, `SESSION_SECRET`, `DEVICE_TOKEN`, and optionally `TZ=Asia/Kolkata` before production. Change all three defaults.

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
