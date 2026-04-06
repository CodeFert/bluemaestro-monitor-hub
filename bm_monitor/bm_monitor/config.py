import os
import yaml
from dataclasses import dataclass, field
from typing import Dict, Any, Optional

@dataclass
class ThresholdConfig:
    min: Optional[float] = None
    max: Optional[float] = None

@dataclass
class DeviceConfig:
    temp_c: ThresholdConfig = field(default_factory=ThresholdConfig)
    rh_pct: ThresholdConfig = field(default_factory=ThresholdConfig)
    pressure_pa: ThresholdConfig = field(default_factory=ThresholdConfig)
    battery_pct: ThresholdConfig = field(default_factory=ThresholdConfig)

@dataclass
class AppConfig:
    bm_api_base_url: str
    bm_api_key: str
    poll_interval_seconds: int = 60
    device_refresh_interval_seconds: int = 600
    alert_consecutive_polls: int = 3
    alert_cooldown_minutes: int = 30
    default_thresholds: DeviceConfig = field(default_factory=DeviceConfig)
    device_overrides: Dict[str, DeviceConfig] = field(default_factory=dict)
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_pass: Optional[str] = None
    smtp_from: Optional[str] = None
    alert_to: list[str] = field(default_factory=list)
    slack_webhook_url: Optional[str] = None
    db_path: str = "bm.sqlite"

def load_config(config_path: str) -> AppConfig:
    data = {}
    if os.path.exists(config_path):
        with open(config_path, 'r') as f:
            data = yaml.safe_load(f) or {}

    def parse_thresholds(t_data: dict) -> DeviceConfig:
        return DeviceConfig(
            temp_c=ThresholdConfig(**t_data.get('temp_c', {})),
            rh_pct=ThresholdConfig(**t_data.get('rh_pct', {})),
            pressure_pa=ThresholdConfig(**t_data.get('pressure_pa', {})),
            battery_pct=ThresholdConfig(**t_data.get('battery_pct', {})),
        )

    # Defaults
    defaults_data = data.get('default_thresholds', {})
    default_thresholds = parse_thresholds(defaults_data)

    # Overrides
    overrides_data = data.get('device_overrides', {})
    device_overrides = {
        mac: parse_thresholds(dev_data) 
        for mac, dev_data in overrides_data.items()
    }
    
    # helper for alert_to env parsing
    alert_to_env = os.environ.get("ALERT_TO")
    if alert_to_env:
        alert_to = [x.strip() for x in alert_to_env.split(",")]
    else:
        alert_to = data.get("alert_to", [])

    return AppConfig(
        bm_api_base_url=os.environ.get("BM_API_BASE_URL", data.get("bm_api_base_url", "")),
        bm_api_key=os.environ.get("BM_API_KEY", data.get("bm_api_key", "")),
        poll_interval_seconds=data.get("poll_interval_seconds", 60),
        device_refresh_interval_seconds=data.get("device_refresh_interval_seconds", 600),
        alert_consecutive_polls=data.get("alert_consecutive_polls", 3),
        alert_cooldown_minutes=data.get("alert_cooldown_minutes", 30),
        default_thresholds=default_thresholds,
        device_overrides=device_overrides,
        smtp_host=os.environ.get("SMTP_HOST", data.get("smtp_host")),
        smtp_port=int(os.environ.get("SMTP_PORT", data.get("smtp_port", 587))),
        smtp_user=os.environ.get("SMTP_USER", data.get("smtp_user")),
        smtp_pass=os.environ.get("SMTP_PASS", data.get("smtp_pass")),
        smtp_from=os.environ.get("SMTP_FROM", data.get("smtp_from")),
        alert_to=alert_to,
        slack_webhook_url=os.environ.get("SLACK_WEBHOOK_URL", data.get("slack_webhook_url")),
        db_path=os.environ.get("DB_PATH", data.get("db_path", "bm.sqlite")),
    )
