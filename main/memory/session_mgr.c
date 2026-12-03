#include "session_mgr.h"
#include "bus/message_bus.h"
#include "mimi_config.h"

#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <stdlib.h>
#include <dirent.h>
#include <time.h>
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "cJSON.h"

static const char *TAG = "session";
static SemaphoreHandle_t s_session_mutex = NULL;

static void session_lock(void)
{
    if (s_session_mutex) {
        xSemaphoreTake(s_session_mutex, portMAX_DELAY);
    }
}

static void session_unlock(void)
{
    if (s_session_mutex) {
        xSemaphoreGive(s_session_mutex);
    }
}

const char *session_resolve_id(const char *channel, const char *chat_id)
{
    if (channel && (
        strcmp(channel, MIMI_CHAN_TELEGRAM) == 0 ||
        strcmp(channel, MIMI_CHAN_CLOUD) == 0 ||
        strcmp(channel, MIMI_CHAN_WEBSOCKET) == 0 ||
        strcmp(channel, MIMI_CHAN_CLI) == 0)) {
        return MIMI_UNIFIED_SESSION_ID;
    }

    if (channel && strcmp(channel, MIMI_CHAN_SYSTEM) == 0 && chat_id && (
        strcmp(chat_id, "voice") == 0 ||
        strcmp(chat_id, "camera") == 0)) {
        return MIMI_UNIFIED_SESSION_ID;
    }

    if (chat_id && chat_id[0] != '\0') {
        return chat_id;
    }
    return MIMI_UNIFIED_SESSION_ID;
}

static void session_path(const char *chat_id, char *buf, size_t size)
{
    const char *id = (chat_id && chat_id[0]) ? chat_id : MIMI_UNIFIED_SESSION_ID;
    snprintf(buf, size, "%s/tg_%s.jsonl", MIMI_SPIFFS_SESSION_DIR, id);
}

esp_err_t session_mgr_init(void)
{
    if (!s_session_mutex) {
        s_session_mutex = xSemaphoreCreateMutex();
    }
    ESP_LOGI(TAG, "Session manager initialized at %s (unified=%s)",
             MIMI_SPIFFS_SESSION_DIR, MIMI_UNIFIED_SESSION_ID);
    return ESP_OK;
}

esp_err_t session_append(const char *chat_id, const char *role, const char *content)
{
    char path[64];
    session_path(chat_id, path, sizeof(path));

    cJSON *obj = cJSON_CreateObject();
    if (!obj) return ESP_ERR_NO_MEM;
    cJSON_AddStringToObject(obj, "role", role ? role : "user");
    cJSON_AddStringToObject(obj, "content", content ? content : "");
    cJSON_AddNumberToObject(obj, "ts", (double)time(NULL));

    char *line = cJSON_PrintUnformatted(obj);
    cJSON_Delete(obj);
    if (!line) return ESP_ERR_NO_MEM;

    session_lock();
    FILE *f = fopen(path, "a");
    if (!f) {
        session_unlock();
        free(line);
        ESP_LOGE(TAG, "Cannot open session file %s", path);
        return ESP_FAIL;
    }

    fprintf(f, "%s\n", line);
    fclose(f);
    session_unlock();

    free(line);
    return ESP_OK;
}

static bool read_tail(FILE *file, char *buf, size_t size)
{
    if (fseek(file, 0, SEEK_END) != 0) return false;
    long end = ftell(file);
    if (end < 0) return false;
    size_t n = (size_t)end < size ? (size_t)end : size - 1;
    long start = end - (long)n;
    if (fseek(file, start ? start - 1 : 0, SEEK_SET) != 0) return false;
    bool partial = start && fgetc(file) != '\n';
    if (fread(buf, 1, n, file) != n) return false;
    buf[n] = '\0';
    if (partial) {
        char *next = strchr(buf, '\n');
        if (next) memmove(buf, next + 1, strlen(next + 1) + 1);
        else buf[0] = '\0';
    }
    return true;
}

