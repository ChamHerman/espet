#include "agent/voice_context.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    char prompt[2048];
    voice_context_prompt(prompt, sizeof(prompt), NULL, NULL);
    const char *cached_docs = strstr(prompt, "\n<!-- ESPET CACHED DOCS BEGIN -->\n"
                                            "\n<!-- ESPET CACHED DOCS END -->\n");
    const char *oled = strstr(prompt, "[OLED: topic | summary]");
    assert(cached_docs && oled && oled < cached_docs);
    char tiny[] = "xx";
    voice_context_prompt(tiny, 1, NULL, NULL);
    assert(tiny[0] == '\0' && tiny[1] == 'x');

    char history[] =
        "{\"role\":\"user\",\"content\":\"old user\"}\n"
        "{\"role\":\"assistant\",\"content\":\"old answer\"}\n"
        "{\"role\":\"user\",\"content\":\"我喜欢用中文聊天。\"}\n"
        "{\"role\":\"assistant\",\"content\":\"当然可以。\"}\n"
        "{\"role\":\"user\",\"content\":\"LED 是什么？\"}\n"
        "{\"role\":\"assistant\",\"content\":\"发光二极管。\\n[Tools executed: private details]\"}\n"
        "{\"role\":\"assistant\",\"content\":\"\\n[Tools executed: private details]\"}\n"
        "{\"role\":\"user\",\"content\":\" \\t \"}\n"
        "{\"role\":\"system\",\"content\":\"not dialogue\"}\n"
        "{\"role\":\"user\",\"content\":[]}\n";
    cJSON *messages = voice_context_messages(history);
    assert(cJSON_GetArraySize(messages) == 4);
    assert(!strcmp(cJSON_GetObjectItem(cJSON_GetArrayItem(messages, 0), "content")->valuestring,
                   "我喜欢用中文聊天。"));
    assert(!strcmp(cJSON_GetObjectItem(cJSON_GetArrayItem(messages, 3), "content")->valuestring,
                   "发光二极管。"));
    cJSON_Delete(messages);

    char oversized[3000];
    strcpy(oversized, "{\"role\":\"user\",\"content\":\"");
    for (int i = 0; i < 400; ++i) strcat(oversized, "你好");
    strcat(oversized, "\"}\n");
    messages = voice_context_messages(oversized);
    const char *preview = cJSON_GetObjectItem(cJSON_GetArrayItem(messages, 0), "content")->valuestring;
    assert(strlen(preview) <= 384 && strlen(preview) >= 380);
    assert(strlen(preview) % 3 == 0);
    cJSON_Delete(messages);

    char damaged[] = "partial line\n{\"role\":\"assistant\",\"content\":\"orphan\"}\n";
    messages = voice_context_messages(damaged);
    assert(cJSON_GetArraySize(messages) == 0);
    cJSON_Delete(messages);
    return 0;
}
