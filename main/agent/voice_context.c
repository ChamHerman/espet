#include "voice_context.h"
#include "cached_docs.h"
#include "history_reference.h"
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
    if (!path) return;
    FILE *f = fopen(path, "r");
    if (!f) return;
    size_t n = fread(out, 1, limit + 1, f);
    fclose(f);
    out[n] = '\0';
    shorten(out, limit);
}

static size_t append_excerpt(char *buf, size_t room, const char *heading, const char *text)
{
    size_t heading_len = strlen(heading);
    if (!text[0] || room <= heading_len) return 0;
    size_t n = strlen(text);
    if (n > room - heading_len) {
        n = room - heading_len;
        while (n && ((unsigned char)text[n] & 0xc0) == 0x80) --n;
    }
    if (!n) return 0;
    memcpy(buf, heading, heading_len);
    memcpy(buf + heading_len, text, n);
    return heading_len + n;
}

void voice_context_prompt(char *buf, size_t size, const char *persona_path, const char *profile_path)
{
    if (!buf || !size) return;
    static const char instructions[] =
        "You are ESPET, speaking with your user. Reply naturally and briefly in the user's language. "
        "Use recent dialogue to resolve references, not as evidence about the user or the world. "
        "If the intended action or its target is still unclear, ask one brief clarification question "
        "and wait for the user's reply. For example, if 'Align to this' has no clear target, ask "
        "what to align and what to align it to. If a direct answer is supported, give it now. "
        "For a clear request that needs an action, a profile update, reminder, alarm, timer, "
        "schedule/cron job, hardware control, live or device information, a lookup, relevant "
        "saved memory or skill instructions, or older context beyond the recent dialogue, call "
        "request_full_context before answering. Never claim an action, reminder, or observation "
        "was performed without its tool result. If the user is signing off, call end_conversation. "
        "Start a spoken answer with [OLED: topic | summary], up to 16 ASCII characters per line.\n";
    const size_t instructions_len = sizeof(instructions) - 1;
    const size_t begin_len = sizeof(CACHED_DOCS_BEGIN) - 1;
    const size_t end_len = sizeof(CACHED_DOCS_END) - 1;
    if (size <= instructions_len + begin_len + end_len) {
        snprintf(buf, size, "%s", instructions);
        return;
    }

    char persona[PERSONA_BYTES + 2], profile[PROFILE_BYTES + 2];
    read_excerpt(persona_path, persona, PERSONA_BYTES);
    read_excerpt(profile_path, profile, PROFILE_BYTES);
    memcpy(buf, instructions, instructions_len);
    memcpy(buf + instructions_len, CACHED_DOCS_BEGIN, begin_len);
    size_t off = instructions_len + begin_len;
    size_t docs_limit = size - end_len - 1;
    off += append_excerpt(buf + off, docs_limit - off, "User profile excerpt:\n", profile);
    off += append_excerpt(buf + off, docs_limit - off, "\nPersona excerpt:\n", persona);
    memcpy(buf + off, CACHED_DOCS_END, sizeof(CACHED_DOCS_END));
}

cJSON *voice_context_messages(char *jsonl)
{
    cJSON *messages = cJSON_CreateArray();
    if (!messages || !jsonl) return messages;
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
        if (!history_has_text(content)) {
            cJSON_Delete(entry);
            continue;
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
    /* Omit an orphaned assistant reply from before the first retained user turn. */
    cJSON *first;
    while ((first = cJSON_GetArrayItem(messages, 0)) &&
           strcmp(cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(first, "role")), "user")) {
        cJSON_DeleteItemFromArray(messages, 0);
    }
    return messages;
}
