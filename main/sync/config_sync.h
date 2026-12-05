#pragma once

#include "esp_err.h"

#include <stdbool.h>

/**
 * Configuration sync — device pulls the web dashboard's config.
 *
 * A background task fetches GET /api/config from the backend every
 * MIMI_CONFIG_SYNC_INTERVAL_S (also once shortly after boot) and applies
 * only sections whose version increased since the last sync:
 *
 *   - USER.md   -> MIMI_USER_FILE
 *   - SOUL.md   -> MIMI_SOUL_FILE
 *   - MEMORY.md -> MIMI_MEMORY_FILE
 *   - jobs      -> ignored; schedules are backend-owned and never stored here
 *   - device    -> timezone via setenv("TZ") + tzset(), sync interval
 *
 * Last-applied versions live in MIMI_SYNC_STATE_FILE on SPIFFS.
 * Transport: plain HTTP + Bearer MIMI_BACKEND_API_KEY (LAN scope).
 */

/**
 * Load the last-applied version state from SPIFFS.
 * Call once during init, before start.
 */
esp_err_t config_sync_init(void);

/* Config sections, used with config_sync_applied_version(). Keep in sync with
 * SEC_NAMES[] in config_sync.c — the .c asserts the same order. */
typedef enum {
    CONFIG_SYNC_SEC_USER = 0,
    CONFIG_SYNC_SEC_SOUL,
    CONFIG_SYNC_SEC_MEMORY,
    CONFIG_SYNC_SEC_JOBS,
    CONFIG_SYNC_SEC_DEVICE,
    CONFIG_SYNC_SEC_SKILLS,
    CONFIG_SYNC_SEC_COUNT,
} config_sync_section_t;

/**
 * Version of a config section the device has actually applied.
 * Used in the cloud-link hello frame so the backend can tell whether the
 * device is behind (e.g. settings edited while it was offline).
 */
uint32_t config_sync_applied_version(int sec);

/**
 * Synchronous first pull, used right after WiFi comes up and before the
 * agent/channels start serving requests. Applies whatever the dashboard
 * changed while the device was offline.
 *
 * @param timeout_ms  Budget for the LAN fallback retry (the HTTP calls inside
 *                    one attempt are bounded by their own timeouts).
 * @return true when the config bundle was fetched.
 */
bool config_sync_first_sync(uint32_t timeout_ms);

/**
 * Create the background sync task. Safe to call before WiFi is up —
 * the task waits for a connection itself.
 */

/**
 * Trigger an immediate config sync cycle.
 */
void config_sync_trigger(void);

/**
 * Compatibility no-op: schedules are backend-owned, so the device has no
 * on-device job list to report.
 */
esp_err_t config_sync_push_report(void);

esp_err_t config_sync_start(void);
