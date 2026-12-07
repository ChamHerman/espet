/* Device — identity/timezone/sync (PUT /api/ui/device), messaging-channel
   summary, and what the device pulls on sync. */

import { Button, Input, Select, Switch, TimePicker } from "antd";
import { createStyles } from "antd-style";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { client } from "../api";
import { Icon } from "../components/Icon";
import { SectionDirtyChip } from "../components/StatusChips";
import { humanInterval, useApp } from "../store";
import { isQuietHoursActive } from "../time";
import type { PhotoDestination, QuietHoursMode } from "../types";
import { Badge, Card, KV, useIsMobile, useLayout } from "../ui";
import { TIMEZONES } from "./deviceZones";

const SYNC_INTERVALS = [60, 300, 900, 1800, 3600];
const DEFAULT_SPEAKER_VOLUME = 100;
const DEFAULT_QUIET_START = "23:00";
const DEFAULT_QUIET_END = "07:00";
const DEFAULT_QUIET_MODE: QuietHoursMode = "suppress";
const PHOTO_DESTINATIONS: { value: PhotoDestination; label: string }[] = [
  { value: "web", label: "Web Chat" },
  { value: "telegram", label: "Telegram" },
  { value: "both", label: "Web Chat and Telegram" },
];
const QUIET_MODES: { value: QuietHoursMode; label: string }[] = [
  { value: "suppress", label: "Mute all proactive alerts" },
  { value: "silent", label: "Mute speaker & OLED only" },
];

function parseHHmm(val: string) {
  const m = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(val.trim());
  const hh = m ? Number(m[1]) : 23;
  const mm = m ? Number(m[2]) : 0;
  return dayjs().hour(hh).minute(mm).second(0).millisecond(0);
}

const useDeviceSummaryStyles = createStyles(({ css }) => ({
  columns: css`
    grid-template-columns: repeat(2, minmax(0, 1fr));
    @media (max-width: 720px) {
      grid-template-columns: minmax(0, 1fr);
    }
  `,
  stackOnPhone: css`
    @media (max-width: 720px) {
      && {
        flex-direction: column;
        align-items: flex-start;
        gap: 8px;
      }
    }
  `,
  wrapText: css`
    overflow-wrap: anywhere;
  `,
  channelName: css`
    @media (max-width: 720px) {
      && {
        white-space: normal;
        overflow: visible;
        text-overflow: clip;
      }
    }
  `,
}));

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 12 }}>
        <span
          style={{
            fontSize: 11,
            fontWeight: 600,
            letterSpacing: "0.08em",
            textTransform: "uppercase",
            color: "#737373",
          }}
        >
          {title}
        </span>
        <span style={{ flex: 1, height: 1, background: "rgba(255,255,255,0.07)" }} />
      </div>
      {children}
    </section>
  );
}

function Field({ label, hint, aside, children }: {
  label: string;
  hint?: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0 }}>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8 }}>
        <span style={{ fontSize: 12, color: "#a3a3a3" }}>{label}</span>
        {aside}
      </div>
      {children}
      {hint && <div style={{ fontSize: 12, lineHeight: 1.5, color: "#737373" }}>{hint}</div>}
    </div>
  );
}

