#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/idf_additions.h"
#include "freertos/queue.h"
#include "esp_log.h"
#include "esp_event.h"
#include "esp_system.h"
#include "esp_heap_caps.h"
#include "esp_spiffs.h"
#include "nvs_flash.h"

#include "mimi_config.h"
#include "bus/message_bus.h"
#include "wifi/wifi_manager.h"
#include "channels/telegram/telegram_bot.h"
#include "channels/cloud_link/cloud_link.h"
#if MIMI_FEISHU_ENABLE
#include "channels/feishu/feishu_bot.h"
#endif
#include "llm/llm_proxy.h"
#include "agent/agent_loop.h"
#include "memory/memory_store.h"
#include "memory/session_mgr.h"
#include "gateway/ws_server.h"
#include "cli/serial_cli.h"
#include "proxy/http_proxy.h"
#include "tools/tool_registry.h"
#include "heartbeat/heartbeat.h"
#include "sync/config_sync.h"
#include "sync/backend_discovery.h"
#include "display/display_status.h"
#include "skills/skill_loader.h"
#include "onboard/wifi_onboard_ble.h"
#include "tools/button_handler.h"
#include "tools/tool_audio.h"
#include "voice/voice_client.h"
#include "tools/tool_camera.h"

static const char *TAG = "mimi";

extern char s_last_chat_id[64]; // Tracked by telegram_bot for camera sends

static camera_fb_t *s_snap_fb = NULL;
static volatile bool s_snap_in_flight = false;

#define SNAP_WORKER_STACK_SIZE 16384
#define SNAP_QUEUE_LEN         2

typedef struct {
    camera_fb_t *fb;
    uint32_t hold_ms;
    size_t samples;
    double rms;
} snap_job_t;

static QueueHandle_t s_snap_queue = NULL;
static TaskHandle_t  s_snap_task  = NULL;

static void snap_process_job(snap_job_t *job)
{
    if (!job) {
        s_snap_in_flight = false;
        return;
    }

    camera_fb_t *fb = job->fb;
    uint32_t hold_ms = job->hold_ms;
    size_t samples = job->samples;
    double rms = job->rms;
    free(job);

    ESP_LOGI(TAG, "[SNAP-TASK] Started: fb=%p len=%u hold=%u ms samples=%u rms=%.1f",
             fb, (unsigned)(fb ? fb->len : 0), (unsigned)hold_ms, (unsigned)samples, rms);

    if (!fb || !fb->buf || fb->len == 0) {
        ESP_LOGE(TAG, "[SNAP-TASK] Invalid frame buffer");
        tool_audio_manual_capture_release();
        if (fb) tool_camera_return_picture(fb);
        s_snap_in_flight = false;
        display_status_idle();
        return;
    }

    /* Check if user held long enough and actually spoke */
    char *transcript = NULL;
    if (hold_ms >= 400 && samples >= 4000 && rms > 200.0) {
        display_status_set("Transcribing...", "");
        const int16_t *pcm = tool_audio_get_last_capture(NULL, NULL);
        if (pcm) {
            ESP_LOGI(TAG, "[SNAP-TASK] Transcribing audio (%u samples)...", (unsigned)samples);
            transcript = voice_client_transcribe(pcm, samples);
        }
    }
    tool_audio_manual_capture_release();

    if (transcript && transcript[0] != '\0') {
        ESP_LOGI(TAG, "📸 Multimodal query: '%s'", transcript);
        display_status_set(MIMI_AGENT_WORKING_STATUS, "");
    } else {
        ESP_LOGI(TAG, "📸 Rule-based snap (hold %u ms, samples %u, rms %.1f)",
                 (unsigned)hold_ms, (unsigned)samples, rms);
        display_status_set("Sending...", "Photo");
    }

    /* Send image and optional voice query to the multimodal backend */
    ESP_LOGI(TAG, "[SNAP-TASK] Sending vision query to backend (%u bytes img)...", (unsigned)fb->len);
    char oled_l1[17] = {0};
    char oled_l2[17] = {0};
    char *reply = voice_client_vision_query_full(fb->buf, fb->len, transcript ? transcript : "",
                                                 oled_l1, sizeof(oled_l1),
                                                 oled_l2, sizeof(oled_l2), "button", NULL);
    if (reply && reply[0] != '\0') {
        ESP_LOGI(TAG, "Vision response: '%s' (OLED: '%s' / '%s')",
                 reply, oled_l1, oled_l2);
        voice_client_speak_with_display(reply, oled_l1[0] ? oled_l1 : NULL, oled_l2[0] ? oled_l2 : NULL);

        /* Record camera interaction in unified session after playback so follow-up
         * corrections or questions on Telegram/Voice have full context (0 ms I/O impact). */
        const char *session_id = session_resolve_id(MIMI_CHAN_SYSTEM, "camera");
        if (transcript && transcript[0] != '\0') {
            size_t ulen = strlen("[via camera+voice, STT transcript]: ") + strlen(transcript) + 1;
            char *user_line = malloc(ulen);
            if (user_line) {
                snprintf(user_line, ulen, "[via camera+voice, STT transcript]: %s", transcript);
                session_append(session_id, "user", user_line);
                free(user_line);
            }
        } else {
            session_append(session_id, "user", "[via camera snapshot]: (photo captured)");
        }
        size_t alen = strlen("[via camera]: ") + strlen(reply) + 1;
        char *asst_line = malloc(alen);
        if (asst_line) {
            snprintf(asst_line, alen, "[via camera]: %s", reply);
            session_append(session_id, "assistant", asst_line);
            free(asst_line);
        }
        free(reply);
    } else {
        ESP_LOGW(TAG, "Vision query returned no reply or failed");
        display_status_set("Photo error", "Check backend");
    }

    if (transcript) {
        free(transcript);
    }

    ESP_LOGI(TAG, "[SNAP-TASK] Returning camera buffer %p", fb);
    tool_camera_return_picture(fb);
    ESP_LOGI(TAG, "[SNAP-TASK] Camera buffer returned successfully");

    vTaskDelay(pdMS_TO_TICKS(1500));
    display_status_idle();
    s_snap_in_flight = false;
}

