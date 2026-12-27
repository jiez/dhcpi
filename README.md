# DHCPi

**DHCPi** is a lightweight, single-page web interface for managing DHCP settings, local DNS resolution, and static leases on a Raspberry Pi powered by `dnsmasq`.

Designed for home labs and local networks, it replaces manual terminal configuration editing with a clean, fast browser UI—complete with global DHCP pool settings, upstream DNS forwarding, active LAN device discovery, automatic vendor detection, one-click backup/restore, password protection, and local DNS hostname registration.

---

## Features

* **Web-Based Basic Settings**: Configure your listening network interface, DHCP pool range, subnet mask, gateway, and upstream DNS servers directly from the browser.
* **Built-In Local DNS & Upstream Forwarding**: DHCP clients automatically receive the Raspberry Pi's interface IP as their default DNS server. Local static hostnames resolve directly on your LAN, while external queries forward to your configured **Upstream DNS** servers.
* **Live MAC Vendor Detection**: Typing or pasting a MAC address into the form automatically looks up and populates the hardware vendor from the local IEEE OUI database.
* **Simple Static IP Management**: Add, edit, and delete fixed IP assignments sorted numerically by IP address.
* **One-Click Network Discovery**: Scans your local network (`arp-scan`, `avahi-resolve`, `nmblookup`, and `dnsmasq` leases) to list online devices with their IP, MAC address, hostname, hardware vendor, and duplicate ARP warnings.
* **Per-Device Custom DNS**: Override the default Raspberry Pi DNS on specific devices by assigning custom DNS servers via `dnsmasq` tags.
* **Configuration Backup & Restore**: Download your entire `dnsmasq` and static leases configuration as a timestamped JSON file, or restore from a previous backup with automatic syntax validation.
* **Password Protection**: Secured out of the box with HTTP Basic Authentication (`DHCPI_USER` / `DHCPI_PASSWORD`).
* **Safe Config Validation**: Validates all changes with `dnsmasq --test` before restarting the service, automatically rolling back on syntax errors.
* **Zero-Bloat Architecture**: Single-file Python (`Flask` + `Waitress`) backend with no external database required.

---

## Prerequisites

1. **Static IP on Raspberry Pi**: Ensure your Raspberry Pi has a fixed IP address configured on your LAN.
2. **Disable Router DHCP**: Turn off the built-in DHCP server on your main router to prevent IP conflicts.

---

## Quick Installation

Run the automated installer on your Raspberry Pi:

```bash
curl -fsSL https://raw.githubusercontent.com/jiez/dhcpi/refs/heads/master/install.sh | sudo bash
```

To set your own password during installation instead of generating a random one:

```bash
curl -fsSL https://raw.githubusercontent.com/jiez/dhcpi/refs/heads/master/install.sh | sudo DHCPI_PASSWORD="your_password" bash
```

The installer will automatically:
1. Install `dnsmasq`, `python3-flask`, `python3-waitress`, `arp-scan`, `avahi-utils`, and `samba-common-bin`.
2. Update the MAC vendor OUI database.
3. Initialize `/etc/dnsmasq.conf` based on your current subnet (with `1.1.1.1` and `8.8.8.8` as default upstream DNS servers) and create `/etc/dnsmasq.d/static_leases.conf`.
4. Download `dhcp_web.py` into `/opt/dhcpi`.
5. Set up and start the `dhcpi` systemd background service and print your login credentials.

---

## Authentication

DHCPi uses HTTP Basic Authentication configured via environment variables in `/etc/systemd/system/dhcpi.service`:

* `DHCPI_USER`: Login username (defaults to `admin`).
* `DHCPI_PASSWORD`: Login password (randomly generated during installation; defaults to `dhcpi` if running `dhcp_web.py` directly).

To change or disable the password later, edit `/etc/systemd/system/dhcpi.service` (set `Environment="DHCPI_PASSWORD="` to disable login prompts) and reload the service:

```bash
sudo systemctl daemon-reload
sudo systemctl restart dhcpi
```

---

## Usage

Open a browser on any device in your local network and navigate to:

```text
http://<raspberry-pi-ip>:5000
```

* **Basic Settings**: Review or update your network interface, DHCP IP pool range, subnet mask, gateway, and **Upstream DNS** servers, then click **Apply**.
* **Scan Network**: Click **Scan Network** to discover active hosts on your LAN.
* **Assign Static IP**: Click **Select** next to any unassigned device—or enter a MAC address directly to auto-detect its vendor—then click **Save Rule**. Once assigned, you can reach that device from any client on your network using its hostname (e.g., `ping myserver`).
* **Backup & Restore**: Use **Download Config** in the top-right header to export a `.json` backup, or **Restore Config** to upload and apply a saved backup file.

---

## Service Management

```bash
# Check status
sudo systemctl status dhcpi

# Restart service
sudo systemctl restart dhcpi

# View logs
sudo journalctl -u dhcpi -n 50
```

---

## License

This project is licensed under the **GNU General Public License v3.0 (GPL-3.0)**. See the [LICENSE](LICENSE) file for details.

