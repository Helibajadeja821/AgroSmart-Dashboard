"""Committed, non-secret application defaults for AgroSmart."""
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = APP_ROOT / "data" / "agro.db"  # Local persistent SQLite database.
DEFAULT_ADMIN_ID = "heli123"  # Seeded owner login ID.
DEFAULT_ADMIN_PASSWORD = "heli123"  # Hashed once during first-run seeding.
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # Browser sessions remain valid for seven days.
SESSION_SECRET_BYTES = 32  # Random session signing secret size.
PAIRING_CODE_TTL_SECONDS = 600  # Pairing codes expire after ten minutes.
PAIRING_POLL_SECONDS = 3  # Firmware pairing status poll interval.
PAIRING_CODE_RATE_LIMIT = 5  # Pairing requests per minute per IP/device.
CLAIM_RATE_LIMIT = 5  # Dashboard claim attempts per minute per owner.
ONLINE_THRESHOLD_SECONDS = 120  # Device is online when seen within this period.
TELEMETRY_RETENTION_DAYS = 30  # Old telemetry and events are removed on writes.
DEFAULT_START_BELOW_PCT = 35  # Hysteresis start threshold.
DEFAULT_STOP_ABOVE_PCT = 60  # Hysteresis stop threshold.
DEFAULT_MAX_RUN_SECONDS = 120  # Pump safety cutoff.
DEFAULT_MIN_OFF_SECONDS = 600  # Pump cooldown.
DEFAULT_DRY_RAW = 3200  # HW-080 dry calibration fallback.
DEFAULT_WET_RAW = 1400  # HW-080 wet calibration fallback.
DEFAULT_TIMEZONE_OFFSET_MIN = 330  # Asia/Kolkata fallback offset.
DEFAULT_SERVER_BASE_URL = "https://agro-smart-dashboard.vercel.app"  # Firmware URL default.