static void snap_worker_task(void *arg)
{
    (void)arg;
    snap_job_t *job = NULL;
    while (1) {
        if (xQueueReceive(s_snap_queue, &job, portMAX_DELAY) == pdTRUE) {
            snap_process_job(job);
        }
    }
}

static bool snap_worker_ensure_started(void)
{
    if (s_snap_task && s_snap_queue) {
        return true;
    }
    if (!s_snap_queue) {
        s_snap_queue = xQueueCreate(SNAP_QUEUE_LEN, sizeof(snap_job_t *));
    }
    if (!s_snap_queue) {
        ESP_LOGE(TAG, "Failed to create snap queue");
        return false;
    }
    /* session_append accesses SPIFFS, which can disable the PSRAM cache. */
    if (xTaskCreateWithCaps(snap_worker_task, "snap_proc", SNAP_WORKER_STACK_SIZE,
                            NULL, 5, &s_snap_task,
                            MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT) != pdPASS) {
        ESP_LOGE(TAG, "Failed to start snap_worker_task with an internal RAM stack");
        return false;
    }
    return true;
}

static void on_camera_button_down(void)
{
    if (s_snap_in_flight) {
        ESP_LOGW(TAG, "Camera snapshot already in flight, ignoring press");
        return;
    }

    ESP_LOGI(TAG, "📸 [CAM BTN] Down: taking snapshot & starting voice capture...");
    display_status_set("📸 Snapped!", "Hold to speak");

    /* Return any previous unreturned buffer */
    if (s_snap_fb) {
        tool_camera_return_picture(s_snap_fb);
        s_snap_fb = NULL;
    }

    s_snap_fb = tool_camera_take_picture();
    if (!s_snap_fb) {
        ESP_LOGE(TAG, "Camera capture failed on button down");
        display_status_set("Cam Error", "Capture failed");
        return;
    }

    /* Immediately start recording microphone */
    tool_audio_manual_record_start();
}

