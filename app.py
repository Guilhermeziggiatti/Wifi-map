import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from scanners.bluetooth_scan import scan_bluetooth, scan_bluetooth_continuous
from scanners.bluetooth_classic import scan_bluetooth_classic
from scanners.network_scan import scan_network_arp, scan_network_continuous
from scanners.ble_chat_server import create_ble_chat_server
from processors.slam_processor import SlamProcessor
from mock_nodes import run_mock_nodes

try:
    import winrt  # type: ignore
    WINRT_AVAILABLE = True
except ImportError:
    WINRT_AVAILABLE = False


class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception:
                pass


manager = ConnectionManager()
slam_processor = SlamProcessor()
bluetooth_devices = []
network_devices = []
selected_device_mac = None
ble_chat_server: Optional["BleChatServer"] = None
USE_MOCK_NODES = os.getenv("USE_MOCK_NODES", "0") == "1"


def update_bluetooth(devices):
    global bluetooth_devices
    bluetooth_devices = devices

def update_network(devices):
    global network_devices
    network_devices = devices
    # Injetar densidade de rede no mapa de calor
    slam_processor.update_heatmap_from_network_density(devices)


def merge_bluetooth_devices(ble_devices, classic_devices):
    merged = {}
    for device in classic_devices:
        merged[device["mac"]] = device
    for device in ble_devices:
        merged[device["mac"]] = device
    return merged


def is_ble_chat_active() -> bool:
    return WINRT_AVAILABLE and bool(ble_chat_server and getattr(ble_chat_server, "running", False))


def build_live_payload(
    bluetooth_devices,
    network_devices,
    grid,
    ble_chat_active,
):
    return {
        "devices_bluetooth": bluetooth_devices,
        "devices_network": network_devices,
        "grid": grid,
        "ble_chat_active": ble_chat_active,
    }


async def on_ble_message_received(message: str, from_mac: str):
    """Callback quando mensagem chega via Bluetooth real"""
    print(f"📨 BLE Message from {from_mac}: {message}")
    payload = {
        "type": "incoming_chat",
        "from_mac": from_mac,
        "message": message
    }
    await manager.broadcast(json.dumps(payload))


async def slam_loop():
    while True:
        slam_processor.process_environment()

        payload = build_live_payload(
            bluetooth_devices=bluetooth_devices,
            network_devices=network_devices,
            grid=slam_processor.get_grid_json(),
            ble_chat_active=is_ble_chat_active(),
        )

        await manager.broadcast(json.dumps(payload))
        await asyncio.sleep(0.5)


async def bluetooth_update_task():
    while True:
        ble_devices = await scan_bluetooth()
        classic_devices = await asyncio.to_thread(scan_bluetooth_classic)
        update_bluetooth(list(merge_bluetooth_devices(ble_devices, classic_devices).values()))
        await asyncio.sleep(4.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(slam_loop())
    asyncio.create_task(bluetooth_update_task())
    asyncio.create_task(scan_network_continuous(update_network, interval=8.0))
    if USE_MOCK_NODES:
        asyncio.create_task(run_mock_nodes(slam_processor, lambda: selected_device_mac, interval=0.5))
    
    # Inicia servidor BLE real para chat
    global ble_chat_server
    ble_chat_server = await create_ble_chat_server(on_ble_message_received)
    
    yield
    
    # Cleanup
    if ble_chat_server:
        ble_chat_server.stop()


app = FastAPI(title="RF-SLAM Backend", lifespan=lifespan)

# 1. Sirva os arquivos estáticos (CSS, JS, imagens) da pasta static
app.mount("/static", StaticFiles(directory="static"), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 2. Rota principal que entrega o HTML do dashboard
@app.get("/")
async def get_dashboard():
    return FileResponse("static/index.html")


@app.get("/status")
async def status():
    return slam_processor.get_status()


@app.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            try:
                data = json.loads(msg)
                msg_type = data.get("type")
                
                if msg_type == "select_device":
                    global selected_device_mac
                    selected_device_mac = data.get("mac")
                    print(f"Dispositivo selecionado: {selected_device_mac}")
                
                elif msg_type == "chat_message":
                    target_mac = data.get("mac")
                    chat_text = data.get("message")
                    print(f"Roteando mensagem para {target_mac}: {chat_text}")
                    
                    # Broadcast to web clients
                    payload = {
                        "type": "incoming_chat",
                        "from_mac": "Dispositivo_Local",
                        "message": chat_text
                    }
                    await manager.broadcast(json.dumps(payload))
                    
                    # Also send via real BLE if server is running
                    if ble_chat_server and ble_chat_server.running:
                        await ble_chat_server.send_to_device(f"[Web] {chat_text}")
                        
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        manager.disconnect(websocket)
