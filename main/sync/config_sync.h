#pragma once

#include "esp_err.h"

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
