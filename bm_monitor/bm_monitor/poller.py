import logging
import time
import json
from datetime import datetime, timezone
from typing import Any, Dict

from bm_monitor.config import AppConfig
from bm_monitor.db import Database
from bm_monitor.client import BMClient
from bm_monitor.alerts import AlertEngine

logger = logging.getLogger(__name__)

class Poller:
    def __init__(self, config: AppConfig, db: Database, client: BMClient, alert_engine: AlertEngine):
        self.config = config
        self.db = db
        self.client = client
        self.alert_engine = alert_engine
        
    def run_once(self):
        """Run a single iteration of the polling loop."""
        logger.info("Starting polling iteration")
        
        # 1. Refresh devices if needed
        last_refresh_str = self.db.get_state("last_device_refresh_ts")
        now = datetime.now(timezone.utc)
        
        needs_refresh = True
        if last_refresh_str:
            last_refresh = datetime.fromisoformat(last_refresh_str.replace("Z", "+00:00"))
            if (now - last_refresh).total_seconds() < self.config.device_refresh_interval_seconds:
                needs_refresh = False
                
        if needs_refresh:
            logger.info("Refreshing device list from API")
            devices = self.client.get_devices()
            for dev in devices:
                self.db.upsert_device(
                    device_id=dev.get("id", dev.get("device_id", "")),
                    name=dev.get("name", ""),
                    mac=dev.get("mac", dev.get("serial", "")),
                    location=dev.get("location", ""),
                    last_seen=dev.get("last_seen", "")
                )
            self.db.set_state("last_device_refresh_ts", now.isoformat())
            
        # 2. Poll readings for each device
        all_devices = self.db.get_all_devices()
        logger.info(f"Polling readings for {len(all_devices)} devices")
        
        for dev in all_devices:
            device_id = dev["device_id"]
            if not device_id:
                continue
                
            last_poll_key = f"last_poll_ts_{device_id}"
            since_ts = self.db.get_state(last_poll_key)
            
            readings = self.client.get_readings(device_id, since=since_ts)
            if readings:
                logger.info(f"Fetched {len(readings)} readings for {device_id}")
                
            latest_ts_for_device = since_ts
            
            for reading in readings:
                # TODO: refine reading parsing based on actual bmCloud data format
                ts_utc = reading.get("ts_utc", reading.get("timestamp_utc", ""))
                if not ts_utc:
                    continue
                    
                temp_c = reading.get("temp_c", reading.get("temperature", None))
                rh_pct = reading.get("rh_pct", reading.get("humidity", None))
                pressure_pa = reading.get("pressure_pa", reading.get("pressure", None))
                battery_pct = reading.get("battery_pct", reading.get("battery", None))
                raw_json = json.dumps(reading)
                
                self.db.insert_reading(
                    device_id=device_id,
                    ts_utc=ts_utc,
                    temp_c=temp_c,
                    rh_pct=rh_pct,
                    pressure_pa=pressure_pa,
                    battery_pct=battery_pct,
                    raw_json=raw_json
                )
                
                # Check for alerts
                self.alert_engine.process_reading(device_id, "temp_c", temp_c, ts_utc)
                self.alert_engine.process_reading(device_id, "rh_pct", rh_pct, ts_utc)
                self.alert_engine.process_reading(device_id, "pressure_pa", pressure_pa, ts_utc)
                self.alert_engine.process_reading(device_id, "battery_pct", battery_pct, ts_utc)
                
                # keep track of the latest timestamp
                if not latest_ts_for_device or ts_utc > latest_ts_for_device:
                    latest_ts_for_device = ts_utc
                    
            if latest_ts_for_device and latest_ts_for_device != since_ts:
                self.db.set_state(last_poll_key, latest_ts_for_device)

    def start(self):
        """Run the polling loop indefinitely."""
        logger.info(f"Starting poller daemon (interval: {self.config.poll_interval_seconds}s)")
        while True:
            try:
                self.run_once()
            except Exception as e:
                logger.error(f"Error in polling loop: {e}", exc_info=True)
                
            logger.debug(f"Sleeping for {self.config.poll_interval_seconds} seconds")
            time.sleep(self.config.poll_interval_seconds)
