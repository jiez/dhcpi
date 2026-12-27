#!/usr/bin/env bash
# Copyright (C) 2026 Jie Zhang <jzhang918@gmail.com>
# SPDX-License-Identifier: GPL-3.0-or-later

set -e

BASE_URL="https://githubusercontent.com"
REPO_PATH="jiez/dhcpi/refs/heads/master"
REPO_RAW_URL="${BASE_URL}/${REPO_PATH}/dhcp_web.py"
INSTALL_URL="${BASE_URL}/${REPO_PATH}/install.sh"
INSTALL_DIR="/opt/dhcpi"
SERVICE_FILE="/etc/systemd/system/dhcpi.service"
DNSMASQ_CONF="/etc/dnsmasq.conf"
STATIC_LEASES_CONF="/etc/dnsmasq.d/static_leases.conf"

# 1. Ensure script is run as root
if [ "$EUID" -ne 0 ]; then
  echo "Please run as root (e.g., curl -fsSL ${INSTALL_URL} | sudo bash)"
  exit 1
fi

echo "=========================================="
echo "          Installing DHCPi...             "
echo "=========================================="

# 2. Auto-detect current interface and subnet for initial defaults
IFACE=$(ip route | awk '/default/ {print $5; exit}')
IFACE=${IFACE:-eth0}

GATEWAY=$(ip route | awk '/default/ {print $3; exit}')
GATEWAY=${GATEWAY:-192.168.1.1}

SUBNET_PREFIX=$(echo "$GATEWAY" | cut -d'.' -f1-3)
POOL_START="${SUBNET_PREFIX}.100"
POOL_END="${SUBNET_PREFIX}.200"
NETMASK="255.255.255.0"

# Use provided DHCPI_PASSWORD or generate a random 12-character password
WEB_USER="${DHCPI_USER:-admin}"
WEB_PASS="${DHCPI_PASSWORD:-$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 12)}"

echo "[1/5] Installing system dependencies..."
apt-get update -qq
apt-get install -y dnsmasq python3-flask python3-waitress arp-scan avahi-utils samba-common-bin curl

echo "[2/5] Updating MAC vendor OUI database..."
get-oui -v >/dev/null 2>&1 || true

echo "[3/5] Initializing dnsmasq configuration..."
if [ -f "$DNSMASQ_CONF" ] && [ ! -f "${DNSMASQ_CONF}.orig" ]; then
  cp "$DNSMASQ_CONF" "${DNSMASQ_CONF}.orig"
fi

cat > "$DNSMASQ_CONF" <<EOF
interface=${IFACE}
dhcp-range=${POOL_START},${POOL_END},${NETMASK},24h
dhcp-option=3,${GATEWAY}
no-resolv
server=1.1.1.1
server=8.8.8.8
conf-file=${STATIC_LEASES_CONF}
EOF

mkdir -p /etc/dnsmasq.d
touch "$STATIC_LEASES_CONF"

dnsmasq --test
systemctl enable dnsmasq
systemctl restart dnsmasq

echo "[4/5] Downloading DHCPi to ${INSTALL_DIR}..."
mkdir -p "$INSTALL_DIR"
curl -fsSL "$REPO_RAW_URL" -o "${INSTALL_DIR}/dhcp_web.py"
chmod 755 "${INSTALL_DIR}/dhcp_web.py"

echo "[5/5] Configuring systemd service..."
cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=DHCPi Web Manager
After=network.target dnsmasq.service

[Service]
Type=simple
User=root
WorkingDirectory=${INSTALL_DIR}
Environment="DHCPI_USER=${WEB_USER}"
Environment="DHCPI_PASSWORD=${WEB_PASS}"
ExecStart=/usr/bin/waitress-serve --host=0.0.0.0 --port=5000 dhcp_web:app
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

chmod 600 "$SERVICE_FILE"
systemctl daemon-reload
systemctl enable --now dhcpi.service

PI_IP=$(hostname -I | awk '{print $1}')

echo ""
echo "=========================================="
echo "       DHCPi Installation Complete!       "
echo "=========================================="
echo "Web UI URL : http://${PI_IP}:5000"
echo "Username   : ${WEB_USER}"
echo "Password   : ${WEB_PASS}"
echo ""
echo "To change or disable the password later, edit:"
echo "  ${SERVICE_FILE}"
echo "and run: sudo systemctl daemon-reload && sudo systemctl restart dhcpi"
echo ""
echo "Next steps:"
echo "1. Open the Web UI to review Basic Settings (pool, gateway, Upstream DNS)."
echo "2. Ensure your Raspberry Pi itself uses a static IP."
echo "3. Disable the DHCP server on your main router."
echo "=========================================="

