import asyncio
import unittest
from unittest.mock import patch

import app
from scanners import bluetooth_scan


class FakeDevice:
    def __init__(self, address: str, name: str | None = None):
        self.address = address
        self.name = name


class FakeAdvData:
    def __init__(self, local_name: str | None, rssi: int):
        self.local_name = local_name
        self.rssi = rssi


class BluetoothScanTests(unittest.TestCase):
    def setUp(self):
        bluetooth_scan.BLE_NAME_CACHE.clear()

    def test_scan_bluetooth_reuses_cached_name_when_advertisement_has_no_name(self):
        first_scan = {
            "1": (FakeDevice("AA:BB:CC:DD:EE:FF"), FakeAdvData("Fone Sala", -55)),
        }
        second_scan = {
            "1": (FakeDevice("AA:BB:CC:DD:EE:FF"), FakeAdvData(None, -60)),
        }

        with patch.object(bluetooth_scan, "BLEAK_AVAILABLE", True):
            with patch.object(bluetooth_scan.BleakScanner, "discover", side_effect=[first_scan, second_scan]):
                first_result = asyncio.run(bluetooth_scan.scan_bluetooth())
                second_result = asyncio.run(bluetooth_scan.scan_bluetooth())

        self.assertEqual(first_result[0]["name"], "Fone Sala")
        self.assertEqual(second_result[0]["name"], "Fone Sala")

    def test_merge_bluetooth_devices_deduplicates_by_mac(self):
        merged = app.merge_bluetooth_devices(
            [
                {"mac": "AA:BB:CC:DD:EE:FF", "name": "BLE Fone", "rssi": -50},
                {"mac": "11:22:33:44:55:66", "name": "BLE Relogio", "rssi": -70},
            ],
            [
                {"mac": "AA:BB:CC:DD:EE:FF", "name": "Classic Fone", "rssi": -65},
                {"mac": "77:88:99:AA:BB:CC", "name": "Classic Caixa", "rssi": -65},
            ],
        )

        self.assertEqual(len(merged), 3)
        self.assertEqual(merged["AA:BB:CC:DD:EE:FF"]["name"], "BLE Fone")
        self.assertIn("77:88:99:AA:BB:CC", merged)


if __name__ == "__main__":
    unittest.main()
