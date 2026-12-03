#include "tools/tool_cron.h"
#include "cron/cron_service.h"
#include "bus/message_bus.h"
#include "channels/cloud_link/cloud_link.h"
#include "sync/config_sync.h"

#include <string.h>
#include <time.h>
#include "esp_log.h"
#include "cJSON.h"

static const char *TAG = "tool_cron";

static bool json_get_int64(const cJSON *obj, const char *key, int64_t *out)
{
    const cJSON *item = cJSON_GetObjectItem(obj, key);
    if (!item) return false;
    if (cJSON_IsNumber(item)) {
        *out = (int64_t)item->valuedouble;
        return true;
    }
    if (cJSON_IsString(item) && item->valuestring && item->valuestring[0]) {
        char *end = NULL;
        long long v = strtoll(item->valuestring, &end, 10);
        if (end && end != item->valuestring) {
            *out = (int64_t)v;
            return true;
        }
    }
    return false;
}

static const char *resolve_cron_job_id(const char *job_id, const char *name)
{
    const cron_job_t *jobs = NULL;
    int count = 0;
    cron_list_jobs(&jobs, &count);

    if (job_id && job_id[0]) {
        for (int i = 0; i < count; i++) {
            if (strcmp(jobs[i].id, job_id) == 0) {
                return jobs[i].id;
            }
        }
    }
    if (name && name[0]) {
        for (int i = 0; i < count; i++) {
            if (strcasecmp(jobs[i].name, name) == 0) {
                return jobs[i].id;
            }
        }
    }
    return NULL;
}

/* ── cron_add ─────────────────────────────────────────────────── */

esp_err_t tool_cron_add_execute(const char *input_json, char *output, size_t output_size)
{
    cJSON *root = cJSON_Parse(input_json);
    if (!root) {
        snprintf(output, output_size, "Error: invalid JSON input");
        return ESP_ERR_INVALID_ARG;
    }

    const char *name = cJSON_GetStringValue(cJSON_GetObjectItem(root, "name"));
    const char *schedule_type = cJSON_GetStringValue(cJSON_GetObjectItem(root, "schedule_type"));
    if (!schedule_type) {
        schedule_type = cJSON_GetStringValue(cJSON_GetObjectItem(root, "kind"));
    }
    const char *message = cJSON_GetStringValue(cJSON_GetObjectItem(root, "message"));
    if (!message) {
        message = cJSON_GetStringValue(cJSON_GetObjectItem(root, "prompt"));
    }
    if (!message && name) {
        message = name;
    }
    if (!name && message) {
        name = message;
    }

    if (!name || !schedule_type || !message || strlen(message) == 0) {
        snprintf(output, output_size, "Error: missing required fields (name, schedule_type, message)");
        cJSON_Delete(root);
        return ESP_ERR_INVALID_ARG;
    }

    cron_job_t job;
    memset(&job, 0, sizeof(job));
    strncpy(job.name, name, sizeof(job.name) - 1);
    strncpy(job.message, message, sizeof(job.message) - 1);

    /* Optional channel and chat_id */
    const char *channel = cJSON_GetStringValue(cJSON_GetObjectItem(root, "channel"));
    const char *chat_id = cJSON_GetStringValue(cJSON_GetObjectItem(root, "chat_id"));
    if (channel) strncpy(job.channel, channel, sizeof(job.channel) - 1);
    if (chat_id) strncpy(job.chat_id, chat_id, sizeof(job.chat_id) - 1);

    if (strcmp(job.channel, MIMI_CHAN_TELEGRAM) == 0 &&
        (job.chat_id[0] == '\0' || strcmp(job.chat_id, "cron") == 0)) {
        snprintf(output, output_size,
                 "Error: cron_add with channel='telegram' requires a valid chat_id");
        cJSON_Delete(root);
        return ESP_ERR_INVALID_ARG;
    }

    if (strcmp(schedule_type, "every") == 0 ||
        strcmp(schedule_type, "recurring") == 0 ||
        strcmp(schedule_type, "repeat") == 0) {
        job.kind = CRON_KIND_EVERY;
        int64_t interval_val = 0;
        if (!json_get_int64(root, "interval_s", &interval_val) &&
            !json_get_int64(root, "interval", &interval_val)) {
            int64_t mins = 0;
            if (json_get_int64(root, "interval_minutes", &mins) && mins > 0) {
                interval_val = mins * 60;
            }
        }
        if (interval_val <= 0) {
            snprintf(output, output_size, "Error: 'every' schedule requires positive 'interval_s' (minimum 60s)");
            cJSON_Delete(root);
            return ESP_ERR_INVALID_ARG;
        }
        if (interval_val < 60) {
            interval_val = 60;
        }
        job.interval_s = (uint32_t)interval_val;
        job.delete_after_run = false;
    } else if (strcmp(schedule_type, "at") == 0 ||
               strcmp(schedule_type, "once") == 0 ||
               strcmp(schedule_type, "one-shot") == 0) {
        job.kind = CRON_KIND_AT;
        int64_t at_val = 0;
        int64_t delay_val = 0;
        int64_t delay_mins = 0;
        if (json_get_int64(root, "in_seconds", &delay_val) && delay_val > 0) {
            job.at_epoch = (int64_t)time(NULL) + delay_val;
        } else if (json_get_int64(root, "delay_s", &delay_val) && delay_val > 0) {
            job.at_epoch = (int64_t)time(NULL) + delay_val;
        } else if (json_get_int64(root, "in_minutes", &delay_mins) && delay_mins > 0) {
            job.at_epoch = (int64_t)time(NULL) + (delay_mins * 60);
        } else if (json_get_int64(root, "at_epoch", &at_val)) {
            job.at_epoch = at_val;
        } else {
            snprintf(output, output_size, "Error: 'at' schedule requires 'at_epoch' or 'in_seconds'");
            cJSON_Delete(root);
            return ESP_ERR_INVALID_ARG;
        }

        /* Check if already in the past */
        time_t now = time(NULL);
        if (job.at_epoch <= now) {
            snprintf(output, output_size, "Error: at_epoch %lld is in the past (now=%lld)",
                     (long long)job.at_epoch, (long long)now);
            cJSON_Delete(root);
            return ESP_ERR_INVALID_ARG;
        }

        cJSON *delete_j = cJSON_GetObjectItem(root, "delete_after_run");
        job.delete_after_run = delete_j ? cJSON_IsTrue(delete_j) : false;
    } else {
        snprintf(output, output_size, "Error: schedule_type must be 'every' or 'at'");
        cJSON_Delete(root);
        return ESP_ERR_INVALID_ARG;
    }

    cJSON_Delete(root);

    esp_err_t err = cron_add_job(&job);
    if (err != ESP_OK) {
        snprintf(output, output_size, "Error: failed to add job (%s)", esp_err_to_name(err));
        return err;
    }

    /* Format success response */
    if (job.kind == CRON_KIND_EVERY) {
        snprintf(output, output_size,
                 "OK: Added recurring job '%s' (id=%s), runs every %lu seconds. Next run at epoch %lld.",
                 job.name, job.id, (unsigned long)job.interval_s, (long long)job.next_run);
    } else {
        snprintf(output, output_size,
                 "OK: Added one-shot job '%s' (id=%s), fires at epoch %lld.%s",
                 job.name, job.id, (long long)job.at_epoch,
                 job.delete_after_run ? " Will be deleted after firing." : "");
    }

    ESP_LOGI(TAG, "cron_add: %s", output);
    if (cloud_link_send_sync_report() != ESP_OK) {
        config_sync_push_report();
    }
    return ESP_OK;
}

