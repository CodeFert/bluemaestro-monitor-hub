import sqlite3
from typing import List, Dict, Any, Optional

class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()

    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            
            # devices table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS devices (
                    device_id TEXT PRIMARY KEY,
                    name TEXT,
                    mac TEXT,
                    location TEXT,
                    last_seen TEXT
                )
            ''')
            
            # readings table
            # Unique constraint on device_id + ts_utc to ensure idempotency.
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT,
                    ts_utc TEXT,
                    temp_c REAL,
                    rh_pct REAL,
                    pressure_pa REAL,
                    battery_pct REAL,
                    raw_json TEXT,
                    UNIQUE(device_id, ts_utc)
                )
            ''')
            
            # alerts table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT,
                    metric TEXT,
                    state TEXT,
                    first_trigger_ts TEXT,
                    last_trigger_ts TEXT,
                    message TEXT,
                    UNIQUE(device_id, metric, state)
                )
            ''')
            
            # state table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS state (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            ''')
            conn.commit()

    def upsert_device(self, device_id: str, name: str, mac: str, location: str, last_seen: str):
        with self._get_conn() as conn:
            conn.execute('''
                INSERT INTO devices (device_id, name, mac, location, last_seen)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    name=excluded.name,
                    mac=excluded.mac,
                    location=excluded.location,
                    last_seen=excluded.last_seen
            ''', (device_id, name, mac, location, last_seen))

    def insert_reading(self, device_id: str, ts_utc: str, temp_c: Optional[float], 
                       rh_pct: Optional[float], pressure_pa: Optional[float], 
                       battery_pct: Optional[float], raw_json: str):
        with self._get_conn() as conn:
            # We use OR IGNORE so exact duplicates simply skip insert silently.
            conn.execute('''
                INSERT OR IGNORE INTO readings (device_id, ts_utc, temp_c, rh_pct, pressure_pa, battery_pct, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (device_id, ts_utc, temp_c, rh_pct, pressure_pa, battery_pct, raw_json))

    def set_state(self, key: str, value: str):
        with self._get_conn() as conn:
            conn.execute('''
                INSERT INTO state (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
            ''', (key, value))

    def get_state(self, key: str) -> Optional[str]:
        with self._get_conn() as conn:
            cur = conn.execute('SELECT value FROM state WHERE key = ?', (key,))
            row = cur.fetchone()
            return row['value'] if row else None

    # Alert management
    def upsert_active_alert(self, device_id: str, metric: str, first_trigger_ts: str, last_trigger_ts: str, message: str):
        with self._get_conn() as conn:
            conn.execute('''
                INSERT INTO alerts (device_id, metric, state, first_trigger_ts, last_trigger_ts, message)
                VALUES (?, ?, 'OPEN', ?, ?, ?)
                ON CONFLICT(device_id, metric, state) DO UPDATE SET
                    last_trigger_ts=excluded.last_trigger_ts,
                    message=excluded.message
            ''', (device_id, metric, first_trigger_ts, last_trigger_ts, message))
            
    def close_active_alert(self, device_id: str, metric: str) -> bool:
        """Returns True if an open alert was closed."""
        with self._get_conn() as conn:
            cur = conn.execute('''
                UPDATE alerts SET state = 'CLOSED' 
                WHERE device_id = ? AND metric = ? AND state = 'OPEN'
            ''', (device_id, metric))
            return cur.rowcount > 0

    def get_active_alert(self, device_id: str, metric: str) -> Optional[Dict[str, Any]]:
        with self._get_conn() as conn:
            cur = conn.execute('''
                SELECT * FROM alerts 
                WHERE device_id = ? AND metric = ? AND state = 'OPEN'
            ''', (device_id, metric))
            row = cur.fetchone()
            return dict(row) if row else None
            
    def get_all_devices(self) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            cur = conn.execute('SELECT * FROM devices')
            return [dict(row) for row in cur.fetchall()]
