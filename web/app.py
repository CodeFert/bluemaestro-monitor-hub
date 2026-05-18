import os
import json
import sqlite3
from flask import Flask, request, jsonify, render_template
from datetime import datetime, timedelta

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENSORS_FILE = os.path.join(BASE_DIR, "sensors.json")
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
DB_FILE = os.path.join(BASE_DIR, "measurements.db")

def get_db():
    """Return a connection with a WAL checkpoint to flush any pending monitor writes."""
    conn = sqlite3.connect(DB_FILE, timeout=20.0)
    # Checkpoint any WAL data written by the monitor container into the main DB file
    # so this reader can see it. Safe to call even if not in WAL mode.
    try:
        conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
    except Exception:
        pass
    conn.row_factory = sqlite3.Row
    return conn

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
            "location": "",
            "log_interval": 600,
            "enable_local_db": True,
            "twilio_account_sid": "",
            "twilio_auth_token": "",
            "twilio_from_number": "",
            "escalation_contacts": ""
        })
        return jsonify(data)
    elif request.method == 'POST':
        settings = request.json
        write_json_file(SETTINGS_FILE, settings)
        return jsonify({"status": "success"})

@app.route('/api/live', methods=['GET'])
def get_live():
    """Return the single most recent reading per sensor. Very fast — used for dashboard cards."""
    if not os.path.exists(DB_FILE):
        return jsonify([])
    try:
        conn = get_db()
        c = conn.cursor()
        # Subquery grabs the max timestamp per MAC from only the last 24h of data.
        # idx_timestamp makes this extremely fast even with millions of rows.
        threshold = (datetime.utcnow() - timedelta(hours=24)).isoformat()
        c.execute("""
            SELECT m.timestamp, m.mac, m.name, m.temp, m.hum, m.batt, m.incubator
            FROM measurements m
            INNER JOIN (
                SELECT mac, MAX(timestamp) as max_ts
                FROM measurements
                WHERE timestamp >= ?
                GROUP BY mac
            ) latest ON m.mac = latest.mac AND m.timestamp = latest.max_ts
            ORDER BY m.mac
        """, (threshold,))
        rows = c.fetchall()
        conn.close()
        return jsonify([dict(r) for r in rows])
    except sqlite3.OperationalError:
        return jsonify([])

@app.route('/api/history', methods=['GET'])
def get_history():
    if not os.path.exists(DB_FILE):
        return jsonify([])

    hours = request.args.get('hours', None)
    mac = request.args.get('mac', None)
    start = request.args.get('start', None)
    end = request.args.get('end', None)
    limit = request.args.get('limit', None)

    try:
        conn = get_db()
        c = conn.cursor()
        params = []

        if hours:
            # Dashboard chart path: downsample into ~10-minute buckets.
            # Cap at 7 days max to prevent full-table scans killing gunicorn.
            h = min(float(hours), 168)  # 168h = 7 days hard cap
            threshold = (datetime.utcnow() - timedelta(hours=h)).isoformat()

            # Bucket size adapts to the window: coarser buckets for longer ranges.
            if h <= 4:
                bucket_len = 13   # ~1-minute buckets  (substr of 13 chars)
            elif h <= 24:
                bucket_len = 15   # ~10-minute buckets
            elif h <= 72:
                bucket_len = 14   # ~hourly buckets (first 14 chars = YYYY-MM-DDTHH)
            else:
                bucket_len = 11   # daily buckets

            query = f"""
                SELECT
                    max(timestamp) as timestamp,
                    mac,
                    name,
                    round(avg(temp), 2) as temp,
                    round(avg(hum), 2) as hum,
                    cast(avg(batt) as integer) as batt,
                    incubator
                FROM measurements INDEXED BY idx_timestamp
                WHERE timestamp >= ?
            """
            params = [threshold]
            if mac:
                query += " AND mac = ?"
                params.append(mac)
            query += f" GROUP BY mac, substr(timestamp, 1, {bucket_len}) ORDER BY timestamp ASC"

            c.execute(query, params)
            rows = c.fetchall()
            conn.close()
            return jsonify([dict(r) for r in rows])

        # Search / export path
        query = "SELECT timestamp, mac, name, temp, hum, batt, incubator FROM measurements WHERE 1=1"
        if mac:
            query += " AND mac = ?"
            params.append(mac)
        if start:
            query += " AND timestamp >= ?"
            params.append(start)
        if end:
            query += " AND timestamp <= ?"
            params.append(end)

        safe_limit = min(int(limit), 5000) if limit else 2000
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(safe_limit)

        c.execute(query, params)
        rows = c.fetchall()
        conn.close()
        return jsonify([dict(r) for r in reversed(rows)])

    except sqlite3.OperationalError:
        return jsonify([])

@app.route('/api/prune', methods=['POST'])
def prune_old_data():
    """Delete measurements older than N days (default 90). Keeps the DB from growing unbounded."""
    days = int(request.json.get('days', 90))
    cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute("DELETE FROM measurements WHERE timestamp < ?", (cutoff,))
        deleted = c.rowcount
        conn.commit()
        conn.execute("VACUUM")
        conn.close()
        return jsonify({"status": "ok", "deleted": deleted})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
