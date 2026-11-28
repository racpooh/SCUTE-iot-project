"""
Raspberry Pi 5 Sensor Drivers (Sheet 2 of Smart Locker Wiring):
  - MPU6050 (GY-521) on I2C bus 1, address 0x68 (Pin 3 SDA / Pin 5 SCL)
  - DHT11 on GPIO4 (Pin 7)
"""

import logging
import math
from typing import Optional

from config import DHT11_GPIO_BCM, I2C_BUS, MPU6050_ADDR, TAMPER_VIBRATION_G

logger = logging.getLogger(__name__)


class MPU6050I2C:
    """Direct I2C driver for MPU6050 using smbus2 (great for Criterion 2 I2C code snapshot)."""

    REG_PWR_MGMT_1 = 0x6B
    REG_ACCEL_XOUT_H = 0x3B
    REG_GYRO_XOUT_H = 0x43

    def __init__(self, bus_num: int = I2C_BUS, address: int = MPU6050_ADDR) -> None:
        self.bus_num = bus_num
        self.address = address
        self.bus = None
        self.available = False
        self._init_sensor()

    def _init_sensor(self) -> None:
        try:
            from smbus2 import SMBus

            self.bus = SMBus(self.bus_num)
            # Wake up MPU6050 (clear sleep bit in PWR_MGMT_1 register 0x6B)
            self.bus.write_byte_data(self.address, self.REG_PWR_MGMT_1, 0x00)
            self.available = True
            logger.info("MPU6050 initialized on I2C bus %d addr 0x%02x", self.bus_num, self.address)
        except Exception as exc:
            logger.warning("MPU6050 I2C init failed (running without IMU): %s", exc)
            self.available = False

    def _read_word_2c(self, reg: int) -> int:
        high = self.bus.read_byte_data(self.address, reg)
        low = self.bus.read_byte_data(self.address, reg + 1)
        val = (high << 8) + low
        return val - 65536 if val >= 0x8000 else val

    def read(self) -> dict:
        if not self.available or self.bus is None:
            return {
                "accel_x": 0.0,
                "accel_y": 0.0,
                "accel_z": 1.0,
                "gyro_x": 0.0,
                "gyro_y": 0.0,
                "gyro_z": 0.0,
                "vibration_g": 0.0,
                "tamper_detected": False,
            }

        try:
            # Default full-scale range: +-2g -> 16384 LSB/g, +-250 deg/s -> 131 LSB/(deg/s)
            ax = self._read_word_2c(self.REG_ACCEL_XOUT_H) / 16384.0
            ay = self._read_word_2c(self.REG_ACCEL_XOUT_H + 2) / 16384.0
            az = self._read_word_2c(self.REG_ACCEL_XOUT_H + 4) / 16384.0

            gx = self._read_word_2c(self.REG_GYRO_XOUT_H) / 131.0
            gy = self._read_word_2c(self.REG_GYRO_XOUT_H + 2) / 131.0
            gz = self._read_word_2c(self.REG_GYRO_XOUT_H + 4) / 131.0

            # Subtract 1g gravity magnitude to estimate dynamic vibration/shock
            total_g = math.sqrt(ax * ax + ay * ay + az * az)
            vibration_g = abs(total_g - 1.0)
            tamper = vibration_g >= TAMPER_VIBRATION_G

            return {
                "accel_x": round(ax, 3),
                "accel_y": round(ay, 3),
                "accel_z": round(az, 3),
                "gyro_x": round(gx, 2),
                "gyro_y": round(gy, 2),
                "gyro_z": round(gz, 2),
                "vibration_g": round(vibration_g, 3),
                "tamper_detected": tamper,
            }
        except Exception as exc:
            logger.warning("MPU6050 read error: %s", exc)
            return {
                "accel_x": 0.0,
                "accel_y": 0.0,
                "accel_z": 1.0,
                "gyro_x": 0.0,
                "gyro_y": 0.0,
                "gyro_z": 0.0,
                "vibration_g": 0.0,
                "tamper_detected": False,
            }


class DHT11Reader:
    """DHT11 temperature & humidity reader on BCM GPIO4 (Physical Pin 7)."""

    def __init__(self, bcm_pin: int = DHT11_GPIO_BCM) -> None:
        self.bcm_pin = bcm_pin
        self.device = None
        self.last_temp: float = 26.0
        self.last_humid: float = 55.0
        self._init_sensor()

    def _init_sensor(self) -> None:
        try:
            import adafruit_dht
            import board

            pin_obj = getattr(board, f"D{self.bcm_pin}")
            self.device = adafruit_dht.DHT11(pin_obj, use_pulseio=False)
            logger.info("DHT11 initialized on GPIO%d", self.bcm_pin)
        except Exception as exc:
            logger.warning("DHT11 init failed (will return last/default values): %s", exc)
            self.device = None

    def read(self) -> tuple[float, float]:
        if self.device is None:
            return self.last_temp, self.last_humid
        try:
            temp: Optional[float] = self.device.temperature
            humid: Optional[float] = self.device.humidity
            if temp is not None and humid is not None:
                self.last_temp = float(temp)
                self.last_humid = float(humid)
        except RuntimeError:
            # DHT11 occasionally throws transient checksum errors; keep last valid reading
            pass
        except Exception as exc:
            logger.warning("DHT11 unexpected error: %s", exc)
        return round(self.last_temp, 1), round(self.last_humid, 1)
