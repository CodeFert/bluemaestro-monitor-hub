#!/bin/bash
pkill -f ble_monitor.py
rm -f /home/thor/ble_monitor.log
cd /home/thor/BlueMaestro
nohup /home/thor/BlueMaestro/venv/bin/python3 -u ble_monitor.py --min 35.0 --max 39.0 --webhook "https://script.google.com/macros/s/AKfycbyZ6hRiAQiYSOzlBEjPqihxd9rY5alDgKw7jf01amW8W1ZjCJOh3CPb2BvaJWkr-RHm/exec" > /home/thor/ble_monitor.log 2>&1 < /dev/null &
echo "Started"
