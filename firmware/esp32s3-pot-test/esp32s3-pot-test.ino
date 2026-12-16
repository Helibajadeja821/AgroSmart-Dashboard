/*
  AgroSmart ESP32-S3 bench test

  Hardware for this test:
    10k potentiometer: one outer pin to 3.3V, the other to GND, wiper to A0
    LED: D1 through a 220 ohm resistor to LED anode, LED cathode to GND

  This sketch tests WiFi, the AgroSmart health endpoint, ADC readings, and
  relay-style output behavior. It is not the production irrigation firmware.
*/
#include <Arduino.h>
#include <HTTPClient.h>
#include <WiFi.h>

// Edit these values before uploading.
const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* SERVER_BASE_URL = "http://192.168.1.10:8000";

// XIAO ESP32-S3: A0/D0 = GPIO1 (ADC), D1 = GPIO2 (external LED output).
const int POTENTIOMETER_PIN = 1;
const int LED_RELAY_PIN = 2;
const bool LED_ACTIVE_HIGH = true;
const int START_BELOW_PERCENT = 35;
const unsigned long REPORT_INTERVAL_MS = 10000;

// Leave empty to test only WiFi and /api/health. Fill after dashboard pairing
// to post telemetry to /api/device/telemetry.
const char* DEVICE_ID = "esp32s3-pot-test";
const char* DEVICE_KEY = "";
const char* FIRMWARE_VERSION = "pot-test-1.0.0";

unsigned long lastReport = 0;
bool ledOn = false;

void setLed(bool on) {
  ledOn = on;
  digitalWrite(LED_RELAY_PIN, LED_ACTIVE_HIGH ? on : !on);
}

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.printf("Connecting to WiFi: %s\n", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  unsigned long started = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - started < 20000) {
    setLed(!ledOn);
    Serial.print(".");
    delay(250);
  }
  setLed(false);
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("WiFi connected. IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("WiFi connection failed. Retrying later.");
  }
}

int readPotentiometerRaw() {
  const int samples = 10;
  long total = 0;

  for (int i = 0; i < samples; i++) {
    total += analogRead(POTENTIOMETER_PIN);
    delay(5);
  }

  return static_cast<int>(total / samples);
}

int rawToPercent(int raw) {
  // Turn the knob clockwise toward 3.3V into a higher moisture percentage.
  return constrain(map(raw, 0, 4095, 0, 100), 0, 100);
}

void checkHealth() {
  HTTPClient http;
  String url = String(SERVER_BASE_URL) + "/api/health";
  http.begin(url);
  int status = http.GET();

  if (status > 0) {
    Serial.printf("Health endpoint: HTTP %d\n", status);
  } else {
    Serial.printf("Health request failed: %s\n", http.errorToString(status).c_str());
  }
  http.end();
}

void postTelemetry(int raw, int moisturePercent) {
  if (strlen(DEVICE_KEY) == 0) {
    Serial.println("Telemetry skipped: pair this device and add DEVICE_KEY first.");
    return;
  }

  HTTPClient http;
  String url = String(SERVER_BASE_URL) + "/api/device/telemetry";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("x-device-id", DEVICE_ID);
  http.addHeader("x-device-key", DEVICE_KEY);

  String payload = "{";
  payload += "\"deviceId\":\"" + String(DEVICE_ID) + "\",";
  payload += "\"raw\":" + String(raw) + ",";
  payload += "\"moisturePct\":" + String(moisturePercent) + ",";
  payload += "\"pumpOn\":" + String(ledOn ? "true" : "false") + ",";
  payload += "\"mode\":\"manual\",";
  payload += "\"rssi\":" + String(WiFi.RSSI()) + ",";
  payload += "\"uptimeSec\":" + String(millis() / 1000) + ",";
  payload += "\"fw\":\"" + String(FIRMWARE_VERSION) + "\"}";

  int status = http.POST(payload);
  Serial.printf("Telemetry: HTTP %d\n", status);
  if (status > 0) Serial.println(http.getString());
  http.end();
}

void setup() {
  // Safe output state before networking starts.
  pinMode(LED_RELAY_PIN, OUTPUT);
  setLed(false);
  pinMode(POTENTIOMETER_PIN, INPUT);
  analogReadResolution(12);

  Serial.begin(115200);
  delay(300);
  Serial.println("\nAgroSmart ESP32-S3 potentiometer test");
  connectWiFi();
}

void loop() {
  connectWiFi();

  if (millis() - lastReport < REPORT_INTERVAL_MS) {
    delay(20);
    return;
  }
  lastReport = millis();

  int raw = readPotentiometerRaw();
  int moisturePercent = rawToPercent(raw);
  setLed(moisturePercent < START_BELOW_PERCENT);

  Serial.printf("raw=%d moisture=%d%% led=%s rssi=%d\n", raw, moisturePercent, ledOn ? "ON" : "OFF", WiFi.RSSI());
  checkHealth();
  postTelemetry(raw, moisturePercent);
}
