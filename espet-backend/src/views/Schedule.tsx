/* Schedule — backend-authoritative scheduled jobs. Each job either delivers
   a Direct Reminder (zero-LLM OLED + TTS / Telegram) or triggers ESPET's AI
   Agent Loop when its deadline arrives. */

import {
  Button,
  DatePicker,
  Form,
  Input,
  InputNumber,
  Modal,
  Radio,
  Select,
  Switch,
  TimePicker,
  Tooltip,
} from "antd";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { client } from "../api";
import { Icon } from "../components/Icon";
import { humanInterval, useApp } from "../store";
import { formatKLDateTime, isQuietHoursActive } from "../time";
import { Badge, Card, useLayout } from "../ui";
import type { Job } from "../types";

const JOB_NAME_MAX = 80;
const JOB_MSG_MAX = 1000;
const JOB_MAX = 500;

type UiTrigger = "every" | "daily_weekly" | "cron" | "at";

const WEEKDAYS = [
  { dow: 1, label: "Mon" },
  { dow: 2, label: "Tue" },
  { dow: 3, label: "Wed" },
  { dow: 4, label: "Thu" },
  { dow: 5, label: "Fri" },
  { dow: 6, label: "Sat" },
  { dow: 0, label: "Sun" },
];

interface JobDraft {
  name: string;
  ui_trigger: UiTrigger;
  execution_mode: "direct" | "agent";
  interval_s: number;
  cron_time: dayjs.Dayjs | null;
  cron_days: number[];
  cron_expr: string;
  at_local: dayjs.Dayjs | null;
  message: string;
  oled_text: string;
  out_device: boolean;
  out_telegram: boolean;
  out_email: boolean;
  email_to: string;
  max_runs: number;
  chat_id: string;
  enabled: boolean;
  delete_after_run: boolean;
}

const emptyDraft = (boundChatId = ""): JobDraft => ({
  name: "",
  ui_trigger: "every",
  execution_mode: "direct",
  interval_s: 86400,
  cron_time: dayjs().hour(8).minute(0).second(0),
  cron_days: [1, 2, 3, 4, 5, 6, 0],
  cron_expr: "0 8 * * *",
  at_local: null,
  message: "",
  oled_text: "",
  out_device: true,
  out_telegram: true,
  out_email: false,
  email_to: "",
  max_runs: 0,
  chat_id: boundChatId,
  enabled: true,
  delete_after_run: false,
});

const INTERVAL_PRESETS = [
  { value: 60, label: "1 minute" },
  { value: 300, label: "5 minutes" },
  { value: 900, label: "15 minutes" },
  { value: 1800, label: "30 minutes" },
  { value: 3600, label: "1 hour" },
  { value: 21600, label: "6 hours" },
  { value: 43200, label: "12 hours" },
  { value: 86400, label: "1 day" },
  { value: 604800, label: "1 week" },
];

const parseDowList = (dowRaw: string): number[] | null => {
  const s = dowRaw.trim().toLowerCase();
  if (s === "*") return [1, 2, 3, 4, 5, 6, 0];
  if (s === "1-5") return [1, 2, 3, 4, 5];
  if (s === "0,6" || s === "6,0") return [6, 0];
  const parts = s.split(",");
  const nums: number[] = [];
  for (const p of parts) {
    if (!/^[0-7]$/.test(p)) return null;
    const n = p === "7" ? 0 : Number(p);
    if (!nums.includes(n)) nums.push(n);
  }
  return nums.length ? nums : null;
};

const buildCronFromDailyWeekly = (time: dayjs.Dayjs | null, days: number[]): string => {
  const hh = time ? time.hour() : 8;
  const mm = time ? time.minute() : 0;
  const sorted = [...new Set(days)];
  let dow = "*";
  if (sorted.length > 0 && sorted.length < 7) {
    const weekdaysOnly = [1, 2, 3, 4, 5].every((d) => sorted.includes(d)) && sorted.length === 5;
    dow = weekdaysOnly ? "1-5" : sorted.join(",");
  }
  return `${mm} ${hh} * * ${dow}`;
};

