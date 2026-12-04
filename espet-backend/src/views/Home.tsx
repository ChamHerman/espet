/* Home — the landing surface for new ESPET owners. Answers "is my setup
   healthy?" at a glance: an onboarding checklist, stat cards, charts,
   the device summary and Google OAuth. */

import { Google } from "@lobehub/icons";
import { Button, Progress, Statistic } from "antd";
import { createStyles } from "antd-style";
import { useCallback, useEffect, useMemo, useState } from "react";
import { client } from "../api";
import { Icon, type IconName } from "../components/Icon";
import { OwnerFaceProfile } from "../components/OwnerFaceProfile";
import { humanInterval, useApp } from "../store";
import { Badge, Card, KV, useLayout } from "../ui";

import { IntegrationsView } from "./Integrations";
import { ToolsView } from "./Tools";

const useS = createStyles(({ css }) => ({
  hero: css`
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 26px 24px;
  `,
  hello: css`
    font-size: 1.5rem;
    font-weight: 700;
    letter-spacing: -0.2px;
  `,
  statIcon: css`
    display: grid;
    place-items: center;
    width: 34px;
    height: 34px;
    border-radius: 10px;
    color: #f5f5f5;
    background: rgba(255, 255, 255, 0.1);
    flex: none;
  `,
  statHead: css`
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 8px;
    color: #a3a3a3;
    font-size: 0.82rem;
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.4px;
  `,
  checkRow: css`
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 11px 14px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.06);
  `,
  tick: css`
    width: 26px;
    height: 26px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    flex: none;
    color: #050505;
    background: #f5f5f5;
  `,
  untick: css`
    width: 26px;
    height: 26px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    flex: none;
    color: #a3a3a3;
    border: 1.5px dashed rgba(163,163,163, 0.5);
  `,
}));

