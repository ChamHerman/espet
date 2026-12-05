#include "agent_loop.h"
#include "agent/context_builder.h"
#include "agent/history_reference.h"
#include "agent/voice_context.h"
#include "bus/message_bus.h"
#include "channels/telegram/telegram_bot.h"
#include "display/display_status.h"
#include "llm/llm_proxy.h"
#include "memory/session_mgr.h"
#include "mimi_config.h"
#include "tools/tool_registry.h"
#include "voice/voice_client.h"


#include "cJSON.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdlib.h>
#include <string.h>


static const char *TAG = "agent";

#define TOOL_OUTPUT_SIZE     (8 * 1024)
#define TOOL_BREADCRUMB_SIZE 768

static const char *origin_tag_for_msg(const mimi_msg_t *msg) {
  if (!msg) return "";
  if (msg->is_cron_fire) {
    return "[via scheduled_cron]: ";
  }
  if (strcmp(msg->channel, MIMI_CHAN_SYSTEM) == 0) {
    if (strcmp(msg->chat_id, "voice") == 0) {
      return "[via voice, STT transcript]: ";
    }
    if (strcmp(msg->chat_id, "camera") == 0) {
      return "[via camera+voice, STT transcript]: ";
    }
    return "";
  }
  if (strcmp(msg->channel, MIMI_CHAN_TELEGRAM) == 0) {
    return "[via telegram]: ";
  }
  if (strcmp(msg->channel, MIMI_CHAN_CLOUD) == 0) {
    if (strcmp(msg->chat_id, "dashboard") == 0 || strncmp(msg->chat_id, "ws_", 3) == 0) {
      return "[via web_chat]: ";
    }
    return "[via telegram]: ";
  }
  if (strcmp(msg->channel, MIMI_CHAN_WEBSOCKET) == 0) {
    return "[via web_chat]: ";
  }
  if (strcmp(msg->channel, MIMI_CHAN_CLI) == 0) {
    return "[via cli]: ";
  }
  return "";
}

static char *build_tagged_user_text(const mimi_msg_t *msg) {
  if (!msg || !msg->content) return NULL;
  const char *prefix = origin_tag_for_msg(msg);
  if (!prefix || prefix[0] == '\0') {
    return NULL;
  }
  /* Avoid double-tagging if caller already prefixed it */
  if (strncmp(msg->content, "[via ", 5) == 0) {
    return NULL;
  }
  size_t plen = strlen(prefix);
  size_t clen = strlen(msg->content);
  char *buf = heap_caps_malloc(plen + clen + 1, MALLOC_CAP_SPIRAM);
  if (!buf) {
    buf = malloc(plen + clen + 1);
  }
  if (!buf) return NULL;
  memcpy(buf, prefix, plen);
  memcpy(buf + plen, msg->content, clen + 1);
  return buf;
}

static void append_compact_snippet(char *dst, size_t dst_sz, const char *src, size_t max_chars) {
  if (!dst || dst_sz == 0 || !src) return;
  size_t off = strnlen(dst, dst_sz - 1);
  size_t count = 0;
  for (size_t i = 0; src[i] != '\0' && count < max_chars && off < dst_sz - 1; i++) {
    char c = src[i];
    if (c == '\r' || c == '\n' || c == '\t') c = ' ';
    dst[off++] = c;
    count++;
  }
  dst[off] = '\0';
}

static void append_tool_breadcrumb(char *breadcrumbs, size_t max_len,
                                   const char *tool_name, const char *tool_input,
                                   const char *tool_output) {
  if (!breadcrumbs || max_len == 0 || !tool_name) return;
  size_t off = strnlen(breadcrumbs, max_len - 1);
  if (off >= max_len - 32) return;

  if (off > 0) {
    snprintf(breadcrumbs + off, max_len - off, "; ");
    off = strnlen(breadcrumbs, max_len - 1);
  }
  snprintf(breadcrumbs + off, max_len - off, "%s(", tool_name);
  append_compact_snippet(breadcrumbs, max_len, tool_input ? tool_input : "{}", 110);
  off = strnlen(breadcrumbs, max_len - 1);
  if (off < max_len - 6) {
    snprintf(breadcrumbs + off, max_len - off, ")->");
    append_compact_snippet(breadcrumbs, max_len, tool_output ? tool_output : "", 110);
  }
}

/* Build the assistant content array from llm_response_t for the messages
 * history. Returns a cJSON array with text and tool_use blocks. */
