import unittest
from unittest.mock import patch

from scanners.network_scan import (
    SOCKET_TOUCH_PORTS,
    get_vendor_by_mac,
    parse_arp_output,
    resolve_hostname,
    scan_network_arp,
)


class NetworkScanTests(unittest.TestCase):
    def test_socket_touch_ports_cover_common_local_services(self):
        self.assertEqual(SOCKET_TOUCH_PORTS, (80, 443, 5341, 8080, 7000))

    def test_parse_arp_output_normalizes_windows_mac_and_resolves_hostname(self):
        arp_output = """
  Interface: 192.168.0.10 --- 0x6
    Internet Address      Physical Address      Type
    192.168.0.1           aa-bb-cc-dd-ee-ff     dynamic
    192.168.0.20          11-22-33-44-55-66     dynamic
"""
        with patch("scanners.network_scan.resolve_hostname", side_effect=["roteador", None]):
            devices = parse_arp_output(arp_output)

        self.assertEqual(
            devices,
            [
                {"ip": "192.168.0.1", "mac": "AA:BB:CC:DD:EE:FF", "name": "roteador"},
                {"ip": "192.168.0.20", "mac": "11:22:33:44:55:66", "name": "Dispositivo Oculto (192.168.0.20)"},
            ],
        )

    def test_scan_network_arp_returns_devices_from_active_scan_pipeline(self):
        arp_output = """
  Interface: 192.168.0.10 --- 0x6
    Internet Address      Physical Address      Type
    192.168.0.1           aa-bb-cc-dd-ee-ff     dynamic
"""
        with patch("scanners.network_scan.get_local_ip_and_prefix", return_value=("192.168.0.10", "192.168.0.")):
            with patch("scanners.network_scan.touch_hosts") as touch_hosts:
                with patch("scanners.network_scan.read_arp_table", return_value=arp_output):
                    with patch("scanners.network_scan.resolve_hostname", return_value="gateway"):
                        devices = scan_network_arp()

        touch_hosts.assert_called_once()
        self.assertEqual(devices[0]["mac"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(devices[0]["name"], "gateway")

    def test_parse_arp_output_uses_vendor_fallback_when_hostname_missing(self):
        arp_output = """
  Interface: 192.168.0.10 --- 0x6
    Internet Address      Physical Address      Type
    192.168.0.99          bc-dd-c2-11-22-33     dynamic
"""
        with patch("scanners.network_scan.resolve_hostname", return_value=None):
            devices = parse_arp_output(arp_output)

        self.assertEqual(devices[0]["name"], "TP-Link Router (192.168.0.99)")

    def test_get_vendor_by_mac_returns_hidden_device_label_when_prefix_is_unknown(self):
        self.assertEqual(get_vendor_by_mac("11:22:33:44:55:66"), "Dispositivo Oculto")

    def test_parse_arp_output_uses_enriched_vendor_name_when_hostname_is_missing(self):
        arp_output = """
  Interface: 192.168.0.10 --- 0x6
    Internet Address      Physical Address      Type
    192.168.0.88          64-52-99-aa-bb-cc     dynamic
"""
        with patch("scanners.network_scan.resolve_hostname", return_value=None):
            devices = parse_arp_output(arp_output)

        self.assertEqual(devices[0]["name"], "Intel Corporation (192.168.0.88)")

    def test_resolve_hostname_uses_arp_ping_fallback_when_reverse_dns_fails(self):
        with patch("scanners.network_scan.socket.gethostbyaddr", side_effect=OSError):
            with patch("scanners.network_scan.resolve_hostname_via_ping", return_value="notebook-casa"):
                with patch("scanners.network_scan.resolve_hostname_via_nbtstat", return_value=None):
                    self.assertEqual(resolve_hostname("192.168.0.25"), "notebook-casa")


if __name__ == "__main__":
    unittest.main()
