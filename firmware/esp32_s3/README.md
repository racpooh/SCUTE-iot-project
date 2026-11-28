# ESP32-S3 Sensor Node Firmware

Matches **Sheet 1 (ESP32-S3-DevKitC-1 N16R8)** in the Smart Locker Wiring schematic:

| Component | Pin on ESP32-S3 | Notes |
| :--- | :--- | :--- |
| Servo `MG90S` | `GPIO4` | PWM 50Hz (`ESP32Servo`) |
| Ultrasonic `HC-SR04` | `TRIG: GPIO5`, `ECHO: GPIO6` | `ECHO` via 1kΩ / 2kΩ voltage divider |
| Reed Switch `KY-021` | `GPIO8` | `INPUT_PULLUP` |
| `LDR` 4-pin module | `AO: GPIO1`, `DO: GPIO2` | 3.3V only, ADC1 works with WiFi |
| Relay `SRD-05VDC` → `5V LED` | `GPIO9` | Flip `RELAY_ACTIVE_LOW` if needed |
| Passive Buzzer | `GPIO10` | `tone()` / LEDC PWM |

## Flashing Steps (Arduino IDE)
1. Install **ESP32 by Espressif Systems** board package.
2. Select Board: **ESP32S3 Dev Module** (USB CDC On Boot: Enabled if using native USB).
3. Install Libraries from Library Manager:
   - `PubSubClient`
   - `ArduinoJson` (v7+)
   - `ESP32Servo`
4. Open `esp32_smart_locker.ino` and update `WIFI_SSID`, `WIFI_PASS`, and `MQTT_HOST` (your AWS EC2 public IP).
5. Upload via USB-C (COM) and open Serial Monitor at `115200` baud.