const describeCron = (expr?: string): string => {
  const raw = (expr || "").trim();
  const parts = raw.split(/\s+/);
  if (parts.length !== 5) return raw || "custom cron";
  const [m, h, dom, mon, dow] = parts;
  if (/^\d+$/.test(m) && /^\d+$/.test(h) && dom === "*" && mon === "*") {
    const hhmm = `${h.padStart(2, "0")}:${m.padStart(2, "0")}`;
    const dows = parseDowList(dow);
    if (!dows || dows.length === 7) return `Daily at ${hhmm}`;
    if (dows.length === 5 && [1, 2, 3, 4, 5].every((d) => dows.includes(d))) return `Weekdays at ${hhmm}`;
    if (dows.length === 2 && dows.includes(0) && dows.includes(6)) return `Weekends at ${hhmm}`;
    const labels = WEEKDAYS.filter((w) => dows.includes(w.dow)).map((w) => w.label);
    return `${labels.join(", ")} at ${hhmm}`;
  }
  return raw;
};

const toDraft = (j: Job): JobDraft => {
  let uiTrigger: UiTrigger = j.kind === "at" ? "at" : j.kind === "cron" ? "cron" : "every";
  let cronTime = dayjs().hour(8).minute(0).second(0);
  let cronDays = [1, 2, 3, 4, 5, 6, 0];
  if (j.kind === "cron" && j.cron_expr) {
    const parts = j.cron_expr.trim().split(/\s+/);
    if (parts.length === 5 && /^\d+$/.test(parts[0]) && /^\d+$/.test(parts[1]) && parts[2] === "*" && parts[3] === "*") {
      const parsedDays = parseDowList(parts[4]);
      if (parsedDays) {
        uiTrigger = "daily_weekly";
        cronTime = dayjs().hour(Number(parts[1])).minute(Number(parts[0])).second(0);
        cronDays = parsedDays;
      }
    }
  }
  return {
    name: j.name,
    ui_trigger: uiTrigger,
    execution_mode: j.execution_mode === "direct" ? "direct" : "agent",
    interval_s: j.interval_s ?? 86400,
    cron_time: cronTime,
    cron_days: cronDays,
    cron_expr: j.cron_expr ?? "0 8 * * *",
    at_local: j.at_epoch ? dayjs(j.at_epoch * 1000) : null,
    message: j.message,
    oled_text: j.oled_text ?? "",
    out_device: j.channel === "system" || j.channel === "both",
    out_telegram: j.channel === "telegram" || j.channel === "both",
    out_email: j.channel === "email",
    email_to: j.email_to ?? "",
    max_runs: j.max_runs ?? 0,
    chat_id: j.channel === "telegram" || j.channel === "both" ? j.chat_id : "",
    enabled: Boolean(j.enabled),
    delete_after_run: Boolean(j.delete_after_run),
  };
};

const scheduleText = (j: Job) => {
  if (j.kind === "every") return `every ${humanInterval(j.interval_s ?? 0)}`;
  if (j.kind === "cron") return describeCron(j.cron_expr);
  return `${formatKLDateTime((j.at_epoch ?? 0) * 1000, {
    dateStyle: "medium",
    timeStyle: "medium",
  })}${j.delete_after_run ? " · once" : ""}`;
};

const destText = (j: Job) => {
  if (j.channel === "both") return `OLED+Voice & Telegram · chat ${j.chat_id}`;
  if (j.channel === "telegram") return `Telegram · chat ${j.chat_id}`;
  if (j.channel === "email") return `Email → ${j.email_to || "no address"}`;
  return "Device (OLED + voice)";
};

const runText = (j: Job): string | null => {
  const runs = j.run_count ?? 0;
  const cap = j.max_runs ?? 0;
  if (!runs && !cap) return null;
  return cap > 0 ? `${runs}/${cap} runs` : `${runs} run${runs === 1 ? "" : "s"}`;
};

