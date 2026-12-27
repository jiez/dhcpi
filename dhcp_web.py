# Copyright (C) 2026 Jie Zhang <jzhang918@gmail.com>
# SPDX-License-Identifier: GPL-3.0-or-later

import datetime
import hmac
import json
import os
import re
import shutil
import subprocess
from flask import Flask, Response, jsonify, render_template_string, request, redirect, url_for

app = Flask(__name__)
MAIN_CONF_FILE = "/etc/dnsmasq.conf"
MAIN_BACKUP_FILE = "/tmp/dnsmasq.conf.bak"
CONF_FILE = "/etc/dnsmasq.d/static_leases.conf"
BACKUP_FILE = "/tmp/static_leases.conf.bak"
LEASE_FILE = "/var/lib/misc/dnsmasq.leases"
CACHE_FILE = "/tmp/hosts_cache.json"

# Authentication settings via environment variables (set DHCPI_PASSWORD="" to disable auth)
AUTH_USER = os.environ.get("DHCPI_USER", "admin")
AUTH_PASS = os.environ.get("DHCPI_PASSWORD", "dhcpi")

@app.before_request
def require_auth():
    if not AUTH_PASS:
        return None
    auth = request.authorization
    if not auth or not (
        hmac.compare_digest(auth.username or "", AUTH_USER)
        and hmac.compare_digest(auth.password or "", AUTH_PASS)
    ):
        return Response(
            "Authentication required to access DHCPi.",
            401,
            {"WWW-Authenticate": 'Basic realm="DHCPi Login"'}
        )

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>DHCPi - Static Lease Manager</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; max-width: 1020px; margin: 30px auto; padding: 0 20px; color: #333; }
        .app-header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; padding-bottom: 12px; border-bottom: 2px solid #0066cc; }
        .header-title { display: flex; align-items: baseline; gap: 12px; }
        .header-title h1 { margin: 0; font-size: 28px; color: #0066cc; letter-spacing: -0.5px; }
        .header-title span { font-size: 14px; color: #64748b; }
        .header-actions { display: flex; align-items: center; gap: 8px; }
        h2 { border-bottom: 2px solid #eee; padding-bottom: 8px; margin-top: 30px; display: flex; justify-content: space-between; align-items: center; font-size: 18px; }
        table { width: 100%; border-collapse: collapse; margin-top: 15px; font-size: 14px; }
        th, td { border: 1px solid #ddd; padding: 10px; text-align: left; }
        th { background-color: #f8f9fa; }
        tr:hover { background-color: #f1f5f9; }
        .form-box { background: #f8f9fa; padding: 15px; border-radius: 6px; border: 1px solid #e2e8f0; display: flex; gap: 8px; flex-wrap: wrap; transition: box-shadow 0.3s ease, border-color 0.3s ease; }
        .basic-form-box { flex-wrap: nowrap; align-items: flex-end; }
        .form-highlight { border-color: #0066cc; box-shadow: 0 0 0 3px rgba(0, 102, 204, 0.2); }
        .field-group { display: flex; flex-direction: column; flex: 1; min-width: 0; gap: 4px; }
        .field-group label { font-size: 12px; font-weight: 600; color: #475569; white-space: nowrap; }
        input, select { padding: 8px; border: 1px solid #ccc; border-radius: 4px; flex: 1; min-width: 0; width: 100%; box-sizing: border-box; background: white; font-size: 13px; }
        button, .btn { padding: 8px 15px; cursor: pointer; border: none; border-radius: 4px; background-color: #0066cc; color: white; font-weight: bold; text-decoration: none; display: inline-block; font-size: 13px; line-height: 1.2; white-space: nowrap; }
        button:hover, .btn:hover { background-color: #0052a3; }
        .btn-backup { background-color: #475569; padding: 6px 12px; font-size: 12px; }
        .btn-backup:hover { background-color: #334155; }
        .btn-restore { background-color: #d97706; padding: 6px 12px; font-size: 12px; }
        .btn-restore:hover { background-color: #b45309; }
        .btn-scan { background-color: #6f42c1; padding: 6px 12px; }
        .btn-scan:hover { background-color: #59339d; }
        .btn-select { background-color: #28a745; padding: 5px 10px; font-size: 12px; }
        .btn-select:hover { background-color: #218838; }
        .btn-select:disabled { background-color: #cbd5e1; color: #64748b; cursor: not-allowed; }
        .btn-edit { background-color: #0066cc; padding: 5px 10px; font-size: 12px; margin-right: 4px; }
        .btn-edit:hover { background-color: #0052a3; }
        .btn-del { background-color: #dc3545; padding: 5px 10px; font-size: 12px; }
        .btn-del:hover { background-color: #c82333; }
        .badge { background: #e2e8f0; padding: 2px 6px; border-radius: 4px; font-size: 12px; color: #475569; }
        .badge-warn { background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; padding: 2px 6px; border-radius: 4px; font-size: 12px; font-weight: 600; margin-left: 4px; }
        .alert { padding: 12px 16px; border-radius: 6px; margin-bottom: 20px; font-size: 14px; font-weight: 500; }
        .alert-success { background-color: #d4edda; color: #155724; border: 1px solid #c3e6cb; }
        .alert-error { background-color: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }
        @media (max-width: 768px) {
            .basic-form-box { flex-wrap: wrap; }
            .basic-form-box .field-group { min-width: 140px; }
        }
    </style>
    <script>
        let lastCheckedOui = '';

        function highlightForm() {
            const form = document.getElementById('lease_form');
            form.classList.add('form-highlight');
            form.scrollIntoView({ behavior: 'smooth', block: 'center' });
            setTimeout(() => form.classList.remove('form-highlight'), 1200);
        }

        function fillForm(mac, ip, hostname, vendor) {
            const remarkInput = document.getElementById('remark_input');
            document.getElementById('mac_input').value = mac;
            document.getElementById('ip_input').value = ip;
            document.getElementById('dns_input').value = '';
            lastCheckedOui = mac.replace(/[^a-fA-F0-9]/g, '').toLowerCase().slice(0, 6);
            
            if (hostname && hostname !== '*' && hostname !== 'Unknown Device') {
                let cleanHost = hostname.split('.')[0].replace(/[^a-zA-Z0-9_-]/g, '');
                document.getElementById('hostname_input').value = cleanHost;
            } else {
                document.getElementById('hostname_input').value = '';
            }

            if (vendor && !vendor.includes('Unknown') && !vendor.includes('Randomized')) {
                remarkInput.value = vendor;
                remarkInput.dataset.autofilled = 'true';
            } else {
                remarkInput.value = '';
                remarkInput.dataset.autofilled = 'false';
            }

            highlightForm();
        }

        function editLease(mac, ip, hostname, dns, remark) {
            const remarkInput = document.getElementById('remark_input');
            document.getElementById('mac_input').value = mac;
            document.getElementById('ip_input').value = ip;
            document.getElementById('hostname_input').value = hostname;
            document.getElementById('dns_input').value = dns;
            remarkInput.value = remark;
            remarkInput.dataset.autofilled = 'false';
            lastCheckedOui = mac.replace(/[^a-fA-F0-9]/g, '').toLowerCase().slice(0, 6);
            highlightForm();
        }

        function handleRestoreFile(input) {
            if (!input.files || !input.files[0]) return;
            const fileName = input.files[0].name;
            if (confirm('Restore configuration from "' + fileName + '"? This will overwrite your current Basic Settings and Static Leases.')) {
                document.getElementById('restore_form').submit();
            } else {
                input.value = '';
            }
        }

        window.addEventListener('DOMContentLoaded', () => {
            const macInput = document.getElementById('mac_input');
            const remarkInput = document.getElementById('remark_input');

            remarkInput.addEventListener('input', () => {
                remarkInput.dataset.autofilled = remarkInput.value.trim() === '' ? 'true' : 'false';
            });

            macInput.addEventListener('input', async () => {
                const hexOnly = macInput.value.replace(/[^a-fA-F0-9]/g, '').toLowerCase();
                if (hexOnly.length < 6) {
                    lastCheckedOui = '';
                    if (remarkInput.dataset.autofilled === 'true') {
                        remarkInput.value = '';
                    }
                    return;
                }

                const oui = hexOnly.slice(0, 6);
                if (oui === lastCheckedOui) return;
                lastCheckedOui = oui;

                if (remarkInput.value.trim() !== '' && remarkInput.dataset.autofilled !== 'true') {
                    return;
                }

                try {
                    const res = await fetch('/lookup_vendor/' + encodeURIComponent(macInput.value.trim()));
                    if (res.ok) {
                        const data = await res.json();
                        if (remarkInput.value.trim() === '' || remarkInput.dataset.autofilled === 'true') {
                            remarkInput.value = data.vendor || '';
                            remarkInput.dataset.autofilled = 'true';
                        }
                    }
                } catch (e) {
                }
            });
        });
    </script>
</head>
<body>
    <header class="app-header">
        <div class="header-title">
            <h1>DHCPi</h1>
            <span>Lightweight Static DHCP &amp; Local DNS Manager</span>
        </div>
        <div class="header-actions">
            <a href="/backup" class="btn btn-backup" title="Download Basic Settings & Static Leases as JSON">⬇ Download Config</a>
            <form id="restore_form" method="POST" action="/restore" enctype="multipart/form-data" style="margin: 0;">
                <input type="file" id="restore_file" name="backup_file" accept=".json,application/json" style="display: none;" onchange="handleRestoreFile(this)">
                <button type="button" class="btn-restore" onclick="document.getElementById('restore_file').click()" title="Upload and restore a previously downloaded JSON config">⬆ Restore Config</button>
            </form>
        </div>
    </header>

    {% if msg %}
    <div class="alert {{ 'alert-success' if status == 'ok' else 'alert-error' }}">
        {{ msg }}
    </div>
    {% endif %}

    <h2>Basic Settings</h2>
    <form class="form-box basic-form-box" method="POST" action="/save_global" autocomplete="off">
        <div class="field-group" style="flex: 0.7;">
            <label for="iface_input">Interface</label>
            <select id="iface_input" name="interface" required>
                {% for iface in interfaces %}
                <option value="{{ iface }}" {{ 'selected' if iface == global_cfg.interface else '' }}>{{ iface }}</option>
                {% endfor %}
            </select>
        </div>
        <div class="field-group">
            <label for="pool_start_input">Pool Start IP</label>
            <input type="text" id="pool_start_input" name="pool_start" value="{{ global_cfg.pool_start }}" placeholder="192.168.1.100" required>
        </div>
        <div class="field-group">
            <label for="pool_end_input">Pool End IP</label>
            <input type="text" id="pool_end_input" name="pool_end" value="{{ global_cfg.pool_end }}" placeholder="192.168.1.200" required>
        </div>
        <div class="field-group">
            <label for="netmask_input">Subnet Mask</label>
            <input type="text" id="netmask_input" name="netmask" value="{{ global_cfg.netmask }}" placeholder="255.255.255.0" required>
        </div>
        <div class="field-group">
            <label for="gateway_input">Gateway IP</label>
            <input type="text" id="gateway_input" name="gateway" value="{{ global_cfg.gateway }}" placeholder="192.168.1.1" required>
        </div>
        <div class="field-group" style="flex: 1.3;">
            <label for="global_dns_input">Upstream DNS</label>
            <input type="text" id="global_dns_input" name="dns_servers" value="{{ global_cfg.dns_servers }}" placeholder="1.1.1.1,8.8.8.8" required>
        </div>
        <button type="submit" style="height: 35px;">Apply</button>
    </form>

    <h2>Add / Update Static IP Rule</h2>
    <form class="form-box" method="POST" action="/add" id="lease_form" autocomplete="off">
        <input type="text" id="mac_input" name="mac" placeholder="MAC Address (aa:bb:cc:dd:ee:ff)" required>
        <input type="text" id="ip_input" name="ip" placeholder="Static IP (192.168.1.50)" required>
        <input type="text" id="hostname_input" name="hostname" placeholder="Hostname / Local DNS (Optional)">
        <input type="text" id="dns_input" name="dns" placeholder="Custom DNS (Blank = Default)">
        <input type="text" id="remark_input" name="remark" placeholder="Remark / Vendor (Auto-detected)">
        <button type="submit">Save Rule</button>
    </form>

    <h2>Active Static Leases ({{ leases|length }} Configured, Sorted by IP)</h2>
    <table>
        <tr>
            <th>Static IP</th>
            <th>MAC Address</th>
            <th>Hostname (Local DNS)</th>
            <th>DNS Server</th>
            <th>Remark</th>
            <th style="width: 130px;">Action</th>
        </tr>
        {% for item in leases %}
        <tr>
            <td><strong>{{ item.ip }}</strong></td>
            <td><code>{{ item.mac }}</code></td>
            <td>
                {% if item.hostname %}
                    <code>{{ item.hostname }}</code>
                {% else %}
                    <span style="color:#999;">-</span>
                {% endif %}
            </td>
            <td>
                {% if item.dns %}
                    <code>{{ item.dns }}</code>
                {% else %}
                    <span class="badge">Default</span>
                {% endif %}
            </td>
            <td>{{ item.remark }}</td>
            <td>
                <button type="button" class="btn-edit" onclick="editLease('{{ item.mac }}', '{{ item.ip }}', '{{ item.hostname }}', '{{ item.dns }}', '{{ item.remark }}')">Edit</button>
                <a class="btn btn-del" href="/delete/{{ item.mac }}" onclick="return confirm('Delete static lease for {{ item.ip }}?')">Delete</a>
            </td>
        </tr>
        {% else %}
        <tr><td colspan="6" style="text-align:center; color:#888;">No static lease rules configured</td></tr>
        {% endfor %}
    </table>

    <h2>
        <span>Active Network Hosts ({{ active_hosts|length }} Discovered)</span>
        <a href="/?scan=1" class="btn btn-scan" onclick="this.innerText='Scanning network, please wait...'">🔍 Scan Network</a>
    </h2>
    <p style="font-size: 13px; color: #666;">Tip: Click "Select" on any unassigned row to populate the form above.</p>
    <table>
        <tr>
            <th>IP Address</th>
            <th>MAC Address</th>
            <th>Hostname</th>
            <th>Vendor / Discovery Source</th>
            <th style="width: 130px;">Action</th>
        </tr>
        {% for host in active_hosts %}
        <tr>
            <td>{{ host.ip }}</td>
            <td><code>{{ host.mac }}</code></td>
            <td><strong>{{ host.hostname }}</strong></td>
            <td>
                <div style="font-size: 13px;">{{ host.vendor }}</div>
                <span class="badge">{{ host.source }}</span>
                {% if host.dup %}
                    <span class="badge-warn">{{ host.dup }}</span>
                {% endif %}
            </td>
            <td>
                {% if host.ip in static_ips %}
                    <button type="button" class="btn-select" disabled title="This IP is already in the static leases table">Assigned</button>
                {% else %}
                    <button type="button" class="btn-select" onclick="fillForm('{{ host.mac }}', '{{ host.ip }}', '{{ host.hostname }}', '{{ host.vendor }}')">
                        Select
                    </button>
                {% endif %}
            </td>
        </tr>
        {% else %}
        <tr><td colspan="5" style="text-align:center; color:#888;">No active hosts detected. Click "Scan Network" to probe the LAN.</td></tr>
        {% endfor %}
    </table>
</body>
</html>
"""

def ip_sort_key(item):
    return [int(p) if p.isdigit() else 0 for p in item["ip"].split(".")]

def is_valid_mac(mac):
    return re.match(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$", mac.lower()) is not None

def is_valid_ip(ip):
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    return all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)

def is_valid_hostname(hostname):
    return re.match(r"^[a-zA-Z0-9_]([a-zA-Z0-9_-]{0,61}[a-zA-Z0-9_])?$", hostname) is not None

def get_network_interfaces(current_iface=""):
    ifaces = []
    try:
        for name in sorted(os.listdir("/sys/class/net")):
            if name != "lo" and not name.startswith("veth") and not name.startswith("docker"):
                ifaces.append(name)
    except Exception:
        pass
    if current_iface and current_iface not in ifaces:
        ifaces.insert(0, current_iface)
    return ifaces or ["eth0", "wlan0"]

def read_global_config():
    cfg = {
        "interface": "eth0",
        "pool_start": "192.168.1.100",
        "pool_end": "192.168.1.200",
        "netmask": "255.255.255.0",
        "gateway": "192.168.1.1",
        "dns_servers": "1.1.1.1,8.8.8.8",
        "lease_time": "24h"
    }
    upstream_servers = []
    if os.path.exists(MAIN_CONF_FILE):
        with open(MAIN_CONF_FILE, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("interface="):
                    cfg["interface"] = line.split("=", 1)[1].strip()
                elif line.startswith("dhcp-range="):
                    parts = [p.strip() for p in line.split("=", 1)[1].split(",")]
                    if len(parts) >= 2:
                        cfg["pool_start"] = parts[0]
                        cfg["pool_end"] = parts[1]
                    if len(parts) >= 3 and is_valid_ip(parts[2]):
                        cfg["netmask"] = parts[2]
                        if len(parts) >= 4:
                            cfg["lease_time"] = parts[3]
                    elif len(parts) >= 3:
                        cfg["lease_time"] = parts[2]
                elif line.startswith("dhcp-option=3,"):
                    cfg["gateway"] = line.split(",", 1)[1].strip()
                elif line.startswith("server="):
                    srv = line.split("=", 1)[1].strip()
                    if is_valid_ip(srv):
                        upstream_servers.append(srv)
                elif line.startswith("dhcp-option=6,") and not upstream_servers:
                    cfg["dns_servers"] = line.split(",", 1)[1].strip()

    if upstream_servers:
        cfg["dns_servers"] = ",".join(upstream_servers)
    return cfg

def save_global_config(new_cfg):
    if os.path.exists(MAIN_CONF_FILE):
        shutil.copy2(MAIN_CONF_FILE, MAIN_BACKUP_FILE)

    try:
        extra_lines = []
        has_conf_file = False
        if os.path.exists(MAIN_CONF_FILE):
            with open(MAIN_CONF_FILE, "r") as f:
                for line in f:
                    stripped = line.strip()
                    if stripped.startswith(("interface=", "dhcp-range=", "dhcp-option=3,", "dhcp-option=6,", "server=", "no-resolv")):
                        continue
                    if stripped.startswith("conf-file="):
                        has_conf_file = True
                    extra_lines.append(line.rstrip("\n"))

        with open(MAIN_CONF_FILE, "w") as f:
            f.write(f"interface={new_cfg['interface']}\n")
            f.write(f"dhcp-range={new_cfg['pool_start']},{new_cfg['pool_end']},{new_cfg['netmask']},{new_cfg['lease_time']}\n")
            f.write(f"dhcp-option=3,{new_cfg['gateway']}\n")
            f.write("no-resolv\n")
            for dns_ip in new_cfg['dns_servers'].split(","):
                if dns_ip.strip():
                    f.write(f"server={dns_ip.strip()}\n")
            if not has_conf_file:
                f.write(f"conf-file={CONF_FILE}\n")
            for extra in extra_lines:
                if extra.strip():
                    f.write(f"{extra}\n")

        test_res = subprocess.run(["dnsmasq", "--test"], capture_output=True, text=True)
        if test_res.returncode != 0:
            raise RuntimeError(f"Syntax check failed: {test_res.stderr.strip()}")

        restart_res = subprocess.run(["systemctl", "restart", "dnsmasq"], capture_output=True, text=True)
        if restart_res.returncode != 0:
            raise RuntimeError(f"Service restart failed: {restart_res.stderr.strip()}")

        return True, "Basic settings saved and dnsmasq restarted successfully!"

    except Exception as e:
        if os.path.exists(MAIN_BACKUP_FILE):
            shutil.copy2(MAIN_BACKUP_FILE, MAIN_CONF_FILE)
            subprocess.run(["systemctl", "restart", "dnsmasq"])
        return False, f"Failed to update basic settings (reverted): {str(e)}"

def check_random_mac(mac):
    clean_hex = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(clean_hex) >= 2 and clean_hex[1].lower() in ['2', '6', 'a', 'e']:
        return "Randomized MAC (Privacy Mode)"
    return "Unknown Vendor"

def lookup_vendor(mac_input):
    clean_hex = re.sub(r"[^0-9a-fA-F]", "", mac_input).upper()
    if len(clean_hex) < 6:
        return ""

    if clean_hex[1] in ['2', '6', 'A', 'E']:
        return "Randomized MAC"

    oui_prefix = clean_hex[:6]

    if len(clean_hex) == 12:
        norm_mac = ":".join(clean_hex[i:i+2].lower() for i in range(0, 12, 2))
        cache = load_host_cache()
        cached_vendor = cache.get(norm_mac, {}).get("vendor", "")
        if cached_vendor and "Unknown" not in cached_vendor and "Randomized" not in cached_vendor:
            return cached_vendor

    oui_files = [
        "/usr/local/share/arp-scan/ieee-oui.txt",
        "/usr/share/arp-scan/ieee-oui.txt",
        "/usr/share/arp-scan/mac-vendor.txt"
    ]
    for path in oui_files:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.startswith(oui_prefix):
                            parts = line.strip().split("\t", 1)
                            if len(parts) == 2 and parts[1].strip():
                                return parts[1].strip()
            except Exception:
                pass
    return ""

def load_host_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_host_cache(cache_data):
    try:
        with open(CACHE_FILE, "w") as f:
            json.dump(cache_data, f)
    except Exception:
        pass

def resolve_hostname(ip):
    try:
        out = subprocess.check_output(["avahi-resolve", "-a", ip], text=True, timeout=0.6, stderr=subprocess.DEVNULL)
        parts = out.strip().split()
        if len(parts) >= 2:
            return parts[1].rstrip(".")
    except Exception:
        pass

    try:
        out = subprocess.check_output(["nmblookup", "-A", ip], text=True, timeout=0.6, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            if "<00>" in line and "GROUP" not in line:
                return line.split()[0].strip()
    except Exception:
        pass

    return "Unknown Device"

def get_active_hosts(do_scan=False):
    hosts = {} if do_scan else load_host_cache()

    valid_hosts = {}
    for mac, info in hosts.items():
        if isinstance(info, dict) and "ip" in info and "mac" in info:
            info.setdefault("dup", "")
            valid_hosts[mac] = info
    hosts = valid_hosts

    if os.path.exists(LEASE_FILE):
        with open(LEASE_FILE, "r") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 4:
                    mac = parts[1].lower()
                    ip = parts[2]
                    lease_host = parts[3] if parts[3] != "*" else "Unknown Device"
                    
                    if mac in hosts:
                        hosts[mac]["ip"] = ip
                        if lease_host != "Unknown Device":
                            hosts[mac]["hostname"] = lease_host
                    else:
                        detected_vendor = lookup_vendor(mac) or check_random_mac(mac)
                        hosts[mac] = {
                            "mac": mac,
                            "ip": ip,
                            "hostname": lease_host,
                            "vendor": detected_vendor,
                            "source": "DHCP Lease",
                            "dup": ""
                        }

    if do_scan:
        try:
            cmd = ["arp-scan", "--localnet"]
            if os.path.exists("/usr/local/share/arp-scan/ieee-oui.txt"):
                cmd.extend(["-O", "/usr/local/share/arp-scan/ieee-oui.txt"])
                
            scan_out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
            for line in scan_out.splitlines():
                m = re.match(r"^(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F:]{17})\s+(.*)$", line.strip())
                if m:
                    ip = m.group(1)
                    mac = m.group(2).lower()
                    raw_col = m.group(3).strip()

                    dup_match = re.search(r"\((DUP:\s*\d+)\)", raw_col)
                    dup_tag = dup_match.group(1) if dup_match else ""
                    clean_vendor = re.sub(r"\s*\(DUP:\s*\d+\)\s*", "", raw_col).strip()
                    vendor = check_random_mac(mac) if (not clean_vendor or "Unknown" in clean_vendor) else clean_vendor

                    if mac in hosts:
                        hosts[mac]["ip"] = ip
                        hosts[mac]["vendor"] = vendor
                        hosts[mac]["source"] = "Online (ARP Scan)"
                        if dup_tag:
                            hosts[mac]["dup"] = dup_tag
                    else:
                        hosts[mac] = {
                            "mac": mac,
                            "ip": ip,
                            "hostname": "Unknown Device",
                            "vendor": vendor,
                            "source": "Online (ARP Scan)",
                            "dup": dup_tag
                        }
        except Exception:
            pass

    try:
        arp_out = subprocess.check_output(["ip", "neigh", "show"], text=True)
        for line in arp_out.splitlines():
            if "FAILED" not in line and "lladdr" in line:
                parts = line.split()
                ip = parts[0]
                lladdr_idx = parts.index("lladdr")
                mac = parts[lladdr_idx + 1].lower()
                if mac in hosts:
                    hosts[mac]["ip"] = ip
                else:
                    detected_vendor = lookup_vendor(mac) or check_random_mac(mac)
                    hosts[mac] = {
                        "mac": mac,
                        "ip": ip,
                        "hostname": "Unknown Device",
                        "vendor": detected_vendor,
                        "source": "System ARP Cache",
                        "dup": ""
                    }
    except Exception:
        pass

    if do_scan:
        for mac, info in hosts.items():
            if info["hostname"] == "Unknown Device":
                info["hostname"] = resolve_hostname(info["ip"])

    save_host_cache(hosts)
    return sorted(hosts.values(), key=ip_sort_key)

def read_leases():
    leases = []
    if os.path.exists(CONF_FILE):
        with open(CONF_FILE, "r") as f:
            lines = f.readlines()
            
        dns_map = {}
        for line in lines:
            line = line.strip()
            m = re.match(r"^dhcp-option=tag:(custom_\d+),6,(.+)$", line)
            if m:
                dns_map[m.group(1)] = m.group(2).strip()

        for line in lines:
            line = line.strip()
            if line.startswith("dhcp-host="):
                parts = line.replace("dhcp-host=", "").split("#")
                remark = parts[1].strip() if len(parts) > 1 else ""
                items = [x.strip() for x in parts[0].split(",")]
                
                mac = items[0]
                tag = None
                hostname = ""
                ip = ""
                
                for token in items[1:]:
                    if token.startswith("set:"):
                        tag = token.replace("set:", "")
                    elif is_valid_ip(token):
                        ip = token
                    else:
                        hostname = token
                    
                dns = dns_map.get(tag, "") if tag else ""
                if mac and ip:
                    leases.append({
                        "mac": mac, 
                        "ip": ip, 
                        "hostname": hostname, 
                        "dns": dns, 
                        "remark": remark
                    })
                    
    return sorted(leases, key=ip_sort_key)

def save_and_reload(leases):
    sorted_leases = sorted(leases, key=ip_sort_key)
    
    if os.path.exists(CONF_FILE):
        shutil.copy2(CONF_FILE, BACKUP_FILE)
        
    try:
        with open(CONF_FILE, "w") as f:
            for idx, item in enumerate(sorted_leases):
                remark = item.get("remark", "")
                dns = item.get("dns", "").strip()
                hostname = item.get("hostname", "").strip()
                
                tokens = [item["mac"]]
                if dns:
                    tag = f"custom_{idx}"
                    tokens.append(f"set:{tag}")
                if hostname:
                    tokens.append(hostname)
                tokens.append(item["ip"])
                
                f.write(f"dhcp-host={','.join(tokens)} # {remark}\n")
                if dns:
                    f.write(f"dhcp-option=tag:{tag},6,{dns}\n")
        
        test_res = subprocess.run(["dnsmasq", "--test"], capture_output=True, text=True)
        if test_res.returncode != 0:
            raise RuntimeError(f"Syntax check failed: {test_res.stderr.strip()}")
            
        restart_res = subprocess.run(["systemctl", "restart", "dnsmasq"], capture_output=True, text=True)
        if restart_res.returncode != 0:
            raise RuntimeError(f"Service restart failed: {restart_res.stderr.strip()}")
            
        return True, "Configuration saved (sorted by IP) and DHCP service restarted successfully!"
        
    except Exception as e:
        if os.path.exists(BACKUP_FILE):
            shutil.copy2(BACKUP_FILE, CONF_FILE)
            subprocess.run(["systemctl", "restart", "dnsmasq"])
        return False, f"Operation failed (reverted to previous config): {str(e)}"

@app.route("/")
def index():
    status = request.args.get("status", "")
    msg = request.args.get("msg", "")
    do_scan = request.args.get("scan") == "1"
    
    global_cfg = read_global_config()
    interfaces = get_network_interfaces(global_cfg["interface"])
    leases = read_leases()
    static_ips = {item["ip"] for item in leases}
    hosts = get_active_hosts(do_scan=do_scan)
    
    if do_scan and not msg:
        status = "ok"
        msg = f"Network scan complete. Found {len(hosts)} active host(s)."

    return render_template_string(
        HTML_TEMPLATE, 
        global_cfg=global_cfg,
        interfaces=interfaces,
        leases=leases,
        static_ips=static_ips,
        active_hosts=hosts,
        status=status,
        msg=msg
    )

@app.route("/lookup_vendor/<path:mac>")
def api_lookup_vendor(mac):
    vendor = lookup_vendor(mac)
    return jsonify({"vendor": vendor})

@app.route("/backup")
def backup():
    main_content = ""
    static_content = ""
    if os.path.exists(MAIN_CONF_FILE):
        with open(MAIN_CONF_FILE, "r") as f:
            main_content = f.read()
    if os.path.exists(CONF_FILE):
        with open(CONF_FILE, "r") as f:
            static_content = f.read()

    payload = {
        "app": "DHCPi",
        "exported_at": datetime.datetime.now().isoformat(),
        "dnsmasq_conf": main_content,
        "static_leases_conf": static_content
    }
    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    filename = f"dhcpi-backup-{timestamp}.json"

    return Response(
        json.dumps(payload, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.route("/restore", methods=["POST"])
def restore():
    uploaded = request.files.get("backup_file")
    if not uploaded or not uploaded.filename:
        return redirect(url_for("index", status="err", msg="Restore failed: No backup file selected."))

    try:
        raw_bytes = uploaded.read()
        data = json.loads(raw_bytes.decode("utf-8"))

        if not isinstance(data, dict) or data.get("app") != "DHCPi":
            raise ValueError("Invalid backup file format (missing DHCPi signature).")
        if "dnsmasq_conf" not in data or "static_leases_conf" not in data:
            raise ValueError("Incomplete backup file (missing configuration sections).")

        if os.path.exists(MAIN_CONF_FILE):
            shutil.copy2(MAIN_CONF_FILE, MAIN_BACKUP_FILE)
        if os.path.exists(CONF_FILE):
            shutil.copy2(CONF_FILE, BACKUP_FILE)

        os.makedirs(os.path.dirname(CONF_FILE), exist_ok=True)
        with open(MAIN_CONF_FILE, "w") as f:
            f.write(data["dnsmasq_conf"])
        with open(CONF_FILE, "w") as f:
            f.write(data["static_leases_conf"])

        test_res = subprocess.run(["dnsmasq", "--test"], capture_output=True, text=True)
        if test_res.returncode != 0:
            raise RuntimeError(f"Syntax check failed: {test_res.stderr.strip()}")

        restart_res = subprocess.run(["systemctl", "restart", "dnsmasq"], capture_output=True, text=True)
        if restart_res.returncode != 0:
            raise RuntimeError(f"Service restart failed: {restart_res.stderr.strip()}")

        return redirect(url_for("index", status="ok", msg="Configuration restored and dnsmasq restarted successfully!"))

    except Exception as e:
        if os.path.exists(MAIN_BACKUP_FILE):
            shutil.copy2(MAIN_BACKUP_FILE, MAIN_CONF_FILE)
        if os.path.exists(BACKUP_FILE):
            shutil.copy2(BACKUP_FILE, CONF_FILE)
        subprocess.run(["systemctl", "restart", "dnsmasq"])
        return redirect(url_for("index", status="err", msg=f"Restore failed (reverted to previous config): {str(e)}"))

@app.route("/save_global", methods=["POST"])
def save_global():
    iface = request.form.get("interface", "").strip()
    pool_start = request.form.get("pool_start", "").strip()
    pool_end = request.form.get("pool_end", "").strip()
    netmask = request.form.get("netmask", "").strip()
    gateway = request.form.get("gateway", "").strip()
    dns_raw = request.form.get("dns_servers", "").strip()

    if not re.match(r"^[a-zA-Z0-9_.-]+$", iface):
        return redirect(url_for("index", status="err", msg=f"Invalid interface name ({iface})"))
    if not is_valid_ip(pool_start):
        return redirect(url_for("index", status="err", msg=f"Invalid Pool Start IP ({pool_start})"))
    if not is_valid_ip(pool_end):
        return redirect(url_for("index", status="err", msg=f"Invalid Pool End IP ({pool_end})"))
    if not is_valid_ip(netmask):
        return redirect(url_for("index", status="err", msg=f"Invalid Subnet Mask ({netmask})"))
    if not is_valid_ip(gateway):
        return redirect(url_for("index", status="err", msg=f"Invalid Gateway IP ({gateway})"))

    dns_list = [d.strip() for d in dns_raw.split(",") if d.strip()]
    if not dns_list or not all(is_valid_ip(d) for d in dns_list):
        return redirect(url_for("index", status="err", msg=f"Invalid Upstream DNS server list ({dns_raw})"))

    current_cfg = read_global_config()
    new_cfg = {
        "interface": iface,
        "pool_start": pool_start,
        "pool_end": pool_end,
        "netmask": netmask,
        "gateway": gateway,
        "dns_servers": ",".join(dns_list),
        "lease_time": current_cfg.get("lease_time", "24h")
    }

    ok, msg = save_global_config(new_cfg)
    return redirect(url_for("index", status="ok" if ok else "err", msg=msg))

@app.route("/add", methods=["POST"])
def add():
    mac = request.form.get("mac", "").strip().lower().replace("-", ":")
    ip = request.form.get("ip", "").strip()
    hostname = request.form.get("hostname", "").strip()
    dns = request.form.get("dns", "").strip()
    remark = request.form.get("remark", "").strip()
    
    if not is_valid_mac(mac):
        return redirect(url_for("index", status="err", msg=f"Save failed: Invalid MAC address format ({mac})"))
    if not is_valid_ip(ip):
        return redirect(url_for("index", status="err", msg=f"Save failed: Invalid IP address format ({ip})"))
    if hostname and not is_valid_hostname(hostname):
        return redirect(url_for("index", status="err", msg=f"Save failed: Hostname must contain only letters, numbers, hyphens, and underscores ({hostname})"))
    if dns:
        dns_list = [d.strip() for d in dns.split(",")]
        if not all(is_valid_ip(d) for d in dns_list):
            return redirect(url_for("index", status="err", msg=f"Save failed: Invalid custom DNS format ({dns})"))
        dns = ",".join(dns_list)

    if not remark:
        remark = lookup_vendor(mac)
    
    leases = read_leases()
    leases = [item for item in leases if item["mac"] != mac]
    leases.append({
        "mac": mac, 
        "ip": ip, 
        "hostname": hostname, 
        "dns": dns, 
        "remark": remark
    })
    
    ok, msg = save_and_reload(leases)
    return redirect(url_for("index", status="ok" if ok else "err", msg=msg))

@app.route("/delete/<mac>")
def delete(mac):
    leases = read_leases()
    new_leases = [item for item in leases if item["mac"] != mac.lower()]
    if len(new_leases) < len(leases):
        ok, msg = save_and_reload(new_leases)
        return redirect(url_for("index", status="ok" if ok else "err", msg=msg))
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

