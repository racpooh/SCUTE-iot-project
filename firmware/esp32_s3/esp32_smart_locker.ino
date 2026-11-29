/*
 * Smart Locker — ESP32-S3 Sensor Node Firmware (2110575 IoT Systems)
 * Board: ESP32-S3-DevKitC-1 (N16R8)
 *
 * Pinout (exact match to Smart Locker Wiring schematic Sheet 1):
 *   - M1  Servo MG90S      : GPIO4  (PWM 50Hz)
 *   - U2  HC-SR04 TRIG     : GPIO5
 *   - U2  HC-SR04 ECHO     : GPIO6  (via 1k/2k voltage divider)
 *   - S1  Reed Switch KY-021: GPIO8 (INPUT_PULLUP)
 *   - U3  LDR AO (ADC1)    : GPIO1
 *   - U3  LDR DO (optional): GPIO2
 *   - K1  Relay SRD-05VDC  : GPIO9  (controls L1 5V LED)
 *   - BZ1 Passive Buzzer   : GPIO10 (tone / LEDC PWM)
 *
 * Required Arduino Libraries:
 *   1. PubSubClient (by Nick O'Leary)
 *   2. ArduinoJson (v7+, by Benoit Blanchon)
 *   3. ESP32Servo (by Kevin Harrington)
 */

#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>

// ===================== USER CONFIGURATION =====================
const char* WIFI_SSID     = "Yoodtrick";           // Change to your WiFi / Hotspot SSID
const char* WIFI_PASS     = "yicktood";  // Change to your WiFi password
const char* MQTT_HOST     = "52.77.215.163";     // Public IP of AWS EC2 running Mosquitto
const int   MQTT_PORT     = 1883;
const char* DEVICE_ID     = "esp32-locker-01";

const char* TOPIC_SENSORS = "smartlocker/esp32/sensors";
const char* TOPIC_CMD     = "smartlocker/esp32/actuators/cmd";

// ===================== PIN DEFINITIONS ========================
constexpr int PIN_SERVO      = 4;   // M1 MG90S
constexpr int PIN_TRIG       = 5;   // U2 HC-SR04 TRIG
constexpr int PIN_ECHO       = 6;   // U2 HC-SR04 ECHO (3.3V divided)
constexpr int PIN_REED       = 8;   // S1 KY-021 Reed Switch (INPUT_PULLUP)
constexpr int PIN_LDR_AO     = 1;   // U3 LDR Analog Out (ADC1)
constexpr int PIN_LDR_DO     = 2;   // U3 LDR Digital Out (optional)
constexpr int PIN_RELAY_LED  = 9;   // K1 SRD-05VDC -> L1 5V LED
constexpr int PIN_BUZZER     = 10;  // BZ1 Passive Buzzer

// ===================== CALIBRATION ============================
constexpr int   SERVO_LOCK_ANGLE       = 0;     // Adjust to match physical latch locked position
constexpr int   SERVO_UNLOCK_ANGLE     = 90;    // Adjust to match physical latch unlocked position
constexpr float PARCEL_DISTANCE_CM     = 25.0;  // Distance < 25 cm means parcel is inside locker
constexpr bool  REED_CLOSED_IS_LOW     = true;  // KY-021 pulls S LOW when magnet is near
constexpr bool  RELAY_ACTIVE_LOW       = false; // Flip to true if your SRD-05VDC module is active-LOW
constexpr bool  BUZZER_ACTIVE_LOW      = false;  // Most 3-pin buzzer modules are Active-LOW (HIGH = silent)
constexpr bool  BUZZER_IS_ACTIVE_TYPE  = false; // Set true if it's an Active Buzzer (DC on/off instead of tone())
constexpr unsigned long TELEMETRY_MS   = 2000;  // Publish sensor telemetry every 2 seconds

// ===================== GLOBALS ================================
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
Servo lockServo;

bool isLocked    = true;
bool ledOn       = false;
bool lastDoor    = false;
unsigned long lastPublishMs = 0;

// ===================== ACTUATOR HELPERS =======================
void setServoLock(bool lock) {
  isLocked = lock;
  lockServo.write(lock ? SERVO_LOCK_ANGLE : SERVO_UNLOCK_ANGLE);
  Serial.printf("[ACTUATOR] Servo MG90S -> %s (%d deg)\n",
                lock ? "LOCKED" : "UNLOCKED",
                lock ? SERVO_LOCK_ANGLE : SERVO_UNLOCK_ANGLE);
}

void setRelayLed(bool on) {
  ledOn = on;
  int level = RELAY_ACTIVE_LOW ? (on ? LOW : HIGH) : (on ? HIGH : LOW);
  digitalWrite(PIN_RELAY_LED, level);
  Serial.printf("[ACTUATOR] Relay 5V LED -> %s\n", on ? "ON" : "OFF");
}

void silenceBuzzer() {
  noTone(PIN_BUZZER);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, BUZZER_ACTIVE_LOW ? HIGH : LOW);
}

void beepOnce(unsigned int freq, unsigned long durationMs) {
  if (BUZZER_IS_ACTIVE_TYPE) {
    digitalWrite(PIN_BUZZER, BUZZER_ACTIVE_LOW ? LOW : HIGH);
    delay(durationMs);
    silenceBuzzer();
  } else {
    tone(PIN_BUZZER, freq, durationMs);
    delay(durationMs + 20);
    silenceBuzzer();
  }
}

