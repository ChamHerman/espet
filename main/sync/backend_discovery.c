#include "backend_discovery.h"

#include <ctype.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mdns.h"

#include "mimi_config.h"
#include "display/display_status.h"
#include "nvs_flash.h"
#include "nvs.h"

#define BACKEND_MDNS_SERVICE "_espet"
#define BACKEND_MDNS_PROTO   "_tcp"
#define LOOKUP_TIMEOUT_MS    3000
#define RETRY_DELAY_MS       5000
#define MAX_ATTEMPTS         6
#define MAX_MDNS_RESULTS     8

static const char *TAG = "discovery";

static char s_base_url[96];
static char s_nvs_url[96];
static volatile bool s_task_running;
static portMUX_TYPE s_url_lock = portMUX_INITIALIZER_UNLOCKED;

static bool has_saved_url(void)
{
    portENTER_CRITICAL(&s_url_lock);
    bool saved = s_nvs_url[0] != '\0';
    portEXIT_CRITICAL(&s_url_lock);
    return saved;
}

bool backend_discovery_is_loopback_url(const char *url)
{
    if (!url || url[0] == '\0') return false;
    const char *host = url;
    if (strncasecmp(host, "http://", 7) == 0) {
        host += 7;
    } else if (strncasecmp(host, "https://", 8) == 0) {
        host += 8;
    }

    char hbuf[64] = {0};
    size_t i = 0;
    if (host[0] == '[') {
        host++;
        while (host[i] && host[i] != ']' && i < sizeof(hbuf) - 1) {
            hbuf[i] = (char)tolower((unsigned char)host[i]);
            i++;
        }
    } else {
        while (host[i] && host[i] != ':' && host[i] != '/' && i < sizeof(hbuf) - 1) {
            hbuf[i] = (char)tolower((unsigned char)host[i]);
            i++;
        }
    }
    hbuf[i] = '\0';

    if (strcmp(hbuf, "localhost") == 0 || strcmp(hbuf, "::1") == 0 ||
        strcmp(hbuf, "0.0.0.0") == 0 || strncmp(hbuf, "127.", 4) == 0) {
        return true;
    }
    size_t hlen = strlen(hbuf);
    if (hlen > 10 && strcmp(hbuf + hlen - 10, ".localhost") == 0) {
        return true;
    }
    return false;
}

static bool get_nvs_backend_url(char *out, size_t out_sz)
{
    if (!out || out_sz == 0) return false;
    nvs_handle_t nvs;
    if (nvs_open(MIMI_NVS_BACKEND, NVS_READONLY, &nvs) == ESP_OK) {
        size_t len = out_sz;
        esp_err_t err = nvs_get_str(nvs, MIMI_NVS_KEY_BACKEND_URL, out, &len);
        nvs_close(nvs);
        if (err == ESP_OK && out[0] != '\0') {
            return true;
        }
    }
    return false;
}

void backend_discovery_init(void)
{
    /* Safe to call from app_main (main task stack in DRAM).
     * Reads NVS once and primes in-memory caches so tasks running with
     * stacks in PSRAM never invoke SPI flash / NVS. */
    if (get_nvs_backend_url(s_nvs_url, sizeof(s_nvs_url))) {
        if (backend_discovery_is_loopback_url(s_nvs_url)) {
            ESP_LOGW(TAG, "Ignoring invalid loopback NVS backend URL '%s' (clearing NVS)", s_nvs_url);
            s_nvs_url[0] = '\0';
            nvs_handle_t nvs;
            if (nvs_open(MIMI_NVS_BACKEND, NVS_READWRITE, &nvs) == ESP_OK) {
                nvs_erase_key(nvs, MIMI_NVS_KEY_BACKEND_URL);
                nvs_commit(nvs);
                nvs_close(nvs);
            }
            return;
        }
        strlcpy(s_base_url, s_nvs_url, sizeof(s_base_url));
        ESP_LOGI(TAG, "Backend discovery primed from NVS: %s", s_nvs_url);
    }
}

