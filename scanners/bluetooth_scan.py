import asyncio
from typing import List, Dict, Any

try:
    from bleak import BleakScanner
    BLEAK_AVAILABLE = True
except ImportError:
    BLEAK_AVAILABLE = False


BLE_NAME_CACHE: Dict[str, str] = {}


async def scan_bluetooth() -> List[Dict[str, Any]]:
    if not BLEAK_AVAILABLE:
        return []
    
    try:
        # Mantem o nome mais recente visto para o dispositivo quando o anuncio seguinte vier sem nome.
        devices = await BleakScanner.discover(timeout=5.0, return_adv=True)
        detected = []
        for device, adv_data in devices.values():
            mac = device.address.upper()
            raw_name = adv_data.local_name or device.name
            if raw_name and raw_name.strip():
                BLE_NAME_CACHE[mac] = raw_name.strip()

            name = BLE_NAME_CACHE.get(mac, "Aparelho Oculto BLE")
            detected.append({
                "mac": mac,
                "name": name,
                "rssi": adv_data.rssi
            })
        return sorted(detected, key=lambda item: item["rssi"], reverse=True)
    except Exception as e:
        print(f"Bluetooth scan error: {e}")
        return []


async def scan_bluetooth_continuous(callback, interval: float = 5.0):
    while True:
        devices = await scan_bluetooth()
        callback(devices)
        await asyncio.sleep(interval)
