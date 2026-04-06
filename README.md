# Blue Maestro Complete BLE Monitoring System

A comprehensive, containerized monitoring solution natively designed for the Raspberry Pi. This system actively scans surrounding Bluetooth frequencies for Blue Maestro Tempo Discs, processes their broadcasted temperature/humidity payloads, and provides a centralized suite of integrations.

### 🌟 Key Features
- **Local SQLite Historian:** All parsed temperature checks are pushed into an efficient local database.
- **Glassmorphic Web Dashboard:** An embedded Python backend spins up a beautiful, modern UI available over your local Wi-Fi, plotting metrics on a real-time tracking canvas.
- **Dynamic Configurator:** Add, edit, or silence sensors instantly via the UI without touching any code.
- **Google Sheets Webhook Engine:** Synchronizes your exact clinic readings directly into cloud cells autonomously.
- **Hardware Integration (Sensaphone):** Grants Docker `privileged` hardware-level access to the Raspberry Pi GPIO headers, automatically triggering a native Active Low 5V Arduino Relay (on GPIO 17) to throw clinic alarms during catastrophic temperature anomalies. 

### 🚀 Getting Started

The easiest way to stand up your system is using Docker Native setup.

**Prerequisites**
Deploying this infrastructure requires:
* Raspberry Pi Hardware (Tested on Pi 3B+ / Pi 4)
* Native Linux Bluetooth Enabled
* Docker & Docker Compose Installed

**Launch Instructions**
The application is unified inside a master `docker-compose.yml` file. Simply securely drop the repository anywhere on your device and spin it up:
```bash
docker compose up -d --build
```
*Note: Because this relies on hardware GPIO interfacing (`RPi.GPIO`), the build process will compile C extensions via `gcc` upon first launch, taking roughly 2-3 minutes. This ensures seamless bridging to the hardware headers.*

### 🛠 Expanding and Configuration
Once operational, load the onboard Dashboard:
`http://<your-raspberry-pi-ip>:5000`

From there, navigate to the **Help & Guides** tab for wiring layouts and detailed integration walkthroughs. 
