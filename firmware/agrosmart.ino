/* AgroSmart ESP32 firmware. Edit this configuration block before flashing. */
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <Preferences.h>
#include <esp_task_wdt.h>

const char* WIFI_SSID = "YOUR_WIFI_SSID"; // WIFI
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD"; // WIFI
const char* SERVER_URL = "http://192.168.1.10:8000"; // SERVER_URL
const char* DEVICE_TOKEN = "change-me";
const unsigned long SYNC_INTERVAL_MS = 5000;
#define SOIL2_PIN 35
#define DHT_PIN 4
#define RELAY_PIN 26
#define DHT_TYPE DHT22
#define RELAY_ACTIVE_LOW 1
const char* FW_VERSION = "1.0.0";

DHT dht(DHT_PIN, DHT_TYPE); Preferences prefs; unsigned long lastSync=0,lastDht=0,lastPumpChange=0,lastOff=0,bootMs; float tempC=NAN,humidity=NAN; int dhtFails=0; bool pump=false; String reason="boot";
struct Config { String mode="auto"; bool manual=false; unsigned long manualUntil=0; int onBelow=35,offAbove=60,maxRun=900,minOff=120,dry=3200,wet=1400; JsonArray schedule; } cfg;
DynamicJsonDocument desiredDoc(8192);
void setPump(bool on,const String& why){ if(on==pump || (millis()-lastPumpChange<5000)) return; pump=on; reason=why; lastPumpChange=millis(); if(on){} else lastOff=millis(); digitalWrite(RELAY_PIN, RELAY_ACTIVE_LOW ? !on : on); Serial.printf("Pump %s: %s\n",on?"ON":"OFF",why.c_str()); }
int soilRaw(){ analogSetPinAttenuation(SOIL2_PIN,ADC_11db); long sum=0; for(int i=0;i<16;i++){sum+=analogRead(SOIL2_PIN); delayMicroseconds(300);} return sum/16; }
int soilPct(int raw){ return constrain(map(raw,cfg.dry,cfg.wet,0,100),0,100); }
bool sensorFault(int raw){ return raw<50||raw>4090||dhtFails>=5; }
void loadConfig(){ prefs.begin("agro",false); cfg.dry=prefs.getInt("dry",3200); cfg.wet=prefs.getInt("wet",1400); cfg.onBelow=prefs.getInt("on",35); cfg.offAbove=prefs.getInt("off",60); cfg.maxRun=prefs.getInt("max",900); cfg.minOff=prefs.getInt("minoff",120); prefs.end(); }
void saveConfig(){ prefs.begin("agro",false); prefs.putInt("dry",cfg.dry); prefs.putInt("wet",cfg.wet); prefs.putInt("on",cfg.onBelow); prefs.putInt("off",cfg.offAbove); prefs.putInt("max",cfg.maxRun); prefs.putInt("minoff",cfg.minOff); prefs.end(); }
void readDht(){ if(millis()-lastDht<2000)return; lastDht=millis(); float t=dht.readTemperature(),h=dht.readHumidity(); if(isnan(t)||isnan(h)) dhtFails++; else {tempC=t;humidity=h;dhtFails=0;} }
bool scheduled(unsigned long epoch){ if(!desiredDoc["schedule"].is<JsonArray>())return false; struct tm tmv; time_t t=epoch; gmtime_r(&t,&tmv); int minute=tmv.tm_hour*60+tmv.tm_min; for(JsonObject s:desiredDoc["schedule"].as<JsonArray>()){if(!s["enabled"]||s["minutes"]==0)continue; bool day=false;for(int d:s["days"].as<JsonArray>())if(d==tmv.tm_wday)day=true;int hh,mm;if(day&&sscanf(s["time"]|"00:00","%d:%d",&hh,&mm)==2&&minute>=hh*60+mm&&minute<hh*60+mm+(int)s["minutes"]) {reason="schedule "+String(s["time"].as<const char*>());return true;}}return false; }
void autoControl(int soil,unsigned long epoch,int raw){ if(sensorFault(raw)&&pump){setPump(false,"sensor fault");return;} unsigned long runtime=pump?(millis()-lastPumpChange)/1000:0; if(runtime>=cfg.maxRun){setPump(false,"max run reached");return;} if(cfg.mode=="manual"){if(cfg.manual&&epoch<cfg.manualUntil)setPump(true,"manual");else if(pump)setPump(false,"manual timer ended");return;} if(pump && soil>=cfg.offAbove)setPump(false,"soil reached "+String(cfg.offAbove)+"%"); else if(!pump && ((soil<cfg.onBelow && (millis()-lastOff)/1000>=cfg.minOff)||scheduled(epoch))) setPump(true,reason.length()?reason:("soil below "+String(cfg.onBelow)+"%")); }
bool sync(){ String url=String(SERVER_URL)+"/api/device/sync"; HTTPClient http; WiFiClient plain; WiFiClientSecure secure; if(url.startsWith("https://")){secure.setInsecure();http.begin(secure,url);}else http.begin(plain,url); http.setTimeout(4000); http.addHeader("Content-Type","application/json");http.addHeader("X-Device-Token",DEVICE_TOKEN);int raw=soilRaw(),pct=soilPct(raw); DynamicJsonDocument doc(1024);doc["soil_raw"]=raw;doc["soil_pct"]=pct;doc["temp_c"]=isnan(tempC)?JsonVariant():tempC;doc["humidity"]=isnan(humidity)?JsonVariant():humidity;doc["pump_on"]=pump;doc["mode"]=cfg.mode;doc["rssi"]=WiFi.RSSI();doc["uptime_s"]=(millis()-bootMs)/1000;doc["fw"]=FW_VERSION;doc["fault"]=sensorFault(raw)?"sensor fault":JsonVariant();doc["reason"]=reason;String body;serializeJson(doc,body);int code=http.POST(body);if(code==200){String response=http.getString();deserializeJson(desiredDoc,response);cfg.mode=desiredDoc["mode"]|"auto";cfg.manual=desiredDoc["manual_pump"]|false;cfg.manualUntil=(unsigned long)(desiredDoc["manual_until_epoch"]|0);cfg.onBelow=desiredDoc["soil_on_below"]|35;cfg.offAbove=desiredDoc["soil_off_above"]|60;cfg.maxRun=desiredDoc["max_run_s"]|900;cfg.minOff=desiredDoc["min_off_s"]|120;cfg.dry=desiredDoc["dry_raw"]|cfg.dry;cfg.wet=desiredDoc["wet_raw"]|cfg.wet;saveConfig();http.end();autoControl(pct,(desiredDoc["server_epoch"]|0)+(desiredDoc["tz_offset_s"]|0),raw);return true;}http.end();autoControl(pct,millis()/1000,raw);return false; }
void connectWifi(){static unsigned long retry=0;if(WiFi.status()==WL_CONNECTED)return;if(millis()<retry)return;WiFi.begin(WIFI_SSID,WIFI_PASS);retry=millis()+15000;}
void setup(){Serial.begin(115200);pinMode(RELAY_PIN,OUTPUT);digitalWrite(RELAY_PIN,RELAY_ACTIVE_LOW?HIGH:LOW);dht.begin();loadConfig();bootMs=millis();esp_task_wdt_init(15,true);esp_task_wdt_add(NULL);}
void loop(){esp_task_wdt_reset();connectWifi();readDht();if(millis()-lastSync>=SYNC_INTERVAL_MS){lastSync=millis();if(WiFi.status()==WL_CONNECTED)sync();else autoControl(soilPct(soilRaw()),millis()/1000,soilRaw());}delay(20);}
