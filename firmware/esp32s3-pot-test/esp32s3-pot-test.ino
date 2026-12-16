/*
  AgroSmart ESP32-S3 BLE bench test

  Install the Arduino libraries: "DHT sensor library" by Adafruit and
  "Adafruit Unified Sensor". BLE is included with the ESP32 Arduino core.

  XIAO ESP32-S3 wiring:
    HW-080 AO -> GPIO1/A0
    DHT22 DATA -> GPIO3/D2
    relay IN -> GPIO2/D1

  Classic ESP32 Dev Module wiring:
    HW-080 AO -> GPIO34
    DHT22 DATA -> GPIO4
    relay IN -> GPIO26

  Power the HW-080 and DHT22 from 3.3V, connect all grounds, and use a
  suitable relay module/driver for a pump. Never drive a pump directly from GPIO.
*/
#include <Arduino.h>
#include <BLE2902.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <DHT.h>

#if defined(CONFIG_IDF_TARGET_ESP32S3)
const int SOIL_SENSOR_PIN = 1;
const int DHT22_PIN = 3;
const int RELAY_PIN = 2;
#else
const int SOIL_SENSOR_PIN = 34;
const int DHT22_PIN = 4;
const int RELAY_PIN = 26;
#endif
const int DHT_TYPE = DHT22;
const bool RELAY_ACTIVE_LOW = true;
const int DRY_RAW = 3200;
const int WET_RAW = 1400;
const int START_BELOW_PERCENT = 35;
const unsigned long REPORT_INTERVAL_MS = 2000;
const char* DEVICE_NAME = "AgroSmart ESP32-S3";
const char* DEVICE_ID = "esp32s3-pot-test";
const char* FIRMWARE_VERSION = "ble-dht22-1.0.0";

static const char* SERVICE_UUID = "7b7a0001-5a11-4f2b-9c90-7a6a4f6d1001";
static const char* TELEMETRY_UUID = "7b7a0002-5a11-4f2b-9c90-7a6a4f6d1001";
static const char* CONTROL_UUID = "7b7a0003-5a11-4f2b-9c90-7a6a4f6d1001";

BLECharacteristic* telemetryCharacteristic;
bool deviceConnected = false;
bool ledOn = false;
float temperatureC = NAN;
float humidityPct = NAN;
unsigned long lastReport = 0;
DHT dht(DHT22_PIN, DHT_TYPE);
void setLed(bool on);

class ServerCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer*) override { deviceConnected = true; }
  void onDisconnect(BLEServer* server) override {
    deviceConnected = false;
    delay(100);
    server->startAdvertising();
  }
};

class ControlCallbacks : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* characteristic) override {
    String command = characteristic->getValue().c_str();
    if (command.indexOf("\"pump\":true") >= 0) setLed(true);
    if (command.indexOf("\"pump\":false") >= 0) setLed(false);
  }
};

void setLed(bool on) {
  ledOn = on;
  digitalWrite(RELAY_PIN, RELAY_ACTIVE_LOW ? !on : on);
}

int readPotentiometerRaw() {
  long total = 0;
  for (int i = 0; i < 10; i++) {
    total += analogRead(SOIL_SENSOR_PIN);
    delay(3);
  }
  return static_cast<int>(total / 10);
}

int rawToPercent(int raw) {
  return constrain(map(raw, DRY_RAW, WET_RAW, 0, 100), 0, 100);
}

String telemetryJson(int raw, int moisturePercent) {
  String payload = "{\"deviceId\":\"" + String(DEVICE_ID) + "\",\"raw\":" + String(raw);
  payload += ",\"moisturePct\":" + String(moisturePercent);
  payload += ",\"tempC\":" + (isnan(temperatureC) ? String("null") : String(temperatureC, 1));
  payload += ",\"humidityPct\":" + (isnan(humidityPct) ? String("null") : String(humidityPct, 1));
  payload += ",\"pumpOn\":" + String(ledOn ? "true" : "false");
  payload += ",\"mode\":\"manual\",\"uptimeSec\":" + String(millis() / 1000);
  payload += ",\"fw\":\"" + String(FIRMWARE_VERSION) + "\"}";
  return payload;
}

void setupBle() {
  BLEDevice::init(DEVICE_NAME);
  BLEServer* server = BLEDevice::createServer();
  server->setCallbacks(new ServerCallbacks());
  BLEService* service = server->createService(SERVICE_UUID);
  telemetryCharacteristic = service->createCharacteristic(TELEMETRY_UUID, BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
  telemetryCharacteristic->addDescriptor(new BLE2902());
  BLECharacteristic* control = service->createCharacteristic(CONTROL_UUID, BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_WRITE_NR);
  control->setCallbacks(new ControlCallbacks());
  telemetryCharacteristic->setValue("{\"status\":\"ready\"}");
  service->start();
  BLEAdvertising* advertising = BLEDevice::getAdvertising();
  advertising->addServiceUUID(SERVICE_UUID);
  advertising->setScanResponse(true);
  advertising->setMinPreferred(0x06);
  advertising->setMinPreferred(0x12);
  BLEDevice::startAdvertising();
}

void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  pinMode(SOIL_SENSOR_PIN, INPUT);
  analogReadResolution(12);
  setLed(false);
  Serial.begin(115200);
  dht.begin();
  setupBle();
  Serial.println("AgroSmart BLE ready. Open the dashboard Device page and connect.");
}

void loop() {
  if (millis() - lastReport < REPORT_INTERVAL_MS) {
    delay(10);
    return;
  }
  lastReport = millis();
  int raw = readPotentiometerRaw();
  int moisturePercent = rawToPercent(raw);
  temperatureC = dht.readTemperature();
  humidityPct = dht.readHumidity();
  if (moisturePercent < START_BELOW_PERCENT) setLed(true);
  if (moisturePercent >= START_BELOW_PERCENT + 10) setLed(false);
  String payload = telemetryJson(raw, moisturePercent);
  telemetryCharacteristic->setValue(payload.c_str());
  if (deviceConnected) telemetryCharacteristic->notify();
  Serial.printf("soil=%d%% temp=%.1fC humidity=%.1f%% relay=%s ble=%s\n", moisturePercent, temperatureC, humidityPct, ledOn ? "ON" : "OFF", deviceConnected ? "connected" : "advertising");
}
