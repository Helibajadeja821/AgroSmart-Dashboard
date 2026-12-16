"""AgroSmart local-first irrigation API."""
import asyncio, base64, csv, hashlib, hmac, io, json, logging, os, secrets, sqlite3, time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Literal
from fastapi import FastAPI, HTTPException, Request, Response, Header
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("AGROSMART_DB_PATH", Path(__file__).resolve().parent / "agrosmart.db"))
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
SESSION_SECRET = os.getenv("SESSION_SECRET", "change-session-secret")
DEVICE_TOKEN = os.getenv("DEVICE_TOKEN", "change-me")
TZ_NAME = os.getenv("TZ", "Asia/Kolkata")
if ADMIN_PASSWORD == "admin123": logging.warning("INSECURE DEFAULT ADMIN_PASSWORD IS IN USE")
if DEVICE_TOKEN == "change-me": logging.warning("INSECURE DEFAULT DEVICE_TOKEN IS IN USE")
if SESSION_SECRET == "change-session-secret": logging.warning("INSECURE DEFAULT SESSION_SECRET IS IN USE")
logging.basicConfig(level=logging.INFO)
LOGIN_TRIES = []
DB_LOCK = asyncio.Lock()

DEFAULTS = {"mode":"auto", "manual_pump":False, "manual_until_epoch":0, "soil_on_below":35, "soil_off_above":60,
 "max_run_s":900, "min_off_s":120, "dry_raw":3200, "wet_raw":1400,
 "schedule":[{"days":[0,1,2,3,4,5,6],"time":"06:00","minutes":10,"enabled":True}],
 "alert_prefs":{"temp_high":True,"temp_low":False,"humidity_high":True,"soil_dry":True,"sensor_fault":True,"pump_events":True,"quiet_start":"22:00","quiet_end":"06:00"}}
LIVE = {"reading":None,"last_seen":0,"pump_on":False,"mode":"auto","reason":"Waiting for device","pending":False,"rssi":None,"uptime_s":0,"fw":"-","fault":None,"last_pump_change":0}

def conn():
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row; return c
def init_db():
    c=conn(); c.executescript("""
    CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS readings (id INTEGER PRIMARY KEY, ts REAL, soil_raw INTEGER, soil_pct REAL, temp_c REAL, humidity REAL, pump_on INTEGER, rssi INTEGER, fault TEXT, reason TEXT);
    CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, ts REAL, severity TEXT, type TEXT, message TEXT, read INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts REAL, kind TEXT, message TEXT);
    """);
    if not c.execute("SELECT 1 FROM settings WHERE id=1").fetchone(): c.execute("INSERT INTO settings VALUES(1,?)",(json.dumps(DEFAULTS),))
    c.commit(); c.close()
def settings():
    c=conn(); row=c.execute("SELECT data FROM settings WHERE id=1").fetchone(); c.close(); return json.loads(row[0])
def save_settings(d):
    c=conn(); c.execute("UPDATE settings SET data=? WHERE id=1",(json.dumps(d),)); c.commit(); c.close()
def add_event(kind,msg):
    c=conn(); c.execute("INSERT INTO events(ts,kind,message) VALUES(?,?,?)",(time.time(),kind,msg)); c.commit(); c.close()
def alert(severity, typ, msg):
    c=conn(); now=time.time(); old=c.execute("SELECT ts FROM alerts WHERE type=? ORDER BY ts DESC LIMIT 1",(typ,)).fetchone()
    if old and now-old[0] < 1800: c.close(); return
    c.execute("INSERT INTO alerts(ts,severity,type,message) VALUES(?,?,?,?,?)".replace("VALUES(?,?,?,?,?)","VALUES(?,?,?,?)"),(now,severity,typ,msg)); c.commit(); c.close()
def signed_cookie():
    payload=f"{int(time.time())+604800}:{secrets.token_urlsafe(12)}"; sig=hmac.new(SESSION_SECRET.encode(),payload.encode(),hashlib.sha256).digest()
    return base64.urlsafe_b64encode(payload.encode()+b"."+sig).decode()
def valid_cookie(value):
    try:
        raw=base64.urlsafe_b64decode(value.encode()); payload,sig=raw.rsplit(b".",1); exp=int(payload.split(b":",1)[0])
        return exp>time.time() and hmac.compare_digest(sig,hmac.new(SESSION_SECRET.encode(),payload,hashlib.sha256).digest())
    except Exception: return False
async def user(request: Request):
    if not valid_cookie(request.cookies.get("agrosmart_session","")): raise HTTPException(401,"Login required")
def device_ok(token):
    if not token or not hmac.compare_digest(token, DEVICE_TOKEN): raise HTTPException(401,"Invalid device token")
