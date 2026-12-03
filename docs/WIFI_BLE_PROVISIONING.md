# Wi-Fi BLE Provisioning Guide

ESPET uses **BLE Wi-Fi Provisioning** (Apache NimBLE + ESP-IDF `wifi_prov_mgr` / `wifi_prov_scheme_ble`) as its sole wireless onboarding mechanism. Legacy SoftAP captive portal provisioning has been removed.

## How It Works

When no valid Wi-Fi credentials exist in NVS or Wi-Fi fails after boot retries, the device starts NimBLE provisioning (`wifi_onboard_ble_start(false)` in `main/onboard/wifi_onboard_ble.c`).

- **BLE Device Name**: `PROV_ESPET_XXXX` (last 2 bytes of STA MAC in uppercase hex, configured by `MIMI_BLE_PROV_PREFIX`).
- **OLED Status**: Shows `WiFi Setup (BLE)` / `PROV_ESPET_XXXX`.
- **Security**: `WIFI_PROV_SECURITY_0` (no PoP required for local companion setup).
- The BLE `custom-config` endpoint saves a supplied backend URL to NVS (`MIMI_NVS_BACKEND`). An empty URL clears the saved setting. The endpoint rejects loopback addresses such as `localhost` and `127.0.0.1`.
- **Clean Handoff & Reboot**: Saves Wi-Fi credentials to NVS (`MIMI_NVS_WIFI`), cleanly disconnects/stops Wi-Fi (`esp_wifi_disconnect()` + `esp_wifi_stop()`), frees BLE controller RAM, and restarts into Station mode after `MIMI_BLE_PROV_RESTART_DELAY_MS` (2000 ms).

## Setup Steps (Web Bluetooth — No Mobile App Required)

1. Power on the ESP32-S3 board and verify the OLED displays `WiFi Setup (BLE)` / `PROV_ESPET_XXXX` (or trigger pairing manually via `espet> wifi_prov` or the `forget_wifi` agent tool).
2. Open `docs/ble_prov.html` in Chrome or Edge on a device within Bluetooth range. On the computer running the backend, you can also use `http://localhost:8000/static/ble_prov.html`. Web Bluetooth requires a secure context, such as localhost or HTTPS.
3. Click **Search & Pair ESPET (BLE)**, select `PROV_ESPET_XXXX`, and complete Web Bluetooth pairing.
4. In **Wi-Fi**, select or enter your 2.4 GHz Wi-Fi **SSID** and **Password**. If ESPET reports saved Wi-Fi, leave both fields blank to reuse it.
5. In **Backend**, enter a URL to replace the saved setting, for example `http://192.168.1.50:8000`. Leave it blank to keep the saved setting when changing Wi-Fi. Select **Use automatic LAN discovery** to clear a manual URL. On a first setup with no saved URL, ESPET uses mDNS (`_espet._tcp`) after joining Wi-Fi. Keep ESPET and the backend on the same local network with multicast available for discovery.
6. Click **Save & Connect** and wait for ESPET to reboot and join your Wi-Fi network.

> You can also use Espressif's **ESP BLE Provisioning** mobile app (select BLE transport, connect to `PROV_ESPET_XXXX`, and supply Wi-Fi credentials).

## Change Wi-Fi or backend during recovery

1. Start ESPET with its saved Wi-Fi credentials. ESPET checks the current backend URL once and, if it fails, checks mDNS-discovered LAN backends. If both checks fail, it immediately restarts into Bluetooth **Backend Setup**. Wait for that message on the OLED.
2. Open the BLE setup page in Chrome or Edge and click **Search & Pair ESPET (BLE)**. Select the device. To change only the backend, leave SSID and password blank and enter the new backend URL. To switch networks, enter the new SSID and password. Click **Save & Connect**.

ESPET reconnects with its saved credentials after a backend-only change or a three-minute recovery timeout. When new Wi-Fi credentials are submitted, ESPET tests the connection before saving them. A verified LAN fallback is used for the current boot and leaves the saved URL intact. Saving a new manual URL replaces the old one. Selecting **Use automatic LAN discovery** clears the saved URL for subsequent boots.
If ESPET remains offline after the session, power-cycle it to allow another automatic setup attempt.
While running on Wi-Fi, ESPET also retries LAN discovery if the backend is unreachable. It waits 10 seconds between failed recovery cycles and uses a discovered backend only after its health check passes.

## Serial CLI Alternative & Recovery (`115200` baud UART)

Connect to the external UART COM port (GPIO 43/44) at `115200` baud:

```text
espet> wifi_set <SSID> <PASSWORD>       # Save Wi-Fi credentials directly to NVS
espet> set_backend http://192.168.1.50:8000
espet> backend_ble                     # Reopen BLE to edit either setting with saved Wi-Fi available
espet> wifi_prov                        # Erase/re-enter BLE provisioning mode immediately
espet> config_show                      # Inspect effective NVS/default settings
espet> config_reset                     # Wipe all saved runtime NVS namespaces
```

## Troubleshooting

- **`PROV_ESPET_XXXX` does not appear**: Confirm `CONFIG_BT_ENABLED=y` in `sdkconfig` and verify the board isn't already connected to another Wi-Fi network (run `espet> wifi_status` or trigger `espet> wifi_prov`).
- **2.4 GHz only**: ESP32-S3 supports 2.4 GHz 802.11 b/g/n networks; 5 GHz-only SSIDs will not appear in BLE scan results.
- **Backend unreachable after BLE setup**: Ensure the backend URL uses your computer's LAN IP (`http://192.168.x.x:8000`), not `localhost` or `127.0.0.1` (loopback URLs are rejected automatically by `backend_discovery_is_loopback_url()`).