void backend_discovery_set_url(const char *url)
{
    portENTER_CRITICAL(&s_url_lock);
    if (url && url[0] != '\0') {
        strlcpy(s_nvs_url, url, sizeof(s_nvs_url));
        strlcpy(s_base_url, url, sizeof(s_base_url));
    } else {
        s_nvs_url[0] = '\0';
        s_base_url[0] = '\0';
    }
    portEXIT_CRITICAL(&s_url_lock);
}

/* Call with s_url_lock held. */
static const char *active_url(void)
{
    return s_base_url[0] != '\0' ? s_base_url : MIMI_BACKEND_URL;
}

void backend_discovery_base_url(char *out, size_t out_sz)
{
    if (!out || out_sz == 0) return;
    /* PURE IN-MEMORY: Never call NVS here because callers like camera_stream_task
     * or agent_loop_task have stacks in PSRAM. SPI flash access disables cache
     * which triggers esp_task_stack_is_sane_cache_disabled() panic. */
    portENTER_CRITICAL(&s_url_lock);
    strlcpy(out, active_url(), out_sz);
    portEXIT_CRITICAL(&s_url_lock);
}

static bool resolve_once(char *out, size_t out_sz, const char *skip_url,
                         bool (*verify)(const char *))
{
    mdns_result_t *results = NULL;
    esp_err_t err = mdns_query_ptr(BACKEND_MDNS_SERVICE, BACKEND_MDNS_PROTO,
                                   LOOKUP_TIMEOUT_MS, MAX_MDNS_RESULTS, &results);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "mDNS query failed: %s", esp_err_to_name(err));
        return false;
    }

    int count = 0;
    /* An HTTP URL with an IPv4 address and port fits in 32 bytes. */
    char candidates[MAX_MDNS_RESULTS][32];
    size_t candidate_count = 0;
    size_t preferred = MAX_MDNS_RESULTS;

    for (mdns_result_t *r = results; r && candidate_count < MAX_MDNS_RESULTS; r = r->next, count++) {
        ESP_LOGI(TAG, "mDNS result: %s port=%u", r->instance_name ? r->instance_name : "?",
                 (unsigned)r->port);

        char candidate_url[32] = {0};
        char candidate_ip[16] = {0};

        for (mdns_ip_addr_t *a = r->addr; a; a = a->next) {
            if (a->addr.type != ESP_IPADDR_TYPE_V4) continue;
            esp_ip4addr_ntoa(&a->addr.u_addr.ip4, candidate_ip, sizeof(candidate_ip));
            snprintf(candidate_url, sizeof(candidate_url), "http://%s:%u",
                     candidate_ip, (unsigned)r->port);
            break;
        }

        /* If no IP in PTR record, resolve hostname or instance name via mdns_query_a */
        if (candidate_url[0] == '\0') {
            const char *names[2] = { r->hostname, r->instance_name };
            for (int c = 0; c < 2; c++) {
                const char *h = names[c];
                if (!h || !h[0]) continue;
                char clean_host[64];
                strlcpy(clean_host, h, sizeof(clean_host));
                char *dot = strstr(clean_host, ".local");
                if (dot) *dot = '\0';
                esp_ip4_addr_t addr;
                if (mdns_query_a(clean_host, LOOKUP_TIMEOUT_MS, &addr) == ESP_OK) {
                    esp_ip4addr_ntoa(&addr, candidate_ip, sizeof(candidate_ip));
                    snprintf(candidate_url, sizeof(candidate_url), "http://%s:%u",
                             candidate_ip, (unsigned)r->port);
                    break;
                }
            }
        }

        if (candidate_url[0] == '\0' || r->port == 0 ||
            backend_discovery_is_loopback_url(candidate_url) ||
            (skip_url && strcmp(candidate_url, skip_url) == 0)) {
            continue;
        }

        strlcpy(candidates[candidate_count], candidate_url, sizeof(candidates[0]));
#ifdef BACKEND_IP
        if (preferred == MAX_MDNS_RESULTS && strcmp(candidate_ip, BACKEND_IP) == 0) {
            preferred = candidate_count;
        }
#endif
        candidate_count++;
        if (!verify && preferred < candidate_count) {
            break;
        }
    }
    mdns_query_results_free(results);

    if (preferred < candidate_count && (!verify || verify(candidates[preferred]))) {
        strlcpy(out, candidates[preferred], out_sz);
        return true;
    }
    for (size_t i = 0; i < candidate_count; i++) {
        if (i != preferred && (!verify || verify(candidates[i]))) {
            strlcpy(out, candidates[i], out_sz);
            return true;
        }
    }

    ESP_LOGW(TAG, "mDNS query ok but %d result(s), none usable", count);
    return false;
}

