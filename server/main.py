"""AgroSmart local-first irrigation API."""
import base64, hashlib, hmac, json, logging, secrets, time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional, Literal
from fastapi import FastAPI, HTTPException, Request, Response, Header
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, model_validator
from config import app_config as cfg
from server import db as database

ROOT = Path(__file__).resolve().parent.parent
LOGIN_TRIES: dict[str, list[float]] = {}
PAIR_TRIES: dict[str, list[float]] = {}
CLAIM_TRIES: dict[str, list[float]] = {}
logging.basicConfig(level=logging.INFO)
DEFAULT_SETTINGS = {"version": 1, "autoEnabled": True, "startBelowPct": cfg.DEFAULT_START_BELOW_PCT, "stopAbovePct": cfg.DEFAULT_STOP_ABOVE_PCT, "maxRunSec": cfg.DEFAULT_MAX_RUN_SECONDS, "minOffSec": cfg.DEFAULT_MIN_OFF_SECONDS, "calibration": {"dryRaw": cfg.DEFAULT_DRY_RAW, "wetRaw": cfg.DEFAULT_WET_RAW}, "calibrateRequest": None, "windows": [], "timezoneOffsetMin": cfg.DEFAULT_TIMEZONE_OFFSET_MIN}

def db():
    return database.connect()
def password_hash(value: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16); digest = hashlib.scrypt(value.encode(), salt=salt, n=2**14, r=8, p=1)
    return "scrypt$" + base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(digest).decode()
def password_ok(value: str, encoded: str) -> bool:
    try:
        _, salt, digest = encoded.split("$"); salt_b = base64.urlsafe_b64decode(salt.encode()); actual = hashlib.scrypt(value.encode(), salt=salt_b, n=2**14, r=8, p=1)
        return hmac.compare_digest(actual, base64.urlsafe_b64decode(digest.encode()))
    except (ValueError, TypeError): return False
def secret_setting(c, key: str, size: int = 32) -> str:
    if key == "sessionSecret" and cfg.SESSION_SECRET:
        return cfg.SESSION_SECRET
    row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if row: return row[0]
    value = secrets.token_urlsafe(size); c.execute("INSERT INTO settings(key,value) VALUES(?,?)", (key, value)); return value
def init_db() -> None:
    c = db()
    schema = database.POSTGRES_SCHEMA if database.using_postgres() else ["""
    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS admin_user (id TEXT PRIMARY KEY, password_hash TEXT NOT NULL, is_default_password INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS devices (id INTEGER PRIMARY KEY, name TEXT NOT NULL, device_id TEXT UNIQUE NOT NULL, key_hash TEXT NOT NULL, paired_at REAL NOT NULL, last_seen_at REAL, fw TEXT, owner_id TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS pairing_requests (code TEXT PRIMARY KEY, device_id TEXT NOT NULL, fw TEXT, expires_at REAL NOT NULL, claimed INTEGER NOT NULL DEFAULT 0, device_key TEXT);
    CREATE TABLE IF NOT EXISTS settings_data (owner_id TEXT PRIMARY KEY, data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS telemetry (id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, ts REAL NOT NULL, raw INTEGER NOT NULL, moisture_pct REAL NOT NULL, pump_on INTEGER NOT NULL, mode TEXT NOT NULL, rssi INTEGER, uptime_sec INTEGER, fw TEXT);
    CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, type TEXT NOT NULL, reason TEXT, ts REAL NOT NULL, value REAL);
    CREATE TABLE IF NOT EXISTS commands (id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, action TEXT NOT NULL, duration_sec INTEGER NOT NULL, created_at REAL NOT NULL, acked_at REAL);
    """]
    c.executescript("\n".join(schema)); database.migrate_sqlite_to_postgres(c); secret_setting(c, "sessionSecret")
    if cfg.AUTH_REQUIRED and not c.execute("SELECT 1 FROM admin_user LIMIT 1").fetchone():
        bootstrap_password = cfg.ADMIN_PASSWORD or secrets.token_urlsafe(12)
        if not cfg.ADMIN_PASSWORD:
            logging.warning("Generated AgroSmart admin password for %s: %s", cfg.ADMIN_ID, bootstrap_password)
        c.execute("INSERT INTO admin_user VALUES(?,?,?)", (cfg.ADMIN_ID, password_hash(bootstrap_password), int(not bool(cfg.ADMIN_PASSWORD))))
    if not c.execute("SELECT 1 FROM settings_data WHERE owner_id=?", (cfg.ADMIN_ID,)).fetchone(): c.execute("INSERT INTO settings_data VALUES(?,?)", (cfg.ADMIN_ID, json.dumps(DEFAULT_SETTINGS)))
    c.commit(); c.close()
