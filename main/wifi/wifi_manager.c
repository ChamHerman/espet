#include "wifi_manager.h"
#include "display/display_status.h"
#include "mimi_config.h"

#include <string.h>
#include <inttypes.h>
#include "esp_log.h"
#include "esp_wifi.h"
#include "esp_netif.h"
#include "nvs_flash.h"
#include "nvs.h"
#include "esp_attr.h"
#include "esp_system.h"
#include "esp_netif_sntp.h"
#include "freertos/task.h"

static const char *TAG = "wifi";

#define RECONN_EVT_STA_START  BIT0
#define RECONN_EVT_LOST       BIT1
#define RECONN_EVT_IP_LOST    BIT2
#define RECONN_EVT_GOT_IP     BIT3
#define RECONN_EVT_STOP       BIT4
#define WIFI_RECONN_TASK_STACK 4096
#define WIFI_RECONN_TASK_PRIO  4

static EventGroupHandle_t s_wifi_event_group;
static EventGroupHandle_t s_reconn_events;
static TaskHandle_t s_reconn_task = NULL;
static uint32_t s_retry_count = 0;
static char s_ip_str[16] = "0.0.0.0";
static volatile bool s_connected = false;
static volatile bool s_reconnect_enabled = true;
static RTC_DATA_ATTR bool s_ble_prov_requested = false;
static volatile bool s_runtime_connected = false;
static volatile bool s_driver_cycling = false;
static volatile bool s_reconn_loop_active = false;
static bool s_lost_banner_shown = false;
static bool s_sntp_initialized = false;
static volatile bool s_server_clock_synced = false;
static wifi_config_t s_sta_cfg = {0};

static const char *wifi_reason_to_str(wifi_err_reason_t reason)
{
    switch (reason) {
    case WIFI_REASON_AUTH_EXPIRE: return "AUTH_EXPIRE";
    case WIFI_REASON_AUTH_FAIL: return "AUTH_FAIL";
    case WIFI_REASON_ASSOC_EXPIRE: return "ASSOC_EXPIRE";
    case WIFI_REASON_ASSOC_FAIL: return "ASSOC_FAIL";
    case WIFI_REASON_HANDSHAKE_TIMEOUT: return "HANDSHAKE_TIMEOUT";
    case WIFI_REASON_NO_AP_FOUND: return "NO_AP_FOUND";
    case WIFI_REASON_BEACON_TIMEOUT: return "BEACON_TIMEOUT";
    case WIFI_REASON_4WAY_HANDSHAKE_TIMEOUT: return "4WAY_HANDSHAKE_TIMEOUT";
    case WIFI_REASON_MIC_FAILURE: return "MIC_FAILURE";
    case WIFI_REASON_CONNECTION_FAIL: return "CONNECTION_FAIL";
    case WIFI_REASON_ASSOC_LEAVE: return "ASSOC_LEAVE";
    default: return "UNKNOWN";
    }
}

static void wifi_reset_link_state(void)
{
    s_driver_cycling = true;
    esp_wifi_disconnect();
    vTaskDelay(pdMS_TO_TICKS(250));
    xEventGroupClearBits(s_reconn_events, RECONN_EVT_LOST | RECONN_EVT_IP_LOST);
    s_driver_cycling = false;
}

static void wifi_cycle_driver(void)
{
    ESP_LOGW(TAG, "Cycling Wi-Fi STA driver to clear stale state...");
    s_driver_cycling = true;
    esp_wifi_disconnect();
    vTaskDelay(pdMS_TO_TICKS(200));
    esp_wifi_stop();
    vTaskDelay(pdMS_TO_TICKS(300));
    if (s_reconnect_enabled) {
        esp_wifi_set_mode(WIFI_MODE_STA);
        if (s_sta_cfg.sta.ssid[0] != '\0') {
            esp_wifi_set_config(WIFI_IF_STA, &s_sta_cfg);
        }
        esp_wifi_start();
        esp_wifi_set_ps(WIFI_PS_NONE);
        vTaskDelay(pdMS_TO_TICKS(250));
    }
    xEventGroupClearBits(s_reconn_events, RECONN_EVT_STA_START | RECONN_EVT_LOST | RECONN_EVT_IP_LOST);
    s_driver_cycling = false;
}

