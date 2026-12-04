/* App-wide store: config / health / auth caches, dirty tracking, version
   chip, toast + confirm helpers (antd App context). Views read config via
   useApp() and mutate through helpers that refresh the version chip. */

import { App as AntdApp } from "antd";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { client, type DeviceInfo } from "./api";
import type { AuthStatus, ConfigBundle, Health } from "./types";

export type Section = "profile" | "soul" | "memory" | "device";

/** Toast semantic: success = dimmed mint, error = dimmed red,
    info/general = neutral glass (no hue). */
export type ToastKind = "success" | "error" | "info";

interface Store {
  config: ConfigBundle | null;
  health: Health | null;
  auth: AuthStatus | null;
  dirty: Partial<Record<Section, boolean>>;
  maxVersion: number | null;
  serverOnline: boolean;
  selectedDeviceId: string;
  devices: DeviceInfo[];
  setSelectedDeviceId: (id: string) => void;
  refreshDevices: () => Promise<void>;
  loadConfig: (device_id?: string) => Promise<ConfigBundle>;
  refreshAuth: () => Promise<void>;
  patchConfig: (fn: (c: ConfigBundle) => void) => void;
  setDirty: (s: Section, v: boolean) => void;
  clearAllDirty: () => void;
  anyDirty: boolean;
  toast: (msg: string, kind?: ToastKind) => void;
  confirm: (opts: {
    title: string;
    message: string;
    okLabel?: string;
    danger?: boolean;
  }) => Promise<boolean>;
}

const Ctx = createContext<Store | null>(null);