static cJSON *build_assistant_content(const llm_response_t *resp) {
  cJSON *content = cJSON_CreateArray();

  /* Text block */
  if (resp->text && resp->text_len > 0) {
    cJSON *text_block = cJSON_CreateObject();
    cJSON_AddStringToObject(text_block, "type", "text");
    cJSON_AddStringToObject(text_block, "text", resp->text);
    cJSON_AddItemToArray(content, text_block);
  }

  /* Tool use blocks */
  for (int i = 0; i < resp->call_count; i++) {
    const llm_tool_call_t *call = &resp->calls[i];
    cJSON *tool_block = cJSON_CreateObject();
    cJSON_AddStringToObject(tool_block, "type", "tool_use");
    cJSON_AddStringToObject(tool_block, "id", call->id);
    cJSON_AddStringToObject(tool_block, "name", call->name);

    cJSON *input = cJSON_Parse(call->input);
    if (input) {
      cJSON_AddItemToObject(tool_block, "input", input);
    } else {
      cJSON_AddItemToObject(tool_block, "input", cJSON_CreateObject());
    }

    cJSON_AddItemToArray(content, tool_block);
  }

  return content;
}

static void json_set_string(cJSON *obj, const char *key, const char *value) {
  if (!obj || !key || !value) {
    return;
  }
  cJSON_DeleteItemFromObject(obj, key);
  cJSON_AddStringToObject(obj, key, value);
}

static void append_turn_context_prompt(char *prompt, size_t size,
                                       const mimi_msg_t *msg) {
  if (!prompt || size == 0 || !msg) {
    return;
  }

  size_t off = strnlen(prompt, size - 1);
  if (off >= size - 1) {
    return;
  }

  const char *tg_last = telegram_get_last_chat_id();
  const char *target_tg =
      ((strcmp(msg->channel, MIMI_CHAN_TELEGRAM) == 0 ||
        (strcmp(msg->channel, MIMI_CHAN_CLOUD) == 0 && strcmp(msg->chat_id, "dashboard") != 0)) &&
       msg->chat_id[0] != '\0')
          ? msg->chat_id
          : ((tg_last && tg_last[0] != '\0') ? tg_last : NULL);

  int n = snprintf(prompt + off, size - off,
                   "\n## Current Turn Context\n"
                   "- source_channel: %s\n"
                   "- source_chat_id: %s\n"
                   "- telegram_target_chat_id: %s\n"
                   "%s"
                   "- If using manage_schedules for Telegram in this turn, set "
                   "channel='telegram' and chat_id to telegram_target_chat_id.\n"
                   "- Never use chat_id 'cron' or 'voice' for Telegram messages.\n",
                   msg->channel[0] ? msg->channel : "(unknown)",
                   msg->chat_id[0] ? msg->chat_id : "(empty)",
                   target_tg ? target_tg : "(none)",
                   msg->is_cron_fire
                       ? "- TRIGGERED SCHEDULED JOB: Execute or deliver this task now. NEVER call manage_schedules to create or re-schedule it.\n"
                       : "");

  if (n < 0 || (size_t)n >= (size - off)) {
    prompt[size - 1] = '\0';
  }
}

