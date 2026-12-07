#include "voice/tts_segment.h"

#include <ctype.h>
#include <stdbool.h>
#include <string.h>

#define TTS_SEGMENT_MIN_BYTES 96

static size_t utf8_width(const char *text)
{
    unsigned char lead = (unsigned char)*text;
    size_t width = lead >= 0xf0 ? 4 : lead >= 0xe0 ? 3 : lead >= 0xc0 ? 2 : 1;
    size_t actual = 1;
    while (actual < width && ((unsigned char)text[actual] & 0xc0) == 0x80) {
        actual++;
    }
    return actual;
}

size_t tts_utterance_length(const char *text)
{
    size_t offset = 0;
    for (size_t chars = 0; chars < TTS_UTTERANCE_MAX_CHARS && text[offset]; chars++) {
        offset += utf8_width(text + offset);
    }
    return offset;
}

static bool closing_mark(const char *text)
{
    return (*text && strchr("\"')]}", *text) != NULL) ||
           strncmp(text, "”", 3) == 0 || strncmp(text, "’", 3) == 0 ||
           strncmp(text, "」", 3) == 0 || strncmp(text, "』", 3) == 0 ||
           strncmp(text, "）", 3) == 0 || strncmp(text, "】", 3) == 0;
}

static bool sentence_mark(const char *text)
{
    if (*text == '.') {
        return !text[1] || isspace((unsigned char)text[1]) ||
               text[1] == '.' || text[1] == '!' || text[1] == '?' ||
               closing_mark(text + 1);
    }
    return *text == '!' || *text == '?' || strncmp(text, "。", 3) == 0 ||
           strncmp(text, "！", 3) == 0 || strncmp(text, "？", 3) == 0 ||
           strncmp(text, "…", 3) == 0;
}

size_t tts_segment_length(const char *text)
{
    size_t offset = 0;
    size_t soft_break = 0;
    while (text[offset] && offset < TTS_SEGMENT_MAX_BYTES) {
        const char *current = text + offset;
        size_t width = utf8_width(current);
        if (offset + width > TTS_SEGMENT_MAX_BYTES) {
            break;
        }
        if (isspace((unsigned char)*current)) {
            if (*current == '\n' && offset >= TTS_SEGMENT_MIN_BYTES) {
                return offset;
            }
            soft_break = offset;
        } else if (*current == ',' || *current == ';' || strncmp(current, "，", 3) == 0 ||
                   strncmp(current, "、", 3) == 0 || strncmp(current, "；", 3) == 0) {
            soft_break = offset + width;
        } else if (sentence_mark(current)) {
            size_t end = offset + width;
            while (end < TTS_SEGMENT_MAX_BYTES &&
                   (sentence_mark(text + end) || closing_mark(text + end))) {
                size_t mark_width = utf8_width(text + end);
                if (end + mark_width > TTS_SEGMENT_MAX_BYTES) {
                    break;
                }
                end += mark_width;
            }
            if (end >= TTS_SEGMENT_MIN_BYTES) {
                return end;
            }
            offset = end;
            continue;
        }
        offset += width;
    }
    if (text[offset] && soft_break >= TTS_SEGMENT_MAX_BYTES / 2) {
        return soft_break;
    }
    return offset;
}