void playBuzzer(const char* pattern) {
  if (strcmp(pattern, "off") == 0) {
    silenceBuzzer();
    return;
  }
  if (strcmp(pattern, "success") == 0) {
    beepOnce(1800, 120);
    delay(40);
    beepOnce(2400, 180);
  } else if (strcmp(pattern, "warn") == 0) {
    for (int i = 0; i < 2; i++) {
      beepOnce(1200, 150);
      delay(100);
    }
  } else if (strcmp(pattern, "alarm") == 0) {
    for (int i = 0; i < 4; i++) {
      beepOnce(2800, 150);
      delay(50);
      beepOnce(1600, 150);
      delay(50);
    }
  }
}

// ===================== SENSOR READERS =========================
float readDistanceCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  unsigned long duration = pulseIn(PIN_ECHO, HIGH, 30000UL); // 30ms timeout (~5m)
  if (duration == 0) return 99.9f;
  return (duration * 0.0343f) / 2.0f;
}

bool readDoorOpen() {
  int val = digitalRead(PIN_REED);
  bool closed = REED_CLOSED_IS_LOW ? (val == LOW) : (val == HIGH);
  return !closed;
}

void readLdr(int& rawOut, float& lightPctOut) {
  rawOut = analogRead(PIN_LDR_AO); // 0..4095 on ESP32-S3 12-bit ADC
  // On typical 4-pin LDR module, brighter light = lower analog voltage (invert if yours is opposite)
  float pct = 100.0f - (rawOut / 4095.0f) * 100.0f;
  if (pct < 0.0f) pct = 0.0f;
  if (pct > 100.0f) pct = 100.0f;
  lightPctOut = pct;
}

// ===================== MQTT CALLBACK ==========================
void onMqttMessage(char* topic, byte* payload, unsigned int length) {
  String msg;
  msg.reserve(length + 1);
  for (unsigned int i = 0; i < length; i++) {
    msg += (char)payload[i];
  }
  Serial.printf("[MQTT RX] %s -> %s\n", topic, msg.c_str());

  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, msg);
  if (err) {
    Serial.printf("[MQTT] JSON parse error: %s\n", err.c_str());
    return;
  }

  if (doc["servo"].is<const char*>()) {
    const char* servoCmd = doc["servo"];
    if (strcmp(servoCmd, "unlock") == 0) {
      setServoLock(false);
    } else if (strcmp(servoCmd, "lock") == 0) {
      setServoLock(true);
    }
  }

  if (doc["led"].is<bool>()) {
    setRelayLed(doc["led"].as<bool>());
  }

  if (doc["buzzer"].is<const char*>()) {
    playBuzzer(doc["buzzer"]);
  }
}

// ===================== NETWORK CONNECT ========================
void ensureWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("[WiFi] Connecting to %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 30) {
    delay(500);
    Serial.print(".");
    tries++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WiFi] Connected! IP: %s\n", WiFi.localIP().toString().c_str());
  } else {
    Serial.println("\n[WiFi] Retry later...");
  }
}

void ensureMqtt() {
  if (mqtt.connected()) return;
  if (WiFi.status() != WL_CONNECTED) return;

  Serial.printf("[MQTT] Connecting to %s:%d...\n", MQTT_HOST, MQTT_PORT);
  if (mqtt.connect(DEVICE_ID)) {
    Serial.println("[MQTT] Connected!");
    mqtt.subscribe(TOPIC_CMD, 1);
    Serial.printf("[MQTT] Subscribed to %s\n", TOPIC_CMD);
  } else {
    Serial.printf("[MQTT] Failed rc=%d, retry in 3s\n", mqtt.state());
    delay(3000);
  }
}

void publishSensors() {
  float distance = readDistanceCm();
  bool parcelPresent = distance < PARCEL_DISTANCE_CM;
  bool doorOpen = readDoorOpen();
  int ldrRaw = 0;
  float lightPct = 0.0f;
  readLdr(ldrRaw, lightPct);

  JsonDocument doc;
  doc["device_id"]      = DEVICE_ID;
  doc["distance_cm"]    = roundf(distance * 10.0f) / 10.0f;
  doc["parcel_present"] = parcelPresent;
  doc["door_open"]      = doorOpen;
  doc["ldr_raw"]        = ldrRaw;
  doc["light_pct"]      = roundf(lightPct * 10.0f) / 10.0f;
  doc["lock_state"]     = isLocked ? "locked" : "unlocked";
  doc["led_on"]         = ledOn;

  char buffer[256];
  serializeJson(doc, buffer);
  mqtt.publish(TOPIC_SENSORS, buffer);
  Serial.printf("[MQTT TX] %s -> %s\n", TOPIC_SENSORS, buffer);
}

// ===================== SETUP & LOOP ===========================
void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("\n=== Smart Locker ESP32-S3 Sensor Node ===");

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_REED, INPUT_PULLUP);
  pinMode(PIN_LDR_DO, INPUT);
  pinMode(PIN_RELAY_LED, OUTPUT);
  silenceBuzzer(); // Silence immediately on boot (Active-LOW safe)

  analogReadResolution(12);

  // Servo 50Hz PWM on GPIO4
  ESP32PWM::allocateTimer(0);
  lockServo.setPeriodHertz(50);
  lockServo.attach(PIN_SERVO, 500, 2400);
  setServoLock(true);
  setRelayLed(false);
  playBuzzer("success");

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMqttMessage);
  mqtt.setBufferSize(1024);

  ensureWifi();
  ensureMqtt();
  lastDoor = readDoorOpen();
}

void loop() {
  ensureWifi();
  ensureMqtt();
  mqtt.loop();

  bool currentDoor = readDoorOpen();
  unsigned long now = millis();

  // Publish immediately on door state change, or every TELEMETRY_MS
  if (currentDoor != lastDoor || (now - lastPublishMs >= TELEMETRY_MS)) {
    lastDoor = currentDoor;
    lastPublishMs = now;
    if (mqtt.connected()) {
      publishSensors();
    }
  }
}