/* ── cron_list ────────────────────────────────────────────────── */

esp_err_t tool_cron_list_execute(const char *input_json, char *output, size_t output_size)
{
    (void)input_json;

    const cron_job_t *jobs;
    int count;
    cron_list_jobs(&jobs, &count);

    if (count == 0) {
        snprintf(output, output_size, "No cron jobs scheduled.");
        return ESP_OK;
    }

    size_t off = 0;
    off += snprintf(output + off, output_size - off,
                    "Scheduled jobs (%d):\n", count);

    for (int i = 0; i < count && off < output_size - 1; i++) {
        const cron_job_t *j = &jobs[i];

        if (j->kind == CRON_KIND_EVERY) {
            off += snprintf(output + off, output_size - off,
                "  %d. [%s] \"%s\" — every %lus, %s, next=%lld, last=%lld, ch=%s:%s\n",
                i + 1, j->id, j->name,
                (unsigned long)j->interval_s,
                j->enabled ? "enabled" : "disabled",
                (long long)j->next_run, (long long)j->last_run,
                j->channel, j->chat_id);
        } else {
            off += snprintf(output + off, output_size - off,
                "  %d. [%s] \"%s\" — at %lld, %s, last=%lld, ch=%s:%s%s\n",
                i + 1, j->id, j->name,
                (long long)j->at_epoch,
                j->enabled ? "enabled" : "disabled",
                (long long)j->last_run,
                j->channel, j->chat_id,
                j->delete_after_run ? " (auto-delete)" : "");
        }
    }

    ESP_LOGI(TAG, "cron_list: %d jobs", count);
    return ESP_OK;
}

/* ── cron_update ──────────────────────────────────────────────── */

