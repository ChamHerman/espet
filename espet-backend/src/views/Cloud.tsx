/* Cloud Gateway — Hybrid Mode configuration:
   Telegram bot poller, server-side LLM relay, and chat bindings. */

import { Button, Input, Segmented, Space, Tooltip, Typography } from "antd";
import { createStyles } from "antd-style";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Icon } from "../components/Icon";
import { StatusChip } from "../components/StatusChips";
import { useApp } from "../store";
import { Badge, Card, useIsMobile, useLayout } from "../ui";

const HELP = {
  status: "Current runtime state of the gateway background worker and device WebSocket links.",
  telegram:
    "The server long-polls Telegram on this token and relays messages over WebSocket to the bound ESP32. The device never creates Telegram HTTPS sockets.",
  enabled: "When off, the backend does not poll Telegram.",
  token: "From @BotFather. Saved on server — never transmitted to ESP32 firmware.",
  relay:
    "The ESP32 agent builds chat completion prompts; the backend injects the API key and forwards them to the provider. The device never holds the LLM key.",
  url: "OpenAI-compatible endpoint (OpenAI, DeepSeek, OpenRouter, Ollama, LM Studio, vLLM).",
  key: "Stored safely on this server. Never shared with the microcontroller.",
  model: "If left empty, the model requested by the device firmware is preserved.",
  bindings:
    "Incoming Telegram messages from a chat ID are forwarded only to the matching ESP32 device ID. Auto-binds on the first message if exactly one device is online.",
  hybrid:
    "Hybrid Mode keeps secrets and heavy network polling on the backend, while the ESP32 focuses on real-time voice, hardware control, and local sensors over the lightweight WebSocket protocol.",
} as const;

const useS = createStyles(({ css }) => ({
  stack: css`
    display: flex;
    flex-direction: column;
    gap: 20px;
  `,
  statusGrid: css`
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
    margin-bottom: 8px;
    @media (max-width: 819px) {
      grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
    }
  `,
  statusBox: css`
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    padding: 14px 16px;
  `,
  statusLabel: css`
    font-size: 11px;
    color: #737373;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    font-weight: 500;
  `,
  statusVal: css`
    font-size: 14px;
    font-weight: 500;
    margin-top: 6px;
    display: flex;
    align-items: center;
    gap: 8px;
    @media (max-width: 819px) {
      & > span {
        min-width: 0;
        white-space: normal;
        overflow-wrap: anywhere;
      }
    }
  `,
  formGroup: css`
    margin-bottom: 16px;
    &:last-child {
      margin-bottom: 0;
    }
  `,
  fieldLabel: css`
    display: block;
    font-size: 13px;
    font-weight: 500;
    margin-bottom: 6px;
    color: #f5f5f5;
  `,
  fieldHead: css`
    @media (max-width: 819px) {
      display: flex;
      align-items: center;
      gap: 4px;
      margin-bottom: 6px;

      & > label {
        margin-bottom: 0;
      }
    }
  `,
  helpButton: css`
    && {
      flex: none;
      width: 32px;
      height: 32px;
    }
  `,
  fieldHint: css`
    font-size: 12px;
    color: #737373;
    margin-top: 5px;
  `,
  toggleBox: css`
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 18px;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    margin-bottom: 18px;
    gap: 16px;
    @media (max-width: 819px) {
      flex-wrap: wrap;
      & > .ant-segmented {
        flex: none;
      }
    }
  `,
  btnRow: css`
    display: flex;
    gap: 10px;
    align-items: center;
    justify-content: flex-end;
    margin-top: 18px;
  `,
  actions: css`
    && {
      margin-top: 10px;
    }
    @media (max-width: 819px) {
      flex-wrap: nowrap;
      gap: 6px;
      & > .ant-btn:not(.ant-btn-text) {
        padding-inline: 10px;
        font-size: 13px;
      }
    }
  `,
  saveButton: css`
    @media (min-width: 820px) {
      && {
        padding-inline: 26px;
      }
    }
  `,
  table: css`
    width: 100%;
    border-collapse: collapse;
    margin-top: 12px;
    font-size: 13px;
    th,
    td {
      text-align: left;
      padding: 10px 12px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }
    th {
      color: #737373;
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      font-weight: 600;
    }
    th:last-child {
      width: 80px;
    }
    @media (max-width: 819px) {
      table-layout: fixed;
      overflow-wrap: anywhere;
      th,
      td {
        padding-inline: 6px;
      }
      th:last-child {
        width: 72px;
      }
    }
  `,
  unbindBtn: css`
    color: #eda7a7;
    background: none;
    border: none;
    padding: 4px 8px;
    cursor: pointer;
    font-size: 12px;
    font-family: inherit;
    transition: opacity 0.15s;
    &:hover {
      text-decoration: underline;
      opacity: 0.85;
    }
  `,
  bindForm: css`
    display: grid;
    grid-template-columns: 1fr 1fr auto;
    gap: 10px;
    margin-top: 14px;
    @media (max-width: 819px) {
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
    }
    @media (max-width: 640px) {
      grid-template-columns: 1fr;
    }
  `,
}));

