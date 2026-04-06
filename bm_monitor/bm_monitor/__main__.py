import os
import sys
import logging
import argparse

from bm_monitor.config import load_config
from bm_monitor.db import Database
from bm_monitor.client import BMClient
from bm_monitor.notifications import NotificationManager
from bm_monitor.alerts import AlertEngine
from bm_monitor.poller import Poller

def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        stream=sys.stdout
    )

def main():
    parser = argparse.ArgumentParser(description="Blue Maestro Monitoring Daemon")
    parser.add_argument("-c", "--config", default="config.yaml", help="Path to configuration YAML file")
    args = parser.parse_args()

    setup_logging()
    logger = logging.getLogger(__name__)
    
    config_path = args.config
    logger.info(f"Loading configuration from {config_path}")
    
    try:
        config = load_config(config_path)
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        sys.exit(1)
        
    if not config.bm_api_base_url or not config.bm_api_key:
        logger.error("BM_API_BASE_URL and BM_API_KEY must be provided via config or environment.")
        sys.exit(1)

    logger.info(f"Connecting to database at {config.db_path}")
    db = Database(config.db_path)
    
    client = BMClient(base_url=config.bm_api_base_url, api_key=config.bm_api_key)
    notifier = NotificationManager(config)
    alert_engine = AlertEngine(config, db, notifier)
    
    poller = Poller(config, db, client, alert_engine)
    
    try:
        poller.start()
    except KeyboardInterrupt:
        logger.info("Monitoring daemon stopped by user.")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