export function DeviceView() {
  const { config, selectedDeviceId, patchConfig, setDirty, toast } = useApp();
  const { styles } = useLayout();
  const isMobile = useIsMobile();
  const { styles: summary, cx } = useDeviceSummaryStyles();
  const dev = config?.device;
  const [name, setName] = useState(dev?.name ?? "");
  const [speakerVoice, setSpeakerVoice] = useState(dev?.tts_voice ?? "");
  const [speakerVolume, setSpeakerVolume] = useState(dev?.tts_volume ?? DEFAULT_SPEAKER_VOLUME);
  const [photoDestination, setPhotoDestination] = useState<PhotoDestination>(dev?.photo_destination ?? "web");
  const [photoTelegramChat, setPhotoTelegramChat] = useState(dev?.photo_telegram_chat_id ?? "");
  const [telegramChats, setTelegramChats] = useState<string[]>([]);
  const [speakerVoices, setSpeakerVoices] = useState<{ value: string; label: string }[]>([]);
  const [tz, setTz] = useState(dev?.timezone ?? "");
  const [interval, setIntervalS] = useState(dev?.sync_interval_s ?? 300);
  const [quietEnabled, setQuietEnabled] = useState(dev?.quiet_hours_enabled ?? false);
  const [quietStart, setQuietStart] = useState(dev?.quiet_hours_start ?? DEFAULT_QUIET_START);
  const [quietEnd, setQuietEnd] = useState(dev?.quiet_hours_end ?? DEFAULT_QUIET_END);
  const [quietMode, setQuietMode] = useState<QuietHoursMode>(
    dev?.quiet_hours_mode === "silent" ? "silent" : DEFAULT_QUIET_MODE
  );
  const [nowTick, setNowTick] = useState(() => Date.now());

  useEffect(() => {
    if (config?.device) {
      setName(config.device.name ?? "");
      setSpeakerVoice(config.device.tts_voice ?? "");
      setSpeakerVolume(config.device.tts_volume ?? DEFAULT_SPEAKER_VOLUME);
      setPhotoDestination(config.device.photo_destination ?? "web");
      setPhotoTelegramChat(config.device.photo_telegram_chat_id ?? "");
      setTz(config.device.timezone ?? "");
      setIntervalS(config.device.sync_interval_s ?? 300);
      setQuietEnabled(Boolean(config.device.quiet_hours_enabled));
      setQuietStart(config.device.quiet_hours_start ?? DEFAULT_QUIET_START);
      setQuietEnd(config.device.quiet_hours_end ?? DEFAULT_QUIET_END);
      setQuietMode(config.device.quiet_hours_mode === "silent" ? "silent" : DEFAULT_QUIET_MODE);
    }
  }, [config?.device]);

  useEffect(() => {
    const id = window.setInterval(() => setNowTick(Date.now()), 30000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    let active = true;
    setTelegramChats([]);
    client.telegramBindings().then(({ bindings }) => {
      if (active) setTelegramChats(Object.keys(bindings).filter((chatId) => bindings[chatId] === selectedDeviceId));
    }).catch(() => {
      if (active) toast("Could not load Telegram chat bindings", "error");
    });
    return () => { active = false; };
  }, [selectedDeviceId, toast]);

  useEffect(() => {
    let active = true;
    client.speakerVoices().then(({ default_voice, voices }) => {
      if (active) setSpeakerVoices([
        { value: "", label: `Backend default (${default_voice})` },
        ...voices.map(({ id, label }) => ({ value: id, label })),
      ]);
    }).catch(() => {
      if (active) toast("Could not load speaker voices", "error");
    });
    return () => { active = false; };
  }, [toast]);

  const savedSpeakerVolume = dev?.tts_volume ?? DEFAULT_SPEAKER_VOLUME;
  const volumeDirty = !!dev && speakerVolume !== savedSpeakerVolume;
  const savedPhotoDestination = dev?.photo_destination ?? "web";
  const savedPhotoChat = dev?.photo_telegram_chat_id ?? "";
  const needsTelegramChat = photoDestination !== "web";
  const photoDirty = !!dev && (
    photoDestination !== savedPhotoDestination ||
    (needsTelegramChat && photoTelegramChat !== savedPhotoChat)
  );
  const photoSelectionValid = !needsTelegramChat || telegramChats.includes(photoTelegramChat);
  const savedQuietEnabled = Boolean(dev?.quiet_hours_enabled);
  const savedQuietStart = dev?.quiet_hours_start ?? DEFAULT_QUIET_START;
  const savedQuietEnd = dev?.quiet_hours_end ?? DEFAULT_QUIET_END;
  const savedQuietMode: QuietHoursMode =
    dev?.quiet_hours_mode === "silent" ? "silent" : DEFAULT_QUIET_MODE;
  const quietTimesEqual = quietEnabled && quietStart === quietEnd;
  const quietValid = !quietTimesEqual;
  const quietDirty = !!dev && (
    quietEnabled !== savedQuietEnabled ||
    quietStart !== savedQuietStart ||
    quietEnd !== savedQuietEnd ||
    quietMode !== savedQuietMode
  );
  const otherSettingsDirty = !!dev && (
    name.trim() !== dev.name ||
    tz !== dev.timezone ||
    speakerVoice !== (dev.tts_voice ?? "") ||
    interval !== dev.sync_interval_s
  );
  const dirty = !!dev && (otherSettingsDirty || volumeDirty || photoDirty || quietDirty);

  useEffect(() => {
    setDirty("device", dirty);
  }, [dirty, setDirty]);

  if (!config || !dev) return null;

  const isQuietNow = isQuietHoursActive(
    { enabled: quietEnabled, start: quietStart, end: quietEnd, timezone: tz || dev.timezone },
    new Date(nowTick)
  );
  const quietWindowSummary = quietStart > quietEnd
    ? `Overnight window: ${quietStart} → ${quietEnd} next day.`
    : `Same-day window: ${quietStart} → ${quietEnd}.`;
  const savedQuietSummary = savedQuietEnabled
    ? `${savedQuietStart}–${savedQuietEnd} (${savedQuietMode === "silent" ? "Speaker muted" : "All suppressed"})`
    : "Off";

  const save = async () => {
    if (!quietValid) {
      toast("Quiet hours start and end times must be different.", "error");
      return;
    }
    try {
      const res = await client.saveDevice({
        name: name.trim(),
        tts_voice: speakerVoice,
        tts_volume: speakerVolume,
        timezone: tz,
        sync_interval_s: interval,
        quiet_hours_enabled: quietEnabled,
        quiet_hours_start: quietStart,
        quiet_hours_end: quietEnd,
        quiet_hours_mode: quietMode,
        ...(photoDirty ? {
          photo_destination: photoDestination,
          photo_telegram_chat_id: needsTelegramChat ? photoTelegramChat : "",
        } : {}),
      }, selectedDeviceId || undefined);
      patchConfig((c) => {
        c.device = { ...c.device, ...res.device };
        c.versions.device = res.versions.device;
      });
      setDirty("device", false);
      toast("Device settings saved — device will pull them");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const pullRows = [
    { k: "USER.md", v: "profile" },
    { k: "SOUL.md", v: "personality" },
    { k: "MEMORY.md", v: "memory" },
    { k: "cron.json", v: "schedules" },
    { k: "skills/*.md", v: "playbooks" },
    { k: "Timezone (TZ)", v: dev.posix_tz || "UTC0" },
    { k: "Quiet hours", v: savedQuietSummary },
  ];

  const channels = [
    {
      name: "Hybrid Cloud Gateway & LLM Relay",
      meta: "Backend polls Telegram and injects LLM API key; device connects via persistent WebSocket. Configure in the Cloud page.",
      badge: "Cloud Mode (/cloud)",
      tone: "success" as const,
    },
    {
      name: "Telegram (Direct)",
      meta: "Bot token stored on the device (NVS — set via serial CLI). Cron jobs and the agent can deliver messages to any chat ID.",
      badge: "Direct Mode",
      tone: "default" as const,
    },
    {
      name: "Feishu / Lark (Archived)",
      meta: "Disabled by default via sdkconfig (CONFIG_ESPET_ENABLE_FEISHU=n). Enable via firmware config if needed.",
      badge: "Archived",
      tone: "default" as const,
    },
    {
      name: "Google (Gmail · Calendar · Drive)",
      meta: "Managed by this backend — link or relink the account from the Home page.",
      badge: "Backend",
      tone: "default" as const,
    },
    {
      name: "Live chat (this dashboard)",
      meta: "Browser connects straight to the device WebSocket gateway — a transparent transcript of prompts and replies.",
      badge: "Browser ⇄ Device",
      tone: "default" as const,
    },
  ];

  return (
    <div className={styles.stack}>
      <Card>
        <div className={styles.cardHead}>
          <div className={styles.cardTitle}>
            <Icon name="cpu" /> Device settings
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <SectionDirtyChip section="device" />
          </div>
        </div>
        <div className={styles.stack} style={{ gap: 24 }}>
          <Group title="Identity">
            <div className={cx(styles.grid, summary.columns)}>
              <Field
                label="Device name"
                hint='Display name in the dashboard. Voice wake phrase is fixed to "Hey Nova" (on-chip WakeNet).'
              >
                <Input
                  maxLength={31}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </Field>
              <Field
                label="Timezone"
                hint={`Browser is in ${Intl.DateTimeFormat().resolvedOptions().timeZone}. Applied on the device via TZ.`}
              >
                <Select
                  style={{ width: "100%" }}
                  value={tz}
                  onChange={(v) => setTz(v)}
                  options={[
                    ...TIMEZONES.map((t) => ({ value: t, label: t })),
                    ...(TIMEZONES.includes(dev.timezone)
                      ? []
                      : [{ value: dev.timezone, label: dev.timezone }]),
                  ]}
                />
              </Field>
            </div>
          </Group>

          <Group title="Sync, audio & camera">
            <div className={cx(styles.grid, summary.columns)}>
              <Field
                label="Config sync interval"
                hint="How often the ESP32 pulls this config (it also pulls once at boot)."
              >
                <Select
                  style={{ width: "100%" }}
                  value={interval}
                  onChange={(v) => setIntervalS(v)}
                  options={[
                    ...SYNC_INTERVALS.map((s) => ({ value: s, label: `Every ${humanInterval(s)}` })),
                    ...(SYNC_INTERVALS.includes(dev.sync_interval_s)
                      ? []
                      : [
                          {
                            value: dev.sync_interval_s,
                            label: `Every ${humanInterval(dev.sync_interval_s)} (custom)`,
                          },
                        ]),
                  ]}
                />
              </Field>
              <Field
                label="Speaker voice"
                hint="Voice replies use this setting after saving. Restart ESPET to refresh the “Yes?” wake prompt."
              >
                <Select
                  aria-label="Speaker voice"
                  style={{ width: "100%" }}
                  value={speakerVoice}
                  options={speakerVoices}
                  disabled={speakerVoices.length === 0}
                  onChange={(value) => setSpeakerVoice(value)}
                />
              </Field>
              <Field
                label="Speaker volume"
                aside={<span className="espet-mono" aria-hidden="true">{speakerVolume}%</span>}
                hint="100% is the default. Changes apply to new voice replies after saving."
              >
                <input
                  type="range"
                  min={0}
                  max={200}
                  value={speakerVolume}
                  aria-label="Speaker volume"
                  aria-valuetext={`${speakerVolume}%`}
                  style={{ accentColor: "var(--espet-accent)", width: "100%", height: 32, margin: 0 }}
                  onChange={(event) => setSpeakerVolume(event.currentTarget.valueAsNumber)}
                />
              </Field>
              <Field
                label="Camera button sends to"
                hint={
                  needsTelegramChat && telegramChats.length === 0
                    ? "Bind a Telegram chat to this device on the Cloud page first."
                    : "Applies to captures started with the device’s camera button."
                }
              >
                <Select<PhotoDestination>
                  aria-label="Camera button sends to"
                  style={{ width: "100%" }}
                  value={photoDestination}
                  options={PHOTO_DESTINATIONS}
                  onChange={(destination) => {
                    const chat = photoTelegramChat || (telegramChats.length === 1 ? telegramChats[0] : "");
                    setPhotoDestination(destination);
                    setPhotoTelegramChat(chat);
                  }}
                />
                {needsTelegramChat && (
                  <Select<string>
                    aria-label="Camera button Telegram chat"
                    placeholder="Choose a bound Telegram chat"
                    style={{ width: "100%", marginTop: 8 }}
                    value={photoTelegramChat || undefined}
                    options={telegramChats.map((chatId) => ({ value: chatId, label: `Telegram chat ${chatId}` }))}
                    onChange={(chatId) => setPhotoTelegramChat(chatId)}
                  />
                )}
              </Field>
            </div>
          </Group>

          <div id="sec-quiet-hours" className="espet-section">
            <Group title="Quiet hours">
              <div className={cx(styles.grid, summary.columns)}>
                <Field
                  label="Sleep / quiet hours"
                  aside={
                    quietEnabled ? (
                      isQuietNow ? (
                        <Badge tone="warning">Active Now</Badge>
                      ) : (
                        <Badge tone="success">Scheduled</Badge>
                      )
                    ) : (
                      <Badge>Off</Badge>
                    )
                  }
                  hint="Pauses unprompted reminders, heartbeats, and camera greetings during sleep hours. Voice wake, buttons, and chat still work."
                >
                  <div className="espet-quiet-toggle">
                    <Switch
                      checked={quietEnabled}
                      aria-label="Enable quiet hours"
                      onChange={(checked) => setQuietEnabled(checked)}
                    />
                    <span className="espet-quiet-toggle-label">
                      {quietEnabled ? "Enabled during sleep window" : "Disabled"}
                    </span>
                  </div>
                </Field>

                <Field
                  label="During quiet hours"
                  hint={
                    quietMode === "silent"
                      ? "Mutes ESP32 speaker & OLED; Telegram and email schedules still deliver silently."
                      : "Suppresses all scheduled jobs, heartbeats, welcome greetings, and stranger alerts."
                  }
                >
                  <Select<QuietHoursMode>
                    aria-label="During quiet hours"
                    style={{ width: "100%" }}
                    value={quietMode}
                    disabled={!quietEnabled}
                    options={QUIET_MODES}
                    onChange={(value) => setQuietMode(value)}
                  />
                </Field>

                <Field
                  label="Start time"
                  hint={
                    <>
                      Evaluated in{" "}
                      <span className="espet-mono">{tz || dev.timezone || "Asia/Kuala_Lumpur"}</span>{" "}
                      (24-hour clock).
                    </>
                  }
                >
                  <TimePicker
                    aria-label="Quiet hours start time"
                    format="HH:mm"
                    allowClear={false}
                    needConfirm={false}
                    inputReadOnly={isMobile}
                    style={{ width: "100%" }}
                    disabled={!quietEnabled}
                    status={quietTimesEqual ? "error" : undefined}
                    value={parseHHmm(quietStart)}
                    onSelect={(v) => {
                      if (v) setQuietStart(v.format("HH:mm"));
                    }}
                    onChange={(v) => {
                      if (v) setQuietStart(v.format("HH:mm"));
                    }}
                  />
                </Field>

                <Field
                  label="End time"
                  hint={
                    quietTimesEqual ? (
                      <span style={{ color: "#eda7a7" }}>Start and end times must be different.</span>
                    ) : (
                      <span className="espet-mono">{quietWindowSummary}</span>
                    )
                  }
                >
                  <TimePicker
                    aria-label="Quiet hours end time"
                    format="HH:mm"
                    allowClear={false}
                    needConfirm={false}
                    inputReadOnly={isMobile}
                    style={{ width: "100%" }}
                    disabled={!quietEnabled}
                    status={quietTimesEqual ? "error" : undefined}
                    value={parseHHmm(quietEnd)}
                    onSelect={(v) => {
                      if (v) setQuietEnd(v.format("HH:mm"));
                    }}
                    onChange={(v) => {
                      if (v) setQuietEnd(v.format("HH:mm"));
                    }}
                  />
                </Field>
              </div>
            </Group>
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <Button
              type="primary"
              disabled={!dirty || !name.trim() || !quietValid || (photoDirty && !photoSelectionValid)}
              icon={<Icon name="save" size={15} />}
              onClick={save}
            >
              Save device settings
            </Button>
          </div>
        </div>
      </Card>

      <div className={cx(styles.grid, summary.columns)}>
        <Card>
          <div className={cx(styles.cardHead, summary.stackOnPhone)}>
            <div className={styles.cardTitle}>
              <Icon name="send" /> Messaging channels
            </div>
            <a
              href="#cloud"
              style={{
                fontSize: 12,
                color: "#93c5fd",
                textDecoration: "none",
                padding: "3px 10px",
                borderRadius: 999,
                border: "1px solid rgba(147,197,253,0.3)",
                background: "rgba(147,197,253,0.08)",
              }}
            >
              Configure Cloud Gateway ↗
            </a>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
            {channels.map((c) => (
              <div className={cx(styles.rowItem, summary.stackOnPhone)} key={c.name}>
                <div className={cx(styles.grow, summary.wrapText)}>
                  <div className={cx(styles.name, summary.channelName)}>{c.name}</div>
                  <div className={styles.meta}>{c.meta}</div>
                </div>
                <Badge tone={c.tone}>{c.badge}</Badge>
              </div>
            ))}
          </div>
        </Card>

        <Card className={summary.wrapText}>
          <div className={styles.cardHead}>
            <div className={styles.cardTitle}>
              <Icon name="refresh" /> What the device pulls
            </div>
          </div>
          <KV rows={pullRows} />
          <div className={styles.sectionNote} style={{ marginTop: 12 }}>
            <Icon name="shield" size={16} style={{ flexShrink: 0 }} />
            <span>
              Transport is plain HTTP with a shared device API key (Bearer).
              Serve over HTTPS when the host terminates TLS.
            </span>
          </div>
        </Card>
      </div>
    </div>
  );
}
