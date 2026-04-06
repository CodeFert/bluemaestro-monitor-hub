FROM python:3.11-slim

# Install necessary system dependencies for bleak/bluetooth on Linux
RUN apt-get update && apt-get install -y \
    dbus \
    libglib2.0-0 \
    gcc \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python requirements
RUN pip install --no-cache-dir bleak RPi.GPIO

# Copy the script and configuration
COPY ble_monitor.py .
# Copy sensors.json if it exists (it's fine if it's empty/missing depending on docker build context, but copying explicitly)
COPY sensors.json ./

# Make sure python output is unbuffered so logs show up immediately
ENV PYTHONUNBUFFERED=1

# Command to run (user can override args via docker-compose or docker run)
ENTRYPOINT ["python", "ble_monitor.py"]