def offset_s():
    try:
        from zoneinfo import ZoneInfo
        return int(datetime.now(ZoneInfo(TZ_NAME)).utcoffset().total_seconds())
    except Exception: return 19800
def desired():
    s=settings(); return {k:s[k] for k in DEFAULTS}|{"server_epoch":int(time.time()),"tz_offset_s":offset_s()}
def current_status():
    age=max(0,time.time()-LIVE["last_seen"]) if LIVE["last_seen"] else None
    c=conn(); unread=c.execute("SELECT count(*) FROM alerts WHERE read=0").fetchone()[0]; day=time.time()-((time.time()+offset_s())%86400)
    runtime=0; rows=c.execute("SELECT ts,pump_on FROM readings WHERE ts>=? ORDER BY ts",(day,)).fetchall(); last=None
    for r in rows:
        if last and last[1]: runtime += max(0,r[0]-last[0])
        last=(r[0],r[1])
    if last and last[1]: runtime += max(0,time.time()-last[0])
    ever_connected=bool(LIVE["last_seen"] or c.execute("SELECT 1 FROM readings LIMIT 1").fetchone())
    c.close(); return {"latest":LIVE["reading"],"online":bool(LIVE["last_seen"] and age<20),"ever_connected":ever_connected,"last_seen_age_s":round(age,1) if age is not None else None,"mode":LIVE["mode"],"pump_on":LIVE["pump_on"],"pending":LIVE["pending"],"reason":LIVE["reason"],"rssi":LIVE["rssi"],"uptime_s":LIVE["uptime_s"],"fw":LIVE["fw"],"fault":LIVE["fault"],"unread_alerts":unread,"pump_runtime_today_s":round(runtime)}

class Login(BaseModel): password: str
class Control(BaseModel): mode: Literal["auto","manual"]; pump: Optional[bool]=None; minutes: int=Field(default=10,ge=1,le=30)
class SettingModel(BaseModel):
    soil_on_below:int=Field(ge=1,le=95); soil_off_above:int=Field(ge=5,le=100); max_run_s:int=Field(ge=10,le=1800); min_off_s:int=Field(ge=0,le=86400)
    dry_raw:int=Field(ge=50,le=4090); wet_raw:int=Field(ge=50,le=4090); schedule:list[dict]=[]; alert_prefs:dict=DEFAULTS["alert_prefs"]
    @model_validator(mode="after")
    def order(self):
        if self.soil_on_below>=self.soil_off_above or self.dry_raw==self.wet_raw: raise ValueError("thresholds/calibration are invalid")
        return self
class Sync(BaseModel):
    soil_raw:int; soil_pct:float; temp_c:Optional[float]=None; humidity:Optional[float]=None; pump_on:bool; mode:str; rssi:Optional[int]=None; uptime_s:int=0; fw:str="-"; fault:Optional[str]=None; reason:str=""

@asynccontextmanager
async def lifespan(app):
    init_db(); task=asyncio.create_task(maintenance())
    yield; task.cancel()
async def maintenance():
    while True:
        await asyncio.sleep(60); status=current_status()
        if LIVE["last_seen"] and not status["online"] and not LIVE.get("offline_alerted"):
            alert("warning","device_offline","Device is offline"); LIVE["offline_alerted"]=True
        if status["online"] and LIVE.get("offline_alerted"):
            alert("info","device_back_online","Device is back online"); LIVE["offline_alerted"]=False
        if int(time.time())%86400<65:
            c=conn(); c.execute("DELETE FROM readings WHERE ts<?",(time.time()-2592000,)); c.execute("DELETE FROM alerts WHERE ts<?",(time.time()-7776000,)); c.commit(); c.close()

app=FastAPI(title="AgroSmart",lifespan=lifespan)
@app.post("/api/login")
async def login(body:Login,response:Response):
    now=time.time(); LOGIN_TRIES[:]=[x for x in LOGIN_TRIES if now-x<60]
    if len(LOGIN_TRIES)>=5: raise HTTPException(429,"Too many attempts")
    LOGIN_TRIES.append(now)
    if not hmac.compare_digest(body.password,ADMIN_PASSWORD): raise HTTPException(401,"Incorrect password")
    response.set_cookie("agrosmart_session",signed_cookie(),httponly=True,samesite="lax",max_age=604800,secure=False); return {"ok":True}