function CloudHelp({ label, text }: { label: string; text: string }) {
  const { styles } = useS();
  return (
    <Tooltip title={text} trigger={["hover", "focus"]}>
      <Button
        type="text"
        size="small"
        className={styles.helpButton}
        aria-label={`About ${label}`}
        icon={<Icon name="info" size={14} />}
      />
    </Tooltip>
  );
}

export function CloudView() {
  const { styles, cx } = useS();
  const mobile = useIsMobile();
  const layout = useLayout();
  const { toast } = useApp();

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testingTg, setTestingTg] = useState(false);
  const [testingLlm, setTestingLlm] = useState(false);

  const [tgEnabled, setTgEnabled] = useState(false);
  const [tgToken, setTgToken] = useState("");
  const [llmUrl, setLlmUrl] = useState("https://api.openai.com/v1");
  const [llmKey, setLlmKey] = useState("");
  const [llmModel, setLlmModel] = useState("");

  const [pollerRunning, setPollerRunning] = useState(false);
  const [devices, setDevices] = useState<string[]>([]);
  const [bindings, setBindings] = useState<Record<string, string>>({});

  const [newChatId, setNewChatId] = useState("");
  const [newDeviceId, setNewDeviceId] = useState("");

  const loadData = useCallback(async () => {
    try {
      const cfg = await api<{
        cloud_gateway_enabled: boolean;
        telegram_bot_token: string;
        llm_base_url: string;
        llm_api_key: string;
        llm_model: string;
        poller_running: boolean;
      }>("/api/cloud/gateway-config");
      setTgEnabled(!!cfg.cloud_gateway_enabled);
      setTgToken(cfg.telegram_bot_token || "");
      setLlmUrl(cfg.llm_base_url || "https://api.openai.com/v1");
      setLlmKey(cfg.llm_api_key || "");
      setLlmModel(cfg.llm_model || "");
      setPollerRunning(!!cfg.poller_running);

      const devRes = await api<{ connected: string[] }>("/api/cloud/devices");
      setDevices(devRes.connected || []);

      const bindRes = await api<{ bindings: Record<string, string> }>("/api/cloud/bindings");
      setBindings(bindRes.bindings || {});
    } catch (err: any) {
      toast("Failed to load cloud gateway: " + err.message, "error");
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onTestTg = async () => {
    const token = tgToken.trim();
    if (!token) {
      toast("Enter a bot token first", "error");
      return;
    }
    setTestingTg(true);
    try {
      const res = await api<{ ok: boolean; bot?: { username: string; first_name: string }; error?: string }>("/api/cloud/test-telegram", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      if (res.ok && res.bot) {
        toast(`Token valid! Bot: @${res.bot.username} (${res.bot.first_name})`, "success");
      } else {
        toast("Telegram check failed: " + (res.error || "unknown error"), "error");
      }
    } catch (err: any) {
      toast("Telegram test failed: " + err.message, "error");
    } finally {
      setTestingTg(false);
    }
  };

  const onTestLlm = async () => {
    const key = llmKey.trim();
    const url = llmUrl.trim();
    const model = llmModel.trim();
    if (!key || !url) {
      toast("Enter API key and Base URL first", "error");
      return;
    }
    setTestingLlm(true);
    try {
      const res = await api<{ ok: boolean; model?: string; reply?: string; error?: string; status?: number }>("/api/cloud/test-llm", {
        method: "POST",
        body: JSON.stringify({ api_key: key, base_url: url, model }),
      });
      if (res.ok) {
        toast(`LLM OK! [${res.model}] replied: "${res.reply}"`, "success");
      } else {
        toast("LLM check failed: " + (res.error || `HTTP ${res.status}`), "error");
      }
    } catch (err: any) {
      toast("LLM test failed: " + err.message, "error");
    } finally {
      setTestingLlm(false);
    }
  };

  const onSaveConfig = async () => {
    setSaving(true);
    try {
      const payload = {
        cloud_gateway_enabled: tgEnabled,
        telegram_bot_token: tgToken.trim(),
        llm_base_url: llmUrl.trim(),
        llm_api_key: llmKey.trim(),
        llm_model: llmModel.trim(),
      };
      await api("/api/cloud/gateway-config", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      toast("Gateway & LLM configuration saved!", "success");
      await loadData();
    } catch (err: any) {
      toast("Save failed: " + err.message, "error");
    } finally {
      setSaving(false);
    }
  };

  const onAddBind = async () => {
    const cid = newChatId.trim();
    const did = newDeviceId.trim();
    if (!cid || !did) {
      toast("Enter both Chat ID and Device ID", "error");
      return;
    }
    try {
      await api("/api/cloud/bind", {
        method: "POST",
        body: JSON.stringify({ chat_id: cid, device_id: did }),
      });
      setNewChatId("");
      setNewDeviceId("");
      toast(`Bound chat ${cid} → ${did}`, "success");
      await loadData();
    } catch (err: any) {
      toast("Bind failed: " + err.message, "error");
    }
  };

  const onUnbind = async (cid: string) => {
    try {
      await api("/api/cloud/unbind", {
        method: "POST",
        body: JSON.stringify({ chat_id: String(cid) }),
      });
      toast(`Unbound chat ${cid}`, "success");
      await loadData();
    } catch (err: any) {
      toast("Unbind failed: " + err.message, "error");
    }
  };

  const bindingKeys = Object.keys(bindings);

  return (
    <div className={styles.stack}>
      {/* LIVE STATUS */}
      <Card>
        <div className={layout.styles.cardHead}>
          <div className={layout.styles.cardTitle}>
            <Icon name="server" size={16} /> Live Status
            {mobile && <CloudHelp label="Live Status" text={HELP.status} />}
          </div>
          <StatusChip tone={pollerRunning ? "success" : "neutral"} pulse={pollerRunning}>
            {pollerRunning ? "Gateway Active" : "Gateway Idle"}
          </StatusChip>
        </div>
        {!mobile && <p className={layout.styles.cardSub}>{HELP.status}</p>}

        <div className={styles.statusGrid}>
          <div className={styles.statusBox}>
            <div className={styles.statusLabel}>Telegram Poller</div>
            <div className={styles.statusVal}>
              <Badge tone={pollerRunning ? "success" : "default"}>
                {pollerRunning ? "Active · Polling" : "Stopped / Disabled"}
              </Badge>
            </div>
          </div>
          <div className={styles.statusBox}>
            <div className={styles.statusLabel}>Connected ESP32 Devices</div>
            <div className={styles.statusVal}>
              <Badge tone={devices.length > 0 ? "success" : "default"}>
                {devices.length > 0
                  ? `${devices.length} online (${devices.join(", ")})`
                  : "0 online (device disconnected)"}
              </Badge>
            </div>
          </div>
          <div className={styles.statusBox}>
            <div className={styles.statusLabel}>Chat ⇄ Device Bindings</div>
            <div className={styles.statusVal}>
              <Badge tone={bindingKeys.length > 0 ? "success" : "default"}>
                {bindingKeys.length} bound
              </Badge>
            </div>
          </div>
        </div>
      </Card>

      {/* TELEGRAM BOT GATEWAY */}
      <Card>
        <div className={layout.styles.cardHead}>
          <div className={layout.styles.cardTitle}>
            <Icon name="bot" size={16} /> Telegram Bot Gateway
            {mobile && <CloudHelp label="Telegram Bot Gateway" text={HELP.telegram} />}
          </div>
        </div>
        {!mobile && <p className={layout.styles.cardSub}>{HELP.telegram}</p>}

        <div className={styles.toggleBox}>
          <div>
            <div className={styles.fieldHead}>
              <div style={{ fontWeight: 500, fontSize: 14, color: "#f5f5f5" }}>
                Enable Cloud Telegram Gateway
              </div>
              {mobile && <CloudHelp label="Enable Cloud Telegram Gateway" text={HELP.enabled} />}
            </div>
            {!mobile && <div className={styles.fieldHint}>{HELP.enabled}</div>}
          </div>
          <Segmented
            options={[
              { label: "Disabled", value: false },
              { label: "Enabled", value: true },
            ]}
            value={tgEnabled}
            onChange={(v) => setTgEnabled(Boolean(v))}
          />
        </div>

        <div className={styles.formGroup}>
          <div className={styles.fieldHead}>
            <label className={styles.fieldLabel} htmlFor="cloud-telegram-token">Telegram Bot Token</label>
            {mobile && <CloudHelp label="Telegram Bot Token" text={HELP.token} />}
          </div>
          <Input.Password
            id="cloud-telegram-token"
            value={tgToken}
            onChange={(r) => setTgToken(r.target.value)}
            placeholder="123456789:ABCdefGhIJKlmNoPQRstuVWXyz"
            className="espet-mono"
          />
          {!mobile && <div className={styles.fieldHint}>{HELP.token}</div>}
        </div>

        <div className={styles.btnRow}>
          <Button
            onClick={onTestTg}
            loading={testingTg}
            icon={<Icon name="check" size={14} />}
          >
            Test Bot Token
          </Button>
        </div>
      </Card>

      {/* SERVER-SIDE LLM RELAY */}
      <Card>
        <div className={layout.styles.cardHead}>
          <div className={layout.styles.cardTitle}>
            <Icon name="spark" size={16} /> Server-Side LLM Relay
            {mobile && <CloudHelp label="Server-Side LLM Relay" text={HELP.relay} />}
          </div>
        </div>
        {!mobile && <p className={layout.styles.cardSub}>{HELP.relay}</p>}

        <div className={styles.formGroup}>
          <div className={styles.fieldHead}>
            <label className={styles.fieldLabel} htmlFor="cloud-llm-url">API Base URL</label>
            {mobile && <CloudHelp label="API Base URL" text={HELP.url} />}
          </div>
          <Input
            id="cloud-llm-url"
            value={llmUrl}
            onChange={(r) => setLlmUrl(r.target.value)}
            placeholder="https://api.openai.com/v1"
            className="espet-mono"
          />
          {!mobile && <div className={styles.fieldHint}>{HELP.url}</div>}
        </div>

        <div className={styles.formGroup}>
          <div className={styles.fieldHead}>
            <label className={styles.fieldLabel} htmlFor="cloud-llm-key">API Key</label>
            {mobile && <CloudHelp label="API Key" text={HELP.key} />}
          </div>
          <Input.Password
            id="cloud-llm-key"
            value={llmKey}
            onChange={(r) => setLlmKey(r.target.value)}
            placeholder="sk-…"
            className="espet-mono"
          />
          {!mobile && <div className={styles.fieldHint}>{HELP.key}</div>}
        </div>

        <div className={styles.formGroup}>
          <div className={styles.fieldHead}>
            <label className={styles.fieldLabel} htmlFor="cloud-llm-model">Model Override (optional)</label>
            {mobile && <CloudHelp label="Model Override" text={HELP.model} />}
          </div>
          <Input
            id="cloud-llm-model"
            value={llmModel}
            onChange={(r) => setLlmModel(r.target.value)}
            placeholder="gpt-4o-mini, deepseek-chat, qwen/qwen3.8-omni-flash:free…"
            className="espet-mono"
          />
          {!mobile && <div className={styles.fieldHint}>{HELP.model}</div>}
        </div>

        <div className={styles.btnRow}>
          <Button
            onClick={onTestLlm}
            loading={testingLlm}
            icon={<Icon name="spark" size={14} />}
          >
            Test LLM Connection
          </Button>
        </div>
      </Card>

      {/* TELEGRAM CHAT ⇄ DEVICE BINDINGS */}
      <Card>
        <div className={layout.styles.cardHead}>
          <div className={layout.styles.cardTitle}>
            <Icon name="send" size={16} /> Telegram Chat ⇄ Device Bindings
            {mobile && <CloudHelp label="Telegram Chat ⇄ Device Bindings" text={HELP.bindings} />}
          </div>
        </div>
        {!mobile && <p className={layout.styles.cardSub}>{HELP.bindings}</p>}

        <table className={styles.table}>
          <thead>
            <tr>
              <th>Telegram Chat ID</th>
              <th>ESP32 Device ID</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {bindingKeys.length === 0 ? (
              <tr>
                <td colSpan={3} style={{ color: "#737373", textAlign: "center", padding: 24 }}>
                  No bindings registered yet.
                </td>
              </tr>
            ) : (
              bindingKeys.map((k) => (
                <tr key={k}>
                  <td className="espet-mono">{k}</td>
                  <td className="espet-mono">{bindings[k]}</td>
                  <td>
                    <button className={styles.unbindBtn} onClick={() => onUnbind(k)}>
                      Unbind
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>

        <div className={styles.bindForm}>
          <Input
            value={newChatId}
            onChange={(r) => setNewChatId(r.target.value)}
            placeholder="Chat ID (e.g. 123456789)"
            className="espet-mono"
          />
          <Input
            value={newDeviceId}
            onChange={(r) => setNewDeviceId(r.target.value)}
            placeholder="Device ID (e.g. espet-device)"
            className="espet-mono"
          />
          <Button onClick={onAddBind} icon={<Icon name="plus" size={14} />}>
            Bind
          </Button>
        </div>
      </Card>

      {/* BOTTOM ACTIONS */}
      <div className={cx(styles.btnRow, styles.actions)}>
        {mobile && <CloudHelp label="Hybrid Mode" text={HELP.hybrid} />}
        <Button onClick={loadData} icon={<Icon name="refresh" size={14} />}>
          Reload
        </Button>
        <Button
          type="primary"
          onClick={onSaveConfig}
          loading={saving}
          icon={<Icon name="save" size={14} />}
          className={styles.saveButton}
        >
          {mobile ? "Save & Restart" : "Save Configuration & Restart Gateway"}
        </Button>
      </div>

      {!mobile && (
        <div className={layout.styles.sectionNote}>
          <Icon name="info" size={16} />
          <span>{HELP.hybrid}</span>
        </div>
      )}
    </div>
  );
}