static void wifi_reconnect_task(void *arg)
{
    (void)arg;
    for (;;) {
        EventBits_t wake = xEventGroupWaitBits(
            s_reconn_events,
            RECONN_EVT_STA_START | RECONN_EVT_LOST | RECONN_EVT_GOT_IP | RECONN_EVT_STOP,
            pdTRUE, pdFALSE, portMAX_DELAY);

        if (wake & RECONN_EVT_STOP) {
            continue;
        }
        if (wake & RECONN_EVT_GOT_IP) {
            if (s_lost_banner_shown) {
                s_lost_banner_shown = false;
                display_status_set_text_timed("WiFi Connected", s_ip_str, 3000);
            }
        }
        if (!s_reconnect_enabled || s_connected) {
            continue;
        }

        s_reconn_loop_active = true;
        uint32_t delay_ms = 0;
        uint32_t consecutive_fails = 0;

        if (wake & RECONN_EVT_IP_LOST) {
            wifi_reset_link_state();
        }

        if (!(wake & RECONN_EVT_STA_START)) {
            if (s_runtime_connected) {
                if (!s_lost_banner_shown) {
                    display_status_set("WiFi lost", "Reconnecting...");
                    s_lost_banner_shown = true;
                }
                delay_ms = MIMI_WIFI_RETRY_BASE_MS;
                s_retry_count = 1;
                ESP_LOGW(TAG, "Disconnected, runtime reconnect #1 in %" PRIu32 "ms", delay_ms);
            } else if (s_retry_count < MIMI_WIFI_MAX_RETRY) {
                uint32_t shift = (s_retry_count < 6) ? s_retry_count : 6U;
                delay_ms = (uint32_t)MIMI_WIFI_RETRY_BASE_MS << shift;
                if (delay_ms > MIMI_WIFI_RETRY_MAX_MS) {
                    delay_ms = MIMI_WIFI_RETRY_MAX_MS;
                }
                s_retry_count++;
                ESP_LOGW(TAG, "Disconnected, boot retry %" PRIu32 "/%d in %" PRIu32 "ms",
                         s_retry_count, MIMI_WIFI_MAX_RETRY, delay_ms);
            } else {
                ESP_LOGE(TAG, "Failed to connect on boot after %d retries", MIMI_WIFI_MAX_RETRY);
                display_status_set("WiFi FAILED", "Starting BLE...");
                xEventGroupSetBits(s_wifi_event_group, WIFI_FAIL_BIT);
                s_reconn_loop_active = false;
                continue;
            }
        }

        while (s_reconnect_enabled && !s_connected) {
            if (delay_ms > 0) {
                EventBits_t wait_res = xEventGroupWaitBits(
                    s_reconn_events,
                    RECONN_EVT_GOT_IP | RECONN_EVT_STOP,
                    pdTRUE, pdFALSE,
                    pdMS_TO_TICKS(delay_ms));
                if (wait_res & RECONN_EVT_GOT_IP) {
                    break;
                }
                if ((wait_res & RECONN_EVT_STOP) || !s_reconnect_enabled || s_connected) {
                    break;
                }
            }

            if (s_runtime_connected && !s_lost_banner_shown) {
                display_status_set("WiFi lost", "Reconnecting...");
                s_lost_banner_shown = true;
            }

            xEventGroupClearBits(s_reconn_events,
                                 RECONN_EVT_STA_START | RECONN_EVT_LOST | RECONN_EVT_IP_LOST | RECONN_EVT_GOT_IP);

            ESP_LOGI(TAG, "Connecting to Wi-Fi (attempt #%" PRIu32 ")...", s_retry_count + 1);
            esp_err_t err = esp_wifi_connect();
            if (err == ESP_ERR_WIFI_CONN) {
                ESP_LOGW(TAG, "esp_wifi_connect returned ESP_ERR_WIFI_CONN; resetting link");
                wifi_reset_link_state();
                if (s_reconnect_enabled && !s_connected) {
                    err = esp_wifi_connect();
                }
            }

            if (err == ESP_OK) {
                EventBits_t attempt_res = xEventGroupWaitBits(
                    s_reconn_events,
                    RECONN_EVT_GOT_IP | RECONN_EVT_LOST | RECONN_EVT_STOP,
                    pdTRUE, pdFALSE,
                    pdMS_TO_TICKS(MIMI_WIFI_CONNECT_TIMEOUT_MS));

                if ((attempt_res & RECONN_EVT_GOT_IP) || s_connected) {
                    break;
                }
                if ((attempt_res & RECONN_EVT_STOP) || !s_reconnect_enabled) {
                    break;
                }
                if (attempt_res == 0) {
                    ESP_LOGW(TAG, "Wi-Fi connect attempt timed out (%d ms); resetting link",
                             MIMI_WIFI_CONNECT_TIMEOUT_MS);
                    wifi_reset_link_state();
                } else if (attempt_res & RECONN_EVT_IP_LOST) {
                    wifi_reset_link_state();
                }
            } else {
                ESP_LOGW(TAG, "esp_wifi_connect failed: %s", esp_err_to_name(err));
            }

            if (!s_reconnect_enabled || s_connected) {
                break;
            }

            if (!s_runtime_connected && s_retry_count >= MIMI_WIFI_MAX_RETRY) {
                ESP_LOGE(TAG, "Failed to connect on boot after %d retries", MIMI_WIFI_MAX_RETRY);
                display_status_set("WiFi FAILED", "Starting BLE...");
                xEventGroupSetBits(s_wifi_event_group, WIFI_FAIL_BIT);
                break;
            }

            consecutive_fails++;
            if (s_runtime_connected && (err == ESP_ERR_WIFI_STATE || err == ESP_ERR_WIFI_NOT_STARTED ||
                                        (consecutive_fails % 5U) == 0U)) {
                wifi_cycle_driver();
            }

            uint32_t shift = (s_retry_count < 6) ? s_retry_count : 6U;
            delay_ms = (uint32_t)MIMI_WIFI_RETRY_BASE_MS << shift;
            uint32_t max_ms = s_runtime_connected ? MIMI_WIFI_RUNTIME_RETRY_MAX_MS : MIMI_WIFI_RETRY_MAX_MS;
            if (delay_ms > max_ms) {
                delay_ms = max_ms;
            }
            s_retry_count++;

            if (s_runtime_connected) {
                ESP_LOGW(TAG, "Runtime Wi-Fi reconnect #%" PRIu32 " in %" PRIu32 "ms",
                         s_retry_count, delay_ms);
            } else {
                ESP_LOGW(TAG, "Boot Wi-Fi retry %" PRIu32 "/%d in %" PRIu32 "ms",
                         s_retry_count, MIMI_WIFI_MAX_RETRY, delay_ms);
            }
        }

        if (s_connected && s_lost_banner_shown) {
            s_lost_banner_shown = false;
            display_status_set_text_timed("WiFi Connected", s_ip_str, 3000);
        }
        s_reconn_loop_active = false;
    }
}