static bool ensure_mdns(void)
{
    static bool ready;
    if (!ready) {
        esp_err_t err = mdns_init();
        if (err != ESP_OK) {
            ESP_LOGW(TAG, "mDNS init failed: %s", esp_err_to_name(err));
            return false;
        }
        ready = true;
    }
    return true;
}

bool backend_discovery_try_lan_fallback(const char *failed_url, bool (*verify)(const char *))
{
    if (!verify) return false;
    char url[96];

    if (!ensure_mdns() || !resolve_once(url, sizeof(url), failed_url, verify)) {
        return false;
    }

    portENTER_CRITICAL(&s_url_lock);
    /* A URL change made during the lookup takes precedence. */
    bool failed_url_is_active = strcmp(active_url(), failed_url) == 0;
    if (failed_url_is_active) {
        strlcpy(s_base_url, url, sizeof(s_base_url));
    }
    portEXIT_CRITICAL(&s_url_lock);

    if (failed_url_is_active) {
        ESP_LOGI(TAG, "Using verified LAN backend for this boot: %s", url);
    }
    return failed_url_is_active;
}

static void discovery_task(void *arg)
{
    char url[96];
    /* Let boot-time allocations settle before querying mDNS. */
    vTaskDelay(pdMS_TO_TICKS(3000));
    for (int attempt = 1; attempt <= MAX_ATTEMPTS && !has_saved_url(); attempt++) {
        if (resolve_once(url, sizeof(url), NULL, NULL)) {
            portENTER_CRITICAL(&s_url_lock);
            bool automatic = s_nvs_url[0] == '\0';
            if (automatic) {
                strlcpy(s_base_url, url, sizeof(s_base_url));
            }
            portEXIT_CRITICAL(&s_url_lock);
            if (automatic) {
                ESP_LOGI(TAG, "Backend discovered via mDNS: %s", url);
            }
            break;
        }
        ESP_LOGW(TAG, "Backend not found via mDNS (attempt %d/%d)", attempt, MAX_ATTEMPTS);
        vTaskDelay(pdMS_TO_TICKS(RETRY_DELAY_MS));
    }
    portENTER_CRITICAL(&s_url_lock);
    bool using_default = s_base_url[0] == '\0';
    portEXIT_CRITICAL(&s_url_lock);
    if (using_default) {
        ESP_LOGI(TAG, "Backend discovery using compiled-in fallback: %s", MIMI_BACKEND_URL);
    }
    s_task_running = false;
    vTaskDelete(NULL);
}

void backend_discovery_start(void)
{
    if (s_task_running || has_saved_url() || !ensure_mdns()) return;
    s_task_running = true;
    if (xTaskCreatePinnedToCore(discovery_task, "backend_disc", 4096, NULL,
                                tskIDLE_PRIORITY + 2, NULL, 0) != pdPASS) {
        s_task_running = false;
        ESP_LOGW(TAG, "Failed to spawn discovery task");
    }
}

void backend_discovery_invalidate(void)
{
    portENTER_CRITICAL(&s_url_lock);
    if (s_nvs_url[0] != '\0') {
        /* Keep the manual or verified LAN target for this boot. */
        portEXIT_CRITICAL(&s_url_lock);
        return;
    }
    bool had_url = s_base_url[0] != '\0';
    s_base_url[0] = '\0';
    portEXIT_CRITICAL(&s_url_lock);

    if (had_url) {
        ESP_LOGW(TAG, "cached backend URL dropped — re-discovering");
    }
    backend_discovery_start();   /* no-op if a pass is still running */
}
