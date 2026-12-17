/*
  AgroSmart ESP32 Dev Module
  HW-080 soil sensor + DHT22 + relay over Bluetooth Low Energy.

  Arduino libraries:
    - DHT sensor library by Adafruit
    - Adafruit Unified Sensor
  BLE2902/BLEDevice/BLEServer/BLEUtils come from the ESP32 board package.

  Wiring:
    HW-080 AO  -> GPIO34, VCC -> 3.3V, GND -> GND
    DHT22 DATA -> GPIO4,  VCC -> 3.3V, GND -> GND
    Relay IN   -> GPIO26, relay power as specified, shared GND
  Power LED  -> GPIO23 through a resistor
  BLE LED    -> GPIO22 through a resistor
*/
#include <Arduino.h>
#include <RTOS.h>       // Fix ESP32 BLE library conflict
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include <DHT.h>

const int SOIL_PIN = 34;
const int DHT_PIN = 4;
const int RELAY_PIN = 26;
#define LED1_PIN 23
#define LED2_PIN 22
const bool RELAY_ACTIVE_LOW = true;
const int DHT_TYPE = DHT22;
const int DRY_RAW = 3200;
const int WET_RAW = 1400;
const int START_BELOW_PERCENT = 35;
const unsigned long SAMPLE_INTERVAL_MS = 2000;
const unsigned long BLE_LED_BLINK_INTERVAL_MS = 500;

const char* DEVICE_NAME = "AgroSmart ESP32";
const char* DEVICE_ID = "esp32dev-hw080";
const char* FIRMWARE_VERSION = "ble-hw080-dht22-1.0.0";

static const char* SERVICE_UUID = "7b7a0001-5a11-4f2b-9c90-7a6a4f6d1001";
static const char* TELEMETRY_UUID = "7b7a0002-5a11-4f2b-9c90-7a6a4f6d1001";
static const char* CONTROL_UUID = "7b7a0003-5a11-4f2b-9c90-7a6a4f6d1001";

BLECharacteristic* telemetry;
DHT dht(DHT_PIN, DHT_TYPE);
volatile bool connected = false;
bool relayOn = false;
float temperatureC = NAN;
float humidityPct = NAN;
unsigned long lastSample = 0;
unsigned long lastBleLedToggle = 0;
bool bleLedState = false;

void setRelay(bool on);

void updateStatusLeds() {
  digitalWrite(LED1_PIN, HIGH);
  if (connected) {
    bleLedState = true;
    digitalWrite(LED2_PIN, HIGH);
    return;
  }
  if (millis() - lastBleLedToggle >= BLE_LED_BLINK_INTERVAL_MS) {
    lastBleLedToggle = millis();
    bleLedState = !bleLedState;
    digitalWrite(LED2_PIN, bleLedState ? HIGH : LOW);
  }
}

class ServerEvents : public BLEServerCallbacks {
  void onConnect(BLEServer*) override { connected = true; updateStatusLeds(); }
  void onDisconnect(BLEServer* server) override {
    connected = false;
    lastBleLedToggle = millis();
    delay(100);
    updateStatusLeds();
    server->startAdvertising();
  }
};

class ControlEvents : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* characteristic) override {
    String command = characteristic->getValue().c_str();
    if (command.indexOf("\"pump\":true") >= 0) setRelay(true);
    if (command.indexOf("\"pump\":false") >= 0) setRelay(false);
  }
};

void setRelay(bool on) {
  relayOn = on;
  digitalWrite(RELAY_PIN, RELAY_ACTIVE_LOW ? !on : on);
}

int readSoilRaw() {
  long total = 0;
  for (int i = 0; i < 10; i++) {
    total += analogRead(SOIL_PIN);
    delay(3);
  }
  return static_cast<int>(total / 10);
}

int soilPercent(int raw) {
  return constrain(map(raw, DRY_RAW, WET_RAW, 0, 100), 0, 100);
}

String makeTelemetry(int raw, int moisture) {
  String json = "{\"deviceId\":\"" + String(DEVICE_ID) + "\",\"raw\":" + String(raw);
  json += ",\"moisturePct\":" + String(moisture);
  json += ",\"tempC\":" + (isnan(temperatureC) ? String("null") : String(temperatureC, 1));
  json += ",\"humidityPct\":" + (isnan(humidityPct) ? String("null") : String(humidityPct, 1));
  json += ",\"pumpOn\":" + String(relayOn ? "true" : "false");
  json += ",\"mode\":\"manual\",\"uptimeSec\":" + String(millis() / 1000);
  json += ",\"fw\":\"" + String(FIRMWARE_VERSION) + "\"}";
  return json;
}

void startBle() {
  BLEDevice::init(DEVICE_NAME);
  BLEServer* server = BLEDevice::createServer();
  server->setCallbacks(new ServerEvents());
  BLEService* service = server->createService(SERVICE_UUID);

  telemetry = service->createCharacteristic(TELEMETRY_UUID, BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
  telemetry->addDescriptor(new BLE2902());

  BLECharacteristic* control = service->createCharacteristic(CONTROL_UUID, BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_WRITE_NR);
  control->setCallbacks(new ControlEvents());

  telemetry->setValue("{\"status\":\"ready\"}");
  service->start();
  BLEAdvertising* advertising = BLEDevice::getAdvertising();
  advertising->addServiceUUID(SERVICE_UUID);
  advertising->setScanResponse(true);
  BLEDevice::startAdvertising();
}

void setup() {
  Serial.begin(115200);
  pinMode(SOIL_PIN, INPUT);
  pinMode(RELAY_PIN, OUTPUT);
  pinMode(LED1_PIN, OUTPUT);
  pinMode(LED2_PIN, OUTPUT);
  analogReadResolution(12);
  digitalWrite(LED1_PIN, HIGH);
  digitalWrite(LED2_PIN, LOW);
  setRelay(false);
  dht.begin();
  startBle();
  Serial.println("AgroSmart BLE ready. Connect from Chrome or Edge.");
}

void loop() {
  updateStatusLeds();
  if (millis() - lastSample < SAMPLE_INTERVAL_MS) {
    delay(10);
    return;
  }
  lastSample = millis();

  int raw = readSoilRaw();
  int moisture = soilPercent(raw);
  temperatureC = dht.readTemperature();
  humidityPct = dht.readHumidity();

  if (moisture < START_BELOW_PERCENT) setRelay(true);
  if (moisture >= START_BELOW_PERCENT + 10) setRelay(false);

  String packet = makeTelemetry(raw, moisture);
  telemetry->setValue(packet.c_str());
  if (connected) telemetry->notify();
  Serial.printf("soil=%d%% temp=%.1fC humidity=%.1f%% relay=%s\n", moisture, temperatureC, humidityPct, relayOn ? "ON" : "OFF");
}
