#include "wifi_onboard_ble.h"
#include "sdkconfig.h"

#if !CONFIG_BT_ENABLED
#error "CONFIG_BT_ENABLED must be enabled in sdkconfig. BLE Wi-Fi provisioning is mandatory for onboarding."
#endif

#include "wifi/wifi_manager.h"
#include "display/display_status.h"
#include "mimi_config.h"

#include <string.h>
#include <stdio.h>
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_system.h"
#include "esp_attr.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "wifi_provisioning/manager.h"
#include "wifi_provisioning/scheme_ble.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "nvs.h"
#include "sync/backend_discovery.h"
#include "cJSON.h"

static const char *TAG = "onboard_ble";

#define MIMI_BLE_BACKEND_TIMEOUT_MS 180000
#define MIMI_BLE_BACKEND_RTC_MAGIC 0x4553424Cu

/* The bootloader reloads RTC_DATA_ATTR after esp_restart(). */
static RTC_NOINIT_ATTR struct {
    uint32_t magic;
    bool requested;
    bool auto_used;
} s_backend_setup;
static SemaphoreHandle_t s_setup_done;

bool wifi_onboard_ble_take_backend_request(void)
{
    esp_reset_reason_t reason = esp_reset_reason();
    if (reason == ESP_RST_POWERON || reason == ESP_RST_BROWNOUT ||
        s_backend_setup.magic != MIMI_BLE_BACKEND_RTC_MAGIC) {
        s_backend_setup.requested = false;
        s_backend_setup.auto_used = false;
        s_backend_setup.magic = MIMI_BLE_BACKEND_RTC_MAGIC;
    }
    bool requested = s_backend_setup.requested;
    s_backend_setup.requested = false;
    return requested;
}

void wifi_onboard_ble_request_backend_setup(void)
{
    s_backend_setup.requested = true;
    wifi_manager_stop();
    vTaskDelay(pdMS_TO_TICKS(500));
    esp_restart();
}

bool wifi_onboard_ble_auto_setup_available(void)
{
    return !s_backend_setup.auto_used;
}

void wifi_onboard_ble_request_auto_setup(void)
{
    s_backend_setup.auto_used = true;
    wifi_onboard_ble_request_backend_setup();
}

void wifi_onboard_ble_backend_reachable(void)
{
    s_backend_setup.auto_used = false;
}

static char s_pending_ssid[33] = {0};
static char s_pending_pass[65] = {0};

static void prov_event_handler(void *user_data, wifi_prov_cb_event_t event, void *event_data)
{
    switch (event) {
    case WIFI_PROV_START:
        ESP_LOGI(TAG, "Provisioning started");
        break;
    case WIFI_PROV_CRED_RECV: {
        wifi_sta_config_t *sta_cfg = (wifi_sta_config_t *)event_data;
        ESP_LOGI(TAG, "Received Wi-Fi credentials for SSID: %s", (const char *)sta_cfg->ssid);
        strncpy(s_pending_ssid, (const char *)sta_cfg->ssid, sizeof(s_pending_ssid) - 1);
        strncpy(s_pending_pass, (const char *)sta_cfg->password, sizeof(s_pending_pass) - 1);
        break;
    }
    case WIFI_PROV_CRED_SUCCESS:
        ESP_LOGI(TAG, "Provisioning successful!");
        if (s_pending_ssid[0] != '\0' &&
            wifi_manager_set_credentials(s_pending_ssid, s_pending_pass) == ESP_OK) {
            wifi_onboard_ble_backend_reachable();
        }
        display_status_set("WiFi Connected", "Saving...");
        break;
    case WIFI_PROV_CRED_FAIL: {
        wifi_prov_sta_fail_reason_t *reason = (wifi_prov_sta_fail_reason_t *)event_data;
        ESP_LOGE(TAG, "Provisioning failed! Reason: %s",
                 (reason && *reason == WIFI_PROV_STA_AUTH_ERROR) ? "Auth error" : "AP not found");
        display_status_set("WiFi Failed", "Check Password");
        break;
    }
    case WIFI_PROV_END:
        ESP_LOGI(TAG, "Provisioning ended");
        if (s_setup_done) xSemaphoreGive(s_setup_done);
        break;
    default:
        break;
    }
}