export function useApp(): Store {
  const v = useContext(Ctx);
  if (!v) throw new Error("useApp outside StoreProvider");
  return v;
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const { message, modal } = AntdApp.useApp();
  const [config, setConfig] = useState<ConfigBundle | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [dirty, setDirtyMap] = useState<Partial<Record<Section, boolean>>>({});
  const [selectedDeviceId, setSelectedDeviceIdState] = useState<string>(
    () => localStorage.getItem("espet.selected_device_id") || ""
  );
  const [devices, setDevices] = useState<DeviceInfo[]>([]);
  const selectedDevRef = useRef(selectedDeviceId);
  selectedDevRef.current = selectedDeviceId;
  const configRef = useRef<ConfigBundle | null>(null);
  configRef.current = config;

  const setSelectedDeviceId = useCallback((id: string) => {
    setSelectedDeviceIdState(id);
    localStorage.setItem("espet.selected_device_id", id);
  }, []);

  const refreshDevices = useCallback(async () => {
    try {
      const res = await client.devices();
      setDevices(res.devices || []);
      const saved = localStorage.getItem("espet.selected_device_id");
      const matched = res.devices.find((d) => d.device_id === saved);
      const chosen = matched ? matched.device_id : (res.latest_device_id || "espet_s3_01");
      if (chosen !== selectedDevRef.current) {
        setSelectedDeviceIdState(chosen);
        localStorage.setItem("espet.selected_device_id", chosen);
      }
    } catch {
      /* ignore */
    }
  }, []);

  const loadConfig = useCallback(async (device_id?: string) => {
    const target = device_id || selectedDevRef.current || undefined;
    const [c, jobsRes] = await Promise.all([client.config(target), client.jobs(target)]);
    const merged: ConfigBundle = { ...c, jobs: jobsRes.jobs || [] };
    setConfig(merged);
    return merged;
  }, []);

  const checkVersion = useCallback(async () => {
    const devId = selectedDevRef.current;
    if (!devId) return;
    try {
      const ver = await client.configVersion(devId);
      const curr = configRef.current;
      if (!curr) {
        await loadConfig(devId);
        return;
      }
      let hasNewer = false;
      const curVersions = curr.versions || {};
      for (const [k, v] of Object.entries(ver.versions || {})) {
        if (typeof v === "number" && v > (curVersions[k as keyof typeof curVersions] ?? 0)) {
          hasNewer = true;
          break;
        }
      }
      if (hasNewer) {
        await loadConfig(devId);
      }
    } catch {
      /* ignore transient poll error */
    }
  }, [loadConfig]);

  const refreshHealth = useCallback(async () => {
    try {
      setHealth(await client.health());
    } catch {
      setHealth(null);
    }
  }, []);

  const refreshAuth = useCallback(async () => {
    try {
      setAuth(await client.auth());
    } catch {
      /* backend down / not linked yet — leave as-is */
    }
  }, []);

  useEffect(() => {
    (async () => {
      let initialDev = localStorage.getItem("espet.selected_device_id") || "";
      try {
        const res = await client.devices();
        setDevices(res.devices || []);
        if (!initialDev || !res.devices.some((d) => d.device_id === initialDev)) {
          initialDev = res.latest_device_id || (res.devices[0]?.device_id ?? "espet_s3_01");
          localStorage.setItem("espet.selected_device_id", initialDev);
        }
        setSelectedDeviceIdState(initialDev);
      } catch {
        if (!initialDev) initialDev = "espet_s3_01";
      }
      loadConfig(initialDev).catch(() => setConfig(null));
    })();
    refreshHealth();
    refreshAuth();
    const t = setInterval(refreshHealth, 30000);
    const v = setInterval(checkVersion, 5000);
    const d = setInterval(refreshDevices, 15000);
    const onFocus = () => {
      checkVersion();
    };
    window.addEventListener("focus", onFocus);

    // App-wide real-time event stream (/api/cloud/ws/chat) so voice/Telegram/scheduler
    // updates appear immediately across Schedule, Assistant, and Home without waiting for polls.
    let closed = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let retryMs = 1000;

    const connectRealtime = () => {
      if (closed) return;
      const proto = location.protocol === "https:" ? "wss:" : "ws:";
      ws = new WebSocket(`${proto}//${location.host}/api/cloud/ws/chat`);
      ws.onopen = () => {
        retryMs = 1000;
      };
      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.type === "config_updated") {
            const devId = selectedDevRef.current;
            if (data.device_id && devId && data.device_id !== devId) return;
            const curr = configRef.current;
            if (!curr) {
              loadConfig(devId || undefined).catch(() => {});
              return;
            }
            const incomingVer = (data.versions || {}) as Record<string, number>;
            const nonJobChanged = Object.entries(incomingVer).some(
              ([k, val]) =>
                k !== "jobs" &&
                typeof val === "number" &&
                val > (curr.versions[k as keyof typeof curr.versions] ?? 0)
            );
            if (Array.isArray(data.jobs)) {
              setConfig((prev) => {
                if (!prev) return prev;
                return {
                  ...prev,
                  jobs: data.jobs,
                  versions: {
                    ...prev.versions,
                    ...(typeof incomingVer.jobs === "number" ? { jobs: incomingVer.jobs } : {}),
                  },
                };
              });
            }
            if (nonJobChanged || !Array.isArray(data.jobs)) {
              loadConfig(devId || undefined).catch(() => {});
            }
          } else if (data.type === "device_status") {
            refreshDevices();
          }
        } catch {
          /* ignore malformed WS event */
        }
      };
      ws.onclose = () => {
        ws = null;
        if (closed) return;
        reconnectTimer = window.setTimeout(connectRealtime, retryMs);
        retryMs = Math.min(retryMs * 2, 10000);
      };
    };
    connectRealtime();

    return () => {
      closed = true;
      if (reconnectTimer !== null) clearTimeout(reconnectTimer);
      if (ws) ws.close();
      clearInterval(t);
      clearInterval(v);
      clearInterval(d);
      window.removeEventListener("focus", onFocus);
    };
  }, [loadConfig, refreshHealth, refreshAuth, checkVersion, refreshDevices]);
  const patchConfig = useCallback((fn: (c: ConfigBundle) => void) => {
    setConfig((prev) => {
      if (!prev) return prev;
      const next: ConfigBundle = {
        ...prev,
        versions: { ...prev.versions },
        device: { ...prev.device },
      };
      fn(next);
      return next;
    });
  }, []);

  const setDirty = useCallback((s: Section, v: boolean) => {
    setDirtyMap((d) => ({ ...d, [s]: v }));
  }, []);
  const clearAllDirty = useCallback(() => setDirtyMap({}), []);

  const toast = useCallback(
    (msg: string, kind: ToastKind = "success") => {
      if (kind === "error") message.error(msg);
      else if (kind === "info") message.info(msg);
      else message.success(msg);
    },
    [message]
  );

  const confirm = useCallback(
    ({
      title,
      message: body,
      okLabel = "Confirm",
      danger,
    }: {
      title: string;
      message: string;
      okLabel?: string;
      danger?: boolean;
    }) =>
      new Promise<boolean>((resolve) => {
        modal.confirm({
          title,
          content: body,
          okText: okLabel,
          cancelText: "Cancel",
          okButtonProps: danger ? { danger: true } : undefined,
          centered: true,
          onOk: () => resolve(true),
          onCancel: () => resolve(false),
        });
      }),
    [modal]
  );

  const maxVersion = useMemo(
    () => (config ? Math.max(...Object.values(config.versions)) : null),
    [config]
  );

  const value: Store = {
    config,
    health,
    auth,
    dirty,
    maxVersion,
    serverOnline: !!health,
    selectedDeviceId,
    devices,
    setSelectedDeviceId,
    refreshDevices,
    loadConfig,
    refreshHealth,
    refreshAuth,
    patchConfig,
    setDirty,
    clearAllDirty,
    anyDirty: Object.values(dirty).some(Boolean),
    toast,
    confirm,
  };

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/* ── shared formatting helpers (ported from legacy app.js) ─────── */
export function humanInterval(s: number): string {
  if (s > 0 && s % 604800 === 0 && s >= 604800)
    return `${s / 604800} week${s > 604800 ? "s" : ""}`;
  if (s > 0 && s % 86400 === 0 && s >= 86400)
    return `${s / 86400} day${s > 86400 ? "s" : ""}`;
  if (s > 0 && s % 3600 === 0) return `${s / 3600} hour${s >= 7200 ? "s" : ""}`;
  if (s > 0 && s % 60 === 0) return `${s / 60} min`;
  return `${s}s`;
}

export function humanBytes(n: number): string {
  return n >= 1024 ? `${(n / 1024).toFixed(1)} KB` : `${n} B`;
}

export const byteLen = (s: string) => new Blob([s]).size;