static void on_camera_button_up(uint32_t hold_duration_ms)
{
    if (hold_duration_ms == 0) {
        /* Cancelled or noise — always stop audio recording so s_recording is not leaked! */
        size_t dummy_samples = 0;
        uint32_t dummy_dur = 0;
        double dummy_rms = 0.0;
        tool_audio_manual_record_stop(&dummy_samples, &dummy_dur, &dummy_rms);
        tool_audio_manual_capture_release();

        if (s_snap_fb) {
            ESP_LOGW(TAG, "📸 [CAM BTN] Noise/cancelled press — returning camera buffer");
            tool_camera_return_picture(s_snap_fb);
            s_snap_fb = NULL;
        }
        display_status_idle();
        return;
    }

    if (!s_snap_fb) {
        ESP_LOGW(TAG, "Button released but no photo was captured");
        size_t dummy_samples = 0;
        uint32_t dummy_dur = 0;
        double dummy_rms = 0.0;
        tool_audio_manual_record_stop(&dummy_samples, &dummy_dur, &dummy_rms);
        tool_audio_manual_capture_release();
        display_status_idle();
        return;
    }

    size_t samples = 0;
    uint32_t rec_dur = 0;
    double rms = 0.0;
    tool_audio_manual_record_stop(&samples, &rec_dur, &rms);
    ESP_LOGI(TAG, "🎙️ [CAM BTN] Up: hold %u ms, audio samples=%u dur=%u ms rms=%.1f",
             (unsigned)hold_duration_ms, (unsigned)samples, (unsigned)rec_dur, rms);

    snap_job_t *job = malloc(sizeof(snap_job_t));
    if (!job) {
        tool_audio_manual_capture_release();
        tool_camera_return_picture(s_snap_fb);
        s_snap_fb = NULL;
        return;
    }
    job->fb = s_snap_fb;
    job->hold_ms = hold_duration_ms;
    job->samples = samples;
    job->rms = rms;

    /* Transfer ownership of s_snap_fb to job */
    s_snap_fb = NULL;
    s_snap_in_flight = true;

    if (!snap_worker_ensure_started() || xQueueSend(s_snap_queue, &job, 0) != pdTRUE) {
        ESP_LOGE(TAG, "Failed to enqueue snap job (queue/worker unavailable)");
        tool_audio_manual_capture_release();
        tool_camera_return_picture(job->fb);
        free(job);
        s_snap_in_flight = false;
        display_status_idle();
    }
}

/* GPIO 41 camera button: short press = snapshot to Telegram,
 * hold >= 400 ms = multimodal push-to-talk voice query. */

static esp_err_t init_nvs(void)
{
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS partition truncated, erasing...");
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    return ret;
}

static esp_err_t init_spiffs(void)
{
    esp_vfs_spiffs_conf_t conf = {
        .base_path = MIMI_SPIFFS_BASE,
        .partition_label = NULL,
        .max_files = 10,
        .format_if_mount_failed = true,
    };

    esp_err_t ret = esp_vfs_spiffs_register(&conf);
    if (ret != ESP_OK) {
        ESP_LOGE(TAG, "SPIFFS mount failed: %s", esp_err_to_name(ret));
        return ret;
    }

    size_t total = 0, used = 0;
    esp_spiffs_info(NULL, &total, &used);
    ESP_LOGI(TAG, "SPIFFS: total=%d, used=%d", (int)total, (int)used);

    return ESP_OK;
}

/* Replies must not die in a network outage window: the bot can hit
 * multi-minute stretches where every outbound TLS connection fails
 * (router/ISP drops) — retry instead of dropping the message. */
#define TG_SEND_RETRIES   6
#define TG_SEND_RETRY_MS  5000

/* Outbound dispatch task: reads from outbound queue and routes to channels */
/* Remote MCP tool discovery: retries in the background until the backend is
 * actually reachable. The boot-time fetch runs before mDNS has resolved, so it
 * hits the stale compiled-in IP and (before this) never retried — the device
 * ended up with zero remote tools. Re-fetch is idempotent (register_tool skips
 * duplicates), so a successful later pass simply adds what was missing. */
static void remote_tools_fetch_task(void *arg)
{
    for (int attempt = 1; attempt <= 10; attempt++) {
        if (tool_registry_fetch_remote_tools() == ESP_OK) {
            ESP_LOGI(TAG, "Remote tools ready (attempt %d)", attempt);
            break;
        }
        vTaskDelay(pdMS_TO_TICKS(10000));
    }
    vTaskDelete(NULL);
}
/* ponytail: skip status and error fallback strings so TTS only speaks true assistant answers */
static bool should_speak_reply(const char *content)
{
    if (!content || content[0] == '\0') return false;
    if (strcmp(content, MIMI_AGENT_WORKING_STATUS) == 0) return false;
    if (strstr(content, "Sorry, I encountered an error") != NULL) return false;
    return true;
}


static void dispatch_voice_turn_async(const char *content, uint32_t turn_gen, bool force_speak)
{
    bool speak = force_speak ? (content && content[0] != '\0') : should_speak_reply(content);
    if (speak) {
        if (!voice_client_speak_async_turn(content, NULL, NULL, turn_gen)) {
            voice_client_turn_finished(turn_gen);
        }
    } else {
        voice_client_turn_finished(turn_gen);
    }
}

typedef esp_err_t (*outbound_send_fn_t)(const char *chat_id, const char *text);

