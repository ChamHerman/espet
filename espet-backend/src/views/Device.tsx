/* Device — identity/timezone/sync (PUT /api/ui/device), messaging-channel
   summary, and the config-version pull table. */

import { Button, Input, Select } from "antd";
import { useEffect, useState } from "react";
import { client } from "../api";
import { Icon } from "../components/Icon";
import { SectionDirtyChip } from "../components/StatusChips";
import { humanInterval, useApp } from "../store";
import type { PhotoDestination } from "../types";
import { Badge, Card, KV, useLayout } from "../ui";
import { TIMEZONES } from "./deviceZones";

const SYNC_INTERVALS = [60, 300, 900, 1800, 3600];
const DEFAULT_SPEAKER_VOLUME = 100;
const PHOTO_DESTINATIONS: { value: PhotoDestination; label: string }[] = [
  { value: "web", label: "Web Chat" },
  { value: "telegram", label: "Telegram" },
  { value: "both", label: "Web Chat and Telegram" },
];

export function DeviceView() {
  const { config, selectedDeviceId, patchConfig, setDirty, toast } = useApp();
  const { styles } = useLayout();
  const dev = config?.device;
  const [name, setName] = useState(dev?.name ?? "");
  const [speakerVoice, setSpeakerVoice] = useState(dev?.tts_voice ?? "");
  const [speakerVolume, setSpeakerVolume] = useState(dev?.tts_volume ?? DEFAULT_SPEAKER_VOLUME);
  const [photoDestination, setPhotoDestination] = useState<PhotoDestination>(dev?.photo_destination ?? "web");
  const [photoTelegramChat, setPhotoTelegramChat] = useState(dev?.photo_telegram_chat_id ?? "");
  const [telegramChats, setTelegramChats] = useState<string[]>([]);
  const [speakerVoices, setSpeakerVoices] = useState<{ value: string; label: string }[]>([]);
  const [pronunciation, setPronunciation] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [tz, setTz] = useState(dev?.timezone ?? "");
  const [interval, setIntervalS] = useState(dev?.sync_interval_s ?? 300);

  useEffect(() => {
    if (config?.device) {
      setName(config.device.name ?? "");
      setSpeakerVoice(config.device.tts_voice ?? "");
      setSpeakerVolume(config.device.tts_volume ?? DEFAULT_SPEAKER_VOLUME);
      setPhotoDestination(config.device.photo_destination ?? "web");
      setPhotoTelegramChat(config.device.photo_telegram_chat_id ?? "");
      setPronunciation(config.device.wake_pronunciation ?? "");
      setTz(config.device.timezone ?? "");
      setIntervalS(config.device.sync_interval_s ?? 300);
    }
  }, [config?.device]);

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
    let cancelled = false;
    setSuggestions([]);
    const value = name.trim();
    const timer = window.setTimeout(() => {
      if (value) client.checkWakeName(value).then(({ suggestions }) => {
        if (!cancelled) setSuggestions(suggestions);
      }).catch(() => {});
    }, 300);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [name]);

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

  if (!config || !dev) return null;

  const savedSpeakerVolume = dev.tts_volume ?? DEFAULT_SPEAKER_VOLUME;
  const volumeDirty = speakerVolume !== savedSpeakerVolume;
  const savedPhotoDestination = dev.photo_destination ?? "web";
  const savedPhotoChat = dev.photo_telegram_chat_id ?? "";
  const needsTelegramChat = photoDestination !== "web";
  const photoDirty = photoDestination !== savedPhotoDestination ||
    (needsTelegramChat && photoTelegramChat !== savedPhotoChat);
  const photoSelectionValid = !needsTelegramChat || telegramChats.includes(photoTelegramChat);
  const otherSettingsDirty =
    dev.wake_pronunciation === undefined || pronunciation.trim() !== dev.wake_pronunciation ||
    name.trim() !== dev.name ||
    tz !== dev.timezone ||
    speakerVoice !== (dev.tts_voice ?? "") ||
    interval !== dev.sync_interval_s;
  const dirty = otherSettingsDirty || volumeDirty || photoDirty;

  const save = async () => {
    try {
      const res = await client.saveDevice({
        name: name.trim(),
        wake_pronunciation: pronunciation.trim(),
        tts_voice: speakerVoice,
        tts_volume: speakerVolume,
        timezone: tz,
        sync_interval_s: interval,
        ...(photoDirty ? {
          photo_destination: photoDestination,
          photo_telegram_chat_id: needsTelegramChat ? photoTelegramChat : "",
        } : {}),
      }, selectedDeviceId || undefined);
      patchConfig((c) => {
        c.device = res.device;
        c.versions.device = res.versions.device;
      });
      setDirty("device", false);
      toast("Device settings saved — device will pull them");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const versionRows = [
    { k: "USER.md — profile", v: `v${config.versions.user}` },
    { k: "SOUL.md — personality", v: `v${config.versions.soul}` },
    { k: "MEMORY.md — memory", v: `v${config.versions.memory}` },
    { k: "cron.json — schedules", v: `v${config.versions.jobs}` },
    { k: "skills/*.md — playbooks", v: `v${config.versions.skills}` },
    { k: "Timezone (TZ)", v: dev.posix_tz || "UTC0" },
  ];

  const channels = [
    {
      name: "Hybrid Cloud Gateway & LLM Relay",
      meta: "Backend polls Telegram and injects LLM API key; device connects via persistent WebSocket. Configure at /cloud.",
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
            <span className="espet-mono" style={{ color: "#737373", fontSize: 12 }}>
              v{config.versions.device}
            </span>
          </div>
        </div>
        <div className={`${styles.grid} ${styles.cols2}`} style={{ marginBottom: 14 }}>
          <div>
            <div style={{ fontSize: 12, color: "#a3a3a3", marginBottom: 4 }}>
              Device name
            </div>
            <Input
              maxLength={31}
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setPronunciation(e.target.value.trim() === dev.name ? dev.wake_pronunciation ?? "" : "");
                setSuggestions([]);
                setDirty(
                  "device",
                  e.target.value.trim() !== dev.name ||
                    volumeDirty || photoDirty ||
                    speakerVoice !== (dev.tts_voice ?? "") ||
                    tz !== dev.timezone ||
                    interval !== dev.sync_interval_s
                );
              }}
            />
            <div style={{ fontSize: 12, color: "#737373", marginTop: 4 }}>
              Wake phrase after saving: Hey {pronunciation || name.trim() || "…"}
            </div>
            {(suggestions.length > 0 || pronunciation) && (
              <div style={{ marginTop: 8 }}>
                <div className={styles.meta}>
                  {suggestions.length > 0
                    ? "No English dictionary entry. Choose what to say to wake the device."
                    : "Wake pronunciation"}
                </div>
                <Select
                  aria-label="Wake pronunciation"
                  style={{ width: "100%", marginTop: 4 }}
                  placeholder="Choose a wake pronunciation"
                  value={pronunciation || undefined}
                  allowClear
                  onChange={(value) => {
                    setPronunciation(value ?? "");
                    setDirty("device", true);
                  }}
                  options={[...new Set([...suggestions, ...(pronunciation ? [pronunciation] : [])])]
                    .map((value) => ({ value, label: value }))}
                />
              </div>
            )}
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#a3a3a3", marginBottom: 4 }}>
              Timezone
            </div>
            <Select
              style={{ width: "100%" }}
              value={tz}
              onChange={(v) => {
                setTz(v);
                setDirty(
                  "device",
                  volumeDirty || photoDirty || speakerVoice !== (dev.tts_voice ?? "") || name.trim() !== dev.name || v !== dev.timezone || interval !== dev.sync_interval_s
                );
              }}
              options={[
                ...TIMEZONES.map((t) => ({ value: t, label: t })),
                ...(TIMEZONES.includes(dev.timezone)
                  ? []
                  : [{ value: dev.timezone, label: dev.timezone }]),
              ]}
            />
            <div style={{ fontSize: 12, color: "#737373", marginTop: 4 }}>
              Browser is in {Intl.DateTimeFormat().resolvedOptions().timeZone}.
              Applied on the device via TZ.
            </div>
          </div>
        </div>
        <div style={{ marginBottom: 6, maxWidth: 420 }}>
          <div style={{ fontSize: 12, color: "#a3a3a3", marginBottom: 4 }}>
            Config sync interval
          </div>
          <Select
            style={{ width: "100%" }}
            value={interval}
            onChange={(v) => {
              setIntervalS(v);
              setDirty(
                "device",
                volumeDirty || photoDirty || speakerVoice !== (dev.tts_voice ?? "") || name.trim() !== dev.name || tz !== dev.timezone || v !== dev.sync_interval_s
              );
            }}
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
          <div style={{ fontSize: 12, color: "#737373", marginTop: 4 }}>
            How often the ESP32 pulls this config (it also pulls once at boot).
          </div>
        </div>
        <div style={{ marginTop: 14, maxWidth: 420 }}>
          <div className={styles.meta}>Speaker voice</div>
          <Select
            aria-label="Speaker voice"
            style={{ width: "100%", marginTop: 4 }}
            value={speakerVoice}
            options={speakerVoices}
            disabled={speakerVoices.length === 0}
            onChange={(value) => {
              setSpeakerVoice(value);
              setDirty("device", true);
            }}
          />
          <div className={styles.meta} style={{ marginTop: 4 }}>
            Voice replies use this setting after saving. Restart ESPET to refresh the “Yes?” wake prompt.
          </div>
        </div>
        <div style={{ marginTop: 14, maxWidth: 420 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <label htmlFor="speaker-volume" className={styles.meta}>Speaker volume</label>
            <span className="espet-mono" aria-hidden="true">{speakerVolume}%</span>
          </div>
          <input
            id="speaker-volume"
            type="range"
            min={0}
            max={200}
            value={speakerVolume}
            aria-valuetext={`${speakerVolume}%`}
            aria-describedby="speaker-volume-hint"
            style={{ accentColor: "var(--espet-accent)", width: "100%", height: 40, margin: 0 }}
            onChange={(event) => {
              const value = event.currentTarget.valueAsNumber;
              setSpeakerVolume(value);
              setDirty("device", otherSettingsDirty || photoDirty || value !== savedSpeakerVolume);
            }}
          />
          <div id="speaker-volume-hint" className={styles.meta}>
            100% is the default. Changes apply to new voice replies after saving.
          </div>
        </div>
        <div style={{ marginTop: 14, maxWidth: 420 }}>
          <div className={styles.meta}>Camera button sends to</div>
          <Select<PhotoDestination>
            aria-label="Camera button sends to"
            style={{ width: "100%", marginTop: 4 }}
            value={photoDestination}
            options={PHOTO_DESTINATIONS}
            onChange={(destination) => {
              const chat = photoTelegramChat || (telegramChats.length === 1 ? telegramChats[0] : "");
              setPhotoDestination(destination);
              setPhotoTelegramChat(chat);
              setDirty("device", otherSettingsDirty || volumeDirty ||
                destination !== savedPhotoDestination || (destination !== "web" && chat !== savedPhotoChat));
            }}
          />
          {needsTelegramChat && (
            <Select<string>
              aria-label="Camera button Telegram chat"
              placeholder="Choose a bound Telegram chat"
              style={{ width: "100%", marginTop: 8 }}
              value={photoTelegramChat || undefined}
              options={telegramChats.map((chatId) => ({ value: chatId, label: `Telegram chat ${chatId}` }))}
              onChange={(chatId) => {
                setPhotoTelegramChat(chatId);
                setDirty("device", otherSettingsDirty || volumeDirty ||
                  photoDestination !== savedPhotoDestination || chatId !== savedPhotoChat);
              }}
            />
          )}
          <div className={styles.meta} style={{ marginTop: 4 }}>
            {needsTelegramChat && telegramChats.length === 0
              ? "Bind a Telegram chat to this device on the Cloud page first."
              : "Applies to captures started with the device’s camera button."}
          </div>
        </div>
        <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 14 }}>
          <Button
            type="primary"
            disabled={!dirty || !name.trim() || (photoDirty && !photoSelectionValid)}
            icon={<Icon name="save" size={15} />}
            onClick={save}
          >
            Save device settings
          </Button>
        </div>
      </Card>

      <div className={`${styles.grid} ${styles.cols2}`}>
        <Card>
          <div className={styles.cardHead}>
            <div className={styles.cardTitle}>
              <Icon name="send" /> Messaging channels
            </div>
            <a
              href="/cloud"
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
              <div className={styles.rowItem} key={c.name}>
                <div className={styles.grow}>
                  <div className={styles.name}>{c.name}</div>
                  <div className={styles.meta}>{c.meta}</div>
                </div>
                <Badge tone={c.tone}>{c.badge}</Badge>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <div className={styles.cardHead}>
            <div className={styles.cardTitle}>
              <Icon name="refresh" /> What the device pulls
            </div>
          </div>
          <KV rows={versionRows} />
          <div className={styles.sectionNote} style={{ marginTop: 12 }}>
            <Icon name="shield" size={16} />
            <span>
              Transport is plain HTTP on your LAN with a shared device API key
              (Bearer). Serve over HTTPS before exposing beyond your network.
            </span>
          </div>
        </Card>
      </div>
    </div>
  );
}
