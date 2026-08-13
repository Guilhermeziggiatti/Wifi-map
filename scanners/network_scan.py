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
    "00:1A:11": "Google / Chromecast",
    "A4:77:33": "Google Device",
    "74:D4:35": "Apple iPhone",
    "B8:27:EB": "Raspberry Pi",
    "F4:F5:DB": "Samsung Galaxy",
    "98:D3:31": "Samsung SmartTV",
    "BC:DD:C2": "TP-Link Router",
    "50:C7:BF": "TP-Link IoT",
    "28:D2:44": "Asus Motherboard",
    "64:52:99": "Intel Corporation",
    "04:D4:C4": "Intel Wireless",
    "C0:3C:59": "Xiaomi Device",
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
        hostname = resolve_hostname_via_ping(ip)
        if hostname:
            return hostname
        return resolve_hostname_via_nbtstat(ip)


def resolve_hostname_via_ping(ip: str) -> Optional[str]:
    try:
        output = subprocess.check_output(
            ["ping", "-a", "-n", "1", "-w", "200", ip],
            text=True,
            encoding="cp850",
            errors="ignore",
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.SubprocessError, OSError):
        return None

    match = re.search(r"Pinging\s+([^\s\[]+)\s+\[", output, re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def resolve_hostname_via_nbtstat(ip: str) -> Optional[str]:
    try:
        output = subprocess.check_output(
            ["nbtstat", "-A", ip],
            text=True,
            encoding="cp850",
            errors="ignore",
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.SubprocessError, OSError):
        return None

    match = re.search(r"^\s*([A-Z0-9\-_.]+)\s+<00>\s+UNIQUE", output, re.IGNORECASE | re.MULTILINE)
    if match:
        return match.group(1).strip()
    return None


def get_vendor_by_mac(mac: str) -> str:
    clean_mac = mac.replace("-", ":").upper()
    oui = clean_mac[:8]

    for prefix, name in KNOWN_OUI_PREFIXES.items():
        if oui.startswith(prefix):
            return name
    return "Dispositivo Oculto"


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
            vendor = get_vendor_by_mac(normalized_mac)
            hostname = f"{vendor} ({ip})"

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
