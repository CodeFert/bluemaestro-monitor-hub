#!/bin/bash
# bt_watchdog.sh - Detects a stalled BLE monitor and automatically resets BlueZ.
# Install on the Pi: sudo systemctl enable --now bt-watchdog.timer
#
# How it works:
# 1. Checks if any new log lines have appeared in the monitor container in the last 3 minutes.
# 2. If no new lines, it means the BlueZ driver has deadlocked.
# 3. Performs a hard reset: stop container → hciconfig down → reload kernel modules → restart.

CONTAINER="blue_maestro_monitor"
LOG_FRESHNESS_SECONDS=180  # If no new log lines in 3 min, consider stalled
LOGFILE="/var/log/bt_watchdog.log"

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') $1" | tee -a "$LOGFILE"
}

# Get the timestamp of the last log line from the container
LAST_LOG=$(docker logs --tail 1 "$CONTAINER" 2>/dev/null | grep -oP '^\[\d+:\d+:\d+\]' | head -1)

if [ -z "$LAST_LOG" ]; then
    log "WARN: No log output at all from $CONTAINER. Checking if container is running..."
    if ! docker ps --filter "name=$CONTAINER" --filter "status=running" | grep -q "$CONTAINER"; then
        log "ERROR: Container not running. Starting it..."
        docker start "$CONTAINER"
    fi
    exit 0
fi

# Parse the time from the log line [HH:MM:SS]
LOG_HOUR=$(echo "$LAST_LOG" | grep -oP '\d+' | sed -n '1p')
LOG_MIN=$(echo "$LAST_LOG"  | grep -oP '\d+' | sed -n '2p')
LOG_SEC=$(echo "$LAST_LOG"  | grep -oP '\d+' | sed -n '3p')

# Current time in seconds since midnight
NOW_SEC=$(( $(date '+%H') * 3600 + $(date '+%M') * 60 + $(date '+%S') ))
LOG_SEC_TOD=$(( LOG_HOUR * 3600 + LOG_MIN * 60 + LOG_SEC ))

# Handle midnight rollover
DIFF=$(( NOW_SEC - LOG_SEC_TOD ))
if [ "$DIFF" -lt 0 ]; then
    DIFF=$(( DIFF + 86400 ))
fi

if [ "$DIFF" -lt "$LOG_FRESHNESS_SECONDS" ]; then
    log "OK: Last log was ${DIFF}s ago. BLE monitor is healthy."
    exit 0
fi

log "ALERT: Last log was ${DIFF}s ago (threshold: ${LOG_FRESHNESS_SECONDS}s). BlueZ appears stalled. Performing deep reset..."

# Step 1: Stop the monitor container
docker stop "$CONTAINER" 2>&1 | while read line; do log "  docker stop: $line"; done

# Step 2: Reset the BLE hardware
hciconfig hci0 down 2>&1 | while read line; do log "  hci down: $line"; done
sleep 1

# Reload BT kernel modules (btusb might be in-use by another process but btbcm may not)
modprobe -r btusb 2>&1 | while read line; do log "  rmmod btusb: $line"; done
sleep 1
modprobe btusb 2>&1 | while read line; do log "  modprobe btusb: $line"; done
sleep 2

hciconfig hci0 up 2>&1 | while read line; do log "  hci up: $line"; done
systemctl restart bluetooth 2>&1 | while read line; do log "  bt restart: $line"; done
sleep 3

# Step 3: Start the monitor container
docker start "$CONTAINER" 2>&1 | while read line; do log "  docker start: $line"; done

log "DONE: BLE monitor restarted after BlueZ stall detection."
