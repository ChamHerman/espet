/* Host regression: cc -std=c11 tests/voice/test_tts_segment.c main/voice/tts_segment.c -Imain -o /tmp/test_tts_segment */
#include "voice/tts_segment.h"

#include <assert.h>
#include <string.h>

static void expect_segment(const char *text, const char *segment)
{
    size_t length = tts_segment_length(text);
    assert(length == strlen(segment));
    assert(memcmp(text, segment, length) == 0);
}

int main(void)
{
    expect_segment("", "");
    expect_segment("Stay hydrated.", "Stay hydrated.");
    expect_segment("Stay hydrated. Take small sips throughout the day. Keep a bottle nearby.",
                   "Stay hydrated. Take small sips throughout the day.");
    expect_segment("Drink water regularly throughout the day. Keep a bottle nearby.",
                   "Drink water regularly throughout the day.");
    expect_segment("“Drink water regularly throughout the day!” Keep a bottle nearby.",
                   "“Drink water regularly throughout the day!”");
    expect_segment("记得随时补充水分。口渴时可以喝几口。运动后也要记得喝水。",
                   "记得随时补充水分。");
    expect_segment("The measured amount is 2.5 liters. Use it as a rough guide.",
                   "The measured amount is 2.5 liters.");
    expect_segment("Please check the example.com link first. Then close the page.",
                   "Please check the example.com link first.");
    expect_segment("Please check with your doctor\nDrink a glass of water.",
                   "Please check with your doctor");
    expect_segment("第一句说明要记得补水……后面也可以细说。",
                   "第一句说明要记得补水……");

    char long_text[2 * TTS_SEGMENT_MAX_BYTES + 1];
    memset(long_text, 'a', sizeof(long_text) - 1);
    long_text[sizeof(long_text) - 1] = '\0';
    long_text[TTS_SEGMENT_MAX_BYTES - 10] = ' ';
    assert(tts_segment_length(long_text) == TTS_SEGMENT_MAX_BYTES - 10);

    for (size_t i = 0; i < sizeof(long_text) - 3; i += 3) {
        memcpy(long_text + i, "水", 3);
    }
    long_text[(sizeof(long_text) - 1) / 3 * 3] = '\0';
    size_t length = tts_segment_length(long_text);
    assert(length <= TTS_SEGMENT_MAX_BYTES && length > TTS_SEGMENT_MAX_BYTES - 3);
    assert(length % 3 == 0);

    char utterance[3 * (TTS_UTTERANCE_MAX_CHARS + 1) + 1];
    for (size_t i = 0; i < sizeof(utterance) - 1; i += 3) {
        memcpy(utterance + i, "水", 3);
    }
    utterance[sizeof(utterance) - 1] = '\0';
    assert(tts_utterance_length(utterance) == 3 * TTS_UTTERANCE_MAX_CHARS);
    assert(tts_utterance_length("喝水。") == strlen("喝水。"));
    return 0;
}