export function ScheduleView() {
  const { config, patchConfig, toast, confirm, selectedDeviceId, devices } = useApp();
  const { styles } = useLayout();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Job | null>(null);
  const [nowTick, setNowTick] = useState(() => Date.now());
  const [form] = Form.useForm<JobDraft>();
  const uiTrigger = Form.useWatch("ui_trigger", form);
  const execMode = Form.useWatch("execution_mode", form);
  const cronExprWatch = Form.useWatch("cron_expr", form);
  const cronDaysWatch = Form.useWatch("cron_days", form) ?? [1, 2, 3, 4, 5, 6, 0];
  const outDevice = Form.useWatch("out_device", form);
  const outTelegram = Form.useWatch("out_telegram", form);
  const outEmail = Form.useWatch("out_email", form);
  const intervalWatch = Form.useWatch("interval_s", form);
  const boundTelegramChatId =
    devices.find((d) => d.device_id === selectedDeviceId)?.telegram_chat_id || "";

  useEffect(() => {
    if (open) {
      form.setFieldsValue(editing ? toDraft(editing) : emptyDraft(boundTelegramChatId));
    }
  }, [open, editing, form, boundTelegramChatId]);

  useEffect(() => {
    const id = window.setInterval(() => setNowTick(Date.now()), 30000);
    return () => window.clearInterval(id);
  }, []);

  if (!config) return null;

  const jobs = config.jobs;
  const dev = config.device;
  const quietEnabled = Boolean(dev.quiet_hours_enabled);
  const quietStart = dev.quiet_hours_start || "23:00";
  const quietEnd = dev.quiet_hours_end || "07:00";
  const quietMode = dev.quiet_hours_mode === "silent" ? "silent" : "suppress";
  const quietActive = isQuietHoursActive(
    {
      enabled: quietEnabled,
      start: quietStart,
      end: quietEnd,
      timezone: dev.timezone,
    },
    new Date(nowTick)
  );
  const intervalOptions =
    intervalWatch && !INTERVAL_PRESETS.some((o) => o.value === intervalWatch)
      ? [{ value: intervalWatch, label: `${humanInterval(intervalWatch)} (custom)` }, ...INTERVAL_PRESETS]
      : INTERVAL_PRESETS;

  const openNew = () => {
    setEditing(null);
    setOpen(true);
  };
  const openEdit = (j: Job) => {
    setEditing(j);
    setOpen(true);
  };

  const submit = async () => {
    let v: JobDraft;
    try {
      v = await form.validateFields();
    } catch {
      return;
    }
    if (!v.out_device && !v.out_telegram && !v.out_email) {
      toast("Enable at least one output (OLED + Voice, Telegram or Email).", "error");
      return;
    }
    const resolvedChatId = (v.chat_id || boundTelegramChatId || "").trim();
    if (v.out_telegram && !resolvedChatId) {
      toast(
        "Telegram is enabled, but no Telegram chat is bound to this ESPET. Pair in Telegram first or disable Telegram output.",
        "error"
      );
      return;
    }
    const emailTo = (v.email_to || "").trim();
    if (v.out_email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(emailTo)) {
      toast("Email output needs a valid recipient address.", "error");
      return;
    }

    const derivedChannel: Job["channel"] = v.out_email
      ? "email"
      : v.out_device && v.out_telegram
        ? "both"
        : v.out_telegram
          ? "telegram"
          : "system";

    const backendKind: Job["kind"] =
      v.ui_trigger === "at" ? "at" : v.ui_trigger === "every" ? "every" : "cron";

    const payload: Partial<Job> = {
      name: v.name.trim(),
      kind: backendKind,
      execution_mode: v.execution_mode,
      message: v.message.trim(),
      oled_text: v.execution_mode === "direct" ? (v.oled_text || "").trim().slice(0, 16) : "",
      channel: derivedChannel,
      chat_id: derivedChannel === "system" || derivedChannel === "email" ? "cron" : resolvedChatId,
      email_to: derivedChannel === "email" ? emailTo : "",
      max_runs: backendKind === "at" ? 0 : Math.max(0, Math.min(1000, Number(v.max_runs) || 0)),
      enabled: v.enabled,
      delete_after_run: backendKind === "at" ? v.delete_after_run : false,
    };
    if (backendKind === "every") {
      payload.interval_s = v.interval_s;
    } else if (backendKind === "cron") {
      payload.cron_expr =
        v.ui_trigger === "daily_weekly"
          ? buildCronFromDailyWeekly(v.cron_time, v.cron_days || [1, 2, 3, 4, 5, 6, 0])
          : v.cron_expr.trim();
    } else {
      payload.at_epoch = Math.floor(v.at_local!.valueOf() / 1000);
      payload.at_local = v.at_local!.format("YYYY-MM-DDTHH:mm:ss");
    }

    try {
      const res = editing
        ? await client.updateJob(editing.id, payload, selectedDeviceId)
        : await client.createJob(payload, selectedDeviceId);
      patchConfig((c) => {
        c.jobs = res.jobs;
        c.versions.jobs = res.versions.jobs;
      });
      setOpen(false);
      toast(editing ? "Job updated" : "Job created");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const toggle = async (j: Job, enabled: boolean) => {
    try {
      const res = await client.updateJob(j.id, { enabled }, selectedDeviceId);
      patchConfig((c) => {
        c.jobs = res.jobs;
        c.versions.jobs = res.versions.jobs;
      });
      toast(enabled ? "Job enabled" : "Job disabled");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const del = async (j: Job) => {
    const ok = await confirm({
      title: `Delete “${j.name}”?`,
      message: "The job will be removed from the device at its next sync.",
      okLabel: "Delete job",
      danger: true,
    });
    if (!ok) return;
    try {
      const res = await client.deleteJob(j.id, selectedDeviceId);
      patchConfig((c) => {
        c.jobs = res.jobs;
        c.versions.jobs = res.versions.jobs;
      });
      toast("Job deleted");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className={styles.stack}>
      <Card className="espet-assistant-card">
        <div className={`${styles.cardHead} espet-assistant-count-head`}>
          <div style={{ display: "flex", alignItems: "center" }}>
            <div className={styles.cardTitle}>
              <Icon name="calendar" /> Scheduled Jobs
            </div>
            <Tooltip title={`Backend scheduler running in ${config.device.timezone || "Asia/Kuala_Lumpur"}. Up to ${JOB_MAX} jobs. Direct Reminders speak/notify with zero AI; AI Tasks run tools & reasoning.`}>
              <span style={{ display: "inline-flex", alignItems: "center", cursor: "pointer", marginLeft: 8 }}>
                <Icon name="info" size={15} style={{ color: "#a3a3a3" }} />
              </span>
            </Tooltip>
          </div>
          <div className="espet-assistant-count-actions">
            <Badge>{jobs.length}/{JOB_MAX} jobs</Badge>
            <Button
              type="primary"
              disabled={jobs.length >= JOB_MAX}
              icon={<Icon name="plus" size={15} />}
              onClick={openNew}
            >
              New job
            </Button>
          </div>
        </div>
        <p className={styles.cardSub}>
          Backend-scheduled reminders and AI tasks evaluated in{" "}
          <span className="espet-mono">{config.device.timezone || "Asia/Kuala_Lumpur"}</span>.
        </p>
        <div
          className="espet-quiet-banner"
          data-active={quietActive ? "true" : undefined}
        >
          <div className="espet-quiet-banner-main">
            <span className="espet-quiet-banner-icon">
              <Icon name="moon" size={15} />
            </span>
            <div className="espet-quiet-banner-text">
              <div className="espet-quiet-banner-title">
                {quietActive
                  ? "Quiet Hours Active"
                  : quietEnabled
                    ? `Quiet Hours · ${quietStart}–${quietEnd}`
                    : "Quiet Hours Off"}
              </div>
              <div className="espet-quiet-banner-meta">
                {quietEnabled ? (
                  <>
                    <span className="espet-mono">{quietStart}–{quietEnd}</span> ·{" "}
                    {quietMode === "silent"
                      ? "Speaker & OLED muted (Telegram & email active)"
                      : "All proactive jobs suppressed"}
                  </>
                ) : (
                  "Scheduled jobs run 24/7. Set sleep hours in Device settings."
                )}
              </div>
            </div>
          </div>
          <Button
            size="small"
            className="espet-quiet-banner-action"
            onClick={() => { location.hash = "#device"; }}
          >
            Configure
          </Button>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {jobs.length ? (
            jobs.map((j) => (
              <div className={styles.rowItem} key={j.id}>
                <Switch
                  checked={j.enabled}
                  size="small"
                  onChange={(v) => toggle(j, v)}
                />
                <div className={styles.grow}>
                  <div className={styles.name}>{j.name}</div>
                  <div className={styles.meta} style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                    <Badge tone={j.enabled ? "success" : "default"}>
                      {scheduleText(j)}
                    </Badge>
                    <Badge>
                      {j.execution_mode === "direct" ? "Direct" : "AI Task"}
                    </Badge>
                    {runText(j) && <Badge>{runText(j)}</Badge>}
                    {j.completed_at && <Badge tone="success">Completed</Badge>}
                    {j.last_result && j.last_result.toLowerCase().includes("quiet hours") && (
                      <Badge tone="warning" title={j.last_result}>Quiet Hours</Badge>
                    )}
                    <span>{destText(j)}</span>
                  </div>
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  <Button
                    type="text"
                    size="small"
                    icon={<Icon name="pencil" size={15} />}
                    onClick={() => openEdit(j)}
                  />
                  <Button
                    type="text"
                    size="small"
                    danger
                    icon={<Icon name="trash" size={15} />}
                    onClick={() => del(j)}
                  />
                </div>
              </div>
            ))
          ) : (
            <div className={styles.empty}>
              <Icon name="calendar" size={28} />
              <div>No jobs yet. Add a morning briefing or a one-time reminder.</div>
            </div>
          )}
        </div>
      </Card>

      <Modal
        title={editing ? "Edit scheduled job" : "New scheduled job"}
        open={open}
        onOk={submit}
        onCancel={() => setOpen(false)}
        okText={editing ? "Save changes" : "Create job"}
        cancelText="Cancel"
        destroyOnClose
        width={520}
      >
        <Form form={form} layout="vertical" preserve={false} initialValues={emptyDraft()} style={{ marginTop: 8 }}>
          <Form.Item
            name="name"
            label="Job name"
            rules={[{ required: true, message: "Job name is required" }]}
          >
            <Input maxLength={JOB_NAME_MAX} placeholder="Morning briefing" />
          </Form.Item>
          <Form.Item name="execution_mode" label="Execution mode">
            <Radio.Group optionType="button" buttonStyle="solid">
              <Radio.Button value="direct">Direct Reminder</Radio.Button>
              <Radio.Button value="agent">AI Agent Task</Radio.Button>
            </Radio.Group>
          </Form.Item>
          <Form.Item name="ui_trigger" label="Trigger">
            <Radio.Group optionType="button" buttonStyle="solid">
              <Radio.Button value="every">Interval</Radio.Button>
              <Radio.Button value="daily_weekly">Daily / Weekly</Radio.Button>
              <Radio.Button value="cron">Custom Cron</Radio.Button>
              <Radio.Button value="at">One-time</Radio.Button>
            </Radio.Group>
          </Form.Item>
          {uiTrigger === "every" && (
            <Form.Item
              name="interval_s"
              label="Repeat every"
              rules={[{ required: true, message: "Interval is required" }]}
            >
              <Select options={intervalOptions} />
            </Form.Item>
          )}
          {uiTrigger === "daily_weekly" && (
            <>
              <Form.Item
                name="cron_time"
                label={`Time (${config.device.timezone || "Asia/Kuala_Lumpur"})`}
                rules={[{ required: true, message: "Pick a time" }]}
              >
                <TimePicker format="HH:mm" style={{ width: "100%" }} />
              </Form.Item>
              <Form.Item name="cron_days" label="Repeat on days">
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {WEEKDAYS.map((w) => {
                    const active = cronDaysWatch.includes(w.dow);
                    return (
                      <Button
                        key={w.dow}
                        size="small"
                        type={active ? "primary" : "default"}
                        onClick={() => {
                          const next = active
                            ? cronDaysWatch.filter((d) => d !== w.dow)
                            : [...cronDaysWatch, w.dow];
                          form.setFieldValue("cron_days", next.length ? next : [w.dow]);
                        }}
                      >
                        {w.label}
                      </Button>
                    );
                  })}
                </div>
              </Form.Item>
            </>
          )}
          {uiTrigger === "cron" && (
            <Form.Item
              name="cron_expr"
              label={`5-field cron (${describeCron(cronExprWatch)})`}
              rules={[{ required: true, message: "Cron expression is required" }]}
            >
              <Input className="espet-mono" maxLength={64} placeholder="0 8 * * 1-5" />
            </Form.Item>
          )}
          {uiTrigger === "at" && (
            <Form.Item
              name="at_local"
              label="Run at (your local time)"
              rules={[{ required: true, message: "Pick a date and time" }]}
            >
              <DatePicker showTime style={{ width: "100%" }} />
            </Form.Item>
          )}
          <Form.Item
            name="message"
            label={execMode === "direct" ? "Reminder text (Voice & Telegram)" : "AI prompt"}
            rules={[{ required: true, message: "Message is required" }]}
          >
            <Input.TextArea
              rows={3}
              maxLength={JOB_MSG_MAX}
              showCount
              placeholder={
                execMode === "direct"
                  ? "Exact reminder text to speak & send (e.g. Jeff, time to visit the management office!)"
                  : "Task prompt for ESPET AI (e.g. Check how many unread emails I have)"
              }
            />
          </Form.Item>
          {execMode === "direct" && (
            <Form.Item
              name="oled_text"
              label="OLED display text (max 16 chars)"
            >
              <Input
                className="espet-mono"
                maxLength={16}
                placeholder="Mgmt Office (optional, defaults to reminder text)"
              />
            </Form.Item>
          )}
          <Form.Item label="Delivery outputs">
            <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Form.Item name="out_device" valuePropName="checked" noStyle>
                  <Switch onChange={(on) => on && form.setFieldValue("out_email", false)} />
                </Form.Item>
                <span style={{ color: "#d4d4d4" }}>OLED + Voice</span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Form.Item name="out_telegram" valuePropName="checked" noStyle>
                  <Switch onChange={(on) => on && form.setFieldValue("out_email", false)} />
                </Form.Item>
                <span style={{ color: "#d4d4d4" }}>
                  Telegram{boundTelegramChatId ? ` (${boundTelegramChatId})` : " (not bound)"}
                </span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Form.Item name="out_email" valuePropName="checked" noStyle>
                  <Switch
                    onChange={(on) => {
                      if (on) {
                        form.setFieldsValue({ out_device: false, out_telegram: false });
                      }
                    }}
                  />
                </Form.Item>
                <span style={{ color: "#d4d4d4" }}>Email</span>
              </div>
            </div>
            {outEmail && (
              <>
                <Form.Item
                  name="email_to"
                  label="Email recipient"
                  style={{ marginTop: 10, marginBottom: 0 }}
                  rules={[
                    { required: true, message: "Recipient address is required" },
                    { type: "email", message: "Enter a valid email address" },
                  ]}
                >
                  <Input className="espet-mono" placeholder="you@example.com" />
                </Form.Item>
                <div style={{ marginTop: 8, fontSize: 12, color: "#9c9c9c" }}>
                  Delivered by the backend and counted as a run. Gmail must be connected; email cannot be combined with OLED/voice or Telegram.
                </div>
              </>
            )}
            {outTelegram && !boundTelegramChatId && (
              <div style={{ marginTop: 8, fontSize: 12, color: "#e6cf94" }}>
                No Telegram chat is bound to this ESPET yet. Send any message to the Telegram bot to bind, or switch off Telegram for OLED + Voice only.
              </div>
            )}
            {outTelegram && (
              <Form.Item
                name="chat_id"
                label="Telegram chat ID"
                style={{ marginTop: 10, marginBottom: 0 }}
                rules={[
                  {
                    required: !boundTelegramChatId,
                    message: "Bind Telegram to this ESPET or enter a chat ID",
                  },
                ]}
              >
                <Input className="espet-mono" placeholder={boundTelegramChatId || "Not bound yet"} />
              </Form.Item>
            )}
            {!outDevice && !outTelegram && !outEmail && (
              <div style={{ marginTop: 8, fontSize: 12, color: "#eda7a7" }}>
                Enable at least one output.
              </div>
            )}
          </Form.Item>
          {uiTrigger !== "at" && (
            <Form.Item
              name="max_runs"
              label="Stop after (runs)"
              extra="0 keeps it running forever. Progress shows on the job card and in receipts."
            >
              <InputNumber min={0} max={1000} style={{ width: "100%" }} placeholder="0" />
            </Form.Item>
          )}
          {uiTrigger === "at" && (
            <Form.Item>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Form.Item name="delete_after_run" valuePropName="checked" noStyle>
                  <Switch />
                </Form.Item>
                <span style={{ color: "#d4d4d4" }}>
                  One-shot: remove after running
                </span>
              </div>
            </Form.Item>
          )}
          <Form.Item>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Form.Item name="enabled" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
              <span style={{ color: "#d4d4d4" }}>Enabled</span>
            </div>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