export function HomeView({ section }: { section?: string }) {
  const { config, health, auth, refreshHealth, refreshAuth, toast, selectedDeviceId } =
    useApp();
  const { styles } = useLayout();
  const { styles: s } = useS();
  const [polling, setPolling] = useState(false);
  const [catalogVersion, setCatalogVersion] = useState(0);
  const [gatewayStatus, setGatewayStatus] = useState<"checking" | "configured" | "missing" | "unavailable">("checking");

  useEffect(() => {
    const controller = new AbortController();
    client.gatewayStatus(controller.signal).then(({ configured }) => {
      if (!controller.signal.aborted) setGatewayStatus(configured ? "configured" : "missing");
    }).catch(() => {
      if (!controller.signal.aborted) setGatewayStatus("unavailable");
    });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (section) document.getElementById(`sec-${section}`)?.scrollIntoView();
  }, [section]);

  const go = (hash: string) => {
    location.hash = hash;
  };

  const loginWithGoogle = useCallback(async () => {
    let seenUpdatedAt: string | null | undefined;
    try {
      seenUpdatedAt = (await client.auth()).token_updated_at || null;
    } catch {
      /* backend down */
    }
    const popup = window.open(
      "/auth/google",
      "esp_google_oauth",
      "width=520,height=640"
    );
    if (!popup) {
      toast("Popup blocked — allow popups, or open /auth/google directly", "error");
      return;
    }
    toast("Waiting for Google login in the popup…", "info");
    setPolling(true);
    const started = Date.now();
    const timer = setInterval(async () => {
      try {
        const st = await client.auth();
        const changed =
          st.token_updated_at && st.token_updated_at !== seenUpdatedAt;
        if (st.authenticated && (seenUpdatedAt === null || changed)) {
          clearInterval(timer);
          setPolling(false);
          toast("Google linked ✓ — reconnecting MCP servers…");
          try {
            await client.reconnectMcp();
          } catch {
            /* non-fatal */
          }
          await refreshHealth();
          await refreshAuth();
        } else if (Date.now() - started > 180000) {
          clearInterval(timer);
          setPolling(false);
          toast("Google login timed out — try again", "error");
        }
      } catch {
        /* transient — keep polling */
      }
    }, 1000);
  }, [toast, refreshHealth, refreshAuth]);

  const dev = config?.device;
  const deviceId = selectedDeviceId || "espet_s3_01";
  const jobs = config?.jobs ?? [];
  const recurring = jobs.filter((j) => j.kind === "every").length;
  const checklist = useMemo(() => {
    const items: {
      label: string;
      done: boolean;
      hint: string;
      action?: () => void;
      icon: IconName;
    }[] = [
      {
        label: "Backend running",
        done: !!health,
        hint: "The FastAPI companion service on this network.",
        icon: "server",
      },
      {
        label: "Google account linked",
        done: !!auth?.authenticated,
        hint: "Enables Gmail, Calendar, Docs and Drive tools.",
        action: auth?.authenticated ? undefined : loginWithGoogle,
        icon: "key",
      },
      {
        label: "Agent personalised",
        done: !!config && config.versions.soul > 1,
        hint: "Give your agent a personality on the Assistant page.",
        action: () => go("#personality"),
        icon: "sparkles",
      },
      {
        label: "Cloud Gateway & LLM configured",
        done: gatewayStatus === "configured",
        hint: {
          checking: "Checking server configuration…",
          configured: "Telegram polling and LLM relay are configured on the server.",
          missing: "Enable the Telegram gateway and configure the LLM relay on the server.",
          unavailable: "Could not check server configuration.",
        }[gatewayStatus],
        action: gatewayStatus === "missing" ? () => { window.location.href = "/cloud"; } : undefined,
        icon: "bot",
      },
    ];
    return items;
  }, [health, auth, config, gatewayStatus, loginWithGoogle]);

  const doneCount = checklist.filter((c) => c.done).length;

  if (!config)
    return (
      <Card>
        <div className={styles.empty}>
          <Icon name="dashboard" size={28} />
          <div>{health ? "Loading configuration…" : "Backend unreachable"}</div>
        </div>
      </Card>
    );

  return (
    <div className={styles.stack}>
      <Card className={s.hero}>
        <div className={s.hello}>
          {dev?.name || "ESPET"}{" "}
          <span style={{ color: "#a3a3a3" }}>is {config.device.posix_tz ? "online & configured" : "ready to configure"}.</span>
        </div>
        <div style={{ color: "#a3a3a3" }}>
          Welcome to your ESPET Control Center — set your agent up in a few
          steps, or explore the menus above.
        </div>
      </Card>

      <OwnerFaceProfile key={deviceId} deviceId={deviceId} />

      <div className={`${styles.grid} ${styles.cols3}`}>
        <Card>
          <div className={s.statHead}>
            <span className={s.statIcon}>
              <Icon name="server" size={18} />
            </span>
            Backend
          </div>
          <Statistic
            value={health ? "Healthy" : "Down"}
            valueStyle={{ color: health ? "#8fd9ae" : "#eda7a7", fontSize: 26 }}
          />
          <div style={{ color: "#737373", fontSize: 13, marginTop: 4 }}>
            {health ? `${health.total_tools} MCP tools · ${Object.keys(health.mcp_servers ?? {}).length} servers` : "Unreachable"}
          </div>
        </Card>
        <Card>
          <div className={s.statHead}>
            <span className={s.statIcon}>
              <Icon name="key" size={18} />
            </span>
            Google account
          </div>
          <Statistic
            value={auth?.authenticated ? "Linked" : "Not Linked"}
            valueStyle={{
              color: auth?.authenticated ? "#8fd9ae" : "#a3a3a3",
              fontSize: 26,
            }}
          />
          <div style={{ color: "#737373", fontSize: 13, marginTop: 4, minHeight: 18 }}>
            {auth?.authenticated ? auth.email || "Google Account" : "Link to enable Gmail, Calendar, Drive"}
          </div>
          <div style={{ marginTop: 10 }}>
            {auth?.authenticated ? (
              <Button
                size="small"
                icon={<Google size={14} />}
                onClick={loginWithGoogle}
              >
                Re-link
              </Button>
            ) : (
              <Button
                type="primary"
                size="small"
                loading={polling}
                icon={<Google size={14} />}
                onClick={loginWithGoogle}
              >
                Login with Google
              </Button>
            )}
          </div>
        </Card>
        <Card>
          <div className={s.statHead}>
            <span className={s.statIcon}>
              <Icon name="calendar" size={18} />
            </span>
            Scheduled jobs
          </div>
          <Statistic value={jobs.length} valueStyle={{ fontSize: 26 }} />
          <div style={{ color: "#737373", fontSize: 13, marginTop: 4 }}>
            {recurring} recurring · {jobs.length - recurring} one-time
          </div>
        </Card>
      </div>

      {/* Onboarding checklist */}
      <Card>
        <div className={styles.cardHead}>
          <div className={styles.cardTitle}>
            <Icon name="check" /> Get started
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span style={{ color: "#737373", fontSize: 13 }}>
              {doneCount}/{checklist.length}
            </span>
            <Progress
              percent={Math.round((doneCount / checklist.length) * 100)}
              size="small"
              style={{ width: 120 }}
            />
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {checklist.map((c) => (
            <div className={s.checkRow} key={c.label}>
              <span className={c.done ? s.tick : s.untick}>
                {c.done ? <Icon name="check" size={15} /> : <Icon name={c.icon} size={14} />}
              </span>
              <div className={styles.grow}>
                <div className={styles.name}>{c.label}</div>
                <div className={styles.meta}>{c.hint}</div>
              </div>
              {!c.done && c.action && (
                <Button size="small" onClick={c.action}>
                  Set up
                </Button>
              )}
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <div className={styles.cardHead}>
          <div className={styles.cardTitle}>
            <Icon name="cpu" /> {dev?.name || "Device"}
          </div>
          <Badge tone="success">pulls every {humanInterval(dev?.sync_interval_s ?? 300)}</Badge>
        </div>
        <KV
          rows={[
            { k: "Timezone", v: dev?.timezone ?? "—" },
            { k: "POSIX TZ on device", v: dev?.posix_tz ?? "UTC0" },
            { k: "Boot behavior", v: "pull once on startup" },
          ]}
        />
      </Card>
      <section id="sec-integrations" className="espet-section">
        <h2>MCP Marketplace</h2>
        <IntegrationsView onChange={() => setCatalogVersion((version) => version + 1)} />
      </section>
      <section id="sec-tools" className="espet-section">
        <ToolsView catalogVersion={catalogVersion} />
      </section>
    </div>
  );
}