static void event_handler(void *arg, esp_event_base_t event_base,
                          int32_t event_id, void *event_data)
{
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        if (s_reconnect_enabled && !s_driver_cycling && !s_reconn_loop_active && s_reconn_events) {
            xEventGroupSetBits(s_reconn_events, RECONN_EVT_STA_START);
        }
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        s_connected = false;
        xEventGroupClearBits(s_wifi_event_group, WIFI_CONNECTED_BIT);
        wifi_event_sta_disconnected_t *disc = (wifi_event_sta_disconnected_t *)event_data;
        if (disc) {
            ESP_LOGW(TAG, "Disconnected (reason=%d:%s)", disc->reason, wifi_reason_to_str(disc->reason));
        }
        if (s_reconnect_enabled && !s_driver_cycling && s_reconn_events) {
            xEventGroupSetBits(s_reconn_events, RECONN_EVT_LOST);
        }
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_LOST_IP) {
        s_connected = false;
        strlcpy(s_ip_str, "0.0.0.0", sizeof(s_ip_str));
        xEventGroupClearBits(s_wifi_event_group, WIFI_CONNECTED_BIT);
        ESP_LOGW(TAG, "IP address lost; scheduling Wi-Fi reconnect");
        if (s_reconnect_enabled && !s_driver_cycling && s_reconn_events) {
            xEventGroupSetBits(s_reconn_events, RECONN_EVT_IP_LOST | RECONN_EVT_LOST);
        }
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *event = (ip_event_got_ip_t *)event_data;
        snprintf(s_ip_str, sizeof(s_ip_str), IPSTR, IP2STR(&event->ip_info.ip));
        ESP_LOGI(TAG, "Connected! IP: %s", s_ip_str);
        s_retry_count = 0;
        s_runtime_connected = true;
        s_connected = true;
        esp_wifi_set_ps(WIFI_PS_NONE);

        /* Public DNS fallbacks: the DHCP-provided (router) DNS stays primary,
         * but when it is unresponsive lwIP retries these instead of failing
         * outright — field logs showed whole outage windows where every TLS
         * connect failed while the LAN stayed up. Idempotent per (re)connect. */
        esp_netif_t *sta_netif = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
        if (sta_netif) {
            esp_netif_dns_info_t dns = {0};
            dns.ip.type = ESP_IPADDR_TYPE_V4;
            dns.ip.u_addr.ip4.addr = esp_ip4addr_aton("8.8.8.8");
            esp_netif_set_dns_info(sta_netif, ESP_NETIF_DNS_FALLBACK, &dns);
            dns.ip.u_addr.ip4.addr = esp_ip4addr_aton("1.1.1.1");
            esp_netif_set_dns_info(sta_netif, ESP_NETIF_DNS_BACKUP, &dns);
            ESP_LOGI(TAG, "Public DNS fallback set (8.8.8.8, 1.1.1.1)");
        }

        if (!s_server_clock_synced && !s_sntp_initialized) {
            esp_sntp_config_t sntp_cfg = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
            esp_netif_sntp_init(&sntp_cfg);
            s_sntp_initialized = true;
            ESP_LOGI(TAG, "SNTP fallback client initialized");
        }

        xEventGroupClearBits(s_wifi_event_group, WIFI_FAIL_BIT);
        xEventGroupSetBits(s_wifi_event_group, WIFI_CONNECTED_BIT);
        if (s_reconn_events) {
            xEventGroupSetBits(s_reconn_events, RECONN_EVT_GOT_IP);
        }
    }
}