def owner_settings() -> dict:
    c = db(); row = c.execute("SELECT data FROM settings_data WHERE owner_id=?", (cfg.ADMIN_ID,)).fetchone(); c.close(); return json.loads(row[0])
def save_settings(data: dict) -> None:
    c = db(); c.execute("UPDATE settings_data SET data=? WHERE owner_id=?", (json.dumps(data), cfg.ADMIN_ID)); c.commit(); c.close()
def session_secret() -> bytes:
    if cfg.SESSION_SECRET:
        return cfg.SESSION_SECRET.encode()
    c = db(); value = secret_setting(c, "sessionSecret"); c.commit(); c.close(); return value.encode()
def make_session(user_id: str) -> str:
    payload = f"{user_id}:{int(time.time()) + cfg.SESSION_TTL_SECONDS}:{secrets.token_urlsafe(8)}".encode(); sig = hmac.new(session_secret(), payload, hashlib.sha256).digest(); return base64.urlsafe_b64encode(payload + b"." + sig).decode()
def session_user(value: str) -> str | None:
    try:
        payload, sig = base64.urlsafe_b64decode(value.encode()).rsplit(b".", 1)
        if not hmac.compare_digest(sig, hmac.new(session_secret(), payload, hashlib.sha256).digest()): return None
        user_id, expiry, _ = payload.decode().split(":", 2); return user_id if float(expiry) > time.time() else None
    except Exception: return None
async def require_user(request: Request) -> str:
    if not cfg.AUTH_REQUIRED:
        return cfg.ADMIN_ID
    user_id = session_user(request.cookies.get("agrosmart_session", ""))
    if not user_id: raise HTTPException(401, "Login required")
    return user_id
def hash_key(key: str) -> str: return hashlib.sha256(key.encode()).hexdigest()
def valid_device(device_id: str | None, key: str | None):
    if not device_id or not key: raise HTTPException(401, "Device authentication required")
    c = db(); row = c.execute("SELECT * FROM devices WHERE device_id=?", (device_id,)).fetchone()
    if not row or not hmac.compare_digest(row["key_hash"], hash_key(key)): c.close(); raise HTTPException(401, "Invalid device credentials")
    c.execute("UPDATE devices SET last_seen_at=? WHERE device_id=?", (time.time(), device_id)); c.commit(); c.close(); return row
def cleanup(c) -> None:
    cutoff = time.time() - cfg.TELEMETRY_RETENTION_DAYS * 86400; c.execute("DELETE FROM telemetry WHERE ts<?", (cutoff,)); c.execute("DELETE FROM events WHERE ts<?", (cutoff,))

class Login(BaseModel): id: str = Field(min_length=1, max_length=64); password: str = Field(min_length=1, max_length=200)
class ChangePassword(BaseModel): currentPassword: str; newId: str = Field(min_length=1, max_length=64); newPassword: str = Field(min_length=8, max_length=200); confirmPassword: str
class SettingsModel(BaseModel):
    autoEnabled: bool = True; startBelowPct: int = Field(ge=0, le=100); stopAbovePct: int = Field(ge=0, le=100); maxRunSec: int = Field(gt=0); minOffSec: int = Field(gt=0); calibration: dict; windows: list[dict] = []; timezoneOffsetMin: int = 0
    @model_validator(mode="after")
    def validate_rules(self):
        if self.stopAbovePct <= self.startBelowPct: raise ValueError("stopAbovePct must be greater than startBelowPct")
        if any(w.get("start", "") >= w.get("end", "") for w in self.windows): raise ValueError("window start must be before end")
        return self
class Telemetry(BaseModel):
    deviceId: str; raw: int; moisturePct: float = Field(ge=0, le=100); pumpOn: bool; mode: Literal["auto", "manual", "idle", "fault"]; rssi: int | None = None; uptimeSec: int = Field(ge=0); fw: str = Field(max_length=32)
class Event(BaseModel):
    deviceId: str; type: Literal["pump_start", "pump_stop", "max_run_stop", "min_off_block", "calibration", "boot", "error"]; reason: str = ""; ts: float | None = None; value: float | None = None