static esp_err_t save_backend_url(const char *url)
{
    if (*url && (strlen(url) >= 96 || backend_discovery_is_loopback_url(url) ||
                 (strncmp(url, "http://", 7) != 0 && strncmp(url, "https://", 8) != 0))) {
        return ESP_ERR_INVALID_ARG;
    }

    nvs_handle_t nvs;
    esp_err_t err = nvs_open(MIMI_NVS_BACKEND, NVS_READWRITE, &nvs);
    if (err != ESP_OK) {
        return err;
    }

    if (*url) {
        err = nvs_set_str(nvs, MIMI_NVS_KEY_BACKEND_URL, url);
    } else {
        err = nvs_erase_key(nvs, MIMI_NVS_KEY_BACKEND_URL);
        if (err == ESP_ERR_NVS_NOT_FOUND) {
            err = ESP_OK;
        }
    }
    if (err == ESP_OK) {
        err = nvs_commit(nvs);
    }
    nvs_close(nvs);
    if (err == ESP_OK) {
        backend_discovery_set_url(url);
    }
    return err;
}

static esp_err_t custom_config_prov_handler(uint32_t session_id, const uint8_t *inbuf, ssize_t inlen,
                                            uint8_t **outbuf, ssize_t *outlen, void *priv_data)
{
    cJSON *root = inbuf && inlen > 0 ? cJSON_ParseWithLength((const char *)inbuf, inlen) : NULL;
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(root, "backend_url");
    const char *url = cJSON_GetStringValue(item);
    bool keep_wifi = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(root, "keep_wifi"));
    bool configure_wifi = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(root, "configure_wifi"));
    esp_err_t err = ESP_ERR_INVALID_ARG;
    if (configure_wifi && !keep_wifi) {
        /* ESP-IDF requires a reset before retrying credentials after a failed join. */
        wifi_prov_sta_state_t state;
        err = wifi_prov_mgr_get_wifi_state(&state);
        if (err == ESP_OK && s_pending_ssid[0] && state == WIFI_PROV_STA_DISCONNECTED) {
            err = wifi_prov_mgr_reset_sm_state_on_failure();
            if (err == ESP_OK) s_pending_ssid[0] = '\0';
        }
        if (err == ESP_OK && item) err = url ? save_backend_url(url) : ESP_ERR_INVALID_ARG;
    } else if (url && (!keep_wifi || priv_data)) {
        err = save_backend_url(url);
    }
    cJSON_Delete(root);

    const char *resp = err == ESP_OK ? "{\"status\":\"ok\"}" : "{\"status\":\"error\"}";
    *outbuf = (uint8_t *)strdup(resp);
    if (*outbuf == NULL) {
        return ESP_ERR_NO_MEM;
    }
    *outlen = strlen(resp) + 1;

    if (err != ESP_OK) {
        ESP_LOGW(TAG, "Could not save backend setting: %s", esp_err_to_name(err));
    } else if (keep_wifi) {
        xSemaphoreGive(s_setup_done);
    }
    return ESP_OK;
}

static void on_ip_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *event = (ip_event_got_ip_t *)data;
        char ip_str[16];
        snprintf(ip_str, sizeof(ip_str), IPSTR, IP2STR(&event->ip_info.ip));
        ESP_LOGI(TAG, "Connected! IP: %s", ip_str);
        display_status_set("WiFi Connected", ip_str);
    }
}

