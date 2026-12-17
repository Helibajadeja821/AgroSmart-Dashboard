"""Environment-driven application configuration."""
import os
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = "/tmp/agrosmart.db" if (os.getenv("VERCEL") or os.getenv("VERCEL_ENV")) else str(APP_ROOT / "data" / "agro.db")
DB_PATH = Path(os.getenv("AGROSMART_DB_PATH", DEFAULT_DB_PATH))
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or ""
ADMIN_ID = os.getenv("AGROSMART_ADMIN_ID", "heli123")
ADMIN_PASSWORD = os.getenv("AGROSMART_ADMIN_PASSWORD", "")
SESSION_SECRET = os.getenv("AGROSMART_SESSION_SECRET", "")
SQLITE_MIGRATION_PATH = Path(os.getenv("AGROSMART_SQLITE_MIGRATION_PATH", str(DB_PATH)))
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000")
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # Browser sessions remain valid for seven days.
AUTH_REQUIRED = False  # This deployment is an internal dashboard without an admin login.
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
DEFAULT_SERVER_BASE_URL = PUBLIC_BASE_URL

def hosted_database_required() -> bool:
    return bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV") or os.getenv("REQUIRE_POSTGRES"))
