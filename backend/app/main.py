import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .config import settings
from .influx_client import influx_store
from .line_service import line_service
from .models import ActuatorCommand, AuthorizedCodeRequest, OTPModeRequest, SystemStateSnapshot
from .mqtt_worker import controller

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self.active: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.active.discard(ws)

    async def broadcast(self, message: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for ws in list(self.active):
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.active.discard(ws)


ws_manager = ConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    loop = asyncio.get_running_loop()
    controller.attach_runtime(loop, ws_manager.broadcast)
    controller.start()
    yield
    controller.stop()


app = FastAPI(
    title="Smart Locker IoT Backend API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "mqtt_connected": controller.mqtt_connected,
        "influx_connected": influx_store.connected,
        "gemini_configured": controller.get_state_snapshot().gemini_configured,
    }


@app.get("/api/state", response_model=SystemStateSnapshot)
def get_state() -> SystemStateSnapshot:
    return controller.get_state_snapshot()


@app.get("/api/history")
def get_history(range: str = "1h") -> dict[str, Any]:
    data = influx_store.query_history(range)
    # Fallback to in-memory buffer if InfluxDB has no points yet
    if not data["esp32"] and controller.in_memory_esp32:
        data["esp32"] = list(controller.in_memory_esp32)
    if not data["pi5"] and controller.in_memory_pi5:
        data["pi5"] = list(controller.in_memory_pi5)
    return {
        "range": range,
        "source": "influxdb" if influx_store.connected else "memory_fallback",
        "series": data,
    }


@app.post("/api/actuators")
def trigger_actuator(cmd: ActuatorCommand) -> dict[str, Any]:
    cmd.source = "dashboard"
    controller.publish_actuator_command(cmd)
    return {"status": "published", "topic": settings.topic_actuators_cmd, "command": cmd.model_dump()}


@app.post("/api/authorized-codes")
def add_authorized_code(req: AuthorizedCodeRequest) -> dict[str, Any]:
    code = req.code.strip().upper()
    if not code:
        raise HTTPException(status_code=400, detail="Code cannot be empty")
    controller.authorized_codes.add(code)
    return {"authorized_codes": sorted(controller.authorized_codes)}


@app.delete("/api/authorized-codes/{code}")
def remove_authorized_code(code: str) -> dict[str, Any]:
    controller.authorized_codes.discard(code.strip().upper())
    return {"authorized_codes": sorted(controller.authorized_codes)}


@app.post("/api/otp/generate")
def generate_otp() -> dict[str, Any]:
    state = controller.generate_hand_otp(parcel_info="Manual OTP Request")
    return state.model_dump()


@app.post("/api/otp/clear")
def clear_otp(cancel: bool = False) -> dict[str, Any]:
    state = controller.clear_hand_otp(cancel=cancel)
    return state.model_dump()


@app.post("/api/otp/mode")
def set_otp_mode(req: OTPModeRequest) -> dict[str, Any]:
    state = controller.set_otp_mode(req.mode)
    return state.model_dump()


@app.post("/api/line/test")
def test_line_oa() -> dict[str, Any]:
    ok, detail = line_service.push_text(f"🤖 {settings.project_name} LINE OA เชื่อมต่อสำเร็จแล้วครับ! พร้อมรับรหัสภาษามือและแจ้งเตือนแบบ Real-time")
    return {"ok": ok, "detail": detail}


@app.post("/api/line/webhook")
async def line_webhook(request: Request) -> dict[str, Any]:
    body = await request.body()
    signature = request.headers.get("x-line-signature", "")
    if not line_service.verify_signature(body, signature):
        raise HTTPException(status_code=403, detail="Invalid LINE signature")

    payload = await request.json()
    for event in payload.get("events", []):
        source = event.get("source", {})
        user_id = source.get("userId")
        if user_id:
            line_service.remember_user_id(user_id)

        if event.get("type") == "message" and event.get("message", {}).get("type") == "text":
            user_text = event["message"].get("text", "")
            reply_token = event.get("replyToken")
            reply_msg = controller.handle_line_user_message(user_text)
            if reply_token:
                line_service.reply_text(reply_token, reply_msg)

    return {"status": "ok"}


@app.get("/api/snapshots/{filename}")
def get_snapshot(filename: str):
    safe_name = Path(filename).name
    path = Path(settings.snapshot_dir) / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(path, media_type="image/jpeg")


@app.websocket("/ws/live")
async def websocket_live(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        # Send full initial snapshot immediately on connect
        await ws.send_json({"type": "init", "data": controller.get_state_snapshot().model_dump()})
        while True:
            # Keep alive; client can send ping
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
    except Exception:
        ws_manager.disconnect(ws)