@app.post("/api/logout")
async def logout(response:Response): response.delete_cookie("agrosmart_session"); return {"ok":True}
@app.get("/api/status")
async def status(request:Request): await user(request); return current_status()
@app.post("/api/device/sync")
async def sync(body:Sync,x_device_token:Optional[str]=Header(None)):
    device_ok(x_device_token); now=time.time(); previous=LIVE["pump_on"]; was_empty=LIVE["reading"] is None; LIVE.update({"reading":body.model_dump(),"last_seen":now,"pump_on":body.pump_on,"mode":body.mode,"reason":body.reason,"rssi":body.rssi,"uptime_s":body.uptime_s,"fw":body.fw,"fault":body.fault,"pending":False})
    if round(now)%30<5 or was_empty:
        c=conn(); c.execute("INSERT INTO readings(ts,soil_raw,soil_pct,temp_c,humidity,pump_on,rssi,fault,reason) VALUES(?,?,?,?,?,?,?,?,?)",(now,body.soil_raw,body.soil_pct,body.temp_c,body.humidity,int(body.pump_on),body.rssi,body.fault,body.reason)); c.commit(); c.close()
    if previous!=body.pump_on: add_event("pump","Pump {}: {}".format("started" if body.pump_on else "stopped",body.reason)); alert("info","pump_started" if body.pump_on else "pump_stopped",body.reason)
    s=settings(); prefs=s["alert_prefs"]
    if body.fault: alert("critical","sensor_fault",body.fault)
    if body.reason == "max run reached": alert("critical","pump_max_run","Pump safety stop: maximum run reached")
    if body.soil_pct<s["soil_on_below"] and prefs.get("soil_dry",True): alert("warning","soil_dry",f"Soil is dry at {body.soil_pct:.0f}%")
    if body.temp_c is not None and body.temp_c>prefs.get("temp_high",99): alert("warning","temperature_high",f"Temperature is {body.temp_c:.1f}°C")
    if body.humidity is not None and body.humidity>prefs.get("humidity_high",99): alert("warning","humidity_high",f"Humidity is {body.humidity:.0f}%")
    return desired()
@app.get("/api/settings")
async def get_settings(request:Request):
    await user(request); d=settings(); d["live_raw"]=(LIVE.get("reading") or {}).get("soil_raw"); return d
@app.put("/api/settings")
async def put_settings(body:SettingModel,request:Request): await user(request); d=body.model_dump(); base=settings(); base.update(d); save_settings(base); return base
@app.post("/api/control")
async def control(body:Control,request:Request):
    await user(request); d=settings(); d["mode"]=body.mode; d["manual_pump"]=bool(body.pump) if body.mode=="manual" else False; d["manual_until_epoch"]=int(time.time()+body.minutes*60) if d["manual_pump"] else 0; save_settings(d); LIVE["pending"]=True; return desired()
@app.post("/api/calibrate")
async def calibrate(body:dict,request:Request):
    await user(request); point=body.get("point"); raw=(LIVE.get("reading") or {}).get("soil_raw");
    if point not in ("dry","wet") or raw is None: raise HTTPException(400,"No current soil reading")
    d=settings(); d[point+"_raw"]=int(raw); save_settings(d); return d
def rows_for(rng):
    seconds={"1h":3600,"24h":86400,"7d":604800,"30d":2592000}.get(rng,86400); c=conn(); rows=c.execute("SELECT * FROM readings WHERE ts>? ORDER BY ts",(time.time()-seconds,)).fetchall(); c.close()
    step=max(1,(len(rows)+299)//300); return [dict(r) for r in rows[::step]]
@app.get("/api/history")
async def history(request:Request,range:str="24h"): await user(request); return {"points":rows_for(range)}
@app.get("/api/history.csv")
async def history_csv(request:Request,range:str="24h"):
    await user(request); out=io.StringIO(); w=csv.DictWriter(out,fieldnames=["ts","soil_raw","soil_pct","temp_c","humidity","pump_on","rssi","fault","reason"]); w.writeheader(); w.writerows(rows_for(range)); return StreamingResponse(iter([out.getvalue()]),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=agrosmart-history.csv"})
@app.get("/api/alerts")
async def alerts(request:Request,limit:int=50):
    await user(request); c=conn(); rows=[dict(x) for x in c.execute("SELECT * FROM alerts ORDER BY ts DESC LIMIT ?",(min(limit,100),))]; c.close(); return {"alerts":rows}
@app.post("/api/alerts/read")
async def read_alerts(request:Request): await user(request); c=conn(); c.execute("UPDATE alerts SET read=1"); c.commit(); c.close(); return {"ok":True}
@app.get("/api/events")
async def events(request:Request): await user(request); c=conn(); rows=[dict(x) for x in c.execute("SELECT * FROM events ORDER BY ts DESC LIMIT 8")]; c.close(); return {"events":rows}
app.mount("/",StaticFiles(directory=ROOT/"public",html=True),name="public")
