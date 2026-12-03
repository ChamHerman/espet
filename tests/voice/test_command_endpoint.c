/* Host regression: cc -std=c11 tests/voice/test_command_endpoint.c -o /tmp/test_endpoint */
#include <assert.h>
#include "../../main/voice/command_endpoint.h"

int main(void)
{
    command_endpoint_t short_word = {0};
    command_endpoint_frame(&short_word, true, 32);
    command_endpoint_frame(&short_word, true, 64);
    command_endpoint_frame(&short_word, true, 96);
    assert(command_endpoint_status(&short_word, 2095, 3500) == COMMAND_LISTEN);
    assert(command_endpoint_status(&short_word, 2096, 3500) == COMMAND_DONE);

    command_endpoint_t click = {0};
    command_endpoint_frame(&click, true, 32);
    command_endpoint_frame(&click, false, 64);
    assert(command_endpoint_status(&click, 3500, 3500) == COMMAND_EMPTY);

    command_endpoint_t late = {0};
    for (int t = 5856; t <= 5920; t += 32)
        command_endpoint_frame(&late, true, t);
    assert(command_endpoint_status(&late, 6000, 6000) == COMMAND_LISTEN);
    command_endpoint_frame(&late, false, 6400);
    for (int t = 7000; t <= 7064; t += 32)
        command_endpoint_frame(&late, true, t);
    assert(command_endpoint_status(&late, 9050, 6000) == COMMAND_LISTEN);
    assert(command_endpoint_status(&late, 9064, 6000) == COMMAND_DONE);
    assert(command_endpoint_status(&click, 6000, 6000) == COMMAND_EMPTY);
    return 0;
}
