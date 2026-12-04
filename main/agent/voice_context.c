#include "voice_context.h"
#include <stdio.h>
#include <string.h>

#define RECENT_MESSAGES 4
#define MESSAGE_BYTES 384
#define PERSONA_BYTES 512
#define PROFILE_BYTES 384

/* Keep complete UTF-8 characters and mark omitted content explicitly. */
static void shorten(char *text, size_t limit)
{
    if (strlen(text) <= limit) return;
    size_t cut = limit - strlen("…");
    while (cut && ((unsigned char)text[cut] & 0xc0) == 0x80) --cut;
    strcpy(text + cut, "…");
}

static void read_excerpt(const char *path, char *out, size_t limit)
{
    out[0] = '\0';
    FILE *f = fopen(path, "r");
    if (!f) return;
    size_t n = fread(out, 1, limit + 1, f);
    fclose(f);
    out[n] = '\0';
    shorten(out, limit);
}

void voice_context_prompt(char *buf, size_t size, const char *persona_path, const char *profile_path)
{
    char persona[PERSONA_BYTES + 2], profile[PROFILE_BYTES + 2];
    read_excerpt(persona_path, persona, PERSONA_BYTES);
    read_excerpt(profile_path, profile, PROFILE_BYTES);
    snprintf(buf, size,
             "You are ESPET, speaking with your user. Use the profile and recent dialogue "
             "when relevant. Reply naturally and briefly in the user's language. "
             "Use the recent dialogue to resolve references. If the intended action or its target "
             "is still unclear, ask one brief clarification question and wait for the user's reply. "
             "For example, if 'Align to this' has no clear target, ask what to align and what to align it to. "
             "If a direct answer is supported, give it now. For a clear request that needs an action, "
             "reminder, alarm, timer, schedule/cron job, hardware control, live or device information, "
             "lookup, or relevant personal or earlier context beyond this excerpt, "
             "call request_full_context before answering. Never claim an action, reminder, "
             "or observation was performed without its tool result. If the user is signing off, call end_conversation. "
             "Start a spoken answer with [OLED: topic | summary], "
             "up to 16 ASCII characters per line.\nPersona excerpt:\n%s\nUser profile excerpt:\n%s",
             persona, profile);
}

cJSON *voice_context_messages(char *jsonl)
{
    cJSON *messages = cJSON_CreateArray();
    if (!messages) return NULL;
    /* Start from the newest record, so older lines never incur JSON heap work. */
    char *end = jsonl + strlen(jsonl);
    while (end > jsonl && cJSON_GetArraySize(messages) < RECENT_MESSAGES) {
        while (end > jsonl && end[-1] == '\n') --end;
        *end = '\0';
        if (end == jsonl) break;
        char *line = end;
        while (line > jsonl && line[-1] != '\n') --line;
        end = line;
        cJSON *entry = cJSON_ParseWithOpts(line, NULL, 1);
        const char *role = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(entry, "role"));
        char *content = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(entry, "content"));
        if (!role || !content || (strcmp(role, "user") && strcmp(role, "assistant"))) {
            cJSON_Delete(entry);
            continue;
        }
        if (!strcmp(role, "assistant")) {
            char *tools = strstr(content, "\n[Tools executed: ");
            if (tools) *tools = '\0';
        }
        shorten(content, MESSAGE_BYTES);
        /* Session records also contain timestamps. Pass only the two chat fields. */
        cJSON *msg = cJSON_CreateObject();
        if (!msg || !cJSON_AddStringToObject(msg, "role", role) ||
            !cJSON_AddStringToObject(msg, "content", content) || !cJSON_InsertItemInArray(messages, 0, msg)) {
            cJSON_Delete(msg);
            cJSON_Delete(entry);
            cJSON_Delete(messages);
            return NULL;
        }
        cJSON_Delete(entry);
    }
    /* Anthropic requires a user message first if the tail starts mid-exchange. */
    cJSON *first;
    while ((first = cJSON_GetArrayItem(messages, 0)) &&
           strcmp(cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(first, "role")), "user")) {
        cJSON_DeleteItemFromArray(messages, 0);
    }
    return messages;
}
