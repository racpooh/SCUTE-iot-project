# 🐢 SCUTE — Security Cube Using Touchless Entry (2110575 IoT)

End-to-end touchless IoT Smart Locker system built for **2110575 IoT Systems and Digital Solutions (2026/1)**, combining an **ESP32-S3 Sensor/Actuator Node**, **Raspberry Pi 5 Edge AI Gateway**, **AWS EC2 Cloud Stack**, **LINE OA**, and **Google Gemini 3.8 Flash**.

## Key Features
- **🥷 Naruto 3-Sign Jutsu OTP (Primary) + 🔢 4-Digit PIN (Backup):** Custom-trained 12-class 2-hand MediaPipe + pure-NumPy MLP ensemble (`86.5%` Leave-One-Person-Out / `84.5%` Nested GroupKFold across 3 subjects, `~0.3 ms` inference on Pi 5), switchable live from the dashboard or LINE OA.
- **🔒 Closed-Loop Security & Auto-Lock:** Automatic servo relocking (`70° → 0°`) when the magnetic reed switch closes, sealed-dark verification (`LDR < 10%`), parcel presence detection (`HC-SR04 < 30 cm`), and `10 Hz` MPU6050 anti-tamper vibration/tilt alerts.
- **🎵 Tactile Audio & Two-Way LINE OA:** Unique C-Major scale buzzer notes per confirmed sign, one-time animal-emoji Jutsu OTP delivery via LINE OA, and natural Thai status Q&A powered by **Gemini 3.8 Flash**.
- **📊 Real-Time Dashboard & Time-Series Storage:** Live Pi Camera 3 feed with interactive 12-sign 2-hand skeleton guide, WebSocket telemetry, and InfluxDB 2.7 historical charts.

## Quick Start (Local or AWS EC2)
1. Copy `.env.example` to `.env` and fill in your **Gemini** and **LINE OA** keys:
   ```bash
   cp .env.example .env
   ```
2. Launch Mosquitto MQTT Broker, InfluxDB 2.7, FastAPI Backend, and React Dashboard:
   ```bash
   docker compose up -d --build
   ```
3. Open **http://localhost** (or `http://<EC2_PUBLIC_IP>`).

## Folder Overview
- `docker-compose.yml` — Mosquitto + InfluxDB 2.7 + FastAPI Backend + React Frontend
- `firmware/esp32_s3/` — ESP32-S3-DevKitC-1 firmware (MG90S Servo, HC-SR04, KY-021, LDR, C-Major Passive Buzzer)
- `gateway/pi5/` — Raspberry Pi 5 gateway (MPU6050 I2C `0x68`, DHT11 Kernel IIO, Pi Camera 3 + MediaPipe 2-Hand NumPy MLP)
- `backend/` — FastAPI server, MQTT closed-loop controller, LINE OA webhook, Gemini 3.8 AI service, InfluxDB 2.7 client
- `frontend/` — SCUTE React Dashboard (Live WebSocket, 12-Sign Skeleton Guide, Dual-Mode Switcher, Recharts)
- `experiments/naruto_signs/` — 12-sign dataset (`2,880` samples across 3 subjects), v2 training/ablation scripts, and evaluation results (`V2_RESULTS.md`)
- `docs/SCUTE_SUCCESS_IMPLEMENTATION.md` — Full system specification & 25-point rubric summary
- `docs/AWS_DEPLOY.md` — Step-by-step AWS EC2 deployment guide