static char *patch_tool_input_with_context(const llm_tool_call_t *call,
                                           const mimi_msg_t *msg) {
  if (!call || !msg) {
    return NULL;
  }
  if (strcmp(call->name, "take_photo") == 0) {
    const char *origin = "";
    const char *chat_id = "";
    if (strcmp(msg->channel, MIMI_CHAN_CLOUD) == 0) {
      if (strcmp(msg->chat_id, "dashboard") == 0 || strncmp(msg->chat_id, "ws_", 3) == 0) {
        origin = "web";
      } else {
        origin = "telegram";
        chat_id = msg->chat_id;
      }
    } else if (strcmp(msg->channel, MIMI_CHAN_TELEGRAM) == 0) {
      origin = "telegram_direct";
      chat_id = msg->chat_id;
    }
    cJSON *original = cJSON_Parse(call->input ? call->input : "{}");
    const char *caption = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(original, "caption"));
    cJSON *input = cJSON_CreateObject();
    char *patched = NULL;
    if (input && (!caption || cJSON_AddStringToObject(input, "caption", caption)) &&
        cJSON_AddStringToObject(input, "_photo_origin", origin) &&
        cJSON_AddStringToObject(input, "chat_id", chat_id)) {
      patched = cJSON_PrintUnformatted(input);
    }
    cJSON_Delete(input);
    cJSON_Delete(original);
    return patched;
  }
  if (strcmp(call->name, "manage_schedules") != 0) {
    return NULL;
  }

  cJSON *root = cJSON_Parse(call->input ? call->input : "{}");
  if (!root || !cJSON_IsObject(root)) {
    cJSON_Delete(root);
    root = cJSON_CreateObject();
  }
  if (!root) {
    return NULL;
  }

  const char *act = cJSON_GetStringValue(cJSON_GetObjectItem(root, "action"));
  if (!act || strcmp(act, "create") != 0) {
    cJSON_Delete(root);
    return NULL;
  }

  bool changed = false;

  cJSON *channel_item = cJSON_GetObjectItem(root, "channel");
  const char *channel =
      cJSON_IsString(channel_item) ? channel_item->valuestring : NULL;

  /* Default omitted channel to "both" (OLED+Voice + Telegram); backend enforces Telegram binding. */
  if (!channel || channel[0] == '\0') {
    json_set_string(root, "channel", "both");
    channel = "both";
    changed = true;
  }

  if (channel && (strcmp(channel, MIMI_CHAN_TELEGRAM) == 0 || strcmp(channel, "both") == 0)) {
    cJSON *chat_item = cJSON_GetObjectItem(root, "chat_id");
    const char *chat_id =
        cJSON_IsString(chat_item) ? chat_item->valuestring : NULL;
    const char *resolved_tg = NULL;
    if ((strcmp(msg->channel, MIMI_CHAN_TELEGRAM) == 0 ||
         (strcmp(msg->channel, MIMI_CHAN_CLOUD) == 0 && strcmp(msg->chat_id, "dashboard") != 0)) &&
        msg->chat_id[0] != '\0') {
      resolved_tg = msg->chat_id;
    } else {
      const char *tg_last = telegram_get_last_chat_id();
      if (tg_last && tg_last[0] != '\0') {
        resolved_tg = tg_last;
      }
    }
    if (resolved_tg &&
        (!chat_id || chat_id[0] == '\0' || strcmp(chat_id, "cron") == 0 ||
         strcmp(chat_id, "voice") == 0 || strcmp(chat_id, "camera") == 0)) {
      json_set_string(root, "chat_id", resolved_tg);
      changed = true;
    }
  }

  char *patched = NULL;
  if (changed) {
    patched = cJSON_PrintUnformatted(root);
    if (patched) {
      ESP_LOGI(TAG, "Patched cron_add target to %s:%s", msg->channel,
               msg->chat_id);
    }
  }

  cJSON_Delete(root);
  return patched;
}

/* Build the user message with tool_result blocks and append compact breadcrumbs */
static cJSON *build_tool_results(const llm_response_t *resp,
                                 const mimi_msg_t *msg, char *tool_output,
                                 size_t tool_output_size,
                                 char *tool_breadcrumbs, size_t breadcrumb_size) {
  cJSON *content = cJSON_CreateArray();

  for (int i = 0; i < resp->call_count; i++) {
    const llm_tool_call_t *call = &resp->calls[i];
    const char *tool_input = call->input ? call->input : "{}";
    char *patched_input = patch_tool_input_with_context(call, msg);
    if (patched_input) {
      tool_input = patched_input;
    }

    /* Execute tool */
    tool_output[0] = '\0';
    esp_err_t tool_err;
    if (strcmp(call->name, "take_photo") == 0 && !patched_input) {
      snprintf(tool_output, tool_output_size, "{\"error\":\"Unable to determine photo delivery route\"}");
      tool_err = ESP_ERR_NO_MEM;
    } else {
      tool_err = tool_registry_execute(call->name, tool_input, tool_output, tool_output_size);
    }
    append_tool_breadcrumb(tool_breadcrumbs, breadcrumb_size, call->name,
                           tool_input, tool_output);
    free(patched_input);

    ESP_LOGI(TAG, "Tool %s result: %d bytes", call->name,
             (int)strlen(tool_output));

    /* Build tool_result block */
    cJSON *result_block = cJSON_CreateObject();
    cJSON_AddStringToObject(result_block, "type", "tool_result");
    cJSON_AddStringToObject(result_block, "tool_use_id", call->id);
    cJSON_AddStringToObject(result_block, "content", tool_output);
    if (tool_err != ESP_OK) {
      cJSON_AddBoolToObject(result_block, "is_error", true);
    }
    cJSON_AddItemToArray(content, result_block);
  }

  return content;
}

