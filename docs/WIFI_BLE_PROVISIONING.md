# Wi-Fi BLE Provisioning Guide

ESPET uses **BLE Wi-Fi Provisioning** (Apache NimBLE + ESP-IDF `wifi_prov_mgr` / `wifi_prov_scheme_ble`) as its sole wireless onboarding mechanism. Legacy SoftAP captive portal provisioning has been removed.

## How It Works

When no valid Wi-Fi credentials exist in NVS—or when Wi-Fi fails after boot retries—the device starts NimBLE provisioning (`wifi_onboard_ble_start()` in `main/onboard/wifi_onboard_ble.c`):

- **BLE Device Name**: `PROV_ESPET_XXXX` (last 2 bytes of STA MAC in uppercase hex, configured by `MIMI_BLE_PROV_PREFIX`).
- **OLED Status**: Shows `WiFi Setup (BLE)` / `PROV_ESPET_XXXX`.
- **Security**: `WIFI_PROV_SECURITY_0` (no PoP required for local companion setup).
- **Custom Config Endpoint**: `custom-config` accepts JSON `{"backend_url": "http://<LAN_IP>:8000"}` and persists it to NVS (`MIMI_NVS_BACKEND`), automatically rejecting loopback hosts (`localhost`, `127.0.0.1`, `::1`, `0.0.0.0`).
- **Clean Handoff & Reboot**: Saves Wi-Fi credentials to NVS (`MIMI_NVS_WIFI`), cleanly disconnects/stops Wi-Fi (`esp_wifi_disconnect()` + `esp_wifi_stop()`), frees BLE controller RAM, and restarts into Station mode after `MIMI_BLE_PROV_RESTART_DELAY_MS` (2000 ms).

## Setup Steps (Web Bluetooth — No Mobile App Required)

1. Power on the ESP32-S3 board and verify the OLED displays `WiFi Setup (BLE)` / `PROV_ESPET_XXXX` (or trigger pairing manually via `espet> wifi_prov` or the `forget_wifi` agent tool).
2. Open Chrome or Edge (desktop or Android) to:
   - `http://localhost:8000/static/ble_prov.html` (served by `espet-backend`), or open `docs/ble_prov.html`.
3. Click **Scan / Pair ESPET**, select `PROV_ESPET_XXXX`, and complete Web Bluetooth pairing.
4. Select or enter your 2.4 GHz Wi-Fi **SSID** and **Password**.
5. Optionally enter your companion backend LAN URL (e.g., `http://192.168.1.50:8000`). Leave blank to rely on mDNS (`_espet._tcp`) or CMake-detected `BACKEND_IP`.
6. Submit and wait ~2 seconds for ESPET to reboot and join your Wi-Fi network.

> You can also use Espressif's **ESP BLE Provisioning** mobile app (select BLE transport, connect to `PROV_ESPET_XXXX`, and supply Wi-Fi credentials).

## Serial CLI Alternative & Recovery (`115200` baud UART)

Connect to the external UART COM port (GPIO 43/44) at `115200` baud:

```text
espet> wifi_set <SSID> <PASSWORD>       # Save Wi-Fi credentials directly to NVS
espet> set_backend http://192.168.1.50:8000
espet> wifi_prov                        # Erase/re-enter BLE provisioning mode immediately
espet> config_show                      # Inspect effective NVS/default settings
espet> config_reset                     # Wipe all saved runtime NVS namespaces
```

## Troubleshooting

- **`PROV_ESPET_XXXX` does not appear**: Confirm `CONFIG_BT_ENABLED=y` in `sdkconfig` and verify the board isn't already connected to another Wi-Fi network (run `espet> wifi_status` or trigger `espet> wifi_prov`).
- **2.4 GHz only**: ESP32-S3 supports 2.4 GHz 802.11 b/g/n networks; 5 GHz-only SSIDs will not appear in BLE scan results.
- **Backend unreachable after BLE setup**: Ensure the backend URL uses your computer's LAN IP (`http://192.168.x.x:8000`), not `localhost` or `127.0.0.1` (loopback URLs are rejected automatically by `backend_discovery_is_loopback_url()`).
