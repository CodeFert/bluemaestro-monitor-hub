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
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS measurements 
                 (timestamp TEXT, mac TEXT, name TEXT, temp REAL, hum REAL, batt INT, incubator TEXT)''')
    # Cleanup old entries to keep DB small (optional)
    c.execute('''DELETE FROM measurements WHERE timestamp <= date('now','-7 day')''')
    conn.commit()
    return conn

# The generic Blue Maestro Tempo device seems to broadcast Company ID 307
# But we will scan all packets for length 19 to debug
BLUE_MAESTRO_COMPANY_ID = 307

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
        elif system == "Linux":
            # Works on Raspberry Pi with desktop/notification daemon
            if shutil.which("notify-send"):
                subprocess.run(["notify-send", title, message], check=False)
            # If notify-send is not installed (e.g. headless), we just silently skip desktop notifications
    except Exception as e:
         print(f"Failed to send native notification: {e}")

def parse_tempo_disc_data(data: bytes):
    if len(data) < 17:
        return None
    try:
        if len(data) >= 19:
            # Full 19-byte payload
            temp_raw = struct.unpack("<h", data[15:17])[0] 
            hum_raw = struct.unpack("<h", data[17:19])[0]
            battery = data[1]
        else:
            # 17-byte payload (Bleak strips the 2-byte Company ID)
            temp_raw = struct.unpack("<h", data[13:15])[0] 
            hum_raw = struct.unpack("<h", data[15:17])[0]
            # When company ID is stripped, indices shift back by 2
            # Notice that battery would be at index 1 -> now at index (1-2) which doesn't make sense unless it's shifted?
            # Actually, standard Blue Maestro tempo disc: 
            # Company ID is bytes 0-1 of the raw manufacturer data.
            # So Version is byte 0, Battery is byte 1 in Bleak!
            battery = data[1]
            
        temperature_c = temp_raw / 100.0
        humidity = hum_raw / 100.0
        
        return {
            "temperature_c": temperature_c,
            "humidity": humidity,
            "battery": battery,
            "raw": data.hex()
        }
    except Exception as e:
        return None

def log_to_google_sheets(webhook_url, sensor_addr, temp, hum, batt, incubator=None):
    """Sends a POST request to the Google Apps Script Webhook."""
    if not webhook_url:
        return
        
    data = {
        "timestamp": datetime.now().isoformat(),
        "sensor": sensor_addr,
        "temperature": temp,
        "humidity": hum,
        "battery": batt,
        "incubator": incubator
    }
    
    try:
        req = urllib.request.Request(webhook_url, method="POST")
        req.add_header('Content-Type', 'application/json')
        jsondata = json.dumps(data)
        jsondataasbytes = jsondata.encode('utf-8')
        req.add_header('Content-Length', len(jsondataasbytes))
        
        # Bypass SSL verification which often fails on default macOS Python installs
        import ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        
        response = urllib.request.urlopen(req, jsondataasbytes, timeout=5.0, context=ctx)
        if response.status == 200:
            print(f"  -> Successfully logged {sensor_addr} to Google Sheets.")
    except Exception as e:
        print(f"Failed to log to Google Sheets: {e}")

async def scan_and_monitor(min_temp: float, max_temp: float, webhook_url: str = None, log_interval: int = 600):
    global GPIO
    print(f"Starting Blue Maestro BLE Monitor...")
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    settings_file = os.path.join(script_dir, "settings.json")
    sensors_file = os.path.join(script_dir, "sensors.json")
    
    # Initialize Local DB
    conn = init_db()
    c = conn.cursor()

    last_alert_time = {}
    last_log_time = {}
    sensor_states = {}
    relay_pin = 17
    
    if GPIO:
        try:
            GPIO.setwarnings(False)
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(relay_pin, GPIO.OUT)
            # Active Low Relay: HIGH means OFF, LOW means ON
            GPIO.output(relay_pin, GPIO.HIGH)
        except Exception as e:
            print(f"GPIO Init Error: {e}")
            GPIO = None

    while True:
        try:
            # Reload Settings exactly as they are right now inside the loop so UI updates happen live!
            current_min_temp = min_temp
            current_max_temp = max_temp
            current_webhook = webhook_url
            current_interval = log_interval
            alert_cooldown = 60
            
            if os.path.exists(settings_file):
                try:
                    with open(settings_file, "r") as sf:
                        settings = json.load(sf)
                        current_min_temp = settings.get("min_temp", current_min_temp)
                        current_max_temp = settings.get("max_temp", current_max_temp)
                        current_webhook = settings.get("webhook_url", current_webhook)
                        current_interval = settings.get("log_interval", current_interval)
                        alert_cooldown = settings.get("alert_cooldown", 60)
                except Exception as e:
                    pass

            # Load sensors configuration
            sensors_config = {}
            if os.path.exists(sensors_file):
                with open(sensors_file, "r") as f:
                    try:
                        sensors_config = json.load(f)
                    except:
                        pass

            devices = await BleakScanner.discover(timeout=5.0, return_adv=True)
            
            for addr, (device, adv_data) in devices.items():
                if adv_data.manufacturer_data:
                    for company_id, data in adv_data.manufacturer_data.items():
                         if company_id == BLUE_MAESTRO_COMPANY_ID or len(data) == 19:
                              print(f"Candidate Sensor: {addr} | Name: {device.name} | ID: {company_id} | Raw: {data.hex()}")
                              parsed = parse_tempo_disc_data(data)
                              if parsed:
                                  temp = parsed["temperature_c"]
                                  hum = parsed["humidity"]
                                  batt = parsed["battery"]
                                  mac_key = addr.replace(":", "").upper()
                                  
                                  # Filter by sensors.json if we have configurations
                                  if sensors_config and mac_key not in sensors_config:
                                      continue
                                      
                                  sensor_info = sensors_config.get(mac_key, {})
                                  sensor_name = sensor_info.get("name", "")
                                  incubator = sensor_info.get("incubator", "Unknown")
                                  
                                  display_name = f"{sensor_name} ({addr})" if sensor_name else addr
                                  
                                  now = datetime.now()
                                  print(f"[{now.strftime('%H:%M:%S')}] Sensor: {display_name} [Incubator {incubator}] | Temp: {temp}°C | Hum: {hum}% | Batt: {batt}%")
                                  
                                  # Local DB Logging
                                  try:
                                      c.execute("INSERT INTO measurements VALUES (?, ?, ?, ?, ?, ?, ?)",
                                                (now.isoformat(), mac_key, sensor_name, temp, hum, batt, incubator))
                                      conn.commit()
                                  except Exception as e:
                                      print(f"Local DB error: {e}")

                                  # Google Sheets Logging
                                  if current_webhook:
                                       if mac_key not in last_log_time or (now - last_log_time[mac_key]).total_seconds() >= current_interval:
                                            log_to_google_sheets(current_webhook, display_name, temp, hum, batt, incubator)
                                            last_log_time[mac_key] = now
                                       
                                  # Alert Logic
                                  if temp < current_min_temp or temp > current_max_temp:
                                       sensor_states[mac_key] = True
                                       msg = f"Temperature is {temp}°C! Allowed range: {current_min_temp}°C - {current_max_temp}°C"
                                       print(f"  --> ALERT for {display_name}: {msg}")
                                       if mac_key not in last_alert_time or (now - last_alert_time[mac_key]).total_seconds() > alert_cooldown:
                                           trigger_notification(f"Blue Maestro Alert ({display_name})", msg)
                                           last_alert_time[mac_key] = now
                                  else:
                                       sensor_states[mac_key] = False

            if GPIO:
                 if any(sensor_states.values()):
                     GPIO.output(relay_pin, GPIO.LOW) # Turn Relay ON (Active Low)
                 else:
                     GPIO.output(relay_pin, GPIO.HIGH) # Turn Relay OFF
                     
            await asyncio.sleep(2)
        except asyncio.CancelledError:
             break
        except Exception as e:
             print(f"Scanner error: {e}")
             await asyncio.sleep(5)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Blue Maestro BLE Monitor for Raspberry Pi / macOS")
    parser.add_argument("--min", type=float, default=DEFAULT_MIN_TEMP, help="Minimum allowed temperature (Celsius)")
    parser.add_argument("--max", type=float, default=DEFAULT_MAX_TEMP, help="Maximum allowed temperature (Celsius)")
    parser.add_argument("--webhook", type=str, default=None, help="Google Apps Script Webhook URL for logging")
    parser.add_argument("--interval", type=int, default=600, help="Seconds to wait between sending data to Google Sheets (Default: 600s / 10m)")
    args = parser.parse_args()
    try:
        asyncio.run(scan_and_monitor(args.min, args.max, args.webhook, args.interval))
    except KeyboardInterrupt:
        print("\nMonitoring stopped by user.")