esp_err_t wifi_onboard_ble_start(bool recovery)
{
    /* Ensure existing STA attempts and reconnect timers are halted */
    wifi_manager_stop();

    uint8_t mac[6] = {0};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);

    char service_name[24];
    snprintf(service_name, sizeof(service_name), "%s%02X%02X", MIMI_BLE_PROV_PREFIX, mac[4], mac[5]);

    ESP_LOGI(TAG, "========================================");
    ESP_LOGI(TAG, "Starting BLE %s setup", recovery ? "recovery" : "Wi-Fi");
    ESP_LOGI(TAG, "========================================");
    ESP_LOGI(TAG, "BLE device name: %s", service_name);
    ESP_LOGI(TAG, "BLE provisioning started");
    ESP_LOGI(TAG, "Open 'ESP BLE Provisioning' app on phone or Chrome Web Bluetooth");
    ESP_LOGI(TAG, "Connect to '%s' to configure Wi-Fi and backend", service_name);

    display_status_set(recovery ? "Backend Setup" : "WiFi Setup (BLE)", service_name);

    esp_event_handler_instance_t ip_handler_instance = NULL;
    esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_ip_event, NULL, &ip_handler_instance);

    wifi_prov_mgr_config_t config = {
        .scheme = wifi_prov_scheme_ble,
        .scheme_event_handler = WIFI_PROV_SCHEME_BLE_EVENT_HANDLER_FREE_BTDM,
        .app_event_handler = {
            .event_cb = prov_event_handler,
            .user_data = NULL,
        },
    };

    ESP_ERROR_CHECK(wifi_prov_mgr_init(config));

    /* Create custom endpoint for custom configuration (e.g. backend URL) */
    ESP_ERROR_CHECK(wifi_prov_mgr_endpoint_create("custom-config"));
    bool saved_wifi = wifi_manager_has_credentials();
    if (saved_wifi || recovery) {
        s_setup_done = xSemaphoreCreateBinary();
        ESP_ERROR_CHECK(s_setup_done ? ESP_OK : ESP_ERR_NO_MEM);
    }
    static const char *capabilities[] = {"editable-wifi", "saved-wifi"};
    ESP_ERROR_CHECK(wifi_prov_mgr_set_app_info("espet", "2", capabilities, saved_wifi ? 2 : 1));

    // ponytail: Security 0 used for personal companion; upgrade to Security 1 (PoP) if deployed in untrusted public environments.
    wifi_prov_security_t security = WIFI_PROV_SECURITY_0;
    const char *pop = NULL;
    ESP_ERROR_CHECK(wifi_prov_mgr_start_provisioning(security, pop, service_name, NULL));

    /* Register handler for custom endpoint */
    ESP_ERROR_CHECK(wifi_prov_mgr_endpoint_register("custom-config", custom_config_prov_handler,
                                                   saved_wifi ? s_setup_done : NULL));

    if (s_setup_done) {
        /* The manager allows time for the BLE response before closing the service. */
        xSemaphoreTake(s_setup_done, recovery ? pdMS_TO_TICKS(MIMI_BLE_BACKEND_TIMEOUT_MS) : portMAX_DELAY);
        wifi_prov_mgr_stop_provisioning();
    }

    /* Block until provisioning completes */
    wifi_prov_mgr_wait();

    if (ip_handler_instance) {
        esp_event_handler_instance_unregister(IP_EVENT, IP_EVENT_STA_GOT_IP, ip_handler_instance);
    }

    wifi_prov_mgr_deinit();
    if (s_setup_done) {
        vSemaphoreDelete(s_setup_done);
        s_setup_done = NULL;
    }

    /* Cleanly disconnect and stop Wi-Fi so the AP receives an 802.11 Deauth/Disassoc frame
     * and clears the station from its active client table before ESP reboots. */
    ESP_LOGI(TAG, "Provisioning complete. Disconnecting Wi-Fi cleanly before restart...");
    esp_wifi_disconnect();
    vTaskDelay(pdMS_TO_TICKS(300));
    esp_wifi_stop();
    vTaskDelay(pdMS_TO_TICKS(200));

    ESP_LOGI(TAG, "Restarting in %dms...", MIMI_BLE_PROV_RESTART_DELAY_MS);
    vTaskDelay(pdMS_TO_TICKS(MIMI_BLE_PROV_RESTART_DELAY_MS));
    esp_restart();

    return ESP_OK;
}
