#!/bin/bash
ips=("192.168.1.69" "192.168.50.37" "192.168.89.107")
for ip in "${ips[@]}"; do
    echo "Deploying to $ip ..."
    ./deploy.exp $ip
done