static void word_wrap_oled_local(const char *text, char *l1, size_t l1_sz, char *l2, size_t l2_sz) {
  if (l1 && l1_sz > 0) l1[0] = '\0';
  if (l2 && l2_sz > 0) l2[0] = '\0';
  if (!text || !*text || !l1 || !l2) return;

  while (*text == ' ' || *text == '\t' || *text == '\n' || *text == '\r') text++;

  size_t tlen = strlen(text);
  if (tlen < l1_sz) {
    strncpy(l1, text, l1_sz - 1);
    l1[l1_sz - 1] = '\0';
    return;
  }

  int split1 = 16;
  while (split1 > 0 && text[split1] != ' ' && text[split1] != '\0') {
    split1--;
  }
  if (split1 == 0) split1 = 16;

  int copy1 = split1 < (int)l1_sz ? split1 : (int)l1_sz - 1;
  strncpy(l1, text, copy1);
  l1[copy1] = '\0';

  const char *p2 = text + split1;
  while (*p2 == ' ' || *p2 == '\t' || *p2 == '\n' || *p2 == '\r') p2++;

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

static bool extract_and_strip_oled_tag(char *text, char *out_l1, size_t l1_sz, char *out_l2, size_t l2_sz) {
  if (out_l1 && l1_sz > 0) out_l1[0] = '\0';
  if (out_l2 && l2_sz > 0) out_l2[0] = '\0';
  if (!text || !*text) return false;

  char *tag_start = strcasestr(text, "[OLED:");
  bool colon_format = true;
  if (!tag_start) {
    tag_start = strcasestr(text, "[OLED]");
    colon_format = false;
  }
  if (!tag_start) return false;

  char *tag_end = strchr(tag_start, ']');
  if (!tag_end) return false;

  char raw_tag[128] = {0};
  size_t tag_len = (size_t)(tag_end - tag_start + 1);
  if (tag_len >= sizeof(raw_tag)) tag_len = sizeof(raw_tag) - 1;
  strncpy(raw_tag, tag_start, tag_len);
  raw_tag[tag_len] = '\0';

  char *content = colon_format ? (raw_tag + 6) : (raw_tag + 6);
  while (*content == ' ' || *content == '\t') content++;

  char *delim = strchr(content, '|');
  if (!delim) delim = strchr(content, '\n');
  if (!delim) delim = strchr(content, ';');

  if (delim) {
    *delim = '\0';
    char *p1 = content;
    char *p2 = delim + 1;

    char *close_bracket = strchr(p2, ']');
    if (close_bracket) *close_bracket = '\0';

    while (*p1 == ' ' || *p1 == '\t') p1++;
    char *end1 = p1 + strlen(p1) - 1;
    while (end1 > p1 && (*end1 == ' ' || *end1 == '\t' || *end1 == '\r' || *end1 == '\n')) {
      *end1 = '\0';
      end1--;
    }

    while (*p2 == ' ' || *p2 == '\t' || *p2 == '\r' || *p2 == '\n') p2++;
    char *end2 = p2 + strlen(p2) - 1;
    while (end2 > p2 && (*end2 == ' ' || *end2 == '\t' || *end2 == '\r' || *end2 == '\n')) {
      *end2 = '\0';
      end2--;
    }

    if (out_l1 && l1_sz > 0) {
      strncpy(out_l1, p1, l1_sz - 1);
      out_l1[l1_sz - 1] = '\0';
    }
    if (out_l2 && l2_sz > 0) {
      strncpy(out_l2, p2, l2_sz - 1);
      out_l2[l2_sz - 1] = '\0';
    }
  } else {
    char *close_bracket = strchr(content, ']');
    if (close_bracket) *close_bracket = '\0';
    while (*content == ' ' || *content == '\t') content++;
    word_wrap_oled_local(content, out_l1, l1_sz, out_l2, l2_sz);
  }

  char *after = tag_end + 1;
  while (*after == ' ' || *after == '\t' || *after == '\r' || *after == '\n') after++;
  memmove(tag_start, after, strlen(after) + 1);

  return true;
}

static void agent_loop_task(void *arg) {
  ESP_LOGI(TAG, "Agent loop started on core %d", xPortGetCoreID());

  /* Allocate large buffers from PSRAM */
  char *system_prompt =
      heap_caps_calloc(1, MIMI_CONTEXT_BUF_SIZE, MALLOC_CAP_SPIRAM);
  char *history_json =
      heap_caps_calloc(1, MIMI_LLM_STREAM_BUF_SIZE, MALLOC_CAP_SPIRAM);
  char *tool_output = heap_caps_calloc(1, TOOL_OUTPUT_SIZE, MALLOC_CAP_SPIRAM);
  char *tool_breadcrumbs =
      heap_caps_calloc(1, TOOL_BREADCRUMB_SIZE, MALLOC_CAP_SPIRAM);

  if (!system_prompt || !history_json || !tool_output || !tool_breadcrumbs) {
    ESP_LOGE(TAG, "Failed to allocate PSRAM buffers");
    vTaskDelete(NULL);
    return;
  }

  while (1) {
    mimi_msg_t msg;
    esp_err_t err = message_bus_pop_inbound(&msg, UINT32_MAX);
    if (err != ESP_OK)
      continue;

    if (msg.turn_gen != 0 && voice_client_is_turn_aborted(msg.turn_gen)) {
      ESP_LOGW(TAG, "Skipping already-aborted turn gen=%lu from %s:%s",
               (unsigned long)msg.turn_gen, msg.channel, msg.chat_id);
      free(msg.content);
      continue;
    }

    msg.turn_gen = voice_client_turn_begin(msg.turn_gen);
    const char *session_id = session_resolve_id(msg.channel, msg.chat_id);
    tool_breadcrumbs[0] = '\0';

    ESP_LOGI(TAG, "Processing message from %s:%s (session=%s gen=%lu)",
             msg.channel, msg.chat_id, session_id, (unsigned long)msg.turn_gen);
    /* Check for /clear or /reset command */
    if (msg.content && (strcmp(msg.content, "/clear") == 0 || strcmp(msg.content, "/reset") == 0)) {
      session_clear(session_id);
      mimi_msg_t out = {0};
      strncpy(out.channel, msg.channel, sizeof(out.channel) - 1);
      strncpy(out.chat_id, msg.chat_id, sizeof(out.chat_id) - 1);
      out.turn_gen = msg.turn_gen;
      out.content = strdup("Chat memory cleared! I'm ready for a fresh start.");
      if (!out.content || message_bus_push_outbound(&out) != ESP_OK) {
        free(out.content);
        voice_client_turn_finished(msg.turn_gen);
      }
      free(msg.content);
      continue;
    }

    display_status_set(MIMI_AGENT_WORKING_STATUS, "");

    bool compact_voice = strcmp(msg.channel, MIMI_CHAN_SYSTEM) == 0 &&
                         strcmp(msg.chat_id, "voice") == 0;

    char *tagged_user_msg = build_tagged_user_text(&msg);
    const char *effective_user_msg = tagged_user_msg ? tagged_user_msg : msg.content;
    char *final_text = NULL;
    const char *tools_json = NULL;
    cJSON *messages = NULL;
    int history_count = 0;
    int iteration = 0;
    bool sent_working_status = false;
    bool turn_aborted = false;

    while (iteration < MIMI_AGENT_MAX_TOOL_ITER) {
      if (voice_client_is_turn_aborted(msg.turn_gen)) {
        turn_aborted = true;
        break;
      }

      if (!messages) {
        if (compact_voice) {
          voice_context_prompt(system_prompt, MIMI_CONTEXT_BUF_SIZE, MIMI_SOUL_FILE, MIMI_USER_FILE);
          _Static_assert(VOICE_HISTORY_TAIL_BYTES + 1 <= MIMI_LLM_STREAM_BUF_SIZE, "voice history buffer");
          if (session_read_tail(session_id, history_json, VOICE_HISTORY_TAIL_BYTES + 1) != ESP_OK) {
            ESP_LOGW(TAG, "Recent conversation unavailable");
          }
          messages = voice_context_messages(history_json);
          ESP_LOGI(TAG, "Voice: compact prompt %u bytes, %d recent messages",
                   (unsigned)strlen(system_prompt), cJSON_GetArraySize(messages));
        } else {
          tools_json = tool_registry_get_tools_json();
          /* Reserve the exact routing suffix even if cached documents fill the prompt. */
          history_json[0] = '\0';
          append_turn_context_prompt(history_json, MIMI_CONTEXT_BUF_SIZE, &msg);
          size_t turn_context_len = strlen(history_json);
          context_build_system_prompt(system_prompt, MIMI_CONTEXT_BUF_SIZE - turn_context_len);
          memcpy(system_prompt + strlen(system_prompt), history_json, turn_context_len + 1);
          session_get_history_json(session_id, history_json, MIMI_LLM_STREAM_BUF_SIZE,
                                   MIMI_AGENT_MAX_HISTORY);
          messages = cJSON_ParseWithOpts(history_json, NULL, 1);
          if (!cJSON_IsArray(messages)) {
            cJSON_Delete(messages);
            messages = cJSON_CreateArray();
          }
          ESP_LOGI(TAG, "Agent route: channel=%s session=%s tools=%u bytes", msg.channel,
                   session_id, tools_json ? (unsigned)strlen(tools_json) : 0);
        }
        /* Count the same valid history prefix for both provider encodings. */
        history_count = 0;
        for (cJSON *entry = messages ? messages->child : NULL; entry;) {
          cJSON *next = entry->next;
          const char *role = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(entry, "role"));
          const char *text = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(entry, "content"));
          if (role && (!strcmp(role, "user") || !strcmp(role, "assistant")) &&
              history_has_text(text)) {
            ++history_count;
          } else {
            cJSON_Delete(cJSON_DetachItemViaPointer(messages, entry));
          }
          entry = next;
        }
        cJSON *user_msg = cJSON_CreateObject();
        if (!messages || !user_msg || !cJSON_AddStringToObject(user_msg, "role", "user") ||
            !cJSON_AddStringToObject(user_msg, "content", effective_user_msg) ||
            !cJSON_AddItemToArray(messages, user_msg)) {
          cJSON_Delete(user_msg);
          ESP_LOGE(TAG, "Cannot build user message");
          break;
        }
      }

      /* Queue the working notice once per turn. */
#if MIMI_AGENT_SEND_WORKING_STATUS
      if (!sent_working_status && msg.chat_id[0] != '\0' && strcmp(msg.channel, MIMI_CHAN_SYSTEM) != 0) {
        mimi_msg_t status = {0};
        strncpy(status.channel, msg.channel, sizeof(status.channel) - 1);
        strncpy(status.chat_id, msg.chat_id, sizeof(status.chat_id) - 1);
        status.content = strdup(MIMI_AGENT_WORKING_STATUS);
        if (status.content) {
          if (message_bus_push_outbound(&status) != ESP_OK) {
            ESP_LOGW(TAG, "Outbound queue full, drop working status");
            free(status.content);
          } else {
            sent_working_status = true;
          }
        }
      }
#endif

      if (iteration > 0) {
        display_status_set(MIMI_AGENT_WORKING_STATUS, "");
      }
      llm_response_t resp;
      if (compact_voice) {
        err = llm_chat_compact_voice(system_prompt, messages, history_count, &resp);
      } else {
        err = llm_chat_tools(system_prompt, messages, history_count, tools_json, &resp);
      }

      if (voice_client_is_turn_aborted(msg.turn_gen)) {
        if (err == ESP_OK) {
          llm_response_free(&resp);
        }
        turn_aborted = true;
        break;
      }

      if (err != ESP_OK) {
        ESP_LOGE(TAG, "LLM call failed: %s", esp_err_to_name(err));
        display_status_set("LLM error", "");
        break;
      }

      if (compact_voice && resp.call_count == 1 &&
          strcmp(resp.calls[0].name, "end_conversation") == 0) {
        cJSON *args = cJSON_Parse(resp.calls[0].input);
        const char *farewell = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(args, "farewell"));
        if (farewell && farewell[0]) final_text = strdup(farewell);
        cJSON_Delete(args);
        if (final_text) {
          voice_client_close_followup(msg.turn_gen);
          llm_response_free(&resp);
          break;
        }
      }

      if (compact_voice && (resp.tool_use || !resp.text_len)) {
        ESP_LOGI(TAG, "Voice: expanding to full agent context");
        llm_response_free(&resp);
        cJSON_Delete(messages);
        messages = NULL;
        compact_voice = false;
        continue;
      }

      if (!resp.tool_use) {
        /* Normal completion — save final text and break */
        if (resp.text && resp.text_len > 0) {
          final_text = strdup(resp.text);
        }
        llm_response_free(&resp);
        break;
      }

      ESP_LOGI(TAG, "Tool use iteration %d: %d calls", iteration + 1,
               resp.call_count);

      /* Append assistant message with content array */
      cJSON *asst_msg = cJSON_CreateObject();
      cJSON_AddStringToObject(asst_msg, "role", "assistant");
      cJSON_AddItemToObject(asst_msg, "content",
                            build_assistant_content(&resp));
      cJSON_AddItemToArray(messages, asst_msg);

      /* Execute tools and append results */
      cJSON *tool_results =
          build_tool_results(&resp, &msg, tool_output, TOOL_OUTPUT_SIZE,
                             tool_breadcrumbs, TOOL_BREADCRUMB_SIZE);
      cJSON *result_msg = cJSON_CreateObject();
      cJSON_AddStringToObject(result_msg, "role", "user");
      cJSON_AddItemToObject(result_msg, "content", tool_results);
      cJSON_AddItemToArray(messages, result_msg);

      llm_response_free(&resp);
      if (voice_client_is_turn_aborted(msg.turn_gen)) {
        turn_aborted = true;
        break;
      }
      iteration++;
    }

    /* Graceful synthesis pass if the ReAct loop exhausted max tool iterations */
    if (!turn_aborted && !final_text && iteration >= MIMI_AGENT_MAX_TOOL_ITER &&
        err == ESP_OK && !voice_client_is_turn_aborted(msg.turn_gen)) {
      ESP_LOGW(TAG, "Reached max tool iterations (%d); requesting final summary without tools",
               MIMI_AGENT_MAX_TOOL_ITER);
      cJSON *summary_msg = cJSON_CreateObject();
      cJSON_AddStringToObject(summary_msg, "role", "user");
      cJSON_AddStringToObject(
          summary_msg, "content",
          "Tool call limit reached. Summarize what you accomplished or explain the exact error concisely based on the tool results above.");
      cJSON_AddItemToArray(messages, summary_msg);

      llm_response_t final_resp;
      esp_err_t sum_err = llm_chat_tools(system_prompt, messages, history_count, NULL, &final_resp);
      if (voice_client_is_turn_aborted(msg.turn_gen)) {
        if (sum_err == ESP_OK) {
          llm_response_free(&final_resp);
        }
        turn_aborted = true;
      } else if (sum_err == ESP_OK) {
        if (final_resp.text && final_resp.text_len > 0) {
          final_text = strdup(final_resp.text);
        }
        llm_response_free(&final_resp);
      } else {
        ESP_LOGE(TAG, "Final summary LLM call failed: %s", esp_err_to_name(sum_err));
      }
    }

    cJSON_Delete(messages);

    /* 5. Send response */
    if (turn_aborted || voice_client_is_turn_aborted(msg.turn_gen)) {
      turn_aborted = true;
      ESP_LOGW(TAG, "Turn gen=%lu aborted by user — skipping session save & outbound reply",
               (unsigned long)msg.turn_gen);
      free(final_text);
      voice_client_turn_finished(msg.turn_gen);
    } else if (final_text && final_text[0]) {
      /* Extract OLED summary tag and update screen immediately with timed hold */
      char oled_l1[17] = {0};
      char oled_l2[17] = {0};
      if (extract_and_strip_oled_tag(final_text, oled_l1, sizeof(oled_l1), oled_l2, sizeof(oled_l2))) {
        ESP_LOGI(TAG, "OLED summary tag parsed: '%s' / '%s'", oled_l1, oled_l2);
        display_status_set_text_timed(oled_l1, oled_l2, 8000);
      } else {
        word_wrap_oled_local(final_text, oled_l1, sizeof(oled_l1), oled_l2, sizeof(oled_l2));
        ESP_LOGI(TAG, "OLED fallback wrap: '%s' / '%s'", oled_l1, oled_l2);
        display_status_set_text_timed(oled_l1, oled_l2, 8000);
      }

      /* Push response to outbound immediately so speaker + chat run in parallel
       * with SPIFFS session flash writes below. */
      mimi_msg_t out = {0};
      strncpy(out.channel, msg.channel, sizeof(out.channel) - 1);
      strncpy(out.chat_id, msg.chat_id, sizeof(out.chat_id) - 1);
      out.turn_gen = msg.turn_gen;
      out.content = strdup(final_text); /* transfer copy ownership to outbound */
      ESP_LOGI(TAG, "Queue final response to %s:%s (%d bytes)", out.channel,
               out.chat_id, (int)strlen(final_text));
      if (!out.content || message_bus_push_outbound(&out) != ESP_OK) {
        ESP_LOGW(TAG, "Outbound queue full, drop final response");
        free(out.content);
        voice_client_turn_finished(msg.turn_gen);
      }

      /* Save to unified session AFTER outbound queue push (zero latency impact on TTS/OLED/Telegram) */
      esp_err_t save_user = session_append(session_id, "user", effective_user_msg);
      char *annotated_asst = NULL;
      if (tool_breadcrumbs[0] != '\0') {
        size_t flen = strlen(final_text);
        size_t blen = strlen(tool_breadcrumbs);
        size_t total_len = flen + sizeof("\n[Tools executed: ]") + blen;
        annotated_asst = heap_caps_malloc(total_len, MALLOC_CAP_SPIRAM);
        if (!annotated_asst) {
          annotated_asst = malloc(total_len);
        }
        if (annotated_asst) {
          snprintf(annotated_asst, total_len, "%s\n[Tools executed: %s]",
                   final_text, tool_breadcrumbs);
        }
      }
      esp_err_t save_asst = session_append(
          session_id, "assistant", annotated_asst ? annotated_asst : final_text);
      free(annotated_asst);
      if (save_user != ESP_OK || save_asst != ESP_OK) {
        ESP_LOGW(TAG, "Session save failed for session %s (user=%s, assistant=%s)",
                 session_id, esp_err_to_name(save_user),
                 esp_err_to_name(save_asst));
      } else {
        ESP_LOGI(TAG, "Session saved (%s) for %s:%s", session_id, msg.channel, msg.chat_id);
      }
      free(final_text);
      final_text = NULL;
    } else {
      /* Error or empty response fallback */
      free(final_text);
      mimi_msg_t out = {0};
      strncpy(out.channel, msg.channel, sizeof(out.channel) - 1);
      strncpy(out.chat_id, msg.chat_id, sizeof(out.chat_id) - 1);
      out.turn_gen = msg.turn_gen;
      if (iteration > 0 && tool_output && (strstr(tool_output, "success") || strstr(tool_output, "displayed") || strstr(tool_output, "HIGH") || strstr(tool_output, "LOW"))) {
        out.content = strdup("Executed tool successfully.");
        display_status_set_text_timed("Action Executed", "Success", 8000);
      } else {
        out.content = strdup("Sorry, I encountered an error.");
        display_status_set_text_timed("Agent Error", "Please try again", 8000);
      }
      if (!out.content || message_bus_push_outbound(&out) != ESP_OK) {
        if (out.content) {
          ESP_LOGW(TAG, "Outbound queue full, drop response");
          free(out.content);
        }
        voice_client_turn_finished(msg.turn_gen);
      }
    }


    /* Free inbound message content and tagged copy */
    free(tagged_user_msg);
    free(msg.content);
    if (!turn_aborted) {
      display_status_idle();
    }

    /* Log memory status */
    ESP_LOGI(TAG, "Free PSRAM: %d bytes",
             (int)heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
  }
}

esp_err_t agent_loop_init(void) {
  ESP_LOGI(TAG, "Agent loop initialized");
  return ESP_OK;
}

esp_err_t agent_loop_start(void) {
  const uint32_t stack_candidates[] = {
      MIMI_AGENT_STACK, 20 * 1024, 16 * 1024, 14 * 1024, 12 * 1024,
  };

  for (size_t i = 0;
       i < (sizeof(stack_candidates) / sizeof(stack_candidates[0])); i++) {
    uint32_t stack_size = stack_candidates[i];
    BaseType_t ret =
        xTaskCreatePinnedToCore(agent_loop_task, "agent_loop", stack_size, NULL,
                                MIMI_AGENT_PRIO, NULL, MIMI_AGENT_CORE);

    if (ret == pdPASS) {
      ESP_LOGI(TAG, "agent_loop task created with stack=%u bytes",
               (unsigned)stack_size);
      return ESP_OK;
    }

    ESP_LOGW(TAG,
             "agent_loop create failed (stack=%u, free_internal=%u, "
             "largest_internal=%u), retrying...",
             (unsigned)stack_size,
             (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL),
             (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL));
  }

  return ESP_FAIL;
}
