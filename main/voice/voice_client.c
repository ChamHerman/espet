/*
 * voice_client.c — hands-free voice pipeline (VAD + backend Whisper wake-word verification & TTS)
 *
 * Flow:
 *   LISTEN   VAD monitors the I2S mic stream for speech activity (RMS > threshold).
 *            Continuous listening consumes virtually 0% CPU (simple RMS calculation).
 *   CAPTURE  When speech is detected, arms capture with a 250ms pre-roll from the
 *            ring buffer (so initial syllables like "Mi-" or "Hey" are preserved).
 *            Captures until the wake silence threshold or the 15s cap.
 *   VERIFY   Audio is sent to backend /api/voice/transcribe (Whisper).
 *            Whisper transcribes and checks for configured wake words ("Mimi", "Hey Mimi", "米米", etc.).
 *            - If wake word NOT present: silently ignored (zero false actions).
 *            - If one-shot command ("Hey Mimi turn on LED"):
 *                Remaining command is queued directly to agent ReAct loop!
 *            - If wake word only ("Mimi"):
 *                Plays the cached "Yes?" ack and arms command capture as playback ends.
 *   SPEAK    A local voice reply plays through the speaker. After the echo guard,
 *            listen briefly for another command in the same session.
 */

#include "voice/voice_client.h"
#include "voice/command_endpoint.h"
#include "voice/tts_segment.h"
#include "mimi_config.h"
#include "display/display_status.h"
#include "sync/backend_discovery.h"
#include "tools/tool_audio.h"
#include "tools/tool_camera.h"
#include "bus/message_bus.h"
#include "channels/telegram/telegram_bot.h"
#include "esp_log.h"
#include "esp_heap_caps.h"
#include "esp_http_client.h"
#include "esp_crt_bundle.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "cJSON.h"
#include "esp_mac.h"
#include "mbedtls/base64.h"

#include <string.h>
#include <strings.h>
#include <stdlib.h>
#include <stdbool.h>
#include <ctype.h>
#include <math.h>

/* debug: feeder-side DMA counters + ambient floor (defined in tool_audio.c) */
extern volatile uint32_t s_feeder_reads;
extern volatile uint32_t s_feeder_zeros;
extern volatile uint32_t s_ring_written;
extern volatile int32_t  s_mic_floor;   /* ambient RMS, updated by the feeder */

static const char *TAG = "voice";

/* -----------------------------------------------------------------------
 * Tuning
 * --------------------------------------------------------------------- */
#define VOICE_TASK_STACK       (12 * 1024)  /* stack lives in PSRAM */
#define VOICE_TASK_PRIO        3            /* low priority to not starve IDLE0 */
#define VOICE_TASK_CORE        0            /* Core 0 */
#define VOICE_TTS_TASK_STACK   (12 * 1024)  /* stack lives in PSRAM */
#define VOICE_TTS_TASK_PRIO    5            /* matches outbound dispatcher */
#define VOICE_TTS_TASK_CORE    0            /* Core 0 */
#define VOICE_TTS_QUEUE_LEN    4

#define VAD_CHUNK_MS           32           /* 32 ms frame */
#define VAD_CHUNK_SAMPLES      (TOOL_AUDIO_SAMPLE_RATE * VAD_CHUNK_MS / 1000) /* 512 samples */
#define VAD_SPEECH_RMS_START   420          /* minimum trigger floor (quiet room).
                                             * Real threshold = max(this, 1.33x ambient floor),
                                             * capped at VAD_RMS_THRESHOLD_MAX: the field room sat
                                             * at ~9500 RMS steady (fan/TV + 2.5x mic gain) — 20x
                                             * this value — and re-triggered every ~1.5s while
                                             * nobody spoke. */
#define VAD_RMS_THRESHOLD_MAX  14000        /* adaptive cap. The field room sits at ~9500 RMS
                                             * steady (speech peaks only 10~16k), so the cap must
                                             * stay below speech peaks — 14000 keeps the device
                                             * responsive while pushing the trigger above most of
                                             * the ambient. Residual noise captures are silently
                                             * rejected by the backend confidence gate. */
#define VAD_TRIGGER_CONSEC     3            /* 3 consecutive frames (~96ms) required to trigger */
#define VAD_PREROLL_SAMPLES    4000         /* 250 ms pre-roll to capture full wake word prefix */

#define ECHO_GUARD_MS          700          /* mic discarded after ANY playback: the amp + room
                                             * keep ringing for hundreds of ms; field showed VAD
                                             * re-triggering 330 ms after TTS end and Whisper
                                             * hallucinating the wake word from the tail. */

#define ACK_CACHE_BYTES        (96 * 1024)  /* "Yes?" WAV cache in PSRAM */

#define VOICE_MAX_RECORD_MS    15000        /* hard cap on dynamic voice capture (15.0s) */
#define UTTERANCE_MAX_MS       VOICE_MAX_RECORD_MS /* flexible wake capture (ends on silence or 15s) */
#define CMD_MAX_MS             VOICE_MAX_RECORD_MS /* flexible command capture (ends on silence or 15s) */
#define CMD_MAX_SAMPLES        (TOOL_AUDIO_SAMPLE_RATE * CMD_MAX_MS / 1000)
#define WAKE_SILENCE_MS        700          /* trailing silence for wake and one-shot utterances */
#define CMD_LEAD_MS            3500         /* initial silence / wait-for-speech timeout */
#define FOLLOWUP_LEAD_MS       6000         /* wait for another question after a spoken reply */
#define CMD_SILENCE_RMS        280          /* trailing silence baseline threshold */
#define VOICE_HTTP_TIMEOUT_MS  30000
#define VOICE_HTTP_RX_MAX      (2 * 1024 * 1024)  /* PSRAM */
#define VOICE_TTS_RX_INITIAL   (16 * 1024)        /* grows in PSRAM as WAV data arrives */
#define VOICE_TX_CHUNK         (4 * 1024)
#define VOICE_TTS_WAIT_MS      50

#define BEEP_ACK_FALLBACK_HZ   880
#define BEEP_ERR_HZ            220
#define BEEP_TIMEOUT_HZ        330
#define BEEP_MS                120
#define BEEP_VOL               0.4f

/* -----------------------------------------------------------------------
 * State
 * --------------------------------------------------------------------- */
static TaskHandle_t         s_voice_task     = NULL;
static StackType_t         *s_voice_stack    = NULL;  /* PSRAM-allocated */
static StaticTask_t        *s_voice_tcb      = NULL;  /* internal RAM */
typedef struct {
    char    *text;
    char     line1[17];
    char     line2[17];
    uint32_t turn_gen;
} voice_tts_job_t;
static QueueHandle_t        s_tts_queue      = NULL;
static TaskHandle_t         s_tts_task       = NULL;
static StackType_t         *s_tts_stack      = NULL;  /* PSRAM-allocated */
static StaticTask_t        *s_tts_tcb        = NULL;  /* internal RAM */
static StaticSemaphore_t    s_tts_init_buf;
static SemaphoreHandle_t    s_tts_init_mutex = NULL;
static StaticSemaphore_t    s_speech_mutex_buf;
static SemaphoreHandle_t    s_speech_mutex = NULL;
static volatile bool        s_running        = false;
static volatile bool        s_listen_enabled = true;  /* autonomous VAD listener toggle (always on by default) */
static volatile bool        s_remote_wake_requested = false;
static portMUX_TYPE         s_voice_mux      = portMUX_INITIALIZER_UNLOCKED;
static volatile bool        s_vad_busy       = false; /* VAD capture / STT / command window in flight */
static volatile bool        s_agent_turn_active = false; /* agent/outbound turn in flight */
static int64_t              s_turn_start_ms  = 0;     /* watchdog timer for active agent turn */
static uint32_t             s_next_turn_gen  = 0;     /* monotonic turn generation generator */
static uint32_t             s_active_turn_gen = 0;    /* currently active turn generation */
/* Protected by s_voice_mux. Only locally submitted voice turns may reopen the mic. */
static uint32_t             s_conversation_gen;
static int64_t              s_followup_deadline_ms;
static volatile uint32_t    s_aborted_gen    = 0;     /* highest aborted turn generation */
static volatile bool        s_has_aborted    = false; /* true once an abort has been issued */
static int64_t              s_mic_guard_until_ms = 0; /* post-playback echo guard deadline */
static int                  s_consec_http_failures = 0; /* debounce backend_discovery_invalidate */
static uint8_t             *s_ack_wav        = NULL;  /* "Yes?" cache */
static size_t               s_ack_wav_len    = 0;

static uint32_t voice_next_turn_gen_locked(void)
{
    s_next_turn_gen++;
    if (s_next_turn_gen == 0) {
        s_next_turn_gen = 1;
    }
    return s_next_turn_gen;
}

static uint32_t begin_turn(uint32_t turn_gen, bool from_mic, uint32_t parent_gen)
{
    int64_t now = esp_timer_get_time() / 1000;
    taskENTER_CRITICAL(&s_voice_mux);
    if (parent_gen && (parent_gen != s_conversation_gen || !s_listen_enabled || !s_running ||
                       (s_has_aborted && (int32_t)(s_aborted_gen - parent_gen) >= 0))) {
        taskEXIT_CRITICAL(&s_voice_mux);
        return 0;
    }
    if (turn_gen == 0) {
        turn_gen = voice_next_turn_gen_locked();
    }
    bool already_aborted = s_has_aborted && ((int32_t)(s_aborted_gen - turn_gen) >= 0);
    if (!already_aborted) {
        if (!s_agent_turn_active || (int32_t)(turn_gen - s_active_turn_gen) >= 0) {
            if (turn_gen != s_conversation_gen) {
                s_followup_deadline_ms = 0;
                s_conversation_gen = from_mic && s_listen_enabled ? turn_gen : 0;
            }
            s_agent_turn_active = true;
            s_active_turn_gen = turn_gen;
            s_turn_start_ms = now;
        }
    }
    taskEXIT_CRITICAL(&s_voice_mux);
    return turn_gen;
}

