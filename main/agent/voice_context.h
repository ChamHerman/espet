#pragma once

#include <stddef.h>
#include "cJSON.h"

/* Bound SPIFFS reads even after months of conversation. */
#define VOICE_HISTORY_TAIL_BYTES 8192

void voice_context_prompt(char *buf, size_t size, const char *persona_path, const char *profile_path);
/* Consumes a mutable, newline-delimited session tail. Caller owns the returned messages. */
cJSON *voice_context_messages(char *jsonl);
