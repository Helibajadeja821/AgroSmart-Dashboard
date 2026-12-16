# Device API

All device traffic uses `x-device-id` and `x-device-key`. The server stores only a SHA-256 hash of each key.

Pairing is intentionally public and rate limited:

```text
ESP32 -> POST /api/device/pair/request -> 6-character code
Dashboard -> POST /api/devices/claim -> device key is generated
ESP32 -> GET /api/device/pair/status -> key exactly once
ESP32 -> config/telemetry/event/command using device headers
```

```bash
curl -X POST http://localhost:8000/api/device/pair/request -H 'Content-Type: application/json' -d '{"deviceId":"AA:BB:CC:DD","fw":"1.0.0"}'
curl 'http://localhost:8000/api/device/pair/status?deviceId=AA:BB:CC:DD'
curl -H 'x-device-id: AA:BB:CC:DD' -H 'x-device-key: DEVICE_KEY' http://localhost:8000/api/device/config
curl -X POST http://localhost:8000/api/device/telemetry -H 'Content-Type: application/json' -H 'x-device-id: AA:BB:CC:DD' -H 'x-device-key: DEVICE_KEY' -d '{"deviceId":"AA:BB:CC:DD","raw":2400,"moisturePct":40,"pumpOn":false,"mode":"idle","rssi":-55,"uptimeSec":20,"fw":"1.0.0"}'
curl -X POST http://localhost:8000/api/device/event -H 'Content-Type: application/json' -H 'x-device-id: AA:BB:CC:DD' -H 'x-device-key: DEVICE_KEY' -d '{"deviceId":"AA:BB:CC:DD","type":"boot","reason":"startup"}'
curl -H 'x-device-id: AA:BB:CC:DD' -H 'x-device-key: DEVICE_KEY' http://localhost:8000/api/device/command
curl -X POST http://localhost:8000/api/device/command/ack -H 'Content-Type: application/json' -H 'x-device-id: AA:BB:CC:DD' -H 'x-device-key: DEVICE_KEY' -d '{"id":1}'
```

Dashboard routes require the owner cookie: `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`, `/api/auth/change-password`, `/api/settings`, `/api/settings/calibration`, `/api/manual`, `/api/devices/claim`, `/api/status`, `/api/history`, and `/api/events`. Public routes are `/api/health`, pairing request/status, and login.
