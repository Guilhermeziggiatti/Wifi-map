import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple


ARP_ENTRY_REGEX = re.compile(
    r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})"
)
SOCKET_TOUCH_PORTS = (80, 443, 5341, 8080, 7000)

KNOWN_OUI_PREFIXES = {
    "00:1A:11": "Google/Chromecast",
    "A4:77:33": "Google/Chromecast",
    "74:D4:35": "Apple",
    "B8:27:EB": "Apple",
    "F4:F5:DB": "Samsung",
    "98:D3:31": "Samsung",
    "BC:DD:C2": "TP-Link",
    "50:C7:BF": "TP-Link",
}


def get_local_ip_and_prefix() -> Tuple[str, str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        prefix = ".".join(ip.split(".")[:3]) + "."
        return ip, prefix
    except OSError:
        return "127.0.0.1", "192.168.0."
    finally:
        sock.close()


def fast_socket_touch(ip: str) -> bool:
    for port in SOCKET_TOUCH_PORTS:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.settimeout(0.15)
            sock.connect((ip, port))
            return True
        except OSError:
            continue
        finally:
            sock.close()
    return False


def touch_hosts(my_ip: str, prefix: str) -> None:
    targets = [f"{prefix}{host}" for host in range(1, 255) if f"{prefix}{host}" != my_ip]
    with ThreadPoolExecutor(max_workers=80) as executor:
        list(executor.map(fast_socket_touch, targets))


def read_arp_table() -> str:
    try:
        return subprocess.check_output(["arp", "-a"], text=True, encoding="cp850", errors="ignore")
    except (subprocess.SubprocessError, OSError):
        return ""


def resolve_hostname(ip: str) -> Optional[str]:
    try:
        return socket.gethostbyaddr(ip)[0]
    except OSError:
        return None


def vendor_from_mac(normalized_mac: str) -> str:
    return KNOWN_OUI_PREFIXES.get(normalized_mac[:8], "Desconhecido")


def parse_arp_output(output: str) -> List[Dict[str, Any]]:
    devices: List[Dict[str, Any]] = []
    seen_macs = set()

    for line in output.splitlines():
        match = ARP_ENTRY_REGEX.search(line)
        if not match:
            continue

        ip, mac = match.groups()
        normalized_mac = mac.replace("-", ":").upper()
        if normalized_mac in seen_macs or normalized_mac in {"FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"}:
            continue

        seen_macs.add(normalized_mac)
        hostname = resolve_hostname(ip)
        if not hostname:
            vendor = vendor_from_mac(normalized_mac)
            hostname = f"{vendor} ({ip})" if vendor != "Desconhecido" else f"Dispositivo de Rede ({ip})"

        devices.append({"ip": ip, "mac": normalized_mac, "name": hostname})

    return devices


def scan_network_arp() -> List[Dict[str, Any]]:
    try:
        my_ip, prefix = get_local_ip_and_prefix()
        touch_hosts(my_ip, prefix)
        return parse_arp_output(read_arp_table())
    except Exception as exc:
        print(f"Network ARP scan error: {exc}")
        return []


async def scan_network_continuous(callback, interval: float = 10.0):
    import asyncio

    while True:
        devices = await asyncio.to_thread(scan_network_arp)
        callback(devices)
        await asyncio.sleep(interval)
