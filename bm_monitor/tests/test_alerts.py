import unittest
from unittest.mock import MagicMock
from datetime import datetime, timezone
import json

from bm_monitor.db import Database
from bm_monitor.config import AppConfig, DeviceConfig, ThresholdConfig
from bm_monitor.alerts import AlertEngine
from bm_monitor.notifications import NotificationManager

class TestAlertEngine(unittest.TestCase):
    def setUp(self):
        # Temp file DB for tests
        import tempfile, os
        self.fd, self.db_path = tempfile.mkstemp()
        self.db = Database(self.db_path)
        
        # Base config: 2 consecutive polls, 30 min cooldown
        self.config = AppConfig(
            bm_api_base_url="https://api.test",
            bm_api_key="test",
            alert_consecutive_polls=2,
            alert_cooldown_minutes=30,
            default_thresholds=DeviceConfig(
                temp_c=ThresholdConfig(min=10.0, max=25.0)
            )
        )
        
        self.notifier = NotificationManager(self.config)
        self.notifier.send_notification = MagicMock()
        
        self.engine = AlertEngine(self.config, self.db, self.notifier)

    def test_normal_reading(self):
        self.engine.process_reading("D1", "temp_c", 20.0, "2023-01-01T00:00:00Z")
        self.notifier.send_notification.assert_not_called()
        self.assertEqual(self.db.get_state("alert_consec_D1_temp_c"), "0")

    def test_out_of_range_consecutive_trigger(self):
        # Poll 1 (out of range, but consec=1 < 2)
        self.engine.process_reading("D1", "temp_c", 30.0, "2023-01-01T00:00:00Z")
        self.notifier.send_notification.assert_not_called()
        self.assertEqual(self.db.get_state("alert_consec_D1_temp_c"), "1")
        
        # Poll 2 (out of range, consec=2 >= 2 -> alert triggered)
        self.engine.process_reading("D1", "temp_c", 30.0, "2023-01-01T00:01:00Z")
        self.notifier.send_notification.assert_called_once()
        self.assertEqual(self.db.get_state("alert_consec_D1_temp_c"), "2")
        
        alert = self.db.get_active_alert("D1", "temp_c")
        self.assertIsNotNone(alert)

    def test_alert_cooldown(self):
        # Trigger alert
        self.engine.process_reading("D1", "temp_c", 30.0, "2023-01-01T00:00:00Z")
        self.engine.process_reading("D1", "temp_c", 30.0, "2023-01-01T00:01:00Z")
        self.notifier.send_notification.reset_mock()
        
        # Poll 3 (out of range, consec=3, but within 30 min cooldown -> no remind)
        self.engine.process_reading("D1", "temp_c", 30.0, "2023-01-01T00:15:00Z")
        self.notifier.send_notification.assert_not_called()
        
        # Poll 4 (out of range, beyond 30 min cooldown -> reminder sent)
        self.engine.process_reading("D1", "temp_c", 30.0, "2023-01-01T00:32:00Z")
        self.notifier.send_notification.assert_called_once()

    def test_recovery(self):
        # Trigger alert
        self.engine.process_reading("D1", "temp_c", 30.0, "2023-01-01T00:00:00Z")
        self.engine.process_reading("D1", "temp_c", 30.0, "2023-01-01T00:01:00Z")
        self.notifier.send_notification.reset_mock()
        
        # Poll 3 (normal -> recovery)
        self.engine.process_reading("D1", "temp_c", 20.0, "2023-01-01T00:02:00Z")
        self.notifier.send_notification.assert_called_once()
        
        args = self.notifier.send_notification.call_args[0]
        self.assertTrue("RECOVERY" in args[0])
        
        alert = self.db.get_active_alert("D1", "temp_c")
        self.assertIsNone(alert)
        self.assertEqual(self.db.get_state("alert_consec_D1_temp_c"), "0")

    def tearDown(self):
        import os
        os.close(self.fd)
        os.unlink(self.db_path)

if __name__ == '__main__':
    unittest.main()