uint32_t voice_client_turn_begin(uint32_t turn_gen)
{
    return begin_turn(turn_gen, false, 0);
}

static bool followup_current(uint32_t gen)
{
    taskENTER_CRITICAL(&s_voice_mux);
    bool current = gen && gen == s_conversation_gen && s_listen_enabled &&
                   !(s_has_aborted && (int32_t)(s_aborted_gen - gen) >= 0);
    taskEXIT_CRITICAL(&s_voice_mux);
    return current;
}

/* Consume at most once, after playback's guard and before the window expires. */
static uint32_t take_followup(int64_t now, int64_t *deadline)
{
    uint32_t gen = 0;
    taskENTER_CRITICAL(&s_voice_mux);
    if (s_followup_deadline_ms && now >= s_mic_guard_until_ms) {
        *deadline = s_followup_deadline_ms;
        s_followup_deadline_ms = 0;
        if (now < *deadline && s_listen_enabled) {
            gen = s_conversation_gen;
        } else {
            s_conversation_gen = 0;
        }
    }
    taskEXIT_CRITICAL(&s_voice_mux);
    return gen;
}

static void cancel_conversation(void)
{
    taskENTER_CRITICAL(&s_voice_mux);
    s_conversation_gen = 0;
    s_followup_deadline_ms = 0;
    taskEXIT_CRITICAL(&s_voice_mux);
}

void voice_client_close_followup(uint32_t turn_gen)
{
    taskENTER_CRITICAL(&s_voice_mux);
    if (turn_gen && turn_gen == s_conversation_gen) {
        s_conversation_gen = 0;
        s_followup_deadline_ms = 0;
    }
    taskEXIT_CRITICAL(&s_voice_mux);
}

void voice_client_turn_finished(uint32_t turn_gen)
{
    if (turn_gen == 0) {
        return;
    }
    taskENTER_CRITICAL(&s_voice_mux);
    if (s_agent_turn_active && s_active_turn_gen == turn_gen) {
        s_agent_turn_active = false;
        s_active_turn_gen = 0;
        s_turn_start_ms = 0;
    }
    taskEXIT_CRITICAL(&s_voice_mux);
}

void voice_client_request_abort(uint32_t turn_gen)
{
    if (turn_gen == 0) {
        return;
    }
    bool updated = false;
    taskENTER_CRITICAL(&s_voice_mux);
    if (!s_has_aborted || (int32_t)(turn_gen - s_aborted_gen) > 0) {
        s_aborted_gen = turn_gen;
        s_has_aborted = true;
        updated = true;
    }
    if (s_agent_turn_active && (int32_t)(s_aborted_gen - s_active_turn_gen) >= 0) {
        s_agent_turn_active = false;
        s_active_turn_gen = 0;
        s_turn_start_ms = 0;
    }
    taskEXIT_CRITICAL(&s_voice_mux);
    if (updated) {
        ESP_LOGW(TAG, "Voice interruption requested — aborting turn gen=%lu",
                 (unsigned long)turn_gen);
    }
}

bool voice_client_is_turn_aborted(uint32_t turn_gen)
{
    if (turn_gen == 0) {
        return false;
    }
    bool aborted;
    taskENTER_CRITICAL(&s_voice_mux);
    aborted = s_has_aborted && ((int32_t)(s_aborted_gen - turn_gen) >= 0);
    taskEXIT_CRITICAL(&s_voice_mux);
    return aborted;
}

static uint32_t voice_abort_if_turn_active(void)
{
    uint32_t aborted_gen = 0;
    taskENTER_CRITICAL(&s_voice_mux);
    if (s_agent_turn_active && s_active_turn_gen != 0) {
        aborted_gen = s_active_turn_gen;
        if (!s_has_aborted || (int32_t)(aborted_gen - s_aborted_gen) > 0) {
            s_aborted_gen = aborted_gen;
            s_has_aborted = true;
        }
        s_agent_turn_active = false;
        s_active_turn_gen = 0;
        s_turn_start_ms = 0;
    }
    taskEXIT_CRITICAL(&s_voice_mux);
    return aborted_gen;
}

/* -----------------------------------------------------------------------
 * Signal Processing Helpers
 * --------------------------------------------------------------------- */

/* Zero-mean (AC) RMS calculation:
 * Measures true acoustic waveform energy without being misled by DC bias,
 * ground bounce, or power-rail noise from OLED/peripherals. */
static inline int32_t calc_ac_rms(const int16_t *samples, size_t count)
{
    if (count == 0) return 0;
    int64_t sum = 0;
    for (size_t i = 0; i < count; i++) {
        sum += samples[i];
    }
    int32_t mean = (int32_t)(sum / (int64_t)count);
    int64_t var_sum = 0;
    for (size_t i = 0; i < count; i++) {
        int32_t diff = (int32_t)samples[i] - mean;
        var_sum += (int64_t)diff * diff;
    }
    return (int32_t)sqrt((double)var_sum / (double)count);
}

/* Adaptive trigger threshold: fixed 420 was calibrated for a quiet room, but
 * the field room floor sits at ~9000 RMS (fan/TV + 2.5x mic gain), making the
 * device fire every ~1.5s on non-speech. The floor is measured by the always-
 * running mic feeder (s_mic_floor, see tool_audio.c); require a margin above it. */
static inline int32_t vad_trigger_threshold(void)
{
    int32_t floor = s_mic_floor;
    int32_t thr = floor + floor / 3;                           /* 1.33x floor */
    if (thr < VAD_SPEECH_RMS_START) thr = VAD_SPEECH_RMS_START;
    if (floor < VAD_RMS_THRESHOLD_MAX && thr > VAD_RMS_THRESHOLD_MAX) {
        thr = VAD_RMS_THRESHOLD_MAX;
    }
    if (thr <= floor) thr = floor + 300;
    return thr;
}

/* Arm the post-playback echo guard: drop mic input for ECHO_GUARD_MS so the
 * amp tail + room reverb can't trigger VAD (and then Whisper-hallucinate the
 * wake word from the TTS tail). */
static void mic_guard_start(uint32_t ms)
{
    int64_t until = esp_timer_get_time() / 1000 + (int64_t)ms;
    taskENTER_CRITICAL(&s_voice_mux);
    if (until > s_mic_guard_until_ms) {
        s_mic_guard_until_ms = until;
    }
    taskEXIT_CRITICAL(&s_voice_mux);
}

static bool mic_guard_active(void)
{
    taskENTER_CRITICAL(&s_voice_mux);
    int64_t until = s_mic_guard_until_ms;
    taskEXIT_CRITICAL(&s_voice_mux);
    return esp_timer_get_time() / 1000 < until;
}

/* -----------------------------------------------------------------------
 * HTTP helpers (PSRAM buffers)
 * --------------------------------------------------------------------- */

static void voice_backend_url(char *out, size_t out_sz, const char *path)
{
    char base[96];
    backend_discovery_base_url(base, sizeof(base));
    snprintf(out, out_sz, "%s%s", base, path);
}

typedef struct {
    uint8_t *buf;
    size_t len;
    size_t cap;
    size_t max_cap;   /* zero for fixed buffers */
    bool oom;
    char oled_line1[17];
    char oled_line2[17];
} rx_buf_t;

static esp_err_t rx_event_handler(esp_http_client_event_t *evt)
{
    rx_buf_t *rx = (rx_buf_t *)evt->user_data;
    if (rx == NULL) {
        return ESP_OK;
    }
    if (evt->event_id == HTTP_EVENT_ON_HEADER && evt->header_key && evt->header_value) {
        if (strcasecmp(evt->header_key, "X-OLED-Line1") == 0) {
            strncpy(rx->oled_line1, evt->header_value, sizeof(rx->oled_line1) - 1);
            rx->oled_line1[sizeof(rx->oled_line1) - 1] = '\0';
        } else if (strcasecmp(evt->header_key, "X-OLED-Line2") == 0) {
            strncpy(rx->oled_line2, evt->header_value, sizeof(rx->oled_line2) - 1);
            rx->oled_line2[sizeof(rx->oled_line2) - 1] = '\0';
        }
        return ESP_OK;
    }
    if (evt->event_id != HTTP_EVENT_ON_DATA || evt->data_len == 0 || rx->oom) {
        return ESP_OK;
    }
    size_t needed = rx->len + evt->data_len;
    if (needed > rx->cap) {
        if (needed > rx->max_cap) {
            rx->oom = true;
            return ESP_OK;
        }
        size_t cap = rx->cap;
        while (cap < needed) {
            cap *= 2;
        }
        uint8_t *buf = heap_caps_realloc(rx->buf, cap, MALLOC_CAP_SPIRAM);
        if (!buf) {
            rx->oom = true;
            return ESP_OK;
        }
        rx->buf = buf;
        rx->cap = cap;
    }
    memcpy(rx->buf + rx->len, evt->data, evt->data_len);
    rx->len += evt->data_len;
    return ESP_OK;
}

/* -----------------------------------------------------------------------
 * Ack: fetch "Yes?" once, keep in PSRAM
 * --------------------------------------------------------------------- */

