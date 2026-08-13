import asyncio
from typing import List, Dict, Any

try:
    from bleak import BleakScanner
    BLEAK_AVAILABLE = True
except ImportError:
    BLEAK_AVAILABLE = False


BLE_NAME_CACHE: Dict[str, str] = {}
BLUETOOTH_VENDORS = {
    "A4:77:33": "Google Pixel / Home",
    "74:D4:35": "Apple Device (iPhone/Watch/Mac)",
    "D3:51:1D": "Smart Watch / Wearable",
    "26:F0:C4": "Dispositivo Wireless Local",
    "F4:F5:DB": "Samsung Mobile",
    "64:52:99": "Intel Bluetooth Audio",
}


def is_placeholder_name(name: str | None) -> bool:
    if not name:
        return True

    normalized = name.strip().lower()
    return normalized in {"unknown", "unknown device", "dispositivo ble oculto", "aparelho oculto ble"}


def is_locally_administered_mac(mac: str) -> bool:
    first_octet = int(mac[:2], 16)
    return bool(first_octet & 0b00000010)


def get_bluetooth_vendor_name(mac: str) -> str:
    known_vendor = BLUETOOTH_VENDORS.get(mac[:8])
    if known_vendor:
        return known_vendor
    if is_locally_administered_mac(mac):
        return "Dispositivo BLE Privado"
    return f"Fabricante Bluetooth ({mac[:8]})"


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
            if raw_name and not is_placeholder_name(raw_name):
                BLE_NAME_CACHE[mac] = raw_name.strip()

            name = BLE_NAME_CACHE.get(mac, "Dispositivo BLE Oculto")
            if is_placeholder_name(name):
                name = get_bluetooth_vendor_name(mac)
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
