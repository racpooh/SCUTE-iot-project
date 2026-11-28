import logging
from datetime import datetime, timezone
from typing import Any

from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

from .config import settings
from .models import (
    ActuatorCommand,
    AlertEvent,
    ESP32SensorPayload,
    Pi5SensorPayload,
    ProcessedVisionEvent,
)

logger = logging.getLogger(__name__)


class InfluxStore:
    def __init__(self) -> None:
        self.client: InfluxDBClient | None = None
        self.write_api = None
        self.query_api = None
        self.connected: bool = False

    def connect(self) -> bool:
        try:
            self.client = InfluxDBClient(
                url=settings.influxdb_url,
                token=settings.influxdb_token,
                org=settings.influxdb_org,
                timeout=5_000,
            )
            health = self.client.health()
            self.connected = health.status == "pass"
            self.write_api = self.client.write_api(write_options=SYNCHRONOUS)
            self.query_api = self.client.query_api()
            logger.info("InfluxDB connected=%s url=%s", self.connected, settings.influxdb_url)
            return self.connected
        except Exception as exc:
            logger.warning("InfluxDB connection failed (will retry on writes): %s", exc)
            self.connected = False
            return False

    def _ensure_connected(self) -> bool:
        if not self.connected or self.write_api is None:
            return self.connect()
        return True

    def write_esp32(self, data: ESP32SensorPayload) -> None:
        if not self._ensure_connected():
            return
        try:
            point = (
                Point("esp32_sensors")
                .tag("device_id", data.device_id)
                .tag("lock_state", data.lock_state)
                .field("distance_cm", float(data.distance_cm))
                .field("parcel_present", 1 if data.parcel_present else 0)
                .field("door_open", 1 if data.door_open else 0)
                .field("ldr_raw", int(data.ldr_raw))
                .field("light_pct", float(data.light_pct))
                .field("led_on", 1 if data.led_on else 0)
                .time(datetime.now(timezone.utc), WritePrecision.NS)
            )
            self.write_api.write(bucket=settings.influxdb_bucket, org=settings.influxdb_org, record=point)
        except Exception as exc:
            logger.error("Failed to write esp32_sensors to InfluxDB: %s", exc)
            self.connected = False

    def write_pi5(self, data: Pi5SensorPayload) -> None:
        if not self._ensure_connected():
            return
        try:
            point = (
                Point("pi5_sensors")
                .tag("device_id", data.device_id)
                .field("temp_c", float(data.temp_c))
                .field("humidity_pct", float(data.humidity_pct))
                .field("accel_x", float(data.accel_x))
                .field("accel_y", float(data.accel_y))
                .field("accel_z", float(data.accel_z))
                .field("vibration_g", float(data.vibration_g))
                .field("tamper_detected", 1 if data.tamper_detected else 0)
                .time(datetime.now(timezone.utc), WritePrecision.NS)
            )
            self.write_api.write(bucket=settings.influxdb_bucket, org=settings.influxdb_org, record=point)
        except Exception as exc:
            logger.error("Failed to write pi5_sensors to InfluxDB: %s", exc)
            self.connected = False

    def write_vision(self, data: ProcessedVisionEvent) -> None:
        if not self._ensure_connected():
            return
        try:
            point = (
                Point("vision_events")
                .tag("device_id", data.device_id)
                .tag("event_type", data.event_type)
                .tag("qr_data", data.qr_data or "none")
                .field("confidence", float(data.confidence))
                .field("fps", float(data.fps))
                .field("inference_ms", float(data.inference_ms))
                .field("authorized", 1 if data.authorized else 0)
                .time(datetime.now(timezone.utc), WritePrecision.NS)
            )
            self.write_api.write(bucket=settings.influxdb_bucket, org=settings.influxdb_org, record=point)
        except Exception as exc:
            logger.error("Failed to write vision_events to InfluxDB: %s", exc)
            self.connected = False

    def write_actuator(self, cmd: ActuatorCommand) -> None:
        if not self._ensure_connected():
            return
        try:
            point = (
                Point("actuator_commands")
                .tag("source", cmd.source)
                .tag("servo", cmd.servo or "unchanged")
                .tag("buzzer", cmd.buzzer or "unchanged")
                .field("led_on", 1 if cmd.led else 0)
                .field("reason", cmd.reason)
                .time(datetime.now(timezone.utc), WritePrecision.NS)
            )
            self.write_api.write(bucket=settings.influxdb_bucket, org=settings.influxdb_org, record=point)
        except Exception as exc:
            logger.error("Failed to write actuator_commands to InfluxDB: %s", exc)
            self.connected = False

    def write_alert(self, alert: AlertEvent) -> None:
        if not self._ensure_connected():
            return
        try:
            point = (
                Point("alerts")
                .tag("severity", alert.severity)
                .tag("category", alert.category)
                .field("title", alert.title)
                .field("message", alert.message)
                .field("count", 1)
                .time(datetime.now(timezone.utc), WritePrecision.NS)
            )
            self.write_api.write(bucket=settings.influxdb_bucket, org=settings.influxdb_org, record=point)
        except Exception as exc:
            logger.error("Failed to write alerts to InfluxDB: %s", exc)
            self.connected = False

    def query_history(self, range_str: str = "1h") -> dict[str, list[dict[str, Any]]]:
        allowed_ranges = {"15m": "10s", "1h": "30s", "6h": "2m", "24h": "10m", "7d": "1h"}
        window = allowed_ranges.get(range_str, "30s")
        if range_str not in allowed_ranges:
            range_str = "1h"

        result: dict[str, list[dict[str, Any]]] = {
            "esp32": [],
            "pi5": [],
            "vision": [],
        }

        if not self._ensure_connected() or self.query_api is None:
            return result

        queries = {
            "esp32": f'''
                from(bucket: "{settings.influxdb_bucket}")
                  |> range(start: -{range_str})
                  |> filter(fn: (r) => r._measurement == "esp32_sensors")
                  |> filter(fn: (r) => r._field == "distance_cm" or r._field == "light_pct" or r._field == "door_open" or r._field == "parcel_present")
                  |> aggregateWindow(every: {window}, fn: mean, createEmpty: false)
                  |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
                  |> sort(columns: ["_time"])
            ''',
            "pi5": f'''
                from(bucket: "{settings.influxdb_bucket}")
                  |> range(start: -{range_str})
                  |> filter(fn: (r) => r._measurement == "pi5_sensors")
                  |> filter(fn: (r) => r._field == "temp_c" or r._field == "humidity_pct" or r._field == "vibration_g" or r._field == "tamper_detected")
                  |> aggregateWindow(every: {window}, fn: mean, createEmpty: false)
                  |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
                  |> sort(columns: ["_time"])
            ''',
            "vision": f'''
                from(bucket: "{settings.influxdb_bucket}")
                  |> range(start: -{range_str})
                  |> filter(fn: (r) => r._measurement == "vision_events")
                  |> filter(fn: (r) => r._field == "fps" or r._field == "confidence" or r._field == "inference_ms")
                  |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
                  |> sort(columns: ["_time"])
            ''',
        }

        for key, flux in queries.items():
            try:
                tables = self.query_api.query(flux, org=settings.influxdb_org)
                rows: list[dict[str, Any]] = []
                for table in tables:
                    for record in table.records:
                        row = {"time": record.get_time().isoformat()}
                        for k, v in record.values.items():
                            if k not in {"result", "table", "_start", "_stop", "_time", "_measurement", "device_id", "lock_state", "event_type", "qr_data"}:
                                row[k] = round(v, 3) if isinstance(v, float) else v
                        rows.append(row)
                result[key] = rows
            except Exception as exc:
                logger.warning("InfluxDB query failed for %s: %s", key, exc)

        return result


influx_store = InfluxStore()
