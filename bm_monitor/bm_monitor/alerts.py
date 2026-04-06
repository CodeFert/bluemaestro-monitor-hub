import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, Optional

from bm_monitor.config import AppConfig
from bm_monitor.db import Database
from bm_monitor.notifications import NotificationManager

logger = logging.getLogger(__name__)

class AlertEngine:
    def __init__(self, config: AppConfig, db: Database, notifier: NotificationManager):
        self.config = config
        self.db = db
        self.notifier = notifier

    def _get_threshold(self, device_id: str, metric: str):
        dev_config = self.config.device_overrides.get(device_id, self.config.default_thresholds)
        return getattr(dev_config, metric, None)

    def _is_out_of_range(self, value: Optional[float], threshold) -> bool:
        if value is None or threshold is None:
            return False
            
        if threshold.min is not None and value < threshold.min:
            return True
        if threshold.max is not None and value > threshold.max:
            return True
            
        return False

    def _format_threshold(self, threshold) -> str:
        if not threshold:
            return "None"
        parts = []
        if threshold.min is not None:
            parts.append(f"Min: {threshold.min}")
        if threshold.max is not None:
            parts.append(f"Max: {threshold.max}")
        return ", ".join(parts)

    def process_reading(self, device_id: str, metric: str, value: Optional[float], ts_utc: str):
        threshold = self._get_threshold(device_id, metric)
        if threshold is None:
            return

        out_of_range = self._is_out_of_range(value, threshold)
        
        consecutive_key = f"alert_consec_{device_id}_{metric}"
        # We assume ts_utc is ISO format from the API, we standardise it slightly
        try:
            current_ts = datetime.fromisoformat(ts_utc.replace("Z", "+00:00"))
        except ValueError:
            logger.warning(f"Invalid timestamp format: {ts_utc}")
            return
            
        active_alert = self.db.get_active_alert(device_id, metric)

        if out_of_range:
            # Increment consecutive counter
            consec_str = self.db.get_state(consecutive_key)
            consec = int(consec_str) if consec_str else 0
            consec += 1
            self.db.set_state(consecutive_key, str(consec))
            
            logger.debug(f"{device_id} {metric} is out of range ({value}). Consecutive: {consec}")

            if consec >= self.config.alert_consecutive_polls:
                # Need to alert if cooldown has passed, or if this is the first alert
                if active_alert:
                    last_trigger = datetime.fromisoformat(active_alert['last_trigger_ts'].replace("Z", "+00:00"))
                    cooldown_delta = timedelta(minutes=self.config.alert_cooldown_minutes)
                    
                    if current_ts - last_trigger >= cooldown_delta:
                        # Send reminder
                        first_trigger = datetime.fromisoformat(active_alert['first_trigger_ts'].replace("Z", "+00:00"))
                        duration = current_ts - first_trigger
                        subject = f"REMINDER ALERT: {device_id} - {metric} Out of Range"
                        body = (
                            f"Device: {device_id}\n"
                            f"Metric: {metric}\n"
                            f"Current Value: {value}\n"
                            f"Threshold: {self._format_threshold(threshold)}\n"
                            f"Duration Out of Range: {duration}\n"
                            f"Timestamp: {ts_utc}\n"
                        )
                        self.notifier.send_notification(subject, body)
                        self.db.upsert_active_alert(device_id, metric, active_alert['first_trigger_ts'], ts_utc, body)
                        logger.info(f"Sent reminder alert for {device_id} {metric}")
                else:
                    # New alert
                    subject = f"ALERT: {device_id} - {metric} Out of Range"
                    body = (
                        f"Device: {device_id}\n"
                        f"Metric: {metric}\n"
                        f"Current Value: {value}\n"
                        f"Threshold: {self._format_threshold(threshold)}\n"
                        f"Timestamp: {ts_utc}\n"
                    )
                    self.notifier.send_notification(subject, body)
                    self.db.upsert_active_alert(device_id, metric, ts_utc, ts_utc, body)
                    logger.info(f"Sent new alert for {device_id} {metric}")
        else:
            # Value is normal
            # Reset consecutive counter
            self.db.set_state(consecutive_key, "0")
            
            if active_alert:
                # Send recovery
                first_trigger = datetime.fromisoformat(active_alert['first_trigger_ts'].replace("Z", "+00:00"))
                duration = current_ts - first_trigger
                subject = f"RECOVERY: {device_id} - {metric} is normal"
                body = (
                    f"Device: {device_id}\n"
                    f"Metric: {metric}\n"
                    f"Current Value: {value}\n"
                    f"Threshold: {self._format_threshold(threshold)}\n"
                    f"Was out of range for: {duration}\n"
                    f"Timestamp: {ts_utc}\n"
                )
                self.notifier.send_notification(subject, body)
                self.db.close_active_alert(device_id, metric)
                logger.info(f"Sent recovery notification for {device_id} {metric}")
