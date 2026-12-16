# AgroSmart setup

1. Install Docker (recommended) or Python 3.13+, an ESP32 board package, and Arduino IDE 2.x.
2. Start the dashboard with `docker compose up --build`. SQLite data is kept in `./data`; no environment file is needed. Defaults are in `config/app_config.py` and generated secrets are stored in SQLite.
3. Open `http://localhost:8000`, sign in with `heli123` / `heli123`, and change the password immediately.
4. Wiring: HW-080 VCC to GPIO27 (switched) or 3.3V, GND to GND, AO to GPIO34; relay IN to GPIO26 and relay VCC/GND to 5V/GND; connect the pump through COM/NO on a separate DC supply with a 1N4007 flyback diode across the pump.
5. Arduino IDE: install “esp32 by Espressif Systems” in Board Manager, select “ESP32 Dev Module”, open `firmware/esp32-irrigation/esp32-irrigation.ino`, set `SERVER_BASE_URL`, and install ArduinoJson, WiFiManager, and Preferences from Library Manager. Upload, then open Serial Monitor at 115200.
6. On first boot the device opens `AgroSmart-XXXX`; choose WiFi. The Serial Monitor shows a six-character pairing code. In the dashboard, claim it with a name. GPIO2 blinks fast in portal mode, slowly while connecting, double-blinks while waiting for pairing, and stays solid when paired/online.
7. In Settings, capture dry with the probe in air, capture wet with the probe in water only to the marked line, then save. Configure start below 35%, stop above 60%, maximum run, minimum off, and windows.
8. Test Manual water for 10 seconds and confirm `pump_start`/`pump_stop` in History.
9. Back up and restore by copying the `data/` folder. Keep `firmware/esp32-irrigation/include/config.h` and `data/` out of Git.

Troubleshooting: hold BOOT for five seconds at power-up to clear WiFi/key storage; restart the ESP32 if the pairing code expires; check WiFi, `SERVER_BASE_URL`, and logs when offline; invert `RELAY_ACTIVE_LOW` if the relay logic is reversed; recalibrate if moisture sticks at 0/100; run `npm run reset-admin` is not applicable to this Python build, so reset the owner row with the project’s database tool before deployment.

Vercel serverless has no persistent disk, so SQLite will not persist there. Use Docker on a VPS or Raspberry Pi. If Vercel is required, use a hosted database connection configured by the platform, which is not implemented here.