static bool ack_fetch(void)
{
    s_ack_wav = heap_caps_calloc(1, ACK_CACHE_BYTES, MALLOC_CAP_SPIRAM);
    if (!s_ack_wav) {
        return false;
    }

    tool_audio_speaker_session_begin();   /* feeder parks for download too */
    bool ok = false;
    char *body = "{\"text\":\"Yes?\"}";
    char url[128];
    voice_backend_url(url, sizeof(url), "/api/voice/tts");
    rx_buf_t rx = { .buf = s_ack_wav, .len = 0, .cap = ACK_CACHE_BYTES, .oom = false };

    esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = VOICE_HTTP_TIMEOUT_MS,
        .event_handler = rx_event_handler,
        .user_data = &rx,
        .buffer_size = VOICE_TX_CHUNK,
        .buffer_size_tx = VOICE_TX_CHUNK,
        .crt_bundle_attach = esp_crt_bundle_attach,
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (!client) {
        tool_audio_speaker_session_end();
        return false;
    }
    esp_http_client_set_header(client, "Authorization", "Bearer " MIMI_BACKEND_API_KEY);
    esp_http_client_set_header(client, "Content-Type", "application/json");
    esp_http_client_set_post_field(client, body, (int)strlen(body));
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);

    if (err == ESP_OK && status == 200 && !rx.oom && rx.len > 44) {
        s_ack_wav_len = rx.len;
        ESP_LOGI(TAG, "ack WAV cached (%u bytes)", (unsigned)s_ack_wav_len);
        ok = true;
    } else {
        ESP_LOGW(TAG, "ack fetch failed (err=%s status=%d) — will beep instead",
                 esp_err_to_name(err), status);
        free(s_ack_wav);
        s_ack_wav = NULL;
    }
    tool_audio_speaker_session_end();
    return ok;
}

static void queue_wake_notification(const char *text)
{
    mimi_msg_t msg = { .channel = MIMI_CHAN_TG_NOTICE };
    strlcpy(msg.chat_id, telegram_get_last_chat_id(), sizeof(msg.chat_id));
    if (!msg.chat_id[0]) return;

    msg.content = strdup(text);
    if (!msg.content || message_bus_try_push_outbound(&msg) != ESP_OK) {
        free(msg.content);
        ESP_LOGW(TAG, "Dropped Telegram wake notification (no memory or outbound queue full)");
    }
}

static void ack_play(void)
{
    if (s_ack_wav) {
        tool_audio_play_wav(s_ack_wav, s_ack_wav_len);
    } else {
        tool_audio_beep(BEEP_ACK_FALLBACK_HZ, BEEP_MS, BEEP_VOL);
    }
}

/* -----------------------------------------------------------------------
 * STT: POST raw PCM → {"text": ..., "raw_text": ..., "wake_matched": ...}
 * --------------------------------------------------------------------- */

bool voice_client_transcribe_with_mode(const int16_t *pcm, size_t samples,
                                       const char *stt_mode, voice_stt_result_t *out_res)
{
    if (!out_res) return false;
    memset(out_res, 0, sizeof(*out_res));
    if (!pcm || samples == 0) return false;

    size_t body_len = samples * sizeof(int16_t);
    rx_buf_t *rx = heap_caps_calloc(1, sizeof(rx_buf_t), MALLOC_CAP_SPIRAM);
    if (!rx) return false;
    rx->cap = 8 * 1024;
    rx->buf = heap_caps_calloc(1, rx->cap, MALLOC_CAP_SPIRAM);
    if (!rx->buf) {
        free(rx);
        return false;
    }

    char url[128];
    voice_backend_url(url, sizeof(url), "/api/voice/transcribe");

    esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = VOICE_HTTP_TIMEOUT_MS,
        .event_handler = rx_event_handler,
        .user_data = rx,
        .buffer_size = VOICE_TX_CHUNK,
        .buffer_size_tx = VOICE_TX_CHUNK,
        .crt_bundle_attach = esp_crt_bundle_attach,
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (!client) {
        free(rx->buf);
        free(rx);
        return false;
    }
    esp_http_client_set_header(client, "Authorization", "Bearer " MIMI_BACKEND_API_KEY);
    esp_http_client_set_header(client, "Content-Type", "application/octet-stream");
    if (stt_mode && stt_mode[0] != '\0') {
        esp_http_client_set_header(client, "X-STT-Mode", stt_mode);
    }
    {
        char rate_hdr[12];
        snprintf(rate_hdr, sizeof(rate_hdr), "%d", TOOL_AUDIO_SAMPLE_RATE);
        esp_http_client_set_header(client, "X-Audio-Rate", rate_hdr);
    }
    esp_http_client_set_post_field(client, (const char *)pcm, (int)body_len);

    uint32_t t0 = (uint32_t)(esp_timer_get_time() / 1000);
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);
    uint32_t dt = (uint32_t)(esp_timer_get_time() / 1000) - t0;

    bool ok = false;
    if (err == ESP_OK && status == 200 && !rx->oom && rx->len > 0) {
        rx->buf[rx->len < rx->cap - 1 ? rx->len : rx->cap - 1] = '\0';
        cJSON *j = cJSON_Parse((const char *)rx->buf);
        if (j) {
            cJSON *w_match = cJSON_GetObjectItem(j, "wake_matched");
            if (cJSON_IsBool(w_match)) {
                out_res->wake_matched = cJSON_IsTrue(w_match);
            }
            cJSON *w_word = cJSON_GetObjectItem(j, "wake_word");
            if (cJSON_IsString(w_word) && w_word->valuestring[0] != '\0') {
                out_res->wake_word = strdup(w_word->valuestring);
            }
            cJSON *t = cJSON_GetObjectItem(j, "text");
            if (cJSON_IsString(t) && t->valuestring[0] != '\0') {
                out_res->text = strdup(t->valuestring);
            }
            cJSON *raw = cJSON_GetObjectItem(j, "raw_text");
            if (cJSON_IsString(raw) && raw->valuestring[0] != '\0') {
                out_res->raw_text = strdup(raw->valuestring);
            }
            cJSON_Delete(j);
            ok = true;
            s_consec_http_failures = 0;
            ESP_LOGI(TAG, "STT %u ms, %u -> %u bytes: wake=%d ('%s'), cmd='%.60s', raw='%.60s'",
                     (unsigned)dt, (unsigned)body_len, (unsigned)rx->len,
                     out_res->wake_matched,
                     out_res->wake_word ? out_res->wake_word : "",
                     out_res->text ? out_res->text : "",
                     out_res->raw_text ? out_res->raw_text : "");
        }
    } else {
        ESP_LOGE(TAG, "STT FAILED: err=%s status=%d oom=%d len=%u (%u ms)",
                 esp_err_to_name(err), status, rx->oom, (unsigned)rx->len, (unsigned)dt);
        if (++s_consec_http_failures >= 3) {
            s_consec_http_failures = 0;
            backend_discovery_invalidate();
        }
    }

    free(rx->buf);
    free(rx);
    return ok;
}

bool voice_client_transcribe_full(const int16_t *pcm, size_t samples, voice_stt_result_t *out_res)
{
    return voice_client_transcribe_with_mode(pcm, samples, "wake", out_res);
}

char *voice_client_transcribe(const int16_t *pcm, size_t samples)
{
    voice_stt_result_t res;
    if (!voice_client_transcribe_with_mode(pcm, samples, "command", &res)) {
        return NULL;
    }
    char *ret = NULL;
    if (res.text && res.text[0] != '\0') {
        ret = res.text;
        res.text = NULL;
    } else if (res.raw_text && res.raw_text[0] != '\0') {
        ret = res.raw_text;
        res.raw_text = NULL;
    }
    free(res.text);
    free(res.raw_text);
    free(res.wake_word);
    return ret;
}

char *voice_client_vision_query_full(const uint8_t *jpeg_data, size_t jpeg_len, const char *query,
                                     char *out_l1, size_t l1_sz, char *out_l2, size_t l2_sz,
                                     const char *origin, const char *chat_id)
{
    if (out_l1 && l1_sz > 0) out_l1[0] = '\0';
    if (out_l2 && l2_sz > 0) out_l2[0] = '\0';
    if (!jpeg_data || jpeg_len == 0) return NULL;

    rx_buf_t *rx = heap_caps_calloc(1, sizeof(rx_buf_t), MALLOC_CAP_SPIRAM);
    if (!rx) return NULL;
    rx->cap = 16 * 1024;
    rx->buf = heap_caps_calloc(1, rx->cap, MALLOC_CAP_SPIRAM);
    if (!rx->buf) {
        free(rx);
        return NULL;
    }

    char url[160];
    voice_backend_url(url, sizeof(url), origin ? "/api/camera/routed-vision-query" : "/api/camera/vision-query");

    esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = 40000,
        .event_handler = rx_event_handler,
        .user_data = rx,
        .buffer_size = 4096,
        .buffer_size_tx = 4096,
        .crt_bundle_attach = esp_crt_bundle_attach,
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (!client) {
        free(rx->buf);
        free(rx);
        return NULL;
    }

    esp_http_client_set_header(client, "Authorization", "Bearer " MIMI_BACKEND_API_KEY);
    esp_http_client_set_header(client, "Content-Type", "image/jpeg");
    if (origin) {
        esp_http_client_set_header(client, "X-Photo-Origin", origin);
        if (chat_id && chat_id[0]) {
            esp_http_client_set_header(client, "X-Photo-Chat-Id", chat_id);
        }
    }

    uint8_t mac[6] = {0};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    char dev_id[32];
    snprintf(dev_id, sizeof(dev_id), "ESP-%02X%02X%02X%02X%02X%02X",
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    esp_http_client_set_header(client, "X-Device-Id", dev_id);

    /* If query provided, base64-encode it into X-Query-B64 header */
    if (query && query[0] != '\0') {
        size_t qlen = strlen(query);
        size_t b64_max = ((qlen + 2) / 3) * 4 + 4;
        char *b64_buf = (char *)malloc(b64_max);
        if (b64_buf) {
            size_t olen = 0;
            if (mbedtls_base64_encode((unsigned char *)b64_buf, b64_max, &olen,
                                      (const unsigned char *)query, qlen) == 0) {
                b64_buf[olen] = '\0';
                esp_http_client_set_header(client, "X-Query-B64", b64_buf);
            }
            free(b64_buf);
        }
    }

    esp_http_client_set_post_field(client, (const char *)jpeg_data, (int)jpeg_len);

    uint32_t t0 = (uint32_t)(esp_timer_get_time() / 1000);
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);
    uint32_t dt = (uint32_t)(esp_timer_get_time() / 1000) - t0;

    char *reply = NULL;
    if (err == ESP_OK && status == 200 && !rx->oom && rx->len > 0) {
        rx->buf[rx->len < rx->cap - 1 ? rx->len : rx->cap - 1] = '\0';
        cJSON *j = cJSON_Parse((const char *)rx->buf);
        if (j) {
            cJSON *rep_item = cJSON_GetObjectItem(j, "reply");
            bool allow_reply = !origin || strcmp(origin, "button") == 0 ||
                               cJSON_IsTrue(cJSON_GetObjectItem(j, "ok"));
            if (allow_reply && cJSON_IsString(rep_item) && rep_item->valuestring[0] != '\0') {
                reply = strdup(rep_item->valuestring);
            }
            if (out_l1 && l1_sz > 0) {
                cJSON *l1_item = cJSON_GetObjectItem(j, "oled_l1");
                if (cJSON_IsString(l1_item) && l1_item->valuestring[0] != '\0') {
                    strncpy(out_l1, l1_item->valuestring, l1_sz - 1);
                    out_l1[l1_sz - 1] = '\0';
                }
            }
            if (out_l2 && l2_sz > 0) {
                cJSON *l2_item = cJSON_GetObjectItem(j, "oled_l2");
                if (cJSON_IsString(l2_item) && l2_item->valuestring[0] != '\0') {
                    strncpy(out_l2, l2_item->valuestring, l2_sz - 1);
                    out_l2[l2_sz - 1] = '\0';
                }
            }
            cJSON_Delete(j);
        }
        ESP_LOGI(TAG, "Vision query OK in %u ms (%u bytes img): '%.60s' (OLED: '%s' / '%s')",
                 (unsigned)dt, (unsigned)jpeg_len, reply ? reply : "",
                 out_l1 ? out_l1 : "", out_l2 ? out_l2 : "");
    } else {
        ESP_LOGE(TAG, "Vision query FAILED: err=%s status=%d len=%u (%u ms)",
                 esp_err_to_name(err), status, (unsigned)rx->len, (unsigned)dt);
        if (err != ESP_OK || status >= 500) {
            backend_discovery_invalidate();
        }
    }

    free(rx->buf);
    free(rx);
    return reply;
}

