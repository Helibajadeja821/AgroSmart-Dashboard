/*
  AgroSmart Arduino IDE firmware.
  Install ESP32 by Espressif, ArduinoJson, WiFiManager and Preferences.
  Copy this file to a folder named esp32-irrigation, edit only SERVER_BASE_URL,
  then select ESP32 Dev Module and Upload. WiFi and device keys are provisioned
  into NVS at first boot; the pump is forced OFF before WiFi starts.
*/
#include <Arduino.h>
#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiManager.h>
#include <esp_task_wdt.h>

const char* SERVER_BASE_URL = "http://192.168.1.10:8000";
const int SOIL_AO_PIN=34, SOIL_POWER_PIN=27, RELAY_PIN=26, BOOT_PIN=0, LED_PIN=2;
const bool RELAY_ACTIVE_LOW=true; const char* FW="1.0.0";
Preferences prefs; String deviceId, deviceKey, baseUrl=SERVER_BASE_URL; JsonDocument config;
bool pump=false, paired=false; unsigned long started,lastSample,lastTelemetry,lastConfig,lastCommand,waterStarted,lastOff;
enum State { IDLE, WATERING, COOLDOWN, FAULT }; State state=IDLE;

void off(){ digitalWrite(RELAY_PIN,RELAY_ACTIVE_LOW?HIGH:LOW); pump=false; }
void setPump(bool on){ digitalWrite(RELAY_PIN,RELAY_ACTIVE_LOW?!on:on); pump=on; state=on?WATERING:COOLDOWN; if(!on)lastOff=millis(); }
int readRaw(){ digitalWrite(SOIL_POWER_PIN,HIGH); delay(20); int values[10],lo=4095,hi=0; long sum=0; for(int i=0;i<10;i++){values[i]=analogRead(SOIL_AO_PIN);lo=min(lo,values[i]);hi=max(hi,values[i]);sum+=values[i];delay(5);} digitalWrite(SOIL_POWER_PIN,LOW); return (sum-lo-hi)/8; }
bool fault(int raw){return raw<50||raw>4090;}
int moisture(int raw){int dry=config["calibration"]["dryRaw"]|3200,wet=config["calibration"]["wetRaw"]|1400;return constrain(map(raw,dry,wet,0,100),0,100);}
bool http(const String& method,const String& path,const String& body,String& output){if(WiFi.status()!=WL_CONNECTED)return false;HTTPClient client;String url=baseUrl+path;client.begin(url);client.addHeader("Content-Type","application/json");client.addHeader("x-device-id",deviceId);client.addHeader("x-device-key",deviceKey);int code=method=="GET"?client.GET():client.POST(body);if(code>0)output=client.getString();client.end();return code>=200&&code<300;}
void event(const char* type,const char* reason,float value=-1){JsonDocument d;d["deviceId"]=deviceId;d["type"]=type;d["reason"]=reason;d["ts"]=(long)(millis()/1000);if(value>=0)d["value"]=value;String body,out;serializeJson(d,body);http("POST","/api/device/event",body,out);}
void pair(){if(deviceKey.length()){paired=true;return;}String body,out;JsonDocument req;req["deviceId"]=deviceId;req["fw"]=FW;serializeJson(req,body);if(!http("POST","/api/device/pair/request",body,out))return;JsonDocument r;if(deserializeJson(r,out))return;Serial.print("Pairing code: ");Serial.println((const char*)r["code"]);delay(3000);if(!http("GET","/api/device/pair/status?deviceId="+deviceId,"",out))return;JsonDocument s;if(!deserializeJson(s,out)&&String((const char*)s["status"])=="paired"){deviceKey=(const char*)s["deviceKey"];prefs.begin("agro",false);prefs.putString("key",deviceKey);prefs.end();paired=true;}}
void getConfig(){String out;if(http("GET","/api/device/config?v="+String((int)(config["version"]|0)),"",out)){JsonDocument next;if(!deserializeJson(next,out))config=next;}}
void sendTelemetry(int raw,int pct){JsonDocument d;d["deviceId"]=deviceId;d["raw"]=raw;d["moisturePct"]=pct;d["pumpOn"]=pump;d["mode"]=state==FAULT?"fault":pump?"auto":"idle";d["rssi"]=WiFi.RSSI();d["uptimeSec"]=(millis()-started)/1000;d["fw"]=FW;String body,out;serializeJson(d,body);http("POST","/api/device/telemetry",body,out);}
void control(int pct,int raw){if(fault(raw)){off();state=FAULT;event("error","sensor fault");return;}int start=config["startBelowPct"]|35,stop=config["stopAbovePct"]|60,maxRun=config["maxRunSec"]|120,minOff=config["minOffSec"]|600;if(pump&&((millis()-waterStarted)/1000>=maxRun||pct>stop)){setPump(false);event("max_run_stop","safety limit");}else if(!pump&&state!=FAULT&&pct<start&&(millis()-lastOff)/1000>=minOff){setPump(true);waterStarted=millis();event("pump_start","soil below threshold");}}
void setup(){off();pinMode(RELAY_PIN,OUTPUT);pinMode(SOIL_POWER_PIN,OUTPUT);pinMode(LED_PIN,OUTPUT);pinMode(BOOT_PIN,INPUT_PULLUP);Serial.begin(115200);started=millis();prefs.begin("agro",false);deviceId=prefs.getString("id",String((uint32_t)ESP.getEfuseMac(),HEX));deviceKey=prefs.getString("key","");baseUrl=prefs.getString("server",SERVER_BASE_URL);prefs.end();if(digitalRead(BOOT_PIN)==LOW){prefs.begin("agro",false);prefs.clear();prefs.end();deviceKey="";}WiFiManager wm;if(WiFi.SSID().isEmpty()){off();wm.startConfigPortal(("AgroSmart-"+deviceId.substring(deviceId.length()-4)).c_str());}else WiFi.begin();pair();event("boot","device booted");esp_task_wdt_init(30,true);esp_task_wdt_add(NULL);}
void loop(){esp_task_wdt_reset();if(!WiFi.isConnected()){off();digitalWrite(LED_PIN,(millis()/150)%2);WiFi.reconnect();delay(100);return;}if(!paired){off();pair();delay(100);return;}if(millis()-lastSample>=5000){lastSample=millis();int raw=readRaw();control(moisture(raw),raw);if(millis()-lastTelemetry>=30000){lastTelemetry=millis();sendTelemetry(raw,moisture(raw));}}if(millis()-lastConfig>=60000){lastConfig=millis();getConfig();}delay(10);}
