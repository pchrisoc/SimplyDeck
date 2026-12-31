import tempfile
import unittest
from pathlib import Path
from simplydeck.telemetry import memory, cpu_temperature, uptime

class TelemetryTest(unittest.TestCase):
    def test_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "meminfo"
            p.write_text("MemTotal: 1024 kB\nMemAvailable: 256 kB\n")
            self.assertEqual(memory(str(p)), {"total": 1048576, "used": 786432, "percent": 75.0})

    def test_temperature(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "temp"
            p.write_text("42123\n")
            self.assertEqual(cpu_temperature(str(p)), 42.1)

    def test_uptime(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "uptime"
            p.write_text("1234.5 0.0\n")
            self.assertEqual(uptime(str(p)), 1234)

if __name__ == "__main__":
    unittest.main()
