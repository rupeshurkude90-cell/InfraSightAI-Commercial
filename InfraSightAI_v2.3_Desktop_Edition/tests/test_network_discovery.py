import unittest
from app.network_discovery import _classify, OUI_HINTS

class NetworkDiscoveryTests(unittest.TestCase):
    def test_printer_classification_from_services(self):
        self.assertEqual(_classify([], ["IPP printer"], "Unknown")[0], "Printer")
    def test_media_classification_from_ssdp(self):
        self.assertEqual(_classify([], ["SSDP/UPnP"], "Unknown")[0], "Smart TV / Media")
    def test_unknown_stays_unknown_without_signals(self):
        self.assertEqual(_classify([], [], "Unknown"), ("Unknown", "low"))
    def test_vendor_hints_are_offline(self):
        self.assertEqual(OUI_HINTS.get("00:1B:A9"), "HP")

if __name__ == "__main__":
    unittest.main()
