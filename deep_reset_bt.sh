#!/bin/bash
echo "Performing deep Bluetooth reset..."

# 1. Stop services
sudo systemctl stop blue_maestro_monitor 2>/dev/null
sudo systemctl stop bluetooth

# 2. Hard reset the HCI interface
sudo hciconfig hci0 down
sudo modprobe -r btusb 2>/dev/null
sudo modprobe -r btbcm
sudo modprobe btbcm
sudo modprobe btusb 2>/dev/null
sleep 2

# 3. Bring it back up
sudo hciconfig hci0 up
sudo systemctl start bluetooth

# 4. Check status
echo "Current HCI status:"
hciconfig -a

echo "Testing scan..."
sudo timeout 5 hcitool lescan --duplicates