char *voice_client_vision_query(const uint8_t *jpeg_data, size_t jpeg_len, const char *query)
{
    return voice_client_vision_query_full(jpeg_data, jpeg_len, query, NULL, 0, NULL, 0, NULL, NULL);
}

/* -----------------------------------------------------------------------
 * TTS speak: text → WAV → speaker
 * --------------------------------------------------------------------- */

static void word_wrap_oled(const char *text, char *l1, size_t l1_sz, char *l2, size_t l2_sz)
{
    if (l1 && l1_sz > 0) l1[0] = '\0';
    if (l2 && l2_sz > 0) l2[0] = '\0';
    if (!text || !*text || !l1 || !l2) return;

    size_t tlen = strlen(text);
    if (tlen < l1_sz) {
        strncpy(l1, text, l1_sz - 1);
        l1[l1_sz - 1] = '\0';
        return;
    }

    /* Find last space before index 16 */
    int split1 = 16;
    while (split1 > 0 && text[split1] != ' ' && text[split1] != '\0') {
        split1--;
    }
    if (split1 == 0) {
        split1 = 16; /* No space found in first 16 chars, hard break */
    }

    int copy1 = split1 < (int)l1_sz ? split1 : (int)l1_sz - 1;
    strncpy(l1, text, copy1);
    l1[copy1] = '\0';

    /* Advance past spaces for line 2 */
    const char *p2 = text + split1;
    while (*p2 == ' ') p2++;

    if (*p2) {
        int split2 = 16;
        size_t rem = strlen(p2);
        if (rem < (size_t)split2) {
            split2 = (int)rem;
        } else {
            while (split2 > 0 && p2[split2] != ' ' && p2[split2] != '\0') {
                split2--;
            }
            if (split2 == 0) split2 = 16;
        }
        int copy2 = split2 < (int)l2_sz ? split2 : (int)l2_sz - 1;
        strncpy(l2, p2, copy2);
        l2[copy2] = '\0';
    }
}

typedef struct {
    char text[TTS_SEGMENT_MAX_BYTES + 1];
    uint32_t turn_gen;
} tts_segment_request_t;

typedef struct {
    uint8_t *wav;
    size_t len;
    char line1[17];
    char line2[17];
    bool silent;
} tts_segment_audio_t;

static tts_segment_audio_t voice_tts_fetch(const tts_segment_request_t *request)
{
    tts_segment_audio_t audio = {0};
    cJSON *j = cJSON_CreateObject();
    if (!j) return audio;
    cJSON_AddStringToObject(j, "text", request->text);
    char *body = cJSON_PrintUnformatted(j);
    cJSON_Delete(j);
    if (!body) return audio;

    rx_buf_t rx = {
        .buf = heap_caps_malloc(VOICE_TTS_RX_INITIAL, MALLOC_CAP_SPIRAM),
        .cap = VOICE_TTS_RX_INITIAL,
        .max_cap = VOICE_HTTP_RX_MAX,
    };
    if (!rx.buf) {
        free(body);
        return audio;
    }

    char url[128];
    voice_backend_url(url, sizeof(url), "/api/voice/tts");
    esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = VOICE_HTTP_TIMEOUT_MS,
        .event_handler = rx_event_handler,
        .user_data = &rx,
        .buffer_size = VOICE_TX_CHUNK,
        .buffer_size_tx = VOICE_TX_CHUNK,
        .crt_bundle_attach = esp_crt_bundle_attach,
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (!client) {
        free(rx.buf);
        free(body);
        return audio;
    }
    esp_http_client_set_header(client, "Authorization", "Bearer " MIMI_BACKEND_API_KEY);
    esp_http_client_set_header(client, "Content-Type", "application/json");
    esp_http_client_set_post_field(client, body, (int)strlen(body));

    uint32_t t0 = (uint32_t)(esp_timer_get_time() / 1000);
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);
    uint32_t dt = (uint32_t)(esp_timer_get_time() / 1000) - t0;
    free(body);

    if (err == ESP_OK && status == 200 && !rx.oom && rx.len > 44) {
        audio.wav = rx.buf;
        audio.len = rx.len;
        memcpy(audio.line1, rx.oled_line1, sizeof(audio.line1));
        memcpy(audio.line2, rx.oled_line2, sizeof(audio.line2));
        ESP_LOGI(TAG, "TTS segment ready in %lu ms (%u WAV bytes)",
                 (unsigned long)dt, (unsigned)audio.len);
        return audio;
    }
    /* Production TTS uses 400 for text emptied by sanitization (e.g. emoji). */
    audio.silent = err == ESP_OK && status == 400;
    if (!audio.silent) {
        ESP_LOGE(TAG, "TTS FAILED: err=%s status=%d oom=%d len=%u (%u ms)",
                 esp_err_to_name(err), status, rx.oom, (unsigned)rx.len, (unsigned)dt);
    }
    free(rx.buf);
    return audio;
}

/* One reusable worker downloads only the segment requested by playback.
 * s_speech_mutex serializes utterances and s_voice_mux protects the slot. */
typedef enum {
    TTS_PREFETCH_IDLE,
    TTS_PREFETCH_FETCHING,
    TTS_PREFETCH_READY,
    TTS_PREFETCH_ABANDONED,
} tts_prefetch_state_t;

static QueueHandle_t s_tts_prefetch_requests;
static tts_prefetch_state_t s_tts_prefetch_state;
static tts_segment_audio_t s_tts_prefetch_audio;
static TaskHandle_t s_tts_prefetch_task;
static StaticTask_t s_tts_prefetch_tcb;

static void voice_tts_prefetch_worker(void *arg)
{
    (void)arg;
    for (;;) {
        tts_segment_request_t request;
        xQueueReceive(s_tts_prefetch_requests, &request, portMAX_DELAY);
        tts_segment_audio_t audio = {0};
        if (!voice_client_is_turn_aborted(request.turn_gen)) {
            audio = voice_tts_fetch(&request);
        }
        taskENTER_CRITICAL(&s_voice_mux);
        if (s_tts_prefetch_state == TTS_PREFETCH_ABANDONED) {
            s_tts_prefetch_state = TTS_PREFETCH_IDLE;
        } else {
            s_tts_prefetch_audio = audio;
            s_tts_prefetch_state = TTS_PREFETCH_READY;
            audio.wav = NULL; /* Playback owns the result now. */
        }
        taskEXIT_CRITICAL(&s_voice_mux);
        free(audio.wav);
    }
}

static bool voice_tts_prefetch_start(void)
{
    if (s_tts_prefetch_task) return true;
    if (!s_tts_prefetch_requests) {
        s_tts_prefetch_requests = xQueueCreate(1, sizeof(tts_segment_request_t));
    }
    if (!s_tts_prefetch_requests) return false;
    StackType_t *stack = heap_caps_malloc(VOICE_TTS_TASK_STACK, MALLOC_CAP_SPIRAM);
    if (!stack) return false;
    s_tts_prefetch_task = xTaskCreateStatic(voice_tts_prefetch_worker, "tts_prefetch",
                                           VOICE_TTS_TASK_STACK, NULL,
                                           VOICE_TTS_TASK_PRIO, stack, &s_tts_prefetch_tcb);
    if (!s_tts_prefetch_task) {
        free(stack);
        return false;
    }
    return true;
}

static void voice_tts_prefetch_abandon(void)
{
    uint8_t *discard = NULL;
    taskENTER_CRITICAL(&s_voice_mux);
    if (s_tts_prefetch_state == TTS_PREFETCH_READY) {
        discard = s_tts_prefetch_audio.wav;
        s_tts_prefetch_audio = (tts_segment_audio_t){0};
        s_tts_prefetch_state = TTS_PREFETCH_IDLE;
    } else if (s_tts_prefetch_state == TTS_PREFETCH_FETCHING) {
        s_tts_prefetch_state = TTS_PREFETCH_ABANDONED;
    }
    taskEXIT_CRITICAL(&s_voice_mux);
    free(discard);
}

