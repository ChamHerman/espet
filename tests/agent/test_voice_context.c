#include "agent/voice_context.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    char history[] =
        "{\"role\":\"user\",\"content\":\"old user\"}\n"
        "{\"role\":\"assistant\",\"content\":\"old answer\"}\n"
        "{\"role\":\"user\",\"content\":\"我喜欢用中文聊天。\"}\n"
        "{\"role\":\"assistant\",\"content\":\"当然可以。\"}\n"
        "{\"role\":\"user\",\"content\":\"LED 是什么？\"}\n"
        "{\"role\":\"assistant\",\"content\":\"发光二极管。\\n[Tools executed: private details]\"}\n";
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
