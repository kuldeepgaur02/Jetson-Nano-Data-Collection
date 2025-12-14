#!/bin/bash
#
# HMI Data Collector - Jetson Nano Deployment Script
# Run this script on Jetson Nano to set up the collector
#

set -e

echo "=================================="
echo "HMI Data Collector Setup"
echo "=================================="
echo ""

# Configuration
INSTALL_DIR="/home/jetson/hmi_collector"
SERVICE_NAME="hmi-collector"

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check if running on Jetson
if [ ! -d "/home/jetson" ]; then
    echo -e "${YELLOW}Warning: /home/jetson not found. Are you on Jetson Nano?${NC}"
    read -p "Continue anyway? (y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# Step 1: Create installation directory
echo -e "${GREEN}[1/7] Creating installation directory...${NC}"
mkdir -p "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR/logs"

# Step 2: Copy files
echo -e "${GREEN}[2/7] Copying files...${NC}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp "$SCRIPT_DIR/collector.py" "$INSTALL_DIR/"
cp "$SCRIPT_DIR/hmi_connector.py" "$INSTALL_DIR/"
cp "$SCRIPT_DIR/db_manager.py" "$INSTALL_DIR/"
cp "$SCRIPT_DIR/config.yaml" "$INSTALL_DIR/"
cp "$SCRIPT_DIR/requirements.txt" "$INSTALL_DIR/"
chmod +x "$INSTALL_DIR/collector.py"

echo -e "${YELLOW}Files copied to $INSTALL_DIR${NC}"

# Step 3: Install Python dependencies
echo -e "${GREEN}[3/7] Installing Python dependencies...${NC}"
pip3 install -r "$INSTALL_DIR/requirements.txt"

# Step 4: Configure config.yaml
echo ""
echo -e "${YELLOW}Please edit the configuration file before continuing:${NC}"
echo "  File: $INSTALL_DIR/config.yaml"
echo ""
read -p "Press Enter after you've configured the file..."

# Step 5: Test configuration (run once)
echo -e "${GREEN}[4/7] Testing configuration (running data collection once)...${NC}"
cd "$INSTALL_DIR"
python3 collector.py --mode once

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Test collection successful!${NC}"
else
    echo -e "${RED}✗ Test collection failed. Please check logs.${NC}"
    exit 1
fi

# Step 6: Install