#pragma once

#include <stdbool.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * Start BLE Wi-Fi provisioning service.
 * Advertises PROV_ESPET_XXXX over BLE, handles Wi-Fi scanning and
 * credential exchange with phone app/web, tests connection,
 * saves credentials to NVS, and restarts device.
 * Both settings are editable. A backend-only submission reuses saved Wi-Fi.
 * Blocks until provisioning finishes or recovery times out.
 */
esp_err_t wifi_onboard_ble_start(bool recovery);

/* Requests are consumed on the next boot. */
bool wifi_onboard_ble_take_backend_request(void);
void wifi_onboard_ble_request_backend_setup(void);

/* Allow one automatic recovery session until contact with the backend is restored. */
bool wifi_onboard_ble_auto_setup_available(void);
void wifi_onboard_ble_request_auto_setup(void);
void wifi_onboard_ble_backend_reachable(void);

#ifdef __cplusplus
}
#endif
