#pragma once

#include <stddef.h>

#define TTS_SEGMENT_MAX_BYTES 320
#define TTS_UTTERANCE_MAX_CHARS 800

/* Length in UTF-8 bytes from the first non-space byte of an utterance. */
size_t tts_segment_length(const char *text);

/* UTF-8 byte length of the prefix within the speaking limit. */
size_t tts_utterance_length(const char *text);
