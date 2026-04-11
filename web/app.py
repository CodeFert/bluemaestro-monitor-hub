import os
import json
import sqlite3
from flask import Flask, request, jsonify, render_template

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENSORS_FILE = os.path.join(BASE_DIR, "sensors.json")
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
DB_FILE = os.path.join(BASE_DIR, "measurements.db")

def read_json_file(filepath, default_content):
    if not os.path.exists(filepath):
        return default_content
    with open(filepath, 'r') as f:
        try:
            return json.load(f)
        except:
            return default_content

def write_json_file(filepath, content):
    with open(filepath, 'w') as f:
        json.dump(content, f, indent=4)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/sensors', methods=['GET', 'POST'])
def manage_sensors():
    if request.method == 'GET':
        data = read_json_file(SENSORS_FILE, {})
        return jsonify(data)
    elif request.method == 'POST':
        # Accept entire dictionary of sensors
        sensors = request.json
        write_json_file(SENSORS_FILE, sensors)
        return jsonify({"status": "success"})

@app.route('/api/settings', methods=['GET', 'POST'])
def manage_settings():
    if request.method == 'GET':
        data = read_json_file(SETTINGS_FILE, {
            "min_temp": 35.0,
            "max_temp": 39.0,
            "webhook_url": "",
            "log_interval": 600,
            "enable_local_db": True
        })
        return jsonify(data)
    elif request.method == 'POST':
        settings = request.json
        write_json_file(SETTINGS_FILE, settings)
        return jsonify({"status": "success"})

@app.route('/api/history', methods=['GET'])
def get_history():
    if not os.path.exists(DB_FILE):
        return jsonify([])
    limit = request.args.get('limit', 1000)
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        # Fetch latest entries for the chart
        c.execute("SELECT timestamp, mac, name, temp, hum, batt, incubator FROM measurements ORDER BY timestamp DESC LIMIT ?", (limit,))
        rows = c.fetchall()
        conn.close()
        
        # Reverse so it's chronologically ascending for the chart
        result = [dict(row) for row in reversed(rows)]
        return jsonify(result)
    except sqlite3.OperationalError:
        # Table might not exist yet if ble_monitor hasn't logged anything
        return jsonify([])

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
