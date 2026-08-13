import unittest

import app


class AppPayloadTests(unittest.TestCase):
    def test_build_live_payload_exposes_ble_chat_status(self):
        bluetooth_devices = [{"mac": "AA:BB:CC:DD:EE:FF", "name": "Fone", "rssi": -55}]
        network_devices = [{"ip": "192.168.0.2", "mac": "11:22:33:44:55:66", "name": "Host"}]
        grid = [[0.1, 0.2], [0.3, 0.4]]

        payload = app.build_live_payload(
            bluetooth_devices=bluetooth_devices,
            network_devices=network_devices,
            grid=grid,
            ble_chat_active=False,
        )

        self.assertEqual(payload["devices_bluetooth"], bluetooth_devices)
        self.assertEqual(payload["devices_network"], network_devices)
        self.assertEqual(payload["grid"], grid)
        self.assertFalse(payload["ble_chat_active"])


if __name__ == "__main__":
    unittest.main()
