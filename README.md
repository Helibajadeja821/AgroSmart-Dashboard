# AgroSmart

Local-first ESP32 irrigation dashboard using FastAPI, SQLite, and a static browser UI.

## Run

```bash
docker compose up --build
```

Open `http://localhost:8000` and sign in with `heli123` / `heli123`. Change the password before exposing the dashboard. No environment file is needed: non-secret defaults are committed in `config/app_config.py`, and generated secrets are stored in `./data/agro.db`.

See [docs/SETUP.md](docs/SETUP.md) for Arduino IDE flashing, wiring, pairing, calibration, backup, and troubleshooting. The API contract is in [docs/DEVICE_API.md](docs/DEVICE_API.md).

Vercel serverless has no persistent disk, so SQLite will not persist there. Docker on a VPS or Raspberry Pi is recommended. A hosted database connection would be required for Vercel and is not implemented.

## Development

```bash
python -m pip install -r server/requirements.txt
uvicorn server.main:app --reload --port 8000
```

Run `python scripts/reset-admin.py` to reset the owner login directly in the configured SQLite database.
