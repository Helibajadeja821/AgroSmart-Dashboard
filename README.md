# AgroSmart

Local-first ESP32 irrigation dashboard using FastAPI, SQLite, and a static browser UI.

## Run

```bash
docker compose up --build
```

Open `http://localhost:8000` and sign in with `heli123` / `heli123`. Change the password before exposing the dashboard. No environment file is needed: non-secret defaults are committed in `config/app_config.py`, and generated secrets are stored in `./data/agro.db`.

See [docs/SETUP.md](docs/SETUP.md) for Arduino IDE flashing, wiring, pairing, calibration, backup, and troubleshooting. The API contract is in [docs/DEVICE_API.md](docs/DEVICE_API.md).

Vercel uses an internal SQLite database under `/tmp` when no `DATABASE_URL` is configured. It works without an external database or admin password, but Vercel may clear the database on a cold start. Use Docker with the local `data/` folder when durable history is required.

## Development

```bash
python -m pip install -r server/requirements.txt
uvicorn server.main:app --reload --port 8000
```

Run `python scripts/reset-admin.py` to reset the owner login directly in the configured SQLite database.
