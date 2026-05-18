import asyncio
import struct
import argparse
import subprocess
import datetime
from datetime import datetime
import json
import urllib.request
import os
import sqlite3
from bleak import BleakScanner

try:
    import RPi.GPIO as GPIO
except ImportError:
    GPIO = None

DEFAULT_MIN_TEMP = 35.0   
DEFAULT_MAX_TEMP = 39.0   

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "measurements.db")

def init_db():
    """Create the DB schema if it doesn't exist. Called once at startup."""
    conn = sqlite3.connect(DB_FILE, timeout=15.0)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS measurements 
                 (timestamp TEXT, mac TEXT, name TEXT, temp REAL, hum REAL, batt INT, incubator TEXT)''')
    c.execute('''CREATE INDEX IF NOT EXISTS idx_timestamp ON measurements(timestamp)''')
    c.execute('''CREATE INDEX IF NOT EXISTS idx_mac ON measurements(mac)''')
    conn.commit()
    conn.close()

def write_measurement(ts, mac, name, temp, hum, batt, incubator):
    """Open a fresh connection, write one row, and close. Avoids stale inode issues."""
    try:
        conn = sqlite3.connect(DB_FILE, timeout=15.0)
        conn.execute(
            "INSERT INTO measurements VALUES (?, ?, ?, ?, ?, ?, ?)",
            (ts, mac, name, temp, hum, batt, incubator)
        )
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"[DB ERROR] {e}")
        return False

# The generic Blue Maestro Tempo device seems to broadcast Company ID 307
BLUE_MAESTRO_COMPANY_ID = 307

def trigger_escalation_sequence(display_name, temp, current_min, current_max, level, settings):
    """Executes Twilio SMS/Voice alerts."""
    twilio_sid = settings.get("twilio_account_sid", "").strip()
    twilio_token = settings.get("twilio_auth_token", "").strip()
    twilio_from = settings.get("twilio_from_number", "").strip()
    contacts_str = settings.get("escalation_contacts", "").strip()
    
    if not twilio_sid or not twilio_token or not contacts_str or not twilio_from:
        return

    try:
        from twilio.rest import Client
        client = Client(twilio_sid, twilio_token)
        contacts = [c.strip() for c in contacts_str.split(',') if c.strip()]
        if not contacts: return
        
        target_number = contacts[level % len(contacts)]
        msg = f"EMERGENCY: BlueMaestro Sensor {display_name} has breached thresholds! Current Temperature is {temp}C. Safe range is {current_min}C to {current_max}C."
        
        message = client.messages.create(body=msg, from_=twilio_from, to=target_number)
        print(f"Twilio SMS dispatched to {target_number} (SID: {message.sid})")
    except Exception as e:
        print(f"Failed to dispatch Twilio escalation: {e}")

def trigger_notification(title, message):
    import platform
    import shutil
    system = platform.system()
    try:
        if system == "Darwin":
            escaped_message = message.replace('"', '\\"')
            escaped_title = title.replace('"', '\\"')
            script = f'display notification "{escaped_message}" with title "{escaped_title}" sound name "Basso"'
            subprocess.run(["osascript", "-e", script], check=True)
        elif system == "Linux" and shutil.which("notify-send"):
            subprocess.run(["notify-send", title, message], check=False)
    except Exception as e:
         print(f"Failed to send native notification: {e}")

def parse_tempo_disc_data(data: bytes):
    if len(data) < 17: return None
    try:
        temp_raw = struct.unpack("<h", data[15:17])[0]
        battery = data[1]
        
        if len(data) >= 19:
            hum_raw = struct.unpack("<h", data[17:19])[0]
            humidity = hum_raw / 100.0
        else:
            humidity = 0.0

        return {
            "temperature_c": temp_raw / 100.0,
            "humidity": humidity,
            "battery": battery,
            "raw": data.hex()
        }
    except: return None

def parse_ibeacon_data(data):
    """Parses common iBeacon formats that encode sensor data."""
    try:
        if len(data) >= 21 and data[0] == 0x02 and data[1] == 0x15:
             major = struct.unpack(">H", data[18:20])[0]
             minor = struct.unpack(">H", data[20:22])[0]
             temp = (major - 1000) / 10.0 if major > 1000 else major / 10.0
             hum = minor / 10.0
             return {"temperature_c": temp, "humidity": hum, "battery": 100}
        return None
    except: return None

def log_to_google_sheets(webhook_url, sensor_addr, temp, hum, batt, incubator=None):
    if not webhook_url: return
    data = {"timestamp": datetime.now().isoformat(), "sensor": sensor_addr, "temperature": temp, "humidity": hum, "battery": batt, "incubator": incubator}
    try:
        req = urllib.request.Request(webhook_url, data=json.dumps(data).encode('utf-8'), method="POST")
        req.add_header('Content-Type', 'application/json')
        import ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        urllib.request.urlopen(req, timeout=5.0, context=ctx)
    except Exception as e:
        print(f"Failed to log to Google Sheets: {e}")

async def scan_and_monitor(min_temp: float, max_temp: float, webhook_url: str = None, log_interval: int = 600):
    print(f"Starting Blue Maestro BLE Monitor...")
    script_dir = os.path.dirname(os.path.abspath(__file__))
    settings_file = os.path.join(script_dir, "settings.json")
    sensors_file = os.path.join(script_dir, "sensors.json")
    init_db()

    last_alert_time, escalation_levels, last_log_time, last_db_time, sensor_states = {}, {}, {}, {}, {}
    relay_pin = 17
    global GPIO
    if GPIO:
        try:
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(relay_pin, GPIO.OUT)
            GPIO.output(relay_pin, GPIO.HIGH)
        except: GPIO = None

    state = {
        "current_min_temp": min_temp,
        "current_max_temp": max_temp,
        "current_webhook": webhook_url,
        "current_interval": log_interval,
        "alert_cooldown": 60,
        "sensors_config": {},
        "settings": {}
    }

    def detection_callback(device, adv_data):
        try:
            addr = device.address
            mac_key = addr.replace(":", "").upper()
            is_in_watchlist = state["sensors_config"] and any(cfg_mac in mac_key for cfg_mac in state["sensors_config"].keys())
            is_blue_maestro = adv_data.manufacturer_data and BLUE_MAESTRO_COMPANY_ID in adv_data.manufacturer_data
            
            if not (is_in_watchlist or is_blue_maestro):
                return
            
            is_recognized = True
            if adv_data.manufacturer_data:
                for company_id, data in adv_data.manufacturer_data.items():
                    if is_recognized or company_id == BLUE_MAESTRO_COMPANY_ID or len(data) >= 17:
                        parsed = parse_tempo_disc_data(data) or parse_ibeacon_data(data)
                        if not parsed and is_recognized:
                            parsed = {"temperature_c": 0.0, "humidity": 0.0, "battery": 100}
                        
                        if not parsed: continue
                        
                        identity_mac = mac_key
                        if company_id == BLUE_MAESTRO_COMPANY_ID and len(data) >= 16:
                            try:
                                embedded = data[10:16]
                                real_mac = ''.join(f'{b:02X}' for b in reversed(embedded))
                                identity_mac = real_mac
                            except: pass
                        
                        matched_mac, matched_sensor = identity_mac, None
                        if state["sensors_config"]:
                            for cfg_mac, details in state["sensors_config"].items():
                                if (identity_mac == cfg_mac or cfg_mac in identity_mac or
                                    mac_key == cfg_mac or cfg_mac in mac_key or
                                    (device.name and cfg_mac in device.name.upper())):
                                    matched_sensor, matched_mac = details, cfg_mac
                                    break
                        
                        if not matched_sensor:
                            continue
                        
                        temp, hum, batt = parsed["temperature_c"], parsed["humidity"], parsed["battery"]
                        sensor_name, incubator = matched_sensor.get("name", ""), matched_sensor.get("incubator", "Unknown")
                        display_name = f"{sensor_name} ({matched_mac})" if sensor_name else matched_mac
                        now = datetime.now()
                        
                        if matched_mac not in last_db_time or (now - last_db_time[matched_mac]).total_seconds() >= 60:
                            print(f"[{now.strftime('%H:%M:%S')}] {display_name}: {temp}C | {hum}%")
                            if write_measurement(now.isoformat() + "Z", matched_mac, sensor_name, temp, hum, batt, incubator):
                                last_db_time[matched_mac] = now
                            
                        if state["current_webhook"] and (matched_mac not in last_log_time or (now - last_log_time[matched_mac]).total_seconds() >= state["current_interval"]):
                            log_to_google_sheets(state["current_webhook"], display_name, temp, hum, batt, incubator)
                            last_log_time[matched_mac] = now
                            
                        if temp < state["current_min_temp"] or temp > state["current_max_temp"]:
                            sensor_states[matched_mac] = True
                            if matched_mac not in last_alert_time or (now - last_alert_time[matched_mac]).total_seconds() > state["alert_cooldown"]:
                                trigger_notification(f"Alert: {display_name}", f"Temp: {temp}C")
                                level = escalation_levels.get(matched_mac, 0)
                                trigger_escalation_sequence(display_name, temp, state["current_min_temp"], state["current_max_temp"], level, state["settings"])
                                escalation_levels[matched_mac] = level + 1
                                last_alert_time[matched_mac] = now
                        else:
                            sensor_states[matched_mac] = False
                            escalation_levels[matched_mac] = 0
        except Exception:
            pass

    scanner = BleakScanner(detection_callback=detection_callback)
    while True:
        try:
            await scanner.start()
            break
        except Exception as e:
            print(f"Failed to start scanner: {e}")
            await asyncio.sleep(5)

    try:
        while True:
            try:
                if os.path.exists(settings_file):
                    try:
                        with open(settings_file, "r") as sf:
                            st = json.load(sf)
                            state["settings"] = st
                            state["current_min_temp"] = st.get("min_temp", state["current_min_temp"])
                            state["current_max_temp"] = st.get("max_temp", state["current_max_temp"])
                            state["current_webhook"] = st.get("webhook_url", state["current_webhook"])
                            state["current_interval"] = st.get("log_interval", state["current_interval"])
                    except: pass

                if os.path.exists(sensors_file):
                    with open(sensors_file, "r") as f:
                        try: state["sensors_config"] = json.load(f)
                        except: pass

                if GPIO:
                    GPIO.output(relay_pin, GPIO.LOW if any(sensor_states.values()) else GPIO.HIGH)
                
                await asyncio.sleep(5)
            except Exception as e:
                print(f"Loop error: {e}")
                import sys
                sys.exit(1)
    finally:
        await scanner.stop()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--min", type=float, default=35.0)
    parser.add_argument("--max", type=float, default=39.0)
    args = parser.parse_args()
    asyncio.run(scan_and_monitor(args.min, args.max))
