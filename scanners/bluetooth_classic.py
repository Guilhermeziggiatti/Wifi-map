import json
import re
import subprocess
from typing import Any, Dict, List


def scan_bluetooth_classic() -> List[Dict[str, Any]]:
    """Consulta dispositivos Bluetooth registrados pelo Windows via PowerShell."""
    try:
        output = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-PnpDevice -Class Bluetooth | Select-Object FriendlyName,InstanceId | ConvertTo-Json -Compress",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.SubprocessError, OSError):
        return []

    if not output.strip():
        return []

    try:
        data: Any = json.loads(output)
    except json.JSONDecodeError:
        return []

    if not isinstance(data, list):
        data = [data]

    devices: List[Dict[str, Any]] = []
    for item in data:
        name = item.get("FriendlyName") or "Dispositivo Classico Oculto"
        instance_id = item.get("InstanceId") or ""
        match = re.search(r"([0-9A-F]{12})", instance_id.upper())
        mac = "00:00:00:00:00:00"
        if match:
            raw_mac = match.group(1)
            mac = ":".join(raw_mac[i : i + 2] for i in range(0, 12, 2))

        devices.append(
            {
                "mac": mac,
                "name": f"Classico: {name}",
                "rssi": -65,
            }
        )

    return devices