static bool voice_tts_prefetch_submit(const tts_segment_request_t *request)
{
    if (!voice_tts_prefetch_start()) return false;
    taskENTER_CRITICAL(&s_voice_mux);
    bool idle = s_tts_prefetch_state == TTS_PREFETCH_IDLE;
    if (idle) s_tts_prefetch_state = TTS_PREFETCH_FETCHING;
    taskEXIT_CRITICAL(&s_voice_mux);
    if (!idle) return false;
    if (xQueueSend(s_tts_prefetch_requests, request, 0) == pdTRUE) return true;

    taskENTER_CRITICAL(&s_voice_mux);
    s_tts_prefetch_state = TTS_PREFETCH_IDLE;
    taskEXIT_CRITICAL(&s_voice_mux);
    return false;
}

static tts_segment_audio_t voice_tts_prefetch_take(uint32_t turn_gen)
{
    while (!voice_client_is_turn_aborted(turn_gen)) {
        taskENTER_CRITICAL(&s_voice_mux);
        if (s_tts_prefetch_state == TTS_PREFETCH_READY) {
            tts_segment_audio_t audio = s_tts_prefetch_audio;
            s_tts_prefetch_audio = (tts_segment_audio_t){0};
            s_tts_prefetch_state = TTS_PREFETCH_IDLE;
            taskEXIT_CRITICAL(&s_voice_mux);
            return audio;
        }
        taskEXIT_CRITICAL(&s_voice_mux);
        vTaskDelay(pdMS_TO_TICKS(VOICE_TTS_WAIT_MS));
    }
    return (tts_segment_audio_t){0};
}

static bool voice_tts_next_segment(const char **cursor, tts_segment_request_t *request)
{
    const char *text = *cursor;
    while (isspace((unsigned char)*text)) text++;
    if (!*text) return false;
    size_t len = tts_segment_length(text);
    memcpy(request->text, text, len);
    request->text[len] = '\0';
    *cursor = text + len;
    return true;
}

static void word_wrap_oled(const char *text, char *l1, size_t l1_sz, char *l2, size_t l2_sz);

static bool voice_play_tts_segments(const char *text, uint32_t turn_gen, bool use_backend_summary)
{
    const char *cursor = text;
    tts_segment_request_t current = {.turn_gen = turn_gen};
    bool prefetched = false;
    bool played = false;
    unsigned segment_number = 0;

    if (!voice_tts_next_segment(&cursor, &current)) return false;
    do {
        if (voice_client_is_turn_aborted(turn_gen)) return false;
        tts_segment_audio_t audio = prefetched ? voice_tts_prefetch_take(turn_gen)
                                               : voice_tts_fetch(&current);
        if (voice_client_is_turn_aborted(turn_gen)) {
            free(audio.wav);
            return false;
        }
        if (!audio.wav && !audio.silent) {
            display_status_set("Voice err", "check backend");
            if (++s_consec_http_failures >= 3) {
                s_consec_http_failures = 0;
                backend_discovery_invalidate();
            }
            tool_audio_beep(BEEP_ERR_HZ, BEEP_MS * 2, BEEP_VOL);
            return false;
        }

        segment_number++;
        tts_segment_request_t next = {.turn_gen = turn_gen};
        bool has_next = voice_tts_next_segment(&cursor, &next);
        /* Submit before blocking on I2S so HTTP and playback overlap. */
        prefetched = audio.wav && has_next && voice_tts_prefetch_submit(&next);
        if (audio.wav) {
            s_consec_http_failures = 0;
            if (!played && use_backend_summary && !display_status_is_held() &&
                (audio.line1[0] || audio.line2[0])) {
                display_status_set_text_timed(audio.line1, audio.line2, 8000);
            }
            ESP_LOGI(TAG, "Playing TTS segment %u%s", segment_number,
                     prefetched ? " while fetching the next segment" : "");
            esp_err_t err = tool_audio_play_wav_turn(audio.wav, audio.len, turn_gen);
            free(audio.wav);
            if (err != ESP_OK) {
                if (!voice_client_is_turn_aborted(turn_gen)) {
                    ESP_LOGE(TAG, "WAV playback failed: %s", esp_err_to_name(err));
                }
                return false;
            }
            played = true;
        }
        if (!has_next) break;
        current = next;
    } while (true);
    return played;
}

static bool voice_speak_internal(const char *text, const char *display_l1,
                                 const char *display_l2, uint32_t turn_gen)
{
    if (voice_client_is_turn_aborted(turn_gen)) return false;

    /* Update OLED immediately before blocking on HTTP TTS synthesis. */
    bool has_display = (display_l1 && display_l1[0]) || (display_l2 && display_l2[0]);
    if (has_display) {
        display_status_set_text_timed(display_l1 ? display_l1 : "", display_l2 ? display_l2 : "", 8000);
    } else if (!display_status_is_held()) {
        char l1[17] = {0};
        char l2[17] = {0};
        word_wrap_oled(text, l1, sizeof(l1), l2, sizeof(l2));
        display_status_set_text_timed(l1, l2, 8000);
    }

    char *truncated = NULL;
    size_t leading_len = tts_utterance_length(text);
    if (text[leading_len]) {
        truncated = heap_caps_malloc(leading_len + sizeof("…"), MALLOC_CAP_SPIRAM);
        if (!truncated) return false;
        memcpy(truncated, text, leading_len);
        memcpy(truncated + leading_len, "…", sizeof("…"));
        text = truncated;
    }

    tool_audio_speaker_session_begin();
    bool played = voice_play_tts_segments(text, turn_gen, !has_display);
    voice_tts_prefetch_abandon();
    tool_audio_speaker_session_end();
    free(truncated);
    if (!voice_client_is_turn_aborted(turn_gen)) {
        display_status_extend_hold(5000);
    }
    return played;
}

/* -----------------------------------------------------------------------
 * Command phase: capture → STT → agent bus (used for 2-step wake)
 * --------------------------------------------------------------------- */