class PairRequest(BaseModel): deviceId: str = Field(min_length=2, max_length=64); fw: str = Field(max_length=32)
class Claim(BaseModel): code: str = Field(min_length=6, max_length=6); name: str = Field(min_length=1, max_length=80)
class Ack(BaseModel): id: int
class Manual(BaseModel): action: Literal["pump_on", "pump_off"]; durationSec: int = Field(default=10, ge=1, le=cfg.DEFAULT_MAX_RUN_SECONDS)

@asynccontextmanager
async def lifespan(app: FastAPI): init_db(); yield
app = FastAPI(title="AgroSmart", lifespan=lifespan)
@app.middleware("http")
async def dashboard_auth(request: Request, call_next):
    path = request.url.path
    if not cfg.AUTH_REQUIRED:
        return await call_next(request)
    if path.startswith("/api/") and path not in {"/api/health", "/api/auth/login", "/api/device/pair/request", "/api/device/pair/status"}:
        if path.startswith("/api/device/"):
            return await call_next(request)
        if not session_user(request.cookies.get("agrosmart_session", "")):
            return JSONResponse({"detail": "Login required"}, status_code=401)
    if request.method == "GET" and path.endswith(("/", ".html")) and not path.endswith("login.html") and not session_user(request.cookies.get("agrosmart_session", "")):
        return RedirectResponse("/login.html", status_code=303)
    return await call_next(request)
@app.get("/api/health")
async def health(): return {"ok": True}
@app.post("/api/auth/login")
async def login(body: Login, request: Request, response: Response):
    ip = request.client.host if request.client else "unknown"; now = time.time(); attempts = [x for x in LOGIN_TRIES.get(ip, []) if x > now - 600]
    if len(attempts) >= 5: raise HTTPException(429, "Too many login attempts")
    c = db(); user = c.execute("SELECT * FROM admin_user WHERE id=?", (body.id,)).fetchone(); c.close()
    if not user or not password_ok(body.password, user["password_hash"]): LOGIN_TRIES[ip] = attempts + [now]; raise HTTPException(401, "Invalid credentials")
    LOGIN_TRIES.pop(ip, None); response.set_cookie("agrosmart_session", make_session(user["id"]), max_age=cfg.SESSION_TTL_SECONDS, httponly=True, samesite="lax", secure=request.url.scheme == "https"); return {"ok": True, "id": user["id"]}
@app.post("/api/auth/logout")
async def logout(response: Response): response.delete_cookie("agrosmart_session"); return {"ok": True}
@app.get("/api/auth/me")
async def me(request: Request):
    if not cfg.AUTH_REQUIRED: return {"id": cfg.ADMIN_ID, "defaultPassword": False}
    user_id = await require_user(request); c = db(); row = c.execute("SELECT is_default_password FROM admin_user WHERE id=?", (user_id,)).fetchone(); c.close(); return {"id": user_id, "defaultPassword": bool(row[0])}
@app.post("/api/auth/change-password")
async def change_password(body: ChangePassword, request: Request):
    user_id = await require_user(request); c = db(); row = c.execute("SELECT password_hash FROM admin_user WHERE id=?", (user_id,)).fetchone()
    if not row or not password_ok(body.currentPassword, row[0]): c.close(); raise HTTPException(401, "Current password is incorrect")
    if body.newPassword != body.confirmPassword: c.close(); raise HTTPException(400, "Passwords do not match")
    c.execute("UPDATE admin_user SET id=?,password_hash=?,is_default_password=0 WHERE id=?", (body.newId, password_hash(body.newPassword), user_id)); c.commit(); c.close(); return {"ok": True}
@app.get("/api/settings")
async def get_settings(request: Request):
    await require_user(request); d = owner_settings(); c = db(); last = c.execute("SELECT * FROM telemetry ORDER BY ts DESC LIMIT 1").fetchone(); c.close(); d["lastSeenAt"] = last["ts"] if last else None; d["currentMoisturePct"] = last["moisture_pct"] if last else None; d["pumpOn"] = bool(last["pump_on"]) if last else False; return d
@app.put("/api/settings")
async def put_settings(body: SettingsModel, request: Request):
    await require_user(request); d = body.model_dump(); d["version"] = owner_settings().get("version", 0) + 1; d["calibrateRequest"] = owner_settings().get("calibrateRequest"); save_settings(d); return d
@app.post("/api/settings/calibration")
async def calibration(body: dict, request: Request):
    await require_user(request); point = body.get("point")
    if point not in ("dry", "wet"): raise HTTPException(400, "point must be dry or wet")
    d = owner_settings(); d["calibrateRequest"] = point; d["version"] += 1; save_settings(d); return d
