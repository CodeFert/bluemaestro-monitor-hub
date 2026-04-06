import os
import tempfile
import sqlite3
import unittest
from bm_monitor.db import Database

class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.fd,self.db_path = tempfile.mkstemp()
        self.db = Database(self.db_path)

    def tearDown(self):
        os.close(self.fd)
        os.unlink(self.db_path)

    def test_schema_created(self):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = set(row[0] for row in cur.fetchall())
        self.assertTrue({'devices', 'readings', 'alerts', 'state'}.issubset(tables))

    def test_upsert_device(self):
        self.db.upsert_device("D1", "Sensor1", "MAC1", "Loc1", "2023-01-01T00:00:00Z")
        devices = self.db.get_all_devices()
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]['name'], "Sensor1")

        # Upsert
        self.db.upsert_device("D1", "Sensor1_Updated", "MAC1", "Loc1", "2023-01-02T00:00:00Z")
        devices = self.db.get_all_devices()
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]['name'], "Sensor1_Updated")

    def test_insert_reading_idempotent(self):
        # Insert first time
        self.db.insert_reading("D1", "2023-01-01T00:00:00Z", 21.5, 45.0, 100000, 95, "{}")
        
        # Insert identical reading again (should be silently ignored)
        self.db.insert_reading("D1", "2023-01-01T00:00:00Z", 21.5, 45.0, 100000, 95, "{}")

        with self.db._get_conn() as conn:
            cur = conn.execute("SELECT COUNT(*) as count FROM readings WHERE device_id = 'D1'")
            count = cur.fetchone()['count']
            self.assertEqual(count, 1)

    def test_state_management(self):
        self.db.set_state("test_key", "value1")
        val = self.db.get_state("test_key")
        self.assertEqual(val, "value1")

        self.db.set_state("test_key", "value2")
        val = self.db.get_state("test_key")
        self.assertEqual(val, "value2")
        
    def test_alerts_management(self):
        # New alert
        self.db.upsert_active_alert("D1", "temp_c", "2023-01-01T00:00:00Z", "2023-01-01T00:00:00Z", "Alert 1")
        alert = self.db.get_active_alert("D1", "temp_c")
        self.assertIsNotNone(alert)
        self.assertEqual(alert['message'], "Alert 1")
        
        # Update alert
        self.db.upsert_active_alert("D1", "temp_c", "2023-01-01T00:00:00Z", "2023-01-01T01:00:00Z", "Alert 2")
        alert = self.db.get_active_alert("D1", "temp_c")
        self.assertEqual(alert['last_trigger_ts'], "2023-01-01T01:00:00Z")
        self.assertEqual(alert['message'], "Alert 2")
        
        # Close alert
        closed = self.db.close_active_alert("D1", "temp_c")
        self.assertTrue(closed)
        alert = self.db.get_active_alert("D1", "temp_c")
        self.assertIsNone(alert)
        
        # Cannot close already closed alert
        closed = self.db.close_active_alert("D1", "temp_c")
        self.assertFalse(closed)

if __name__ == '__main__':
    unittest.main()
