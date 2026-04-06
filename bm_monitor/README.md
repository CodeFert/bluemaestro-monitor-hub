# Blue Maestro Monitoring Service

An Ubuntu-deployable monitoring daemon for Blue Maestro Disc sensors.

## Features
- Ingests environmental readings from bmCloud REST API continuously.
- Stores historical data in a local SQLite database with migrations-on-startup.
- Supports robust JSON parsing, pagination, HTTP retries, and jitter exponential backoffs.
- Highly configurable alerting engine with state tracking.
- Out-of-the-box Slack Webhook and SMTP Email notification providers.
- `systemd` integration for hands-off server deployment.

## Tech Choices
- Python 3.11+
- HTTP: `requests` + `tenacity`
- Storage: `sqlite3`
- Config: YAML (`pyyaml`)

## Ubuntu Deployment Guide

### 1. Pre-requisites
Install standard Python development tools on the Ubuntu host:
```bash
sudo apt update
sudo apt install python3 python3-pip python3-venv sqlite3
```

### 2. Setup the User & Directories
Create an isolated system user and setup required directories structure:
```bash
sudo useradd -r -s /bin/false bm-monitor
sudo mkdir -p /opt/bm-monitor
sudo mkdir -p /etc/bm-monitor
sudo mkdir -p /var/lib/bm-monitor

# Hand over permissions
sudo chown -R bm-monitor:bm-monitor /opt/bm-monitor
sudo chown -R bm-monitor:bm-monitor /var/lib/bm-monitor
```

### 3. Application Installation
Copy this repository into `/opt/bm-monitor`.
```bash
sudo cp -r . /opt/bm-monitor/
```
Switch to the user space and create the virtualenv:
```bash
sudo -u bm-monitor bash -c 'cd /opt/bm-monitor && python3 -m venv venv'
sudo -u bm-monitor bash -c '/opt/bm-monitor/venv/bin/pip install -r /opt/bm-monitor/requirements.txt'
```

### 4. Configuration
Move the example configuration logic into `/etc`:
```bash
sudo cp /opt/bm-monitor/config.example.yaml /etc/bm-monitor/config.yaml
```
Create the environment file (which stores secrets and shouldn't be source controlled):
```bash
sudo nano /etc/bm-monitor/env
```
Inside `/etc/bm-monitor/env`:
```
BM_API_BASE_URL=https://api.bluemaestro.com/v1
BM_API_KEY=YOUR_API_KEY
DB_PATH=/var/lib/bm-monitor/bm.sqlite
```
Fix the configuration permissions:
```bash
sudo chown -R bm-monitor:bm-monitor /etc/bm-monitor
sudo chmod 600 /etc/bm-monitor/env
```

### 5. `systemd` Initialization
```bash
sudo cp /opt/bm-monitor/bm-monitor.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable bm-monitor.service
sudo systemctl start bm-monitor.service
```

### 6. Health & Logs
Monitor the process and read the live tail:
```bash
sudo systemctl status bm-monitor.service
sudo journalctl -u bm-monitor.service -f
```

Look out for configuration or REST API mismatches in the startup logs.