@app.post("/api/manual")
async def manual(body: Manual, request: Request):
    await require_user(request); c = db(); device = c.execute("SELECT device_id FROM devices ORDER BY paired_at LIMIT 1").fetchone()
    if not device: c.close(); raise HTTPException(409, "No paired device")
    row = c.execute("INSERT INTO commands(device_id,action,duration_sec,created_at) VALUES(?,?,?,?) RETURNING id", (device[0], body.action, body.durationSec, time.time())).fetchone(); c.commit(); command_id = row["id"]; c.close(); return {"id": command_id, "action": body.action, "durationSec": body.durationSec}
@app.post("/api/device/pair/request")
async def pair_request(body: PairRequest, request: Request):
    ip = request.client.host if request.client else "unknown"; now = time.time(); key = ip + ":" + body.deviceId; attempts = [x for x in PAIR_TRIES.get(key, []) if x > now - 60]
    if len(attempts) >= cfg.PAIRING_CODE_RATE_LIMIT: raise HTTPException(429, "Too many pairing requests")
    PAIR_TRIES[key] = attempts + [now]; c = db(); active = c.execute("SELECT code,expires_at FROM pairing_requests WHERE device_id=? AND claimed=0 AND expires_at>?", (body.deviceId, now)).fetchone()
    if active: c.close(); return {"code": active[0], "expiresIn": int(active[1] - now), "pollAfterSec": cfg.PAIRING_POLL_SECONDS}
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; code = "".join(secrets.choice(alphabet) for _ in range(6)); c.execute("INSERT INTO pairing_requests(code,device_id,fw,expires_at) VALUES(?,?,?,?)", (code, body.deviceId, body.fw, now + cfg.PAIRING_CODE_TTL_SECONDS)); c.commit(); c.close(); return {"code": code, "expiresIn": cfg.PAIRING_CODE_TTL_SECONDS, "pollAfterSec": cfg.PAIRING_POLL_SECONDS}
@app.get("/api/device/pair/status")
async def pair_status(deviceId: str):
    c = db(); row = c.execute("SELECT * FROM pairing_requests WHERE device_id=? ORDER BY expires_at DESC LIMIT 1", (deviceId,)).fetchone()
    if not row or (not row["claimed"] and row["expires_at"] <= time.time()): c.close(); return {"status": "expired"}
    if not row["claimed"]: c.close(); return {"status": "pending"}
    key = row["device_key"]; c.execute("UPDATE pairing_requests SET device_key=NULL WHERE code=?", (row["code"],)); c.commit(); c.close(); return {"status": "paired", "deviceKey": key}
@app.post("/api/devices/claim")
async def claim(body: Claim, request: Request):
    owner = await require_user(request); now = time.time(); attempts = [x for x in CLAIM_TRIES.get(owner, []) if x > now - 60]
    if len(attempts) >= cfg.CLAIM_RATE_LIMIT: raise HTTPException(429, "Too many claim attempts")
    CLAIM_TRIES[owner] = attempts + [now]; c = db(); row = c.execute("SELECT * FROM pairing_requests WHERE code=?", (body.code.upper(),)).fetchone()
    if not row or row["claimed"] or row["expires_at"] <= now: c.close(); raise HTTPException(400, "Invalid or expired pairing code")
    key = secrets.token_urlsafe(32); c.execute("INSERT INTO devices(name,device_id,key_hash,paired_at,last_seen_at,fw,owner_id) VALUES(?,?,?,?,?,?,?)", (body.name, row["device_id"], hash_key(key), now, None, row["fw"], owner)); c.execute("UPDATE pairing_requests SET claimed=1,device_key=? WHERE code=?", (key, body.code.upper())); c.commit(); c.close(); return {"ok": True, "deviceId": row["device_id"]}
@app.get("/api/devices")
async def devices(request: Request):
    await require_user(request); c = db(); rows = [dict(x) for x in c.execute("SELECT id,name,device_id AS deviceId,paired_at AS pairedAt,last_seen_at AS lastSeenAt,fw FROM devices ORDER BY paired_at")]; c.close(); return {"devices": rows}
@app.patch("/api/devices/{device_id}")
async def rename_device(device_id: str, body: dict, request: Request):
    await require_user(request); name = str(body.get("name", "")).strip()
    if not name: raise HTTPException(400, "name is required")
    c = db(); c.execute("UPDATE devices SET name=? WHERE device_id=?", (name, device_id)); c.commit(); c.close(); return {"ok": True}
