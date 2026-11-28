# AWS EC2 Deployment Guide — Smart Locker IoT System

## 1. Launch AWS EC2 Instance
1. Go to **AWS Console → EC2 → Launch Instance**.
2. **Name:** `smart-locker-iot`
3. **AMI:** `Ubuntu Server 24.04 LTS` (or `22.04 LTS`), `64-bit (x86)`
4. **Instance type:** `t3.small` (2 vCPU, 2 GB RAM — recommended for Docker + InfluxDB + React build; ~$0.02/hr, stop/terminate after presentation!)
5. **Key pair:** Create/select a `.pem` key pair.
6. **Security Group (Inbound Rules):**
   | Type | Port | Source | Purpose |
   | :--- | :--- | :--- | :--- |
   | SSH | `22` | My IP | SSH management |
   | HTTP | `80` | `0.0.0.0/0` | React Web Dashboard |
   | Custom TCP | `1883` | `0.0.0.0/0` | MQTT Broker (ESP32-S3 & Raspberry Pi 5) |
   | Custom TCP | `8000` | `0.0.0.0/0` | FastAPI Backend (optional direct debug) |
   | Custom TCP | `8086` | My IP | InfluxDB UI (for presentation screenshots) |
7. **Storage:** `20 GB gp3` (plenty for Docker images + snapshots + InfluxDB).

---

## 2. Install Docker & Docker Compose on EC2
SSH into your instance:
```bash
ssh -i your-key.pem ubuntu@<EC2_PUBLIC_IP>
```
Install Docker:
```bash
sudo apt update
sudo apt install -y ca-certificates curl git mosquitto-clients
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker
```

---

## 3. Upload Project & Configure `.env`
From your Mac (inside `/Users/POOH/Development/junior/iot/project`), copy the project to EC2 (or `git clone` if you push to GitHub):
```bash
rsync -avz --exclude node_modules --exclude .venv --exclude .git \
  -e "ssh -i your-key.pem" \
  /Users/POOH/Development/junior/iot/project/ \
  ubuntu@<EC2_PUBLIC_IP>:~/smartlocker/
```

On the EC2 instance:
```bash
cd ~/smartlocker
cp .env.example .env
nano .env
```
Paste your **Gemini API Key** into `GEMINI_API_KEY=...` and save (`Ctrl+O`, `Enter`, `Ctrl+X`).

---

## 4. Start All Services
```bash
docker compose up -d --build
docker compose ps
```
Open in your browser:
- **Dashboard:** `http://<EC2_PUBLIC_IP>`
- **InfluxDB UI:** `http://<EC2_PUBLIC_IP>:8086` (User: `admin`, Password: `smartlocker_admin_2026`)
- **Backend Health:** `http://<EC2_PUBLIC_IP>/api/health`

---

## 5. Verify MQTT Topics (Great for Presentation Slide 10 Screenshot!)
On EC2, subscribe to all Smart Locker topics to see live messages from ESP32-S3, Pi 5, Vision, Actuators, and Alerts:
```bash
mosquitto_sub -h localhost -p 1883 -t "smartlocker/#" -v
```

---

## 6. Point Hardware to EC2
- **ESP32-S3 (`firmware/esp32_s3/esp32_smart_locker.ino`):** Set `MQTT_HOST = "<EC2_PUBLIC_IP>"` and your WiFi/Hotspot credentials (`Yoodtrick`).
- **Raspberry Pi 5 (`gateway/pi5/.env`):** Set `MQTT_HOST=<EC2_PUBLIC_IP>`.

---

## 7. After Presentation (Avoid AWS Charges)
Go to **AWS Console → EC2 → Instances** → select `smart-locker-iot` → **Instance state → Terminate instance** (or Stop).
