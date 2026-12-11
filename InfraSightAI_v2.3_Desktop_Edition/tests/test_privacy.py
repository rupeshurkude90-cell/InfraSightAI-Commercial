import unittest
from ai_engine.privacy_filter import sanitise_prompt_payload
from ai_engine.troubleshooting import build_prompt

class PrivacyTests(unittest.TestCase):
    def test_allowlist_excludes_identity_and_network_data(self):
        prompt = build_prompt("CORP-LAPTOP-01", {
            "hostname": "CORP-LAPTOP-01", "os_name": "Windows", "os_release": "11",
            "architecture": "AMD64", "primary_ip": "10.1.2.3", "mac_address": "aa:bb:cc:dd:ee:ff",
            "cpu": {"model": "Example CPU", "physical_cores": 4, "logical_cores": 8, "serial": "SECRET123"},
            "memory": {"total_gb": 16, "available_gb": 4, "used_percent": 75, "username": "alice"},
            "disks": [{"mountpoint": "C:\\Users\\alice", "filesystem": "NTFS", "total_gb": 500, "free_gb": 100, "used_percent": 80}],
            "network": {"interfaces": [{"name": "Ethernet", "ipv4": "10.1.2.3"}]}
        }, {"cpu_percent": 20, "memory_percent": 75}, [], [{"metric":"cpu", "message":"host 10.1.2.3 token=abc", "severity":"warning"}])
        for forbidden in ("CORP-LAPTOP-01", "10.1.2.3", "aa:bb:cc:dd:ee:ff", "alice", "SECRET123", "C:\\\\Users"):
            self.assertNotIn(forbidden, prompt)
        self.assertIn("Managed Endpoint", prompt)
        self.assertIn("Example CPU", prompt)

if __name__ == "__main__": unittest.main()
