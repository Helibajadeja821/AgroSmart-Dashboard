# Direct ESP32 BLE connection

The firmware in `firmware/esp32-ble-dht22/esp32-ble-dht22.ino` connects directly to the browser over Bluetooth Low Energy. It does not use Wi-Fi, HTTPS, a server URL, pairing codes, or device keys.

## Hardware

- XIAO ESP32-S3: HW-080 AO GPIO1/A0, DHT22 GPIO3/D2, relay/LED GPIO2/D1
- Classic ESP32 Dev Module: HW-080 AO GPIO34, DHT22 GPIO4, relay IN GPIO26
- Classic ESP32 Dev Module status LEDs: power LED GPIO23 (steady on), BLE LED GPIO22 (blinks while disconnected and stays on after BLE connects). Use a resistor in series with each LED.
- HW-080 and DHT22 VCC to 3.3V, with all grounds connected
- Power the relay module as specified; never drive a pump directly from an ESP32 pin

## Firmware

In Arduino IDE, install the ESP32 board package and these libraries:

- DHT sensor library by Adafruit
- Adafruit Unified Sensor

Open the sketch, select either **XIAO ESP32-S3** or **ESP32 Dev Module**, upload it, and open Serial Monitor at 115200 baud. The sketch selects the correct soil, DHT22, and relay pins automatically. The initial HW-080 calibration is dry `3200` and wet `1400`; adjust `DRY_RAW` and `WET_RAW` after observing your sensor values.

## Dashboard

Open the dashboard over HTTPS in Chrome or Edge, visit **Device**, select **Connect over BLE**, and choose **AgroSmart ESP32-S3**. The page receives soil moisture, temperature, humidity, pump state, and uptime notifications. The relay/LED can be toggled from the same page.

Web Bluetooth requires a secure origin and is not supported by every browser. The device must be powered and advertising before selecting it. BLE is a direct local connection; it does not provide remote/cloud telemetry or durable history by itself.