static void voice_run_command(uint32_t parent_gen, int64_t followup_deadline_ms)
{
    /* Playback has drained TX DMA. Flush stale mic samples before arming. */
    tool_audio_clear_cache();

    if (!tool_audio_capture_arm(CMD_MAX_SAMPLES)) {
        ESP_LOGW(TAG, "command capture could not arm (bus busy)");
        tool_audio_clear_cache();
        s_vad_busy = false;
        display_status_idle();
        return;
    }

    display_status_set(parent_gen ? "Your turn" : "Listening...", "Say command");
    int16_t scratch[VAD_CHUNK_SAMPLES];
    size_t filled = 0, total = 0, analyzed = 0;
    size_t speech_begin = 0, speech_end = 0;
    int64_t start_ms = esp_timer_get_time() / 1000;
    int64_t lead_ms = parent_gen ? followup_deadline_ms - start_ms : CMD_LEAD_MS;
    command_endpoint_t endpoint = {0};
    ESP_LOGI(TAG, "[CMD] %s listening (start within %lld ms, silence %d ms)",
             parent_gen ? "follow-up" : "initial", (long long)lead_ms, COMMAND_TRAILING_MS);

    bool capturing = true;
    while (capturing && s_running && !tool_audio_is_manual_active() && !tool_audio_is_speaker_busy() &&
           (!parent_gen || followup_current(parent_gen))) {
        size_t written = 0;
        bool full = false;
        capturing = tool_audio_rx_read(scratch + filled, VAD_CHUNK_SAMPLES - filled,
                                       &written, &total, &full, VAD_CHUNK_MS);
        int64_t elapsed = esp_timer_get_time() / 1000 - start_ms;
        filled += written;
        if (filled == VAD_CHUNK_SAMPLES) {
            analyzed += filled;
            bool loud = calc_ac_rms(scratch, filled) >= vad_trigger_threshold();
            bool first = !endpoint.heard_speech;
            if (command_endpoint_frame(&endpoint, loud, elapsed)) {
                if (first) speech_begin = analyzed - COMMAND_ONSET_FRAMES * VAD_CHUNK_SAMPLES;
                speech_end = analyzed;
            }
            filled = 0;
        }
        command_status_t status = command_endpoint_status(&endpoint, elapsed, lead_ms);
        if (status != COMMAND_LISTEN || full || elapsed >= CMD_MAX_MS) break;
    }

    tool_audio_capture_disarm();
    if (!s_running || tool_audio_was_capture_preempted() || tool_audio_is_manual_active() ||
        tool_audio_is_speaker_busy() || (parent_gen && !followup_current(parent_gen))) {
        ESP_LOGI(TAG, "[CMD] interrupted; discarding partial capture");
        s_vad_busy = false;
        display_status_idle();
        return;
    }
    if (!endpoint.heard_speech) {
        ESP_LOGI(TAG, "[CMD] no speech before timeout; returning to wake listener");
        if (!parent_gen) {
            telegram_send_to_last_chat("⏱️ Listening timed out (no speech heard).");
            tool_audio_beep(BEEP_TIMEOUT_HZ, BEEP_MS, BEEP_VOL);
        }
        tool_audio_clear_cache();
        s_vad_busy = false;
        display_status_idle();
        return;
    }
    uint32_t dur = (uint32_t)(esp_timer_get_time() / 1000) - (uint32_t)start_ms;
    ESP_LOGI(TAG, "[CMD] captured %u samples (%u ms)", (unsigned)total, (unsigned)dur);

    if (total < TOOL_AUDIO_SAMPLE_RATE / 2) {
        ESP_LOGW(TAG, "command capture too short (< 500ms)");
        telegram_send_to_last_chat("⚠️ Command too short or unclear.");
        tool_audio_beep(BEEP_TIMEOUT_HZ, BEEP_MS, BEEP_VOL);
        tool_audio_clear_cache();
        s_vad_busy = false;
        display_status_idle();
        return;
    }

    size_t samples = 0;
    const int16_t *pcm = tool_audio_get_last_capture(&samples, &dur);
    if (!pcm) {
        tool_audio_clear_cache();
        s_vad_busy = false;
        display_status_idle();
        return;
    }

    /* Avoid diluting a short word with seconds of leading and trailing quiet
     * at the backend RMS gate. Preserve 250 ms of context on both sides. */
    size_t offset = speech_begin > VAD_PREROLL_SAMPLES ? speech_begin - VAD_PREROLL_SAMPLES : 0;
    size_t end = speech_end + VAD_PREROLL_SAMPLES;
    if (end > samples) end = samples;
    if (end <= offset) {
        s_vad_busy = false;
        display_status_idle();
        return;
    }
    pcm += offset;
    samples = end - offset;
    ESP_LOGI(TAG, "[CMD] sending %u samples to STT (recorded %u ms)", (unsigned)samples, (unsigned)dur);

    voice_stt_result_t stt_res = {0};
    bool ok = voice_client_transcribe_with_mode(pcm, samples, "command", &stt_res);
    if (!ok) {
        ESP_LOGW(TAG, "transcript failed or backend unavailable");
        telegram_send_to_last_chat("⚠️ Speech recognition failed or backend unavailable.");
        tool_audio_beep(BEEP_TIMEOUT_HZ, BEEP_MS, BEEP_VOL);
        tool_audio_clear_cache();
        s_vad_busy = false;
        display_status_idle();
        return;
    }

    /* Extract actual command:
     * - If wake_matched and text is non-empty: user gave a command.
     * - If wake_matched but text is empty: user ONLY repeated wake word ("米米"), no command!
     * - If !wake_matched and raw_text is non-empty: user gave a direct command ("开灯").
     */
    char *cmd_text = NULL;
    if (stt_res.wake_matched) {
        if (stt_res.text && strlen(stt_res.text) > 0) {
            cmd_text = strdup(stt_res.text);
        } else {
            ESP_LOGW(TAG, "[CMD] only wake word ('%s') heard during command phase — no command given",
                     stt_res.wake_word ? stt_res.wake_word : "mimi");
        }
    } else {
        if (stt_res.raw_text && strlen(stt_res.raw_text) > 0) {
            cmd_text = strdup(stt_res.raw_text);
        }
    }

    free(stt_res.text);
    free(stt_res.raw_text);
    free(stt_res.wake_word);

    if (!cmd_text || strlen(cmd_text) < 1) {
        ESP_LOGW(TAG, "no valid command text — clearing cache and returning to listen");
        if (cmd_text) free(cmd_text);
        telegram_send_to_last_chat("⚠️ Didn't catch that. Please speak again.");
        tool_audio_beep(BEEP_TIMEOUT_HZ, BEEP_MS, BEEP_VOL);
        tool_audio_clear_cache();
        s_vad_busy = false;
        display_status_idle();
        return;
    }

    if (parent_gen && !followup_current(parent_gen)) {
        ESP_LOGI(TAG, "[CMD] follow-up closed");
        free(cmd_text);
        tool_audio_ring_flush();
        s_vad_busy = false;
        display_status_idle();
        return;
    }

    /* Queue agent work first so LLM processing runs in parallel with Telegram echo */
    char *you_msg = NULL;
    size_t you_sz = strlen("🗣️ You: \"\"") + strlen(cmd_text) + 1;
    you_msg = malloc(you_sz);
    if (you_msg) {
        snprintf(you_msg, you_sz, "🗣️ You: \"%s\"", cmd_text);
    }

    uint32_t new_gen = begin_turn(0, true, parent_gen);
    if (!new_gen) {
        free(cmd_text);
        free(you_msg);
        s_vad_busy = false;
        display_status_idle();
        return;
    }
    mimi_msg_t msg = {0};
    strlcpy(msg.channel, MIMI_CHAN_SYSTEM, sizeof(msg.channel));
    strlcpy(msg.chat_id, "voice", sizeof(msg.chat_id));
    msg.content = cmd_text;                    /* bus takes ownership */
    msg.turn_gen = new_gen;
    display_status_set(MIMI_AGENT_WORKING_STATUS, "");
    esp_err_t perr = message_bus_push_inbound(&msg);
    if (perr != ESP_OK) {
        ESP_LOGE(TAG, "inbound push failed: %s", esp_err_to_name(perr));
        free(cmd_text);
        voice_client_turn_finished(new_gen);
        tool_audio_clear_cache();
        s_vad_busy = false;
        display_status_idle();
    } else {
        ESP_LOGI(TAG, "transcript queued to agent (gen=%lu)", (unsigned long)new_gen);
        s_vad_busy = false;
        if (you_msg) {
            telegram_send_to_last_chat(you_msg);
        }
    }
    free(you_msg);
}

/* -----------------------------------------------------------------------
 * VAD Wake listener task
 * --------------------------------------------------------------------- */

