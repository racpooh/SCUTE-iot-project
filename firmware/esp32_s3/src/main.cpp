/*
 * Smart Locker — ESP32-S3 Sensor Node Firmware (PlatformIO)
 * Board: ESP32-S3-DevKitC-1 (N16R8)
 *
 * Pinout (exact match to real hardware):
 *   - M1  Servo MG90S       : GPIO4  (PWM 50Hz, LEDC Timer 0)
 *   - U2  HC-SR04 TRIG      : GPIO5
 *   - U2  HC-SR04 ECHO      : GPIO6  (via 1k/2k voltage divider)
 *   - S1  Reed Switch KY-021: GPIO8  (INPUT_PULLUP)
 *   - U3  LDR AO (ADC1)     : GPIO1
 *   - U3  LDR DO (optional) : GPIO2
 *   - BZ1 Passive Buzzer    : GPIO10 (dedicated LEDC Channel 4 — no Servo conflict)
 */

#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>

// ===================== USER CONFIGURATION =====================
const char* WIFI_SSID     = "Yoodtrick";           // Hotspot SSID (2.4 GHz / Maximize Compatibility ON)
const char* WIFI_PASS     = "yicktood";            // Hotspot password
const char* MQTT_HOST     = "52.77.215.163";       // AWS EC2 Public IP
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
constexpr int PIN_BUZZER     = 10;  // BZ1 Passive Buzzer

// Dedicated LEDC channel for Buzzer (away from ESP32Servo Timer 0 / Ch 0)
constexpr int BUZZER_LEDC_CH = 4;

// ===================== CALIBRATION ============================
constexpr int   SERVO_LOCK_ANGLE       = 0;     // Locked position (0 deg)
constexpr int   SERVO_UNLOCK_ANGLE     = 70;    // Unlocked position (70 deg)
constexpr float PARCEL_DISTANCE_CM     = 30.0;  // Distance < 30 cm means parcel is inside SCUTE
constexpr bool  REED_CLOSED_IS_LOW     = true;  // KY-021 pulls S LOW when magnet is near
constexpr unsigned long TELEMETRY_MS   = 2000;  // Publish sensor telemetry every 2 seconds

// ===================== GLOBALS ================================
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
Servo lockServo;

bool isLocked    = true;
int  currentServoAngle = SERVO_LOCK_ANGLE;
bool lastDoor    = false;
unsigned long lastPublishMs = 0;

// ===================== ACTUATOR HELPERS =======================
void setServoAngle(int angle) {
  int clamped = constrain(angle, 0, 180);
  currentServoAngle = clamped;
  isLocked = (clamped < 45);
  lockServo.write(clamped);
  Serial.printf("[ACTUATOR] Servo MG90S -> %d deg (%s)\n",
                clamped, isLocked ? "LOCKED" : "UNLOCKED");
}

void setServoLock(bool lock) {
  setServoAngle(lock ? SERVO_LOCK_ANGLE : SERVO_UNLOCK_ANGLE);
}

void silenceBuzzer() {
  ledcWriteTone(BUZZER_LEDC_CH, 0);
  ledcWrite(BUZZER_LEDC_CH, 0);
}

void beepOnce(unsigned int freq, unsigned long durationMs) {
  ledcWriteTone(BUZZER_LEDC_CH, freq);
  delay(durationMs);
  silenceBuzzer();
}

// C Major scale frequencies (Hz) for digits 0-9: C5..E6
constexpr unsigned int DIGIT_TONES[10] = {
  523,  // 0: C5
  587,  // 1: D5
  659,  // 2: E5
  698,  // 3: F5
  784,  // 4: G5
  880,  // 5: A5
  988,  // 6: B5
  1047, // 7: C6
  1175, // 8: D6
  1319  // 9: E6
};

void playBuzzer(const char* pattern) {
  if (strcmp(pattern, "off") == 0) {
    silenceBuzzer();
    return;
  }
  if (strncmp(pattern, "digit_", 6) == 0 && pattern[6] >= '0' && pattern[6] <= '9') {
    int d = pattern[6] - '0';
    beepOnce(DIGIT_TONES[d], 140);
    return;
  }
  if (strcmp(pattern, "success") == 0) {
    // Celebratory C6 -> E6 -> G6 arpeggio
    beepOnce(1047, 100);
    delay(30);
    beepOnce(1319, 100);
    delay(30);
    beepOnce(1568, 180);
  } else if (strcmp(pattern, "warn") == 0) {
    for (int i = 0; i < 2; i++) {
      beepOnce(1200, 150);
      delay(100);
    }
  } else if (strcmp(pattern, "alarm") == 0) {
    for (int i = 0; i < 3; i++) {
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

  unsigned long duration = pulseIn(PIN_ECHO, HIGH, 30000UL);
  if (duration == 0) return 99.9f;
  return (duration * 0.0343f) / 2.0f;
}

bool readDoorOpen() {
  int val = digitalRead(PIN_REED);
  bool closed = REED_CLOSED_IS_LOW ? (val == LOW) : (val == HIGH);
  return !closed;
}

void readLdr(int& rawOut, float& lightPctOut) {
  rawOut = analogRead(PIN_LDR_AO);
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

  if (doc["servo_angle"].is<int>()) {
    setServoAngle(doc["servo_angle"].as<int>());
  } else if (doc["servo"].is<const char*>()) {
    const char* servoCmd = doc["servo"];
    if (strcmp(servoCmd, "unlock") == 0) {
      setServoLock(false);
    } else if (strcmp(servoCmd, "lock") == 0) {
      setServoLock(true);
    }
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
  doc["servo_angle"]    = currentServoAngle;
  doc["led_on"]         = false;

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

  // Initialize Buzzer on dedicated LEDC Channel 4 (silent on boot!)
  ledcSetup(BUZZER_LEDC_CH, 2000, 8);
  ledcAttachPin(PIN_BUZZER, BUZZER_LEDC_CH);
  silenceBuzzer();

  analogReadResolution(12);

  // Servo 50Hz PWM on GPIO4 (LEDC Timer 0)
  ESP32PWM::allocateTimer(0);
  lockServo.setPeriodHertz(50);
  lockServo.attach(PIN_SERVO, 500, 2400);
  setServoLock(true);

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

  if (currentDoor != lastDoor || (now - lastPublishMs >= TELEMETRY_MS)) {
    lastDoor = currentDoor;
    lastPublishMs = now;
    if (mqtt.connected()) {
      publishSensors();
    }
  }
}
