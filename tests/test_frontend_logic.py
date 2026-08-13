import pathlib
import unittest


class FrontendLogicTests(unittest.TestCase):
    def test_frontend_tracks_selected_device_rssi_in_data_instead_of_html_regex(self):
        source = pathlib.Path("static/main.js").read_text(encoding="utf-8", errors="ignore")
        self.assertIn("let selectedBluetoothDevice = null;", source)
        self.assertIn("selectedBluetoothDevice = filteredBluetooth[0] || null;", source)
        self.assertIn("const currentRssi = selectedBluetoothDevice?.rssi;", source)


if __name__ == "__main__":
    unittest.main()