static void voice_task(void *arg)
{
    int16_t vad_chunk[VAD_CHUNK_SAMPLES];
    size_t  vad_filled = 0;
    int     consec_speech = 0;

    /* ---- listen diagnostics (rate-limited) ---- */
    uint32_t dbg_frames   = 0;
    uint64_t dbg_rms_sum  = 0;
    int32_t  dbg_rms_peak = 0;
    uint32_t dbg_loud     = 0;
    uint32_t dbg_empties  = 0;
    int64_t  dbg_last_report_ms = esp_timer_get_time() / 1000;
    bool     was_paused = false;

    ESP_LOGI(TAG, "software wake listener running — say \"Hey ESPET\" or \"ESPET\" (sounds like \"Expert\") "
                  "(adaptive VAD: feeder floor, base thr=%d, x1.33)",
             VAD_SPEECH_RMS_START);

    while (s_running) {
        /* Handle remote wake trigger (e.g., Thumbs-Up gesture) before VAD idle check */
        if (s_remote_wake_requested && !s_vad_busy && !tool_audio_is_speaker_busy() &&
            !tool_audio_is_busy() && !tool_audio_is_manual_active()) {
            s_remote_wake_requested = false;
            s_vad_busy = true;
            ESP_LOGI(TAG, "*** REMOTE WAKE TRIGGERED — playing 'Yes?' and listening for command ***");
            display_status_set("Listening...", "");
            tool_camera_stream_pause_for_voice(true);
            queue_wake_notification("👍 Gesture wake! Listening for your command...");
            ack_play();
            voice_run_command(0, 0);
            tool_camera_stream_pause_for_voice(false);
            s_vad_busy = false;
            continue;
        }

        /* When autonomous VAD listening is disabled, sleep quietly without sampling or logging */
        if (!s_listen_enabled) {
            vTaskDelay(pdMS_TO_TICKS(150));
            continue;
        }

        /* ---- 5-second debug report & watchdog ---- */
        int64_t now = esp_timer_get_time() / 1000;
        if (now - dbg_last_report_ms >= 5000) {
            uint32_t avg = dbg_frames ? (uint32_t)(dbg_rms_sum / dbg_frames) : 0;
            bool turn_active_snap = false;
            uint32_t active_gen_snap = 0;
            int64_t turn_start_snap = 0;
            taskENTER_CRITICAL(&s_voice_mux);
            turn_active_snap = s_agent_turn_active;
            active_gen_snap = s_active_turn_gen;
            turn_start_snap = s_turn_start_ms;
            taskEXIT_CRITICAL(&s_voice_mux);

            ESP_LOGI(TAG, "[listen] 5s: frames=%u avg_rms=%u peak_rms=%d loud=%u paused/empty=%u",
                     (unsigned)dbg_frames, avg, (int)dbg_rms_peak,
                     (unsigned)dbg_loud, (unsigned)dbg_empties);
            ESP_LOGI(TAG, "[debug] feeder: dma_reads=%u zero_reads=%u ring_written=%u | vad_busy=%d turn_active=%d(gen=%lu) audio_busy=%d spk_busy=%d",
                     (unsigned)s_feeder_reads, (unsigned)s_feeder_zeros,
                     (unsigned)s_ring_written,
                     s_vad_busy, turn_active_snap, (unsigned long)active_gen_snap,
                     tool_audio_is_busy(), tool_audio_is_speaker_busy());
            dbg_frames = 0; dbg_rms_sum = 0; dbg_rms_peak = 0; dbg_loud = 0; dbg_empties = 0;
            dbg_last_report_ms = now;

            /* Auto-recover if an agent turn dropped without calling voice_client_turn_finished() */
            if (turn_active_snap && turn_start_snap > 0 && (now - turn_start_snap >= 60000)) {
                ESP_LOGW(TAG, "agent thinking watchdog (60s, gen=%lu) — clearing turn active flag",
                         (unsigned long)active_gen_snap);
                voice_client_turn_finished(active_gen_snap);
                display_status_idle();
            }
        }

        /* Pause while speaker plays, own VAD capture is active, another audio recording
         * or manual upload session is active, or the post-playback echo guard is active.
         * s_agent_turn_active does NOT pause listening so wake-word barge-in works. */
        if (s_vad_busy || tool_audio_is_speaker_busy() || mic_guard_active() || tool_audio_is_busy() || tool_audio_is_manual_active()) {
            dbg_empties++;
            was_paused = true;
            consec_speech = 0;
            vTaskDelay(pdMS_TO_TICKS(50));
            continue;
        }
        if (was_paused) {
            was_paused = false;
            tool_audio_clear_cache();   /* drop everything buffered during the pause */
            vad_filled = 0;
            consec_speech = 0;
        }

        int64_t deadline = 0;
        uint32_t parent_gen = take_followup(esp_timer_get_time() / 1000, &deadline);
        if (parent_gen && followup_current(parent_gen)) {
            s_vad_busy = true;
            tool_camera_stream_pause_for_voice(true);
            voice_run_command(parent_gen, deadline);
            /* Success installed a new generation. Timeout, stop and errors close this one. */
            voice_client_close_followup(parent_gen);
            tool_camera_stream_pause_for_voice(false);
            vad_filled = 0;
            consec_speech = 0;
            continue;
        }

        /* Read one VAD chunk from the ring */
        while (vad_filled < VAD_CHUNK_SAMPLES) {
            size_t got = tool_audio_ring_read(vad_chunk + vad_filled,
                                              VAD_CHUNK_SAMPLES - vad_filled,
                                              20);
            if (got == 0) {
                dbg_empties++;
                break;
            }
            vad_filled += got;
        }
        if (vad_filled < VAD_CHUNK_SAMPLES) {
            vTaskDelay(1);
            continue;
        }
        vad_filled = 0;

        /* Calculate AC-RMS of the chunk (zero-mean) */
        int32_t rms = calc_ac_rms(vad_chunk, VAD_CHUNK_SAMPLES);
        int32_t vad_thr = vad_trigger_threshold();
        dbg_frames++;
        dbg_rms_sum += rms;
        if (rms > dbg_rms_peak) dbg_rms_peak = rms;

        /* If ambient floor or signal is persistently railed (> 25000 RMS), do not trigger VAD.
         * Report wiring error periodically and pause to avoid permanent capture loops. */
        if (s_mic_floor > 25000 && rms > 25000) {
            consec_speech = 0;
            static int64_t s_last_railed_log = 0;
            if (now - s_last_railed_log >= 5000) {
                s_last_railed_log = now;
                ESP_LOGW(TAG, "[VAD] mic signal railed (rms=%d, floor=%d) — check INMP441 GND/VDD/SD wiring",
                         (int)rms, (int)s_mic_floor);
            }
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }

        if (rms >= vad_thr) {
            consec_speech++;
            dbg_loud++;
            ESP_LOGI(TAG, "🎤 [VAD] speech energy: rms=%d (frame %d/%d, thr=%d)",
                     rms, consec_speech, VAD_TRIGGER_CONSEC, vad_thr);
        } else {
            consec_speech = 0;
        }

        /* Noise floor is maintained by the always-running mic feeder
         * (s_mic_floor in tool_audio.c) — it keeps updating even while this
         * task is blocked in capture/STT, which is exactly when the old
         * in-loop estimator fell behind and never converged. */

        /* Need N consecutive frames (~96 ms) above the adaptive threshold */
        if (consec_speech >= VAD_TRIGGER_CONSEC) {
            consec_speech = 0;
            s_vad_busy = true;
            ESP_LOGI(TAG, ">>> SPEECH DETECTED (rms=%d) — capturing utterance with 250ms pre-roll...", rms);

            /* Arm capture with 250ms (4000 samples) pre-roll from the ring */
            if (!tool_audio_capture_arm_preroll(CMD_MAX_SAMPLES, VAD_PREROLL_SAMPLES)) {
                ESP_LOGW(TAG, "could not arm capture (bus busy)");
                s_vad_busy = false;
                continue;
            }

            int32_t floor = s_mic_floor;
            int32_t silence_cutoff = floor + floor / 4;  /* 1.25x floor */
            if (silence_cutoff < CMD_SILENCE_RMS) silence_cutoff = CMD_SILENCE_RMS;
            if (silence_cutoff > VAD_RMS_THRESHOLD_MAX) silence_cutoff = VAD_RMS_THRESHOLD_MAX;

            int16_t scratch[VAD_CHUNK_SAMPLES];
            size_t total = 0;
            int64_t last_voice_ms = esp_timer_get_time() / 1000;
            int64_t start_ms = last_voice_ms;

            bool capturing = true;
            while (capturing && s_running && !tool_audio_is_speaker_busy()) {
                size_t written = 0;
                bool full = false;
                capturing = tool_audio_rx_read(scratch, VAD_CHUNK_SAMPLES, &written,
                                               &total, &full, VAD_CHUNK_MS);

                if (written > 0) {
                    int32_t chunk_rms = calc_ac_rms(scratch, written);
                    if (chunk_rms >= silence_cutoff) {
                        last_voice_ms = esp_timer_get_time() / 1000;
                    }
                }
                if (full) {
                    break;
                }
                int64_t cur_ms = esp_timer_get_time() / 1000;
                /* Stop on trailing silence */
                if (cur_ms - last_voice_ms >= WAKE_SILENCE_MS) {
                    ESP_LOGI(TAG, "[utterance] silence timeout (%d ms)", WAKE_SILENCE_MS);
                    break;
                }
                /* Hard cap for utterance (15.0s) */
                if (cur_ms - start_ms >= UTTERANCE_MAX_MS) {
                    ESP_LOGI(TAG, "[utterance] max %d ms reached", UTTERANCE_MAX_MS);
                    break;
                }
            }

            tool_audio_capture_disarm();
            if (tool_audio_was_capture_preempted()) {
                ESP_LOGI(TAG, "[utterance] preempted by speaker playback — discarding partial capture");
                s_vad_busy = false;
                continue;
            }
            uint32_t dur = (uint32_t)(esp_timer_get_time() / 1000) - (uint32_t)start_ms;
            ESP_LOGI(TAG, "[utterance] captured %u samples (%u ms)", (unsigned)total, (unsigned)dur);

            /* If captured audio is too short (< 0.25s), discard */
            if (total < TOOL_AUDIO_SAMPLE_RATE / 4) {
                ESP_LOGI(TAG, "[utterance] too short (< 250ms), ignoring");
                s_vad_busy = false;
                continue;
            }

            size_t cap_samples = 0;
            uint32_t cap_dur = 0;
            const int16_t *pcm = tool_audio_get_last_capture(&cap_samples, &cap_dur);
            if (!pcm || cap_samples == 0) {
                s_vad_busy = false;
                continue;
            }

            voice_stt_result_t stt_res;
            bool ok = voice_client_transcribe_full(pcm, cap_samples, &stt_res);
            if (!ok) {
                ESP_LOGW(TAG, "[utterance] STT failed or backend unavailable");
                s_vad_busy = false;
                continue;
            }

            if (!stt_res.wake_matched) {
                ESP_LOGI(TAG, "[wake] not matched — raw='%.60s' (ignoring ambient talk)",
                         stt_res.raw_text ? stt_res.raw_text : "");
                free(stt_res.text);
                free(stt_res.raw_text);
                free(stt_res.wake_word);
                tool_audio_ring_flush();
                consec_speech = 0;
                vad_filled = 0;
                s_vad_busy = false;
                continue;
            }

            /* --- WAKE WORD MATCHED! --- */
            ESP_LOGI(TAG, "*** WAKE WORD MATCHED: '%s' (raw='%.60s') ***",
                     stt_res.wake_word ? stt_res.wake_word : "",
                     stt_res.raw_text ? stt_res.raw_text : "");

            uint32_t aborted_gen = voice_abort_if_turn_active();
            if (aborted_gen != 0) {
                ESP_LOGW(TAG, "*** WAKE WORD INTERRUPT: In-flight turn gen=%lu aborted ***",
                         (unsigned long)aborted_gen);
            }

            /* Feedback will be sent below depending on one-shot vs wake-only */
            display_status_set("Listening...", "");

            if (stt_res.text && strlen(stt_res.text) > 0) {
                /* Case 1: One-shot command! E.g. "Hey Mimi turn on the LED" */
                ESP_LOGI(TAG, "*** ONE-SHOT COMMAND: '%.60s' ***", stt_res.text);
                display_status_set(MIMI_AGENT_WORKING_STATUS, "");

                uint32_t new_gen = begin_turn(0, true, 0);
                mimi_msg_t msg = {0};
                strlcpy(msg.channel, MIMI_CHAN_SYSTEM, sizeof(msg.channel));
                strlcpy(msg.chat_id, "voice", sizeof(msg.chat_id));
                msg.content = strdup(stt_res.text);
                msg.turn_gen = new_gen;
                esp_err_t perr = msg.content ? message_bus_push_inbound(&msg) : ESP_ERR_NO_MEM;
                if (perr != ESP_OK) {
                    ESP_LOGE(TAG, "inbound push failed: %s", esp_err_to_name(perr));
                    free(msg.content);
                    voice_client_turn_finished(new_gen);
                    tool_audio_clear_cache();
                    display_status_idle();
                } else {
                    ESP_LOGI(TAG, "one-shot command queued to agent (gen=%lu): %.60s",
                             (unsigned long)new_gen, stt_res.text);
                    tool_audio_ring_flush();
                    char notif[384];
                    snprintf(notif, sizeof(notif), "🎤 Wake word matched: %s\n🗣️ You: \"%s\"",
                             stt_res.wake_word ? stt_res.wake_word : "ESPET", stt_res.text);
                    queue_wake_notification(notif);
                }
                s_vad_busy = false;
            } else {
                /* Case 2: Wake word only! E.g. "Mimi" or "Hey Mimi" */
                ESP_LOGI(TAG, "*** WAKE WORD ONLY — playing 'Yes?' and listening for command ***");
                tool_camera_stream_pause_for_voice(true);
                queue_wake_notification("🎤 I heard you! Listening for your command...");
                ack_play();
                voice_run_command(0, 0);
                tool_camera_stream_pause_for_voice(false);
                s_vad_busy = false;
            }

            free(stt_res.text);
            free(stt_res.raw_text);
            free(stt_res.wake_word);
        }

        vTaskDelay(1);
    }

    ESP_LOGI(TAG, "voice task stopped");
    s_voice_task = NULL;
    vTaskDelete(NULL);
}

/* -----------------------------------------------------------------------
 * Public API
 * --------------------------------------------------------------------- */

bool voice_client_speak(const char *text)
{
    return voice_client_speak_with_display_turn(text, NULL, NULL, 0);
}

bool voice_client_speak_turn(const char *text, uint32_t turn_gen)
{
    return voice_client_speak_with_display_turn(text, NULL, NULL, turn_gen);
}

bool voice_client_speak_with_display(const char *text, const char *line1, const char *line2)
{
    return voice_client_speak_with_display_turn(text, line1, line2, 0);
}

