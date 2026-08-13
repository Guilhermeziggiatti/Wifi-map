import pathlib
import unittest


class FrontendLogicTests(unittest.TestCase):
    def test_static_files_use_clean_utf8_copy_for_visible_alerts(self):
        index_source = pathlib.Path("static/index.html").read_text(encoding="utf-8", errors="ignore")
        main_source = pathlib.Path("static/main.js").read_text(encoding="utf-8", errors="ignore")

        self.assertIn("Dispositivo proximo detectado. Canal experimental BLE selecionado.", index_source)
        self.assertIn("Dispositivo proximo detectado. Canal experimental BLE selecionado.", main_source)
        self.assertNotIn("PrÃ³ximo", index_source)
        self.assertNotIn("prÃ³ximo", main_source)
        self.assertNotIn("Ã¢", main_source)

    def test_frontend_tracks_selected_device_rssi_in_data_instead_of_html_regex(self):
        source = pathlib.Path("static/main.js").read_text(encoding="utf-8", errors="ignore")
        self.assertIn("let selectedBluetoothDevice = null;", source)
        self.assertIn("selectedBluetoothDevice = filteredBluetooth[0] || null;", source)
        self.assertIn("const currentRssi = selectedBluetoothDevice?.rssi;", source)

    def test_frontend_sanitizes_unknown_names_and_updates_existing_dropdown_options(self):
        source = pathlib.Path("static/main.js").read_text(encoding="utf-8", errors="ignore")
        self.assertIn("function normalizeDeviceName(device)", source)
        self.assertIn("dropdown.querySelector(`option[value=\"${dev.mac}\"]`)", source)
        self.assertIn("existingOption.textContent = `${normalizeDeviceName(dev)} (${dev.mac})`;", source)
        self.assertIn("const cleanName = isClassic ? dev.name.replace(\"Classico:\", \"\").trim() : normalizeDeviceName(dev);", source)


if __name__ == "__main__":
    unittest.main()