@app.delete("/api/devices/{device_id}")
async def remove_device(device_id: str, request: Request):
    await require_user(request); c = db(); c.execute("DELETE FROM devices WHERE device_id=?", (device_id,)); c.commit(); c.close(); return {"ok": True}
@app.get("/api/device/config")
async def device_config(request: Request, x_device_id: Optional[str] = Header(None), x_device_key: Optional[str] = Header(None)):
    valid_device(x_device_id, x_device_key); current = owner_settings(); requested = request.query_params.get("v")
    if requested and int(requested) == current["version"]: return Response(status_code=304)
    return {**current, "serverTime": int(time.time())}
@app.post("/api/device/telemetry")
async def telemetry(body: Telemetry, x_device_id: Optional[str] = Header(None), x_device_key: Optional[str] = Header(None)):
    if body.deviceId != x_device_id: raise HTTPException(400, "deviceId does not match header")
    valid_device(x_device_id, x_device_key); c = db(); c.execute("INSERT INTO telemetry VALUES(NULL,?,?,?,?,?,?,?,?,?)", (body.deviceId,time.time(),body.raw,body.moisturePct,int(body.pumpOn),body.mode,body.rssi,body.uptimeSec,body.fw)); cleanup(c); c.execute("UPDATE devices SET fw=?,last_seen_at=? WHERE device_id=?", (body.fw,time.time(),body.deviceId)); c.commit(); c.close(); return {"ok": True}
@app.post("/api/device/event")
async def event(body: Event, x_device_id: Optional[str] = Header(None), x_device_key: Optional[str] = Header(None)):
    if body.deviceId != x_device_id: raise HTTPException(400, "deviceId does not match header")
    valid_device(x_device_id, x_device_key); c = db(); c.execute("INSERT INTO events VALUES(NULL,?,?,?,?,?)", (body.deviceId,body.type,body.reason,body.ts or time.time(),body.value)); cleanup(c); c.commit(); c.close()
    if body.type == "calibration" and body.value is not None:
        d = owner_settings(); point = d.get("calibrateRequest")
        if point in ("dry", "wet"): d["calibration"][point + "Raw"] = int(body.value); d["calibrateRequest"] = None; d["version"] += 1; save_settings(d)
    return {"ok": True}
@app.get("/api/device/command")
async def command(x_device_id: Optional[str] = Header(None), x_device_key: Optional[str] = Header(None)):
    valid_device(x_device_id, x_device_key); c = db(); row = c.execute("SELECT * FROM commands WHERE device_id=? AND acked_at IS NULL ORDER BY created_at LIMIT 1", (x_device_id,)).fetchone(); c.close()
    if not row: return Response(status_code=204)
    return {"id": row["id"], "action": row["action"], "durationSec": row["duration_sec"]}
@app.post("/api/device/command/ack")
async def command_ack(body: Ack, x_device_id: Optional[str] = Header(None), x_device_key: Optional[str] = Header(None)):
    valid_device(x_device_id, x_device_key); c = db(); c.execute("UPDATE commands SET acked_at=? WHERE id=? AND device_id=?", (time.time(),body.id,x_device_id)); c.commit(); c.close(); return {"ok": True}
@app.get("/api/status")
async def status(request: Request):
    await require_user(request); c = db(); row = c.execute("SELECT * FROM telemetry ORDER BY ts DESC LIMIT 1").fetchone(); c.close(); return {"latest": dict(row) if row else None, "online": bool(row and time.time() - row["ts"] < cfg.ONLINE_THRESHOLD_SECONDS), "last_seen_age_s": time.time() - row["ts"] if row else None, "pump_on": bool(row["pump_on"]) if row else False}
@app.get("/api/history")
async def history(request: Request, range: str = "24h"):
    await require_user(request); seconds = {"1h":3600,"24h":86400,"7d":604800,"30d":2592000}.get(range,86400); c = db(); rows = [dict(x) for x in c.execute("SELECT * FROM telemetry WHERE ts>? ORDER BY ts", (time.time()-seconds,))]; c.close(); return {"points": rows}
@app.get("/api/events")
async def events(request: Request):
    await require_user(request); c = db(); rows = [dict(x) for x in c.execute("SELECT * FROM events ORDER BY ts DESC LIMIT 50")]; c.close(); return {"events": rows}
app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="public")