esp_err_t wifi_manager_init(void)
{
    s_wifi_event_group = xEventGroupCreate();
    s_reconn_events = xEventGroupCreate();
    ESP_ERROR_CHECK((s_wifi_event_group && s_reconn_events) ? ESP_OK : ESP_ERR_NO_MEM);

    ESP_ERROR_CHECK(esp_netif_init());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));

    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        WIFI_EVENT, ESP_EVENT_ANY_ID, &event_handler, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        IP_EVENT, IP_EVENT_STA_GOT_IP, &event_handler, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        IP_EVENT, IP_EVENT_STA_LOST_IP, &event_handler, NULL, NULL));

    BaseType_t ok = xTaskCreatePinnedToCore(
        wifi_reconnect_task, "wifi_reconn", WIFI_RECONN_TASK_STACK,
        NULL, WIFI_RECONN_TASK_PRIO, &s_reconn_task, 0);
    ESP_ERROR_CHECK(ok == pdPASS ? ESP_OK : ESP_FAIL);

    ESP_LOGI(TAG, "WiFi manager initialized");
    return ESP_OK;
}

esp_err_t wifi_manager_start(void)
{
    wifi_config_t wifi_cfg = {
        .sta = {
            .scan_method = WIFI_ALL_CHANNEL_SCAN,
            .sort_method = WIFI_CONNECT_AP_BY_SIGNAL,
            .threshold.authmode = WIFI_AUTH_WPA_PSK,
            .pmf_cfg = {
                .capable = true,
                .required = false,
            },
        },
    };
    bool found = false;

    /* 1. Prioritize NVS runtime credentials (e.g. provisioned via BLE or CLI) */
    nvs_handle_t nvs;
    if (nvs_open(MIMI_NVS_WIFI, NVS_READONLY, &nvs) == ESP_OK) {
        size_t len = sizeof(wifi_cfg.sta.ssid);
        if (nvs_get_str(nvs, MIMI_NVS_KEY_SSID, (char *)wifi_cfg.sta.ssid, &len) == ESP_OK && wifi_cfg.sta.ssid[0] != '\0') {
            len = sizeof(wifi_cfg.sta.password);
            nvs_get_str(nvs, MIMI_NVS_KEY_PASS, (char *)wifi_cfg.sta.password, &len);
            found = true;
            ESP_LOGI(TAG, "Loaded WiFi credentials from NVS");
        }
        nvs_close(nvs);
    }

    if (!found) {
        ESP_LOGW(TAG, "No WiFi credentials. Use BLE provisioning or CLI: wifi_set <SSID> <PASS>");
        return ESP_ERR_NOT_FOUND;
    }

    s_reconnect_enabled = true;
    s_retry_count = 0;
    s_lost_banner_shown = false;
    s_sta_cfg = wifi_cfg;
    xEventGroupClearBits(s_wifi_event_group, WIFI_CONNECTED_BIT | WIFI_FAIL_BIT);
    ESP_LOGI(TAG, "Connecting to SSID: '%s' (pass_len=%d)",
             wifi_cfg.sta.ssid, (int)strlen((char *)wifi_cfg.sta.password));

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);

    return ESP_OK;
}

