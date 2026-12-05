#pragma once

#include <stdbool.h>
#include <string.h>
#include "cJSON.h"

static inline bool history_has_text(const char *text)
{
    return text && text[strspn(text, " \t\r\n\v\f")] != '\0';
}

/* Fold the validated history prefix in a provider-owned array (after an optional system
 * message). On failure, leave the array unchanged. */
bool history_reference_fold(cJSON *messages, int history_count);