esp_err_t session_read_tail(const char *chat_id, char *buf, size_t size)
{
    if (!buf || size < 2) return ESP_ERR_INVALID_ARG;
    buf[0] = '\0';
    char path[64];
    session_path(chat_id, path, sizeof(path));
    session_lock();
    FILE *f = fopen(path, "r");
    if (!f) {
        esp_err_t err = errno == ENOENT ? ESP_OK : ESP_FAIL;
        session_unlock();
        return err;
    }
    bool ok = read_tail(f, buf, size);
    fclose(f);
    session_unlock();
    if (!ok) buf[0] = '\0';
    return ok ? ESP_OK : ESP_FAIL;
}

esp_err_t session_get_history_json(const char *chat_id, char *buf, size_t size, int max_msgs)
{
    char path[64];
    session_path(chat_id, path, sizeof(path));

    session_lock();
    FILE *f = fopen(path, "r");
    if (!f) {
        session_unlock();
        /* No history yet */
        snprintf(buf, size, "[]");
        return ESP_OK;
    }

    /* Read all lines into a ring buffer of cJSON objects */
    if (max_msgs <= 0 || max_msgs > MIMI_SESSION_MAX_MSGS) {
        max_msgs = MIMI_SESSION_MAX_MSGS;
    }
    cJSON *messages[MIMI_SESSION_MAX_MSGS];
    int count = 0;
    int write_idx = 0;

    char line[2048];
    while (fgets(line, sizeof(line), f)) {
        /* Strip newline */
        size_t len = strlen(line);
        if (len > 0 && line[len - 1] == '\n') line[len - 1] = '\0';
        if (line[0] == '\0') continue;

        cJSON *obj = cJSON_Parse(line);
        if (!obj) continue;

        /* Ring buffer: overwrite oldest if full */
        if (count >= max_msgs) {
            cJSON_Delete(messages[write_idx]);
        }
        messages[write_idx] = obj;
        write_idx = (write_idx + 1) % max_msgs;
        if (count < max_msgs) count++;
    }
    fclose(f);
    session_unlock();

    /* Build JSON array with only role + content */
    cJSON *arr = cJSON_CreateArray();
    int start = (count < max_msgs) ? 0 : write_idx;
    for (int i = 0; i < count; i++) {
        int idx = (start + i) % max_msgs;
        cJSON *src = messages[idx];

        cJSON *entry = cJSON_CreateObject();
        cJSON *role = cJSON_GetObjectItem(src, "role");
        cJSON *content = cJSON_GetObjectItem(src, "content");
        if (role && content) {
            cJSON_AddStringToObject(entry, "role", role->valuestring);
            cJSON_AddStringToObject(entry, "content", content->valuestring);
        }
        cJSON_AddItemToArray(arr, entry);
    }

    /* Cleanup ring buffer */
    int cleanup_start = (count < max_msgs) ? 0 : write_idx;
    for (int i = 0; i < count; i++) {
        int idx = (cleanup_start + i) % max_msgs;
        cJSON_Delete(messages[idx]);
    }

    char *json_str = cJSON_PrintUnformatted(arr);
    cJSON_Delete(arr);

    if (json_str) {
        strncpy(buf, json_str, size - 1);
        buf[size - 1] = '\0';
        free(json_str);
    } else {
        snprintf(buf, size, "[]");
    }

    return ESP_OK;
}

esp_err_t session_clear(const char *chat_id)
{
    char path[64];
    session_path(chat_id, path, sizeof(path));

    session_lock();
    int rc = remove(path);
    session_unlock();

    if (rc == 0) {
        ESP_LOGI(TAG, "Session %s cleared", chat_id ? chat_id : MIMI_UNIFIED_SESSION_ID);
        return ESP_OK;
    }
    return ESP_ERR_NOT_FOUND;
}

void session_list(void)
{
    DIR *dir = opendir(MIMI_SPIFFS_SESSION_DIR);
    if (!dir) {
        /* SPIFFS is flat, so list all files matching pattern */
        dir = opendir(MIMI_SPIFFS_BASE);
        if (!dir) {
            ESP_LOGW(TAG, "Cannot open SPIFFS directory");
            return;
        }
    }

    struct dirent *entry;
    int count = 0;
    while ((entry = readdir(dir)) != NULL) {
        if (strstr(entry->d_name, "tg_") && strstr(entry->d_name, ".jsonl")) {
            ESP_LOGI(TAG, "  Session: %s", entry->d_name);
            count++;
        }
    }
    closedir(dir);

    if (count == 0) {
        ESP_LOGI(TAG, "  No sessions found");
    }
}