esp_err_t wifi_manager_wait_connected(uint32_t timeout_ms)
{
    TickType_t ticks = (timeout_ms == UINT32_MAX) ? portMAX_DELAY : pdMS_TO_TICKS(timeout_ms);
    EventBits_t bits = xEventGroupWaitBits(
        s_wifi_event_group, WIFI_CONNECTED_BIT | WIFI_FAIL_BIT,
        pdFALSE, pdFALSE, ticks);

    if (bits & WIFI_CONNECTED_BIT) {
        return ESP_OK;
    }
    return ESP_ERR_TIMEOUT;
}

bool wifi_manager_is_connected(void)
{
    return s_connected;
}

const char *wifi_manager_get_ip(void)
{
    return s_ip_str;
}

esp_err_t wifi_manager_set_credentials(const char *ssid, const char *password)
{
    nvs_handle_t nvs;
    ESP_ERROR_CHECK(nvs_open(MIMI_NVS_WIFI, NVS_READWRITE, &nvs));
    ESP_ERROR_CHECK(nvs_set_str(nvs, MIMI_NVS_KEY_SSID, ssid));
    ESP_ERROR_CHECK(nvs_set_str(nvs, MIMI_NVS_KEY_PASS, password));
    ESP_ERROR_CHECK(nvs_commit(nvs));
    nvs_close(nvs);
    ESP_LOGI(TAG, "WiFi credentials saved for SSID: %s", ssid);
    return ESP_OK;
}

esp_err_t wifi_manager_clear_credentials(void)
{
    nvs_handle_t nvs;
    if (nvs_open(MIMI_NVS_WIFI, NVS_READWRITE, &nvs) == ESP_OK) {
        nvs_erase_key(nvs, MIMI_NVS_KEY_SSID);
        nvs_erase_key(nvs, MIMI_NVS_KEY_PASS);
        nvs_commit(nvs);
        nvs_close(nvs);
        ESP_LOGI(TAG, "WiFi credentials cleared from NVS");
    }
    s_runtime_connected = false;
    memset(&s_sta_cfg, 0, sizeof(s_sta_cfg));
    return ESP_OK;
}

EventGroupHandle_t wifi_manager_get_event_group(void)
{
    return s_wifi_event_group;
}

