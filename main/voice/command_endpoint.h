#pragma once

#include <stdbool.h>
#include <stdint.h>

/* Called once per complete 32 ms PCM frame. Isolated peaks neither confirm a
 * command nor extend a pause between words. */
#define COMMAND_ONSET_FRAMES 3
#define COMMAND_TRAILING_MS 1500

typedef struct {
    unsigned consecutive;
    bool heard_speech;
    int64_t last_voice_ms;
} command_endpoint_t;

typedef enum { COMMAND_LISTEN, COMMAND_EMPTY, COMMAND_DONE } command_status_t;

static inline bool command_endpoint_frame(command_endpoint_t *ep, bool loud, int64_t elapsed_ms)
{
    if (!loud) {
        ep->consecutive = 0;
        return false;
    }
    if (ep->consecutive < COMMAND_ONSET_FRAMES) ep->consecutive++;
    if (ep->consecutive < COMMAND_ONSET_FRAMES) return false;
    ep->heard_speech = true;
    ep->last_voice_ms = elapsed_ms;
    return true;
}

static inline command_status_t command_endpoint_status(const command_endpoint_t *ep,
                                                       int64_t elapsed_ms, int64_t lead_ms)
{
    if (!ep->heard_speech && elapsed_ms >= lead_ms) return COMMAND_EMPTY;
    if (ep->heard_speech && elapsed_ms - ep->last_voice_ms >= COMMAND_TRAILING_MS) return COMMAND_DONE;
    return COMMAND_LISTEN;
}
