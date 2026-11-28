# Raspberry Pi 5 Gateway & Vision Pipeline

Matches **Sheet 2 (Raspberry Pi 5)** in the Smart Locker Wiring schematic:

| Component | Pi 5 Pin | Notes |
| :--- | :--- | :--- |
| `MPU6050 (GY-521)` | Pin 1 (`3V3`), Pin 6 (`GND`), Pin 3 (`GPIO2/SDA1`), Pin 5 (`GPIO3/SCL1`), `AD0→GND` | I2C bus 1, addr `0x68` |
| `DHT11` (3-pin) | Pin 17 (`3V3`), Pin 7 (`GPIO4`), Pin 9 (`GND`) | 3.3V only |
| `Pi Camera 3` | `CAM/DISP 0` (22→15 pin ribbon) | Uses `picamera2` |

## 1. Enable I2C & Verify Hardware
```bash
sudo raspi-config
# Interface Options -> I2C -> Enable -> Reboot

sudo apt update
sudo apt install -y python3-picamera2 python3-libgpiod i2c-tools python3-venv
i2cdetect -y 1   # Should show "68" for MPU6050
```

## 2. Install Python Dependencies
Use `--system-site-packages` so `picamera2` from apt is visible inside the venv:
```bash
cd ~/smartlocker/gateway/pi5
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install adafruit-circuitpython-dht
```

## 3. Configure & Run
Create `.env` in `gateway/pi5/`:
```env
MQTT_HOST=<YOUR_AWS_EC2_PUBLIC_IP>
MQTT_PORT=1883
```
Then run:
```bash
python main.py
```
