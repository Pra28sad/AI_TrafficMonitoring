#!/bin/bash

cd /home/antz-jetson-1/traffic_platform || { echo "Directory /home/antz-jetson-1/traffic_platform not found!"; exit 1; }

# Check and activate virtual environment
source env/bin/activate

# Navigate to the project directory
cd /home/antz-jetson-1/traffic_platform/camera11/antz_edgedevice_traffic_monitoring || { echo "Project folder not found!"; exit 1; }

# Run main.py
python3 main.py