static esp_err_t send_with_retries(const char *chan_label, outbound_send_fn_t fn,
                                   const char *chat_id, const char *text)
{
    esp_err_t err = ESP_FAIL;
    for (int attempt = 1; attempt <= TG_SEND_RETRIES; attempt++) {
        err = fn(chat_id, text);
        if (err == ESP_OK) {
            return ESP_OK;
        }
        if (attempt < TG_SEND_RETRIES) {
            ESP_LOGW(TAG, "%s send failed (attempt %d/%d) — retrying in %d s",
                     chan_label, attempt, TG_SEND_RETRIES, TG_SEND_RETRY_MS / 1000);
            vTaskDelay(pdMS_TO_TICKS(TG_SEND_RETRY_MS));
        }
    }
    ESP_LOGE(TAG, "%s send failed for %s after %d attempts: %s",
             chan_label, chat_id, TG_SEND_RETRIES, esp_err_to_name(err));
    return err;
}

static void outbound_dispatch_task(void *arg)
{
    ESP_LOGI(TAG, "Outbound dispatch started");

    while (1) {
        mimi_msg_t msg;
        if (message_bus_pop_outbound(&msg, UINT32_MAX) != ESP_OK) continue;

        if (msg.turn_gen != 0 && voice_client_is_turn_aborted(msg.turn_gen)) {
            ESP_LOGW(TAG, "Skipping aborted outbound response (gen=%lu, %s:%s)",
                     (unsigned long)msg.turn_gen, msg.channel, msg.chat_id);
            voice_client_turn_finished(msg.turn_gen);
            free(msg.content);
            continue;
        }

        ESP_LOGI(TAG, "Dispatching response to %s:%s", msg.channel, msg.chat_id);

        if (strcmp(msg.channel, MIMI_CHAN_SESSION_NOTE) == 0) {
            esp_err_t err = session_append(MIMI_UNIFIED_SESSION_ID, "assistant", msg.content);
            if (err != ESP_OK) {
                ESP_LOGW(TAG, "Failed to log scheduled reminder: %s", esp_err_to_name(err));
            }
        } else if (strcmp(msg.channel, MIMI_CHAN_TG_NOTICE) == 0) {
            esp_err_t err = telegram_send_notification(msg.chat_id, msg.content);
            if (err != ESP_OK) {
                ESP_LOGW(TAG, "Telegram wake notification failed: %s", esp_err_to_name(err));
            }
        } else if (strcmp(msg.channel, MIMI_CHAN_TELEGRAM) == 0) {
            /* Start speaker asynchronously first so TTS fetch/playback runs in parallel with Telegram HTTP */
            dispatch_voice_turn_async(msg.content, msg.turn_gen, false);
            if (msg.chat_id[0] == '\0') {
                ESP_LOGW(TAG, "Skipping Telegram send: chat_id is empty");
            } else if (send_with_retries("Telegram", telegram_send_message, msg.chat_id, msg.content) == ESP_OK) {
                ESP_LOGI(TAG, "Telegram send success for %s (%d bytes)", msg.chat_id, (int)strlen(msg.content));
            }
#if MIMI_CLOUD_LINK_ENABLE
        } else if (strcmp(msg.channel, MIMI_CHAN_CLOUD) == 0) {
            /* Enqueue TTS first (<1ms) then push Cloud Link WS text immediately so both run in parallel */
            dispatch_voice_turn_async(msg.content, msg.turn_gen, false);
            if (msg.chat_id[0] == '\0') {
                ESP_LOGW(TAG, "Skipping cloud send: chat_id is empty");
            } else if (send_with_retries("Cloud", cloud_link_send_text, msg.chat_id, msg.content) == ESP_OK) {
                ESP_LOGI(TAG, "Cloud send success for %s (%d bytes)",
                         msg.chat_id, (int)strlen(msg.content));
            }
        }
#endif
#if MIMI_FEISHU_ENABLE
        else if (strcmp(msg.channel, MIMI_CHAN_FEISHU) == 0) {
            esp_err_t send_err = feishu_send_message(msg.chat_id, msg.content);
            if (send_err != ESP_OK) {
                ESP_LOGE(TAG, "Feishu send failed for %s: %s", msg.chat_id, esp_err_to_name(send_err));
            } else {
                ESP_LOGI(TAG, "Feishu send success for %s (%d bytes)", msg.chat_id, (int)strlen(msg.content));
            }
            voice_client_turn_finished(msg.turn_gen);
        }
#endif
        else if (strcmp(msg.channel, MIMI_CHAN_WEBSOCKET) == 0) {
            esp_err_t ws_err = ws_server_send(msg.chat_id, msg.content);
            if (ws_err != ESP_OK) {
                ESP_LOGW(TAG, "WS send failed for %s: %s", msg.chat_id, esp_err_to_name(ws_err));
            }
            voice_client_turn_finished(msg.turn_gen);
        } else if (strcmp(msg.channel, MIMI_CHAN_SYSTEM) == 0) {
            ESP_LOGI(TAG, "System message [%s]: %.128s", msg.chat_id, msg.content);
            /* Voice pipeline output: launch TTS worker asynchronously (<1ms) and immediately
             * send the reply to Telegram/Chat in parallel instead of waiting for WAV playback. */
            if (strcmp(msg.chat_id, "voice") == 0) {
                dispatch_voice_turn_async(msg.content, msg.turn_gen, true);
                if (msg.turn_gen == 0 || !voice_client_is_turn_aborted(msg.turn_gen)) {
                    size_t prefix_len = strlen("🤖 ESPET: ");
                    size_t content_len = msg.content ? strlen(msg.content) : 0;
                    char *tlg_msg = (char *)malloc(prefix_len + content_len + 1);
                    if (tlg_msg) {
                        snprintf(tlg_msg, prefix_len + content_len + 1, "🤖 ESPET: %s", msg.content ? msg.content : "");
                        telegram_send_to_last_chat(tlg_msg);
                        free(tlg_msg);
                    } else if (msg.content) {
                        telegram_send_to_last_chat(msg.content);
                    }
                }
            } else if (strcmp(msg.chat_id, "cron") == 0) {
                /* Device-targeted scheduled job ("Device (OLED + voice)"): speak reply via TTS */
                dispatch_voice_turn_async(msg.content, msg.turn_gen, false);
            } else {
                voice_client_turn_finished(msg.turn_gen);
            }
        } else {
            ESP_LOGW(TAG, "Unknown channel: %s", msg.channel);
            voice_client_turn_finished(msg.turn_gen);
        }

        free(msg.content);
    }
}

