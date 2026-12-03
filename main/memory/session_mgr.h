#pragma once

#include "esp_err.h"
#include <stddef.h>

/* Canonical unified session key shared across interactive owner channels
 * (Telegram, Voice, Camera+Voice, Backend Web Chat, WebSocket, Serial CLI). */
#define MIMI_UNIFIED_SESSION_ID "main"

/**
 * Initialize session manager.
 */
esp_err_t session_mgr_init(void);

/**
 * Resolve the canonical session identifier for a (channel, chat_id) pair.
 * Interactive user surfaces map to MIMI_UNIFIED_SESSION_ID ("main") so
 * cross-channel context (e.g. Voice -> Telegram follow-ups) is continuous.
 * Background channels ("cron", "heartbeat") remain isolated.
 */
const char *session_resolve_id(const char *channel, const char *chat_id);

/**
 * Append a message to a session file (JSONL format).
 * @param chat_id   Session identifier (e.g., "12345")
 * @param role      "user" or "assistant"
 * @param content   Message text
 */
esp_err_t session_append(const char *chat_id, const char *role, const char *content);

/**
 * Load session history as a JSON array string suitable for LLM messages.
 * Returns the last max_msgs messages as:
 * [{"role":"user","content":"..."},{"role":"assistant","content":"..."},...]
 *
 * @param chat_id   Session identifier
 * @param buf       Output buffer (caller allocates)
 * @param size      Buffer size
 * @param max_msgs  Maximum number of messages to return
 */
esp_err_t session_get_history_json(const char *chat_id, char *buf, size_t size, int max_msgs);

/* Copy at most size-1 trailing JSONL bytes, starting at a record boundary. */
esp_err_t session_read_tail(const char *chat_id, char *buf, size_t size);

/**
 * Clear a session (delete the file).
 */
esp_err_t session_clear(const char *chat_id);

/**
 * List all session files (prints to log).
 */
void session_list(void);
