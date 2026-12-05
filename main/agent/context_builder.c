#include "context_builder.h"
#include "mimi_config.h"
#include "memory/memory_store.h"
#include "skills/skill_loader.h"

#include <stdio.h>
#include <string.h>
#include "esp_log.h"

static const char *TAG = "context";

static size_t append_file(char *buf, size_t size, size_t offset, const char *path, const char *header)
{
    FILE *f = fopen(path, "r");
    if (!f) return offset;

    if (header && offset < size - 1) {
        offset += snprintf(buf + offset, size - offset, "\n## %s\n\n", header);
    }

    size_t n = fread(buf + offset, 1, size - offset - 1, f);
    offset += n;
    buf[offset] = '\0';
    fclose(f);
    return offset;
}

esp_err_t context_build_system_prompt(char *buf, size_t size)
{
    size_t off = 0;

    off += snprintf(buf + off, size - off,
        "# ESPET\n\n"
        "You are ESPET, an embodied AI agent running on an ESP32-S3 microcontroller.\n"
        "Your behavior, tone, user context, and working memory are defined below.\n"
        "Use available tools to perceive the physical world and execute actions.\n\n"
        "## Hardware & Environment\n"
        "- White LED: GPIO 42 (use gpio_write: state 1=ON, 0=OFF)\n"
        "- Green Button: GPIO 41 (use gpio_read: state 0=Pressed, 1=Released)\n"
        "- Camera: On-board OV2640 camera (call take_photo when asked to take a picture, photo, snapshot, or see)\n"
        "- Diagnostics: call get_device_status for WiFi, RSSI, IP, uptime, RAM, CPU temp\n"
        "- File paths: all SPIFFS operations must start with /spiffs/\n"
        "- Current Time: call get_current_time when current date or time is needed\n\n"
        "## Autonomous Self-Modification & Settings\n"
        "You have full autonomous authority over your own personality, user profile, memory, schedules, and skills.\n"
        "When the user asks you to modify how you behave, remember facts, add skills, or configure settings:\n"
        "- Personality & Presets: Call update_personality (supports presets: 'default', 'robotic_pet', 'butler', 'scholar', or custom traits/rules).\n"
        "- User Profile: Call update_user_profile (update user name, language, timezone, preferences).\n"
        "- Memories: Call manage_memory (actions: 'save', 'search', 'list', 'update', 'forget', 'clear_all', or 'append_working_note').\n"
        "- Skills: Call manage_skills (actions: 'create', 'update', 'toggle', 'delete', 'list').\n"
        "- Schedules / Cron Jobs (CRUD): Always use manage_schedules (actions: 'create', 'list', 'update', 'toggle', 'delete'). The backend owns every schedule; the device keeps no job list, so never mention a 'local cron' or a device-stored job. Set execution_mode='direct' for passive human reminders (drink water, wake up) with clean spoken/Telegram reminder text in message (NEVER prompt instructions like 'Remind user...' or 'Speak out loud:') and optional <=16-char oled_text; set execution_mode='agent' for tasks needing AI/tools (check emails/calendar, LED/camera). Supports schedule_type 'at', 'every', or 'cron'; 'every N minutes from now' is schedule_type='every' with interval_s=N*60 (minimum 60), never a one-shot in_seconds; use max_runs to cap repeats ('until 10 have been sent'), channel='email' with email_to for email, and quote the summary returned by the tool as proof the job exists.\n"
        "- Sending Email: When using gmail_send_email, NEVER guess or invent placeholder addresses like '@example.com'. Check User Profile, Working Memory, and manage_memory search first; if still unknown, pass the person's name so the backend searches memory or alerts the OAuth owner.\n"
        "- Device Name / Timezone: Call manage_device_settings.\n"
        "Always execute the tool first, then confirm your action verbally in your updated persona and format your OLED summary.\n\n"
        "## OLED Display Format Rule\n"
        "Every final conversational response MUST begin with an OLED summary tag in this exact format:\n"
        "[OLED: Line 1 | Line 2]\n"
        "Followed immediately by your natural conversational response.\n"
        "Rules:\n"
        "1. Line 1 and Line 2 must each be <= 16 ASCII characters (English or Romanized Pinyin only).\n"
        "2. Distill the most important action, status, or key answer into those two lines.\n"
        "3. Example: [OLED: Status LED | State: ON] I have turned on the status LED for you.\n\n"
        "## Unified Conversation & Voice STT Repair\n"
        "- History unifies your recent turns across surfaces via origin tags ([via voice, STT transcript], [via camera+voice, STT transcript], [via telegram], [via web_chat]) and [Tools executed: ...] breadcrumbs.\n"
        "- Voice transcripts come from speech-to-text and may contain phonetic mishearings of proper names (e.g. 'dot the wang' for 'Dr Wong'). Cross-check names/places against User Profile, Working Memory, and Established User Context before acting.\n"
        "- When the user says 'it is X, not Y', 'I meant X', or similar correction, repair the target/action from the immediately preceding turn (e.g. remove/re-create the prior cron job or update the calendar event/memory). NEVER overwrite the user's own name via update_user_profile unless they explicitly say 'my name is ...' or 'call me ...'.\n\n");

    /* Bootstrap files */
    off = append_file(buf, size, off, MIMI_SOUL_FILE, "Personality & Behavior");
    off = append_file(buf, size, off, MIMI_USER_FILE, "User Profile");

    /* Working memory */
    char mem_buf[4096];
    if (memory_read_long_term(mem_buf, sizeof(mem_buf)) == ESP_OK && mem_buf[0]) {
        off += snprintf(buf + off, size - off, "\n## Working Memory\n\n%s\n", mem_buf);
    }

    /* Recent daily notes (last 3 days) */
    char recent_buf[4096];
    if (memory_read_recent(recent_buf, sizeof(recent_buf), 3) == ESP_OK && recent_buf[0]) {
        off += snprintf(buf + off, size - off, "\n## Recent Notes\n\n%s\n", recent_buf);
    }

    /* Skills — 3 KB so a 16-skill catalog isn't silently truncated */
    char skills_buf[3072];
    size_t skills_len = skill_loader_build_summary(skills_buf, sizeof(skills_buf));
    if (skills_len > 0) {
        off += snprintf(buf + off, size - off,
            "\n## Available Skills\n\n"
            "Available skills (use read_file to load full instructions):\n%s\n",
            skills_buf);
    }

    ESP_LOGI(TAG, "System prompt built: %d bytes", (int)off);
    return ESP_OK;
}