void app_main(void)
{
    /* Silence noisy components */
    esp_log_level_set("esp-x509-crt-bundle", ESP_LOG_WARN);

    ESP_LOGI(TAG, "========================================");
    ESP_LOGI(TAG, "  ESPET - ESP32-S3 AI Agent");
    ESP_LOGI(TAG, "========================================");
    display_status_init();
    display_status_set("Starting...", "");

    /* Print memory info */
    ESP_LOGI(TAG, "Internal free: %d bytes",
             (int)heap_caps_get_free_size(MALLOC_CAP_INTERNAL));
    ESP_LOGI(TAG, "PSRAM free:    %d bytes",
             (int)heap_caps_get_free_size(MALLOC_CAP_SPIRAM));

    esp_reset_reason_t rst = esp_reset_reason();
    ESP_LOGI(TAG, "Hardware Reset Reason: %d (%s)", rst,
             rst == ESP_RST_POWERON ? "Power-on" :
             rst == ESP_RST_SW ? "Software reset" :
             rst == ESP_RST_PANIC ? "Exception / Panic / Stack overflow" :
             rst == ESP_RST_INT_WDT ? "Interrupt WDT" :
             rst == ESP_RST_TASK_WDT ? "Task WDT" :
             rst == ESP_RST_BROWNOUT ? "BROWNOUT (Power supply voltage drop!)" : "Other");

    /* Phase 1: Core infrastructure */
    ESP_ERROR_CHECK(init_nvs());
    backend_discovery_init();
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    ESP_ERROR_CHECK(init_spiffs());

    /* Initialize subsystems */
    ESP_ERROR_CHECK(message_bus_init());
    ESP_ERROR_CHECK(memory_store_init());
    ESP_ERROR_CHECK(skill_loader_init());
    ESP_ERROR_CHECK(session_mgr_init());
    ESP_ERROR_CHECK(wifi_manager_init());
    ESP_ERROR_CHECK(http_proxy_init());
    ESP_ERROR_CHECK(telegram_bot_init());
#if MIMI_FEISHU_ENABLE
    ESP_ERROR_CHECK(feishu_bot_init());
#endif
    ESP_ERROR_CHECK(llm_proxy_init());
    ESP_ERROR_CHECK(tool_registry_init());
    ESP_ERROR_CHECK(tool_camera_init());
    snap_worker_ensure_started();
    ESP_ERROR_CHECK(button_handler_init(on_camera_button_down, on_camera_button_up));
    ESP_ERROR_CHECK(heartbeat_init());
    ESP_ERROR_CHECK(config_sync_init());
    ESP_ERROR_CHECK(agent_loop_init());

    /* Schedules are backend-owned: drop the legacy device cron list once so
     * no orphan jobs survive the update. */
    if (remove("/spiffs/cron.json") == 0) {
        ESP_LOGI(TAG, "Removed legacy /spiffs/cron.json");
    }

    bool backend_setup_requested = wifi_onboard_ble_take_backend_request();

    /* Start Serial CLI first (works without WiFi) */
    ESP_ERROR_CHECK(serial_cli_init());

    if (backend_setup_requested) {
        wifi_onboard_ble_start(true);
        return;
    }

    /* Check if BLE onboarding was explicitly requested (e.g. via forget_wifi) */
    if (wifi_manager_is_ble_prov_requested()) {
        ESP_LOGW(TAG, "BLE onboarding requested; entering BLE provisioning mode...");
        display_status_set("WiFi Setup (BLE)", "PROV_ESPET");
        wifi_onboard_ble_start(false);
        return;
    }

    /* Start WiFi */
    esp_err_t wifi_err = wifi_manager_start();
    bool wifi_ok = false;
    if (wifi_err == ESP_OK) {
        ESP_LOGI(TAG, "Waiting for WiFi connection...");
        if (wifi_manager_wait_connected(60000) == ESP_OK) {
            wifi_ok = true;
            ESP_LOGI(TAG, "WiFi connected: %s", wifi_manager_get_ip());
        } else {
            ESP_LOGW(TAG, "WiFi connection timeout");
        }
    } else {
        ESP_LOGW(TAG, "No WiFi credentials configured");
    }

    if (!wifi_ok) {
        ESP_LOGW(TAG, "Entering WiFi BLE onboarding mode...");
        wifi_onboard_ble_start(false);  /* blocks, restarts on success */
        return;  /* unreachable */
    }

#if MIMI_CONFIG_SYNC_ENABLED
    /* Settings edited in the dashboard while the device was offline must be
     * applied before anything can serve a request (agent, channels).
     * Bounded: on failure the background sync task retries. */
    if (!config_sync_first_sync(MIMI_CONFIG_SYNC_FIRST_TIMEOUT_MS)) {
        ESP_LOGW(TAG, "First config sync did not complete; background sync will retry");
    }
#endif

    {
        /* Outbound dispatch task should start first to avoid dropping early replies. */
        ESP_ERROR_CHECK((xTaskCreatePinnedToCore(
            outbound_dispatch_task, "outbound",
            MIMI_OUTBOUND_STACK, NULL,
            MIMI_OUTBOUND_PRIO, NULL, MIMI_OUTBOUND_CORE) == pdPASS)
            ? ESP_OK : ESP_FAIL);

        /* Start network-dependent services */
        ESP_ERROR_CHECK(agent_loop_start());
#if MIMI_CLOUD_LINK_ENABLE
        /* Hybrid mode: the backend owns Telegram polling; the device keeps
         * one persistent WS to it. telegram_bot polling must NOT start
         * (one poller per bot token, and replies route via channel "cloud"). */
        ESP_ERROR_CHECK(cloud_link_start());
#else
        ESP_ERROR_CHECK(telegram_bot_start());
#endif
#if MIMI_FEISHU_ENABLE
        ESP_ERROR_CHECK(feishu_bot_start());
#endif
        heartbeat_start();
        ESP_ERROR_CHECK(ws_server_start());

        /* Hands-free wake word listener ("Hi ESP" -> Yes? -> command -> speaker) */
        esp_err_t v_err = voice_client_start();
        if (v_err != ESP_OK) {
            ESP_LOGW(TAG, "voice wake listener not started: %s", esp_err_to_name(v_err));
        }

        xTaskCreate(remote_tools_fetch_task, "tools_fetch", 8192, NULL,
                    tskIDLE_PRIORITY + 2, NULL);

        /* Check the backend after the other network services have started. */
#if MIMI_CONFIG_SYNC_ENABLED
        if (config_sync_start() != ESP_OK) {
            backend_discovery_start();
        }
#else
        backend_discovery_start();
#endif

        ESP_LOGI(TAG, "All services started!");
        display_status_idle();   /* shows "Hi ESP to wake" */
    }

    ESP_LOGI(TAG, "ESPET ready. Type 'help' for CLI commands.");
}
