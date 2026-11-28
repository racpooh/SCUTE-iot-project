# Smart Locker IoT System — 2110575

Complete end-to-end IoT Smart Locker implementation matching all **2110575 Term Project Criteria** and exact hardware wiring (**ESP32-S3 Sensor Node** + **Raspberry Pi 5 Gateway**).

## Quick Start (Local or AWS EC2)
1. Copy `.env.example` to `.env` and put your **Gemini API Key** in `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Launch Mosquitto MQTT Broker, InfluxDB 2.7, FastAPI Backend, and React Dashboard:
   ```bash
   docker compose up -d --build
   ```
3. Open **http://localhost** (or `http://<EC2_PUBLIC_IP>`).
4. Test without hardware using the simulator:
   ```bash
   pip install paho-mqtt pillow
   python scripts/simulate_iot.py --host localhost --port 1883
   ```

## Folder Overview
- `docker-compose.yml` — Mosquitto + InfluxDB 2.7 + FastAPI Backend + React Frontend
- `firmware/esp32_s3/` — ESP32-S3-DevKitC-1 firmware (Servo MG90S, HC-SR04, KY-021, LDR, Relay+LED, Buzzer)
- `gateway/pi5/` — Raspberry Pi 5 gateway (MPU6050 I2C 0x68, DHT11, Pi Camera 3 + OpenCV/QR/RapidOCR)
- `backend/` — FastAPI server, MQTT worker, Gemini Vision AI service, InfluxDB time-series client
- `frontend/` — Real-time WebSocket & Historical InfluxDB React Dashboard
- `evaluation/` — Quantitative (FPS, Accuracy) & Qualitative (Success/Fail) vision evaluation script
- `scripts/simulate_iot.py` — Full IoT hardware + vision MQTT simulator
- `docs/AWS_DEPLOY.md` — Step-by-step AWS EC2 deployment guide