void wifi_manager_scan_and_print(void)
{
    wifi_scan_config_t scan_cfg = {
        .ssid = NULL,
        .bssid = NULL,
        .channel = 0,
        .show_hidden = true,
    };

    ESP_LOGI(TAG, "Scanning nearby APs...");

    /* Pause auto-reconnect while blocking scan runs */
    bool prev_reconnect = s_reconnect_enabled;
    wifi_manager_set_reconnect_enabled(false);
    esp_wifi_disconnect();
    vTaskDelay(pdMS_TO_TICKS(200));

    esp_err_t err = esp_wifi_scan_start(&scan_cfg, true /* block */);
    if (err == ESP_ERR_WIFI_STATE) {
        /* Try a quick stop/start cycle and scan again */
        esp_wifi_stop();
        vTaskDelay(pdMS_TO_TICKS(200));
        esp_wifi_start();
        vTaskDelay(pdMS_TO_TICKS(200));
        err = esp_wifi_scan_start(&scan_cfg, true /* block */);
    }
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Scan failed: %s", esp_err_to_name(err));
        s_reconnect_enabled = prev_reconnect;
        if (prev_reconnect && s_reconn_events) xEventGroupSetBits(s_reconn_events, RECONN_EVT_LOST);
        return;
    }

    uint16_t ap_count = 0;
    esp_wifi_scan_get_ap_num(&ap_count);
    if (ap_count == 0) {
        ESP_LOGW(TAG, "No APs found");
        s_reconnect_enabled = prev_reconnect;
        if (prev_reconnect && s_reconn_events) xEventGroupSetBits(s_reconn_events, RECONN_EVT_LOST);
        return;
    }

    wifi_ap_record_t *ap_list = calloc(ap_count, sizeof(wifi_ap_record_t));
    if (!ap_list) {
        ESP_LOGE(TAG, "Out of memory for AP list");
        s_reconnect_enabled = prev_reconnect;
        if (prev_reconnect && s_reconn_events) xEventGroupSetBits(s_reconn_events, RECONN_EVT_LOST);
        return;
    }

    uint16_t ap_max = ap_count;
    if (esp_wifi_scan_get_ap_records(&ap_max, ap_list) != ESP_OK) {
        ESP_LOGE(TAG, "Failed to get AP records");
        free(ap_list);
        s_reconnect_enabled = prev_reconnect;
        if (prev_reconnect && s_reconn_events) xEventGroupSetBits(s_reconn_events, RECONN_EVT_LOST);
        return;
    }

    ESP_LOGI(TAG, "Found %u APs:", ap_max);
    for (uint16_t i = 0; i < ap_max; i++) {
        const wifi_ap_record_t *ap = &ap_list[i];
        ESP_LOGI(TAG, "  [%u] SSID=%s RSSI=%d CH=%d Auth=%d",
                 i + 1, (const char *)ap->ssid, ap->rssi, ap->primary, ap->authmode);
    }

    free(ap_list);
    s_reconnect_enabled = prev_reconnect;
    if (prev_reconnect && s_reconn_events) {
        xEventGroupSetBits(s_reconn_events, RECONN_EVT_LOST);
    }
}

bool wifi_manager_has_credentials(void)
{
    /* Check NVS (BLE/CLI provisioning) */
    nvs_handle_t nvs;
    if (nvs_open(MIMI_NVS_WIFI, NVS_READONLY, &nvs) == ESP_OK) {
        char ssid[33] = {0};
        size_t len = sizeof(ssid);
        esp_err_t err = nvs_get_str(nvs, MIMI_NVS_KEY_SSID, ssid, &len);
        nvs_close(nvs);
        if (err == ESP_OK && ssid[0] != '\0') return true;
    }

    return false;
}

esp_err_t wifi_manager_stop(void)
{
    s_reconnect_enabled = false;
    if (s_reconn_events) {
        xEventGroupSetBits(s_reconn_events, RECONN_EVT_STOP);
    }
    esp_wifi_disconnect();
    esp_wifi_stop();
    s_connected = false;
    s_lost_banner_shown = false;
    s_retry_count = 0;
    strlcpy(s_ip_str, "0.0.0.0", sizeof(s_ip_str));
    xEventGroupClearBits(s_wifi_event_group, WIFI_CONNECTED_BIT | WIFI_FAIL_BIT);
    ESP_LOGI(TAG, "WiFi stopped");
    return ESP_OK;
}

void wifi_manager_set_reconnect_enabled(bool enabled)
{
    s_reconnect_enabled = enabled;
    if (!enabled) {
        s_retry_count = 0;
        if (s_reconn_events) {
            xEventGroupSetBits(s_reconn_events, RECONN_EVT_STOP);
        }
    }
}

void wifi_manager_trigger_ble_prov(void)
{
    s_ble_prov_requested = true;
    display_status_set("WiFi Setup (BLE)", "Starting BLE...");
    ESP_LOGW(TAG, "Stopping Wi-Fi and rebooting into BLE onboarding mode...");
    wifi_manager_stop();
    vTaskDelay(pdMS_TO_TICKS(500));
    esp_restart();
}

bool wifi_manager_is_ble_prov_requested(void)
{
    bool req = s_ble_prov_requested;
    s_ble_prov_requested = false;
    return req;
}

void wifi_manager_on_server_clock_synced(void)
{
    s_server_clock_synced = true;
    if (s_sntp_initialized) {
        s_sntp_initialized = false;
        esp_netif_sntp_deinit();
        ESP_LOGI(TAG, "SNTP fallback stopped (authoritative server clock synced)");
    }
}