esp_err_t tool_cron_update_execute(const char *input_json, char *output, size_t output_size)
{
    cJSON *root = cJSON_Parse(input_json);
    if (!root) {
        snprintf(output, output_size, "Error: invalid JSON input");
        return ESP_ERR_INVALID_ARG;
    }

    const char *job_id = cJSON_GetStringValue(cJSON_GetObjectItem(root, "job_id"));
    const char *name = cJSON_GetStringValue(cJSON_GetObjectItem(root, "name"));
    const char *resolved = resolve_cron_job_id(job_id, job_id ? NULL : name);
    if (!resolved) {
        snprintf(output, output_size, "Error: cron job not found");
        cJSON_Delete(root);
        return ESP_ERR_NOT_FOUND;
    }

    char id_copy[16] = {0};
    strncpy(id_copy, resolved, sizeof(id_copy) - 1);

    cron_job_patch_t patch = {0};
    const char *new_name = cJSON_GetStringValue(cJSON_GetObjectItem(root, "new_name"));
    if (new_name && new_name[0]) {
        patch.has_name = true;
        strncpy(patch.name, new_name, sizeof(patch.name) - 1);
    } else if (job_id && name && name[0]) {
        patch.has_name = true;
        strncpy(patch.name, name, sizeof(patch.name) - 1);
    }

    const char *message = cJSON_GetStringValue(cJSON_GetObjectItem(root, "message"));
    if (message && message[0]) {
        patch.has_message = true;
        strncpy(patch.message, message, sizeof(patch.message) - 1);
    }

    const char *channel = cJSON_GetStringValue(cJSON_GetObjectItem(root, "channel"));
    if (channel && channel[0]) {
        patch.has_channel = true;
        strncpy(patch.channel, channel, sizeof(patch.channel) - 1);
    }
    const char *chat_id = cJSON_GetStringValue(cJSON_GetObjectItem(root, "chat_id"));
    if (chat_id && chat_id[0]) {
        patch.has_chat_id = true;
        strncpy(patch.chat_id, chat_id, sizeof(patch.chat_id) - 1);
    }

    const char *sched = cJSON_GetStringValue(cJSON_GetObjectItem(root, "schedule_type"));
    if (!sched) sched = cJSON_GetStringValue(cJSON_GetObjectItem(root, "kind"));
    if (sched) {
        if (strcmp(sched, "every") == 0 || strcmp(sched, "recurring") == 0) {
            patch.has_kind = true;
            patch.kind = CRON_KIND_EVERY;
        } else if (strcmp(sched, "at") == 0 || strcmp(sched, "once") == 0) {
            patch.has_kind = true;
            patch.kind = CRON_KIND_AT;
        }
    }

    int64_t interval_val = 0;
    if (json_get_int64(root, "interval_s", &interval_val) && interval_val > 0) {
        if (interval_val < 60) interval_val = 60;
        patch.has_interval_s = true;
        patch.interval_s = (uint32_t)interval_val;
    }

    int64_t at_val = 0;
    if (json_get_int64(root, "at_epoch", &at_val) && at_val > 0) {
        patch.has_at_epoch = true;
        patch.at_epoch = at_val;
    }

    cJSON *en_j = cJSON_GetObjectItem(root, "enabled");
    if (cJSON_IsBool(en_j)) {
        patch.has_enabled = true;
        patch.enabled = cJSON_IsTrue(en_j);
    }
    cJSON *del_j = cJSON_GetObjectItem(root, "delete_after_run");
    if (cJSON_IsBool(del_j)) {
        patch.has_delete_after = true;
        patch.delete_after_run = cJSON_IsTrue(del_j);
    }

    cJSON_Delete(root);

    esp_err_t err = cron_update_job(id_copy, &patch);
    if (err == ESP_OK) {
        snprintf(output, output_size, "OK: Updated cron job %s", id_copy);
        if (cloud_link_send_sync_report() != ESP_OK) {
            config_sync_push_report();
        }
    } else {
        snprintf(output, output_size, "Error: failed to update job (%s)", esp_err_to_name(err));
    }
    return err;
}

/* ── cron_remove ──────────────────────────────────────────────── */

esp_err_t tool_cron_remove_execute(const char *input_json, char *output, size_t output_size)
{
    cJSON *root = cJSON_Parse(input_json);
    if (!root) {
        snprintf(output, output_size, "Error: invalid JSON input");
        return ESP_ERR_INVALID_ARG;
    }

    const char *job_id = cJSON_GetStringValue(cJSON_GetObjectItem(root, "job_id"));
    const char *name = cJSON_GetStringValue(cJSON_GetObjectItem(root, "name"));
    const char *resolved = resolve_cron_job_id(job_id, name);
    if (!resolved) {
        snprintf(output, output_size, "Error: cron job not found");
        cJSON_Delete(root);
        return ESP_ERR_NOT_FOUND;
    }

    char job_id_copy[16] = {0};
    strncpy(job_id_copy, resolved, sizeof(job_id_copy) - 1);

    esp_err_t err = cron_remove_job(job_id_copy);
    cJSON_Delete(root);

    if (err == ESP_OK) {
        snprintf(output, output_size, "OK: Removed cron job %s", job_id_copy);
        cloud_link_send_job_deleted(job_id_copy);
        if (cloud_link_send_sync_report() != ESP_OK) {
            config_sync_push_report();
        }
    } else if (err == ESP_ERR_NOT_FOUND) {
        snprintf(output, output_size, "Error: job '%s' not found", job_id_copy);
    } else {
        snprintf(output, output_size, "Error: failed to remove job (%s)", esp_err_to_name(err));
    }

    ESP_LOGI(TAG, "cron_remove: %s -> %s", job_id_copy, esp_err_to_name(err));
    return err;
}