static bool voice_speech_take(uint32_t turn_gen)
{
    taskENTER_CRITICAL(&s_voice_mux);
    if (!s_speech_mutex) {
        s_speech_mutex = xSemaphoreCreateMutexStatic(&s_speech_mutex_buf);
    }
    taskEXIT_CRITICAL(&s_voice_mux);

    while (!voice_client_is_turn_aborted(turn_gen)) {
        if (xSemaphoreTake(s_speech_mutex, pdMS_TO_TICKS(VOICE_TTS_WAIT_MS)) == pdTRUE) {
            if (!voice_client_is_turn_aborted(turn_gen)) return true;
            xSemaphoreGive(s_speech_mutex);
            break;
        }
    }
    return false;
}

bool voice_client_speak_with_display_turn(const char *text, const char *line1,
                                          const char *line2, uint32_t turn_gen)
{
    if (!text || !*text) {
        voice_client_turn_finished(turn_gen);
        if (turn_gen != 0) {
            display_status_idle();
        }
        return false;
    }
    if (!voice_speech_take(turn_gen)) {
        ESP_LOGW(TAG, "Skipping aborted TTS reply (gen=%lu)", (unsigned long)turn_gen);
        voice_client_turn_finished(turn_gen);
        return false;
    }

    if (turn_gen == 0) cancel_conversation();
    bool played = voice_speak_internal(text, line1, line2, turn_gen);
    /* Echo guard: drop mic input for ECHO_GUARD_MS after playback. The amp
     * tail + room reverb outlive the WAV by hundreds of ms; without this the
     * VAD re-triggered 330 ms after TTS end and Whisper hallucinated the wake
     * word from the tail — an endless self-wake loop (field log 2026-10-09). */
    mic_guard_start(ECHO_GUARD_MS);
    /* Clear cache so wake listener starts completely fresh */
    tool_audio_clear_cache();
    taskENTER_CRITICAL(&s_voice_mux);
    /* The thinking watchdog can expire during a long answer. The originating
     * generation remains authoritative until superseded, cancelled or aborted. */
    if (played && turn_gen && turn_gen == s_conversation_gen && s_running && s_listen_enabled &&
        !(s_has_aborted && (int32_t)(s_aborted_gen - turn_gen) >= 0)) {
        s_followup_deadline_ms = s_mic_guard_until_ms + FOLLOWUP_LEAD_MS;
    }
    taskEXIT_CRITICAL(&s_voice_mux);
    voice_client_turn_finished(turn_gen);

    bool aborted = (turn_gen != 0 && voice_client_is_turn_aborted(turn_gen));
    if (!aborted) {
        display_status_idle();
        ESP_LOGI(TAG, "voice reply complete — %d ms echo guard, returning to listener", ECHO_GUARD_MS);
    }
    xSemaphoreGive(s_speech_mutex);
    return played && !aborted;
}

static void voice_tts_worker_task(void *arg)
{
    (void)arg;
    voice_tts_job_t job;
    while (1) {
        if (xQueueReceive(s_tts_queue, &job, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        if (job.text) {
            voice_client_speak_with_display_turn(
                job.text,
                job.line1[0] ? job.line1 : NULL,
                job.line2[0] ? job.line2 : NULL,
                job.turn_gen);
            free(job.text);
        } else {
            voice_client_turn_finished(job.turn_gen);
        }
    }
}

static bool voice_tts_worker_ensure_started(void)
{
    if (s_tts_task && s_tts_queue) {
        return true;
    }

    taskENTER_CRITICAL(&s_voice_mux);
    if (!s_tts_init_mutex) {
        s_tts_init_mutex = xSemaphoreCreateMutexStatic(&s_tts_init_buf);
    }
    taskEXIT_CRITICAL(&s_voice_mux);

    if (!s_tts_init_mutex || xSemaphoreTake(s_tts_init_mutex, pdMS_TO_TICKS(5000)) != pdTRUE) {
        return false;
    }

    bool ok = (s_tts_task != NULL && s_tts_queue != NULL);
    if (!ok) {
        if (!s_tts_queue) {
            s_tts_queue = xQueueCreate(VOICE_TTS_QUEUE_LEN, sizeof(voice_tts_job_t));
        }
        if (s_tts_queue && !s_tts_task) {
            if (!s_tts_stack) {
                s_tts_stack = heap_caps_malloc(VOICE_TTS_TASK_STACK * sizeof(StackType_t), MALLOC_CAP_SPIRAM);
            }
            if (!s_tts_tcb) {
                s_tts_tcb = heap_caps_malloc(sizeof(StaticTask_t), MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
            }
            if (s_tts_stack && s_tts_tcb) {
                s_tts_task = xTaskCreateStatic(voice_tts_worker_task, "voice_tts",
                                               VOICE_TTS_TASK_STACK, NULL,
                                               VOICE_TTS_TASK_PRIO, s_tts_stack, s_tts_tcb);
            }
            if (!s_tts_task) {
                free(s_tts_stack); s_tts_stack = NULL;
                free(s_tts_tcb);   s_tts_tcb = NULL;
                xTaskCreatePinnedToCore(voice_tts_worker_task, "voice_tts",
                                        6 * 1024, NULL,
                                        VOICE_TTS_TASK_PRIO, &s_tts_task,
                                        VOICE_TTS_TASK_CORE);
            }
        }
        ok = (s_tts_task != NULL && s_tts_queue != NULL);
    }

    xSemaphoreGive(s_tts_init_mutex);
    return ok;
}

bool voice_client_speak_async_turn(const char *text, const char *line1,
                                   const char *line2, uint32_t turn_gen)
{
    if (!text || !*text) {
        voice_client_turn_finished(turn_gen);
        return false;
    }
    if (turn_gen != 0 && voice_client_is_turn_aborted(turn_gen)) {
        ESP_LOGW(TAG, "Skipping aborted async TTS enqueue (gen=%lu)", (unsigned long)turn_gen);
        voice_client_turn_finished(turn_gen);
        return false;
    }
    if (!voice_tts_worker_ensure_started()) {
        ESP_LOGW(TAG, "TTS worker unavailable, falling back to synchronous speak");
        return voice_client_speak_with_display_turn(text, line1, line2, turn_gen);
    }

    if ((line1 && line1[0]) || (line2 && line2[0])) {
        display_status_set_text_timed(line1 ? line1 : "", line2 ? line2 : "", 8000);
    }

    voice_tts_job_t job = {0};
    job.text = strdup(text);
    if (!job.text) {
        voice_client_turn_finished(turn_gen);
        return false;
    }
    if (line1) strlcpy(job.line1, line1, sizeof(job.line1));
    if (line2) strlcpy(job.line2, line2, sizeof(job.line2));
    job.turn_gen = turn_gen;

    if (xQueueSend(s_tts_queue, &job, 0) != pdTRUE) {
        ESP_LOGW(TAG, "TTS queue full, dropping speech for gen=%lu", (unsigned long)turn_gen);
        free(job.text);
        voice_client_turn_finished(turn_gen);
        return false;
    }
    return true;
}

esp_err_t voice_client_start(void)
{
    /* Pre-start async TTS worker even if voice wake listener setup later fails */
    voice_tts_worker_ensure_started();

    if (s_voice_task) {
        return ESP_OK;
    }

    /* Cache the "Yes?" ack at boot so it plays instantly on wake */
    if (!ack_fetch()) {
        ESP_LOGW(TAG, "ack not cached (backend down?) — falling back to beep");
    }

    /* Gap-free mic stream for VAD listening */
    esp_err_t serr = tool_audio_rx_stream_start();
    if (serr != ESP_OK) {
        ESP_LOGE(TAG, "mic feeder failed to start: %s", esp_err_to_name(serr));
        return serr;
    }

    s_running = true;

    /* Stack allocated in PSRAM via xTaskCreateStatic if available */
    s_voice_stack = heap_caps_malloc(VOICE_TASK_STACK * sizeof(StackType_t),
                                     MALLOC_CAP_SPIRAM);
    s_voice_tcb = heap_caps_malloc(sizeof(StaticTask_t),
                                   MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    if (s_voice_stack && s_voice_tcb) {
        s_voice_task = xTaskCreateStatic(voice_task, "voice_wake",
                                         VOICE_TASK_STACK, NULL,
                                         VOICE_TASK_PRIO, s_voice_stack,
                                         s_voice_tcb);
    }
    if (!s_voice_task) {
        /* Fallback: classic dynamic creation with a small internal stack */
        free(s_voice_stack); s_voice_stack = NULL;
        free(s_voice_tcb);   s_voice_tcb = NULL;
        BaseType_t ok = xTaskCreatePinnedToCore(voice_task, "voice_wake",
                                                6 * 1024, NULL,
                                                VOICE_TASK_PRIO, &s_voice_task,
                                                VOICE_TASK_CORE);
        if (ok != pdPASS) {
            ESP_LOGE(TAG, "failed to create voice task (static + dynamic both failed)");
            s_running = false;
            return ESP_FAIL;
        }
        ESP_LOGW(TAG, "voice task using small internal-stack fallback");
    }
    ESP_LOGI(TAG, "voice task created (%s stack)",
             s_voice_stack ? "12 KB PSRAM" : "6 KB internal");
    return ESP_OK;
}

void voice_client_stop(void)
{
    s_running = false;
    cancel_conversation();
    tool_audio_rx_stream_stop();
}

void voice_client_set_listen(bool enable)
{
    s_listen_enabled = enable;
    ESP_LOGI(TAG, "VAD real-time wake listener %s", enable ? "ENABLED" : "DISABLED");
    if (!enable) {
        cancel_conversation();
        tool_audio_clear_cache();
    }
}

bool voice_client_is_listen_enabled(void)
{
    return s_listen_enabled;
}

bool voice_client_trigger_wake(void)
{
    if (!s_running || !s_voice_task || s_vad_busy || tool_audio_is_manual_active()) {
        return false;
    }
    cancel_conversation();
    s_remote_wake_requested = true;
    return true;
}
