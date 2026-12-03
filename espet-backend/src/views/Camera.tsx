/* Camera — backend-relayed live MJPEG view of the ESP32-S3 OV2640 with face & gesture HUD. */

import { Button, Space, Switch, Tag, Tooltip, Typography } from "antd";
import { createStyles } from "antd-style";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CameraDetection,
  CameraGesture,
  cameraSnapshotUrl,
  cameraStreamUrl,
  CameraStatus,
  client,
  ownerFacePreviewUrl,
  OwnerFaceStatus,
  uploadOwnerFace,
} from "../api";
import { Icon } from "../components/Icon";
import { StatusChip } from "../components/StatusChips";
import { useApp } from "../store";
import { Badge, Card, useLayout } from "../ui";

const { Text } = Typography;
const CAMERA_FPS = 8;

interface ImageRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

const useS = createStyles(({ css }) => ({
  head: css`
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 14px;
  `,
  title: css`
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-weight: 600;
    font-size: 15px;
  `,
  frame: css`
    position: relative;
    border-radius: 16px;
    overflow: hidden;
    background: #000;
    border: 1px solid rgba(255, 255, 255, 0.12);
    aspect-ratio: 16 / 10;
    display: grid;
    place-items: center;
  `,
  img: css`
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
  `,
  overlayLayer: css`
    position: absolute;
    pointer-events: none;
    z-index: 2;
    overflow: hidden;
  `,
  faceBox: css`
    position: absolute;
    border-radius: 10px;
    transition: left 180ms ease-out, top 180ms ease-out, width 180ms ease-out, height 180ms ease-out;
  `,
  faceCorner: css`
    position: absolute;
    width: 14px;
    height: 14px;
    border-style: solid;
    border-color: inherit;
  `,
  faceLabel: css`
    position: absolute;
    left: 0;
    transform: translateY(calc(-100% - 6px));
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    line-height: 1.25;
    white-space: nowrap;
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
  `,
  faceLabelInside: css`
    top: 6px;
    left: 6px;
    transform: none;
  `,
  off: css`
    display: grid;
    place-items: center;
    gap: 12px;
    padding: 30px;
    text-align: center;
    color: #737373;
    height: 100%;
  `,
  liveTag: css`
    position: absolute;
    top: 12px;
    left: 14px;
    z-index: 3;
  `,
  stopIcon: css`
    transform: rotate(180deg);
  `,
  controls: css`
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
    margin-top: 16px;
  `,
  telemetry: css`
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 12px;
  `,
  ownerPanel: css`
    display: flex;
    flex-direction: column;
    gap: 10px;
    margin-top: 14px;
    padding: 12px 14px;
    border-radius: 14px;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.09);
  `,
  panelRow: css`
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  `,
  ownerAlert: css`
    color: #8fd9ae;
    border: 1px solid rgba(143, 217, 174, 0.28);
    background: rgba(143, 217, 174, 0.1);
    border-radius: 999px;
    padding: 5px 10px;
    font-size: 13px;
  `,
  ownerEnrollRow: css`
    display: grid;
    grid-template-columns: 96px 1fr;
    gap: 14px;
    align-items: center;
    @media (max-width: 640px) {
      grid-template-columns: 1fr;
    }
  `,
  ownerPreview: css`
    width: 96px;
    height: 96px;
    border-radius: 14px;
    object-fit: cover;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.1);
    display: grid;
    place-items: center;
    color: #737373;
    overflow: hidden;
    @media (max-width: 640px) {
      width: 100%;
      height: 150px;
    }
  `,
  meta: css`
    margin-top: 10px;
    font-size: 12px;
    color: #737373;
  `,
}));

function latestDeviceId(devices: Awaited<ReturnType<typeof client.devices>> | null) {
  return devices?.latest_device_id || devices?.devices?.[0]?.device_id || "espet_s3_01";
}

function computeContainRect(
  containerW: number,
  containerH: number,
  naturalW: number,
  naturalH: number,
): ImageRect | null {
  if (containerW <= 0 || containerH <= 0 || naturalW <= 0 || naturalH <= 0) return null;
  const scale = Math.min(containerW / naturalW, containerH / naturalH);
  const width = naturalW * scale;
  const height = naturalH * scale;
  return {
    left: (containerW - width) / 2,
    top: (containerH - height) / 2,
    width,
    height,
  };
}

function detectionStyle(det: CameraDetection) {
  if (det.owner_match || det.label === "Owner") {
    return {
      border: "#8fd9ae",
      bg: "rgba(143, 217, 174, 0.14)",
      pillBg: "rgba(12, 24, 17, 0.82)",
      text: "#8fd9ae",
      glow: "0 0 0 1px rgba(143, 217, 174, 0.25), 0 0 18px rgba(143, 217, 174, 0.18)",
    };
  }
  if (det.label === "Unknown Face") {
    return {
      border: "#e6cf94",
      bg: "rgba(230, 207, 148, 0.10)",
      pillBg: "rgba(26, 22, 12, 0.82)",
      text: "#e6cf94",
      glow: "0 0 0 1px rgba(230, 207, 148, 0.22), 0 0 14px rgba(230, 207, 148, 0.14)",
    };
  }
  return {
    border: "#d4d4d4",
    bg: "rgba(255, 255, 255, 0.08)",
    pillBg: "rgba(16, 16, 16, 0.82)",
    text: "#f5f5f5",
    glow: "0 0 0 1px rgba(255, 255, 255, 0.18)",
  };
}

function formatGestureLabel(g: CameraGesture): { text: string; active: boolean } {
  const pct = Math.round((g.confidence || 0) * 100);
  if (g.gesture === "Victory") return { text: `Peace · TG Snap · ${pct}%`, active: true };
  if (g.gesture === "Thumb_Up") return { text: `Thumb Up · Voice Wake · ${pct}%`, active: true };
  return { text: `${g.gesture.replace(/_/g, " ")} · ${pct}%`, active: false };
}

export function CameraView() {
  const { styles } = useS();
  const layout = useLayout();
  const { toast } = useApp();
  const [deviceId, setDeviceId] = useState("espet_s3_01");
  const [live, setLive] = useState(false);
  const [mode, setMode] = useState<"raw" | "processed">("processed");
  const [status, setStatus] = useState<CameraStatus | null>(null);
  const [ownerFace, setOwnerFace] = useState<OwnerFaceStatus | null>(null);
  const [ownerPreviewRev, setOwnerPreviewRev] = useState(Date.now());
  const [error, setError] = useState<string | null>(null);
  const [streamRev, setStreamRev] = useState(0);
  const [imageRect, setImageRect] = useState<ImageRect | null>(null);
  const [policyBusy, setPolicyBusy] = useState(false);

  const frameRef = useRef<HTMLDivElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const ownerFileRef = useRef<HTMLInputElement | null>(null);
  const lastGestureTsRef = useRef<number>(0);
  const lastStrangerTsRef = useRef<number>(0);

  const updateImageRect = useCallback(() => {
    const frameEl = frameRef.current;
    const imgEl = imgRef.current;
    if (!frameEl) return;
    const nw = imgEl?.naturalWidth || status?.frame_width || 480;
    const nh = imgEl?.naturalHeight || status?.frame_height || 640;
    setImageRect(computeContainRect(frameEl.clientWidth, frameEl.clientHeight, nw, nh));
  }, [status?.frame_width, status?.frame_height]);

  useEffect(() => {
    client.devices().then((res) => setDeviceId(latestDeviceId(res))).catch(() => undefined);
  }, []);

  const refreshOwnerFace = useCallback(() => {
    client.ownerFaceStatus(deviceId).then(setOwnerFace).catch(() => undefined);
  }, [deviceId]);

  useEffect(() => {
    refreshOwnerFace();
  }, [refreshOwnerFace]);

  useEffect(() => {
    updateImageRect();
    const el = frameRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const obs = new ResizeObserver(() => updateImageRect());
    obs.observe(el);
    return () => obs.disconnect();
  }, [updateImageRect, live]);

  useEffect(() => {
    let cancelled = false;
    let inFlight = false;
    const tick = () => {
      if (inFlight) return;
      inFlight = true;
      client.cameraStatus(deviceId)
        .then((s) => {
          if (cancelled) return;
          setStatus(s);
          if (s.last_gesture_event && s.last_gesture_event.ts > lastGestureTsRef.current) {
            if (lastGestureTsRef.current > 0) {
              const g = s.last_gesture_event.gesture;
              if (g === "Victory") toast("Peace gesture — photo sent to Telegram", "success");
              else if (g === "Thumb_Up") toast("Thumb Up gesture — ESPET voice wake triggered", "success");
            }
            lastGestureTsRef.current = s.last_gesture_event.ts;
          }
          if (s.last_stranger_event && s.last_stranger_event.ts > lastStrangerTsRef.current) {
            if (lastStrangerTsRef.current > 0) {
              toast("Stranger Alert — photo sent to Telegram", "error");
            }
            lastStrangerTsRef.current = s.last_stranger_event.ts;
          }
          const stalled = live && s.has_frame && s.last_frame_age_ms > 5000;
          if (stalled) {
            setError("Camera stream stalled; reconnecting...");
            client.startCameraStream({ device_id: deviceId, fps: CAMERA_FPS }).catch(() => undefined);
            setStreamRev((v) => v + 1);
          }
        })
        .catch((e) => !cancelled && setError(e.message))
        .finally(() => {
          inFlight = false;
        });
    };
    tick();
    const timer = window.setInterval(tick, live ? 350 : 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [deviceId, live, toast]);

  const streamSrc = live ? `${cameraStreamUrl(deviceId, mode, CAMERA_FPS)}&r=${streamRev}` : "";
  const activeDetections = useMemo(() => {
    if (!live || mode !== "processed" || !status) return [];
    if (status.last_frame_age_ms > 3000) return [];
    return status.detections || [];
  }, [live, mode, status]);

  const activeGestures = useMemo(() => {
    if (!live || mode !== "processed" || !status) return [];
    if (status.last_frame_age_ms > 3000) return [];
    return status.gestures || [];
  }, [live, mode, status]);

  const detectionsCount = activeDetections.length;
  const stalled = live && !!status?.has_frame && (status?.last_frame_age_ms ?? 0) > 5000;
  const ownerLastSeen = status?.owner_last_seen_ts
    ? new Date(status.owner_last_seen_ts * 1000).toLocaleString()
    : "Never";

  const demoMode = status?.demo_mode ?? ownerFace?.demo_mode ?? false;
  const gestureControl = status?.gesture_control ?? ownerFace?.gesture_control ?? true;
  const strangerAlert = status?.stranger_alert ?? ownerFace?.stranger_alert ?? true;
  const watchInterval = status?.watch_interval_s ?? ownerFace?.watch_interval_s ?? 60;
  const absenceS = status?.absence_s ?? ownerFace?.absence_s ?? 600;
  const cooldownS = status?.cooldown_s ?? ownerFace?.cooldown_s ?? 1800;
  const cooldownRem = status?.welcome_cooldown_remaining_s ?? ownerFace?.welcome_cooldown_remaining_s ?? 0;
  const absenceRem = status?.absence_remaining_s ?? ownerFace?.absence_remaining_s ?? 0;
  const strangerCooldownRem = status?.stranger_cooldown_remaining_s ?? ownerFace?.stranger_cooldown_remaining_s ?? 0;
  const welcomeReady = status?.welcome_ready ?? ownerFace?.welcome_ready ?? false;
  const strangerRecentlyTriggered = !!status?.last_stranger_event && (Date.now() / 1000 - status.last_stranger_event.ts) < 12;

  const toggleLive = async () => {
    setError(null);
    if (live) {
      setLive(false);
      await client.stopCameraStream(deviceId).catch(() => undefined);
      return;
    }
    const res = await client.startCameraStream({ device_id: deviceId, fps: CAMERA_FPS });
    if (!res.pushed) {
      toast("No ESP32 camera device online", "error");
    }
    setStreamRev((v) => v + 1);
    setLive(true);
  };

  const changeMode = async (checked: boolean) => {
    const next = checked ? "processed" : "raw";
    setMode(next);
    await client.setCameraConfig({ device_id: deviceId, mode: next }).catch(() => undefined);
  };

  const updatePolicy = async (
    patch: {
      demo_mode?: boolean;
      gesture_control?: boolean;
      stranger_alert?: boolean;
      scan_now?: boolean;
    },
    msg?: string,
  ) => {
    setPolicyBusy(true);
    try {
      const next = await client.setOwnerFacePolicy({ device_id: deviceId, ...patch });
      setOwnerFace(next);
      if (msg) toast(msg, "info");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to update camera AI policy", "error");
    } finally {
      setPolicyBusy(false);
    }
  };

  const handleRearm = async () => {
    setPolicyBusy(true);
    try {
      const next = await client.rearmOwnerWelcome({ device_id: deviceId, scan_now: true });
      setOwnerFace(next);
      toast("Welcome trigger re-armed — ready for owner detection", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to re-arm welcome", "error");
    } finally {
      setPolicyBusy(false);
    }
  };

  const readinessLabel = !ownerFace?.enrolled
    ? null
    : welcomeReady
      ? "Welcome Armed"
      : cooldownRem > 0
        ? `Cooldown ${Math.ceil(cooldownRem)}s`
        : absenceRem > 0
          ? `Away Wait ${Math.ceil(absenceRem)}s`
          : "Standby";

  return (
    <div className={layout.styles.stack}>
      <Card>
        <div className={styles.head}>
          <span className={styles.title}>
            <Icon name="camera" size={16} /> ESP32-S3 Camera
          </span>
          <StatusChip
            tone={live && !error && !stalled ? "success" : error || stalled ? "danger" : "neutral"}
            pulse={live && !error && !stalled}
          >
            {stalled ? "Stalled" : live && !error ? "Live" : error ? "Error" : "Paused"}
          </StatusChip>
        </div>

        <div ref={frameRef} className={styles.frame}>
          {live ? (
            <>
              <img
                ref={imgRef}
                key={`${deviceId}-${mode}-${streamRev}-${Number(live)}`}
                className={styles.img}
                src={streamSrc}
                alt="ESP32 camera live stream"
                onError={() => setError("Camera stream unavailable")}
                onLoad={() => {
                  setError(null);
                  updateImageRect();
                }}
              />
              {mode === "processed" && imageRect && (activeDetections.length > 0 || activeGestures.length > 0) && (
                <div
                  className={styles.overlayLayer}
                  style={{
                    left: imageRect.left,
                    top: imageRect.top,
                    width: imageRect.width,
                    height: imageRect.height,
                  }}
                >
                  {activeDetections.map((det, idx) => {
                    const fw = status?.frame_width || imgRef.current?.naturalWidth || 480;
                    const fh = status?.frame_height || imgRef.current?.naturalHeight || 640;
                    const norm = det.bbox_norm && det.bbox_norm.length === 4
                      ? det.bbox_norm
                      : det.bbox && det.bbox.length === 4
                        ? [det.bbox[0] / fw, det.bbox[1] / fh, det.bbox[2] / fw, det.bbox[3] / fh]
                        : null;
                    if (!norm) return null;
                    const [nx1, ny1, nx2, ny2] = norm;
                    const leftPct = Math.max(0, Math.min(100, nx1 * 100));
                    const topPct = Math.max(0, Math.min(100, ny1 * 100));
                    const widthPct = Math.max(2, Math.min(100 - leftPct, (nx2 - nx1) * 100));
                    const heightPct = Math.max(2, Math.min(100 - topPct, (ny2 - ny1) * 100));
                    const palette = detectionStyle(det);
                    const pct = det.confidence !== undefined ? `${Math.round(det.confidence * 100)}%` : "";
                    const labelText = pct ? `${det.label || "Face"} · ${pct}` : (det.label || "Face");
                    const labelInside = topPct < 9;

                    return (
                      <div
                        key={`face-${idx}-${det.label || "face"}`}
                        className={styles.faceBox}
                        style={{
                          left: `${leftPct}%`,
                          top: `${topPct}%`,
                          width: `${widthPct}%`,
                          height: `${heightPct}%`,
                          borderColor: palette.border,
                          background: palette.bg,
                          boxShadow: palette.glow,
                        }}
                      >
                        <span
                          className={styles.faceCorner}
                          style={{ top: 0, left: 0, borderWidth: "2.5px 0 0 2.5px", borderTopLeftRadius: 8 }}
                        />
                        <span
                          className={styles.faceCorner}
                          style={{ top: 0, right: 0, borderWidth: "2.5px 2.5px 0 0", borderTopRightRadius: 8 }}
                        />
                        <span
                          className={styles.faceCorner}
                          style={{ bottom: 0, left: 0, borderWidth: "0 0 2.5px 2.5px", borderBottomLeftRadius: 8 }}
                        />
                        <span
                          className={styles.faceCorner}
                          style={{ bottom: 0, right: 0, borderWidth: "0 2.5px 2.5px 0", borderBottomRightRadius: 8 }}
                        />
                        <div
                          className={`${styles.faceLabel} ${labelInside ? styles.faceLabelInside : ""}`}
                          style={{
                            background: palette.pillBg,
                            color: palette.text,
                            border: `1px solid ${palette.border}66`,
                          }}
                        >
                          <span>{labelText}</span>
                        </div>
                      </div>
                    );
                  })}

                  {activeGestures.map((g, idx) => {
                    if (!g.bbox_norm || g.bbox_norm.length !== 4) return null;
                    const [nx1, ny1, nx2, ny2] = g.bbox_norm;
                    const leftPct = Math.max(0, Math.min(100, nx1 * 100));
                    const topPct = Math.max(0, Math.min(100, ny1 * 100));
                    const widthPct = Math.max(2, Math.min(100 - leftPct, (nx2 - nx1) * 100));
                    const heightPct = Math.max(2, Math.min(100 - topPct, (ny2 - ny1) * 100));
                    const info = formatGestureLabel(g);
                    const border = info.active ? "#93c5fd" : "#d4d4d4";
                    const bg = info.active ? "rgba(147, 197, 253, 0.12)" : "rgba(255, 255, 255, 0.06)";
                    const pillBg = info.active ? "rgba(15, 23, 36, 0.85)" : "rgba(16, 16, 16, 0.82)";
                    const text = info.active ? "#dbeafe" : "#e5e5e5";
                    const labelInside = topPct < 9;

                    return (
                      <div
                        key={`gesture-${idx}-${g.gesture}`}
                        className={styles.faceBox}
                        style={{
                          left: `${leftPct}%`,
                          top: `${topPct}%`,
                          width: `${widthPct}%`,
                          height: `${heightPct}%`,
                          borderColor: border,
                          background: bg,
                          boxShadow: `0 0 0 1px ${border}44`,
                        }}
                      >
                        <span
                          className={styles.faceCorner}
                          style={{ top: 0, left: 0, borderWidth: "2px 0 0 2px", borderTopLeftRadius: 8 }}
                        />
                        <span
                          className={styles.faceCorner}
                          style={{ top: 0, right: 0, borderWidth: "2px 2px 0 0", borderTopRightRadius: 8 }}
                        />
                        <span
                          className={styles.faceCorner}
                          style={{ bottom: 0, left: 0, borderWidth: "0 0 2px 2px", borderBottomLeftRadius: 8 }}
                        />
                        <span
                          className={styles.faceCorner}
                          style={{ bottom: 0, right: 0, borderWidth: "0 2px 2px 0", borderBottomRightRadius: 8 }}
                        />
                        <div
                          className={`${styles.faceLabel} ${labelInside ? styles.faceLabelInside : ""}`}
                          style={{
                            background: pillBg,
                            color: text,
                            border: `1px solid ${border}66`,
                          }}
                        >
                          <span>{info.text}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </>
          ) : (
            <div className={styles.off}>
              <Icon name="camera" size={40} />
              <div>
                Press <b>Go Live</b> to view the camera.
              </div>
              <Text style={{ fontSize: 12, color: "#737373", maxWidth: 560 }}>
                {gestureControl && "Gesture detection stays on in standby. "}Owner Watch interval: {watchInterval}s.
              </Text>
            </div>
          )}
          {live && !error && (
            <Tag
              className={styles.liveTag}
              bordered={false}
              style={{ background: "rgba(143, 217, 174, 0.12)", color: "#8fd9ae", border: "1px solid rgba(143, 217, 174, 0.3)" }}
            >
              LIVE · {mode === "raw" ? "RAW" : "AI HUD"}
            </Tag>
          )}
        </div>

        <div className={styles.controls}>
          <Space wrap>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
              <Switch checked={mode === "processed"} onChange={changeMode} />
              <span>AI Overlay</span>
            </span>
          </Space>
          <Space wrap>
            <Button href={cameraSnapshotUrl(deviceId, mode)} target="_blank" icon={<Icon name="refresh" size={14} />}>
              Snapshot
            </Button>
            <Button
              type="primary"
              onClick={toggleLive}
              icon={<Icon name={live ? "send" : "camera"} size={14} className={live ? styles.stopIcon : undefined} />}
            >
              {live ? "Stop" : "Go Live"}
            </Button>
          </Space>
        </div>

        <div className={styles.ownerPanel}>
          <div className={styles.panelRow}>
            <Space wrap>
              <StatusChip
                tone={status?.owner_detected ? "success" : ownerFace?.enrolled ? "neutral" : "warning"}
                pulse={!!status?.owner_detected}
              >
                {status?.owner_detected ? "Owner Detected" : ownerFace?.enrolled ? "Owner Enrolled" : "Owner Not Set"}
              </StatusChip>
              {status?.owner_detected && (
                <span className={styles.ownerAlert}>
                  Owner Detected · {Math.round((status.owner_similarity || 0) * 100)}%
                </span>
              )}
              {readinessLabel && (
                <StatusChip tone={welcomeReady ? "success" : "neutral"}>
                  {readinessLabel}
                </StatusChip>
              )}
              {strangerRecentlyTriggered && (
                <StatusChip tone="danger" pulse>
                  Stranger Alert Sent
                </StatusChip>
              )}
              <Tag bordered={false}>Last Seen {ownerLastSeen}</Tag>
              {ownerFace?.error && <Tag bordered={false} style={{ color: "#eda7a7" }}>Face AI Not Installed</Tag>}
            </Space>
            <Space wrap size={16}>
              <Tooltip title="Auto-captures unknown faces when owner is absent and alerts via Telegram + OLED/TTS">
                <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                  <Switch
                    size="small"
                    checked={strangerAlert}
                    loading={policyBusy}
                    onChange={(checked) => updatePolicy({ stranger_alert: checked })}
                  />
                  <span style={{ fontSize: 13, color: "#d4d4d4" }}>Stranger Alert</span>
                </span>
              </Tooltip>
              <Tooltip title="Works in standby. Use ✌️ to send a Telegram snapshot or 👍 to wake voice.">
                <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                  <Switch
                    size="small"
                    checked={gestureControl}
                    loading={policyBusy}
                    onChange={(checked) => updatePolicy({ gesture_control: checked })}
                  />
                  <span style={{ fontSize: 13, color: "#d4d4d4" }}>Gestures (Peace / Thumb Up)</span>
                </span>
              </Tooltip>
              <Tooltip title="Shortens background watch to 12s, absence to 10s, and cooldown to 15s for live presentations">
                <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                  <Switch
                    size="small"
                    checked={demoMode}
                    loading={policyBusy}
                    onChange={(checked) =>
                      updatePolicy(
                        { demo_mode: checked, scan_now: checked },
                        checked
                          ? "Presentation Demo Mode On (12s watch · 10s away · 15s cooldown)"
                          : "Standard Mode On (60s watch · 10m away · 30m cooldown)",
                      )
                    }
                  />
                  <span style={{ fontSize: 13, color: "#d4d4d4" }}>Presentation Demo</span>
                </span>
              </Tooltip>
              {ownerFace?.enrolled && (
                <Button size="small" loading={policyBusy} onClick={handleRearm}>
                  Re-arm Welcome
                </Button>
              )}
            </Space>
          </div>
        </div>

        <div className={styles.telemetry}>
          <Tag bordered={false}>Device <span className="espet-mono">{deviceId}</span></Tag>
          <Tag bordered={false}>Inference {status?.inference_ms ?? 0} ms</Tag>
          <Tag bordered={false}>Faces {detectionsCount}</Tag>
          <Tag bordered={false}>Hands {activeGestures.length}</Tag>
          <Tag bordered={false}>Frame Age {Math.round(status?.last_frame_age_ms ?? 0)} ms</Tag>
          <Tag bordered={false}>Owner Similarity {status?.owner_similarity ?? 0}</Tag>
          <Tag bordered={false}>
            Watch {watchInterval}s · Away {absenceS}s · Cooldown {cooldownS}s
          </Tag>
          {strangerCooldownRem > 0 && (
            <Tag bordered={false}>Stranger Cooldown {Math.ceil(strangerCooldownRem)}s</Tag>
          )}
        </div>
        {error && <div className={styles.meta}>{error}</div>}
      </Card>

      <Card>
        <div className={layout.styles.cardHead}>
          <div className={layout.styles.cardTitle}>
            <Icon name="camera" /> Owner Face Profile
          </div>
          <Badge tone={ownerFace?.enrolled ? "success" : "warning"}>
            {ownerFace?.enrolled ? "Enrolled" : "Not Set"}
          </Badge>
        </div>
        <div className={styles.ownerEnrollRow}>
          {ownerFace?.has_preview ? (
            <img
              className={styles.ownerPreview}
              src={ownerFacePreviewUrl(deviceId, ownerPreviewRev)}
              alt="Owner face preview"
            />
          ) : (
            <div className={styles.ownerPreview}>
              <Icon name="camera" size={28} />
            </div>
          )}
          <div>
            <div style={{ color: "#a3a3a3", fontSize: 13, marginBottom: 10 }}>
              Upload one clear front-facing owner photo. Live camera matching and rotated photo uploads stay on this computer.
            </div>
            <Space wrap>
              <input
                ref={ownerFileRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                style={{ display: "none" }}
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  try {
                    const res = await uploadOwnerFace(deviceId, file);
                    setOwnerFace(res);
                    setOwnerPreviewRev(Date.now());
                    toast("Owner face enrolled", "success");
                  } catch (err) {
                    toast(err instanceof Error ? err.message : "Owner face enrollment failed", "error");
                  } finally {
                    if (ownerFileRef.current) ownerFileRef.current.value = "";
                  }
                }}
              />
              <Button type="primary" onClick={() => ownerFileRef.current?.click()} icon={<Icon name="camera" size={14} />}>
                Upload Owner Photo
              </Button>
              {ownerFace?.enrolled && (
                <Button
                  danger
                  onClick={async () => {
                    const res = await client.deleteOwnerFace(deviceId);
                    setOwnerFace(res);
                    setOwnerPreviewRev(Date.now());
                    toast("Owner face removed", "info");
                  }}
                >
                  Remove
                </Button>
              )}
              <Button
                onClick={async () => {
                  const res = await client.testOwnerDetection(deviceId);
                  if (res.detected && res.action_sent) {
                    toast("Owner detected — welcome action sent", "success");
                  } else if (!res.detected) {
                    toast(res.error || "Owner not detected in test window", "error");
                  } else {
                    toast("Owner detected, but ESP32 cloud link is offline", "error");
                  }
                }}
              >
                Test Detection
              </Button>
            </Space>
          </div>
        </div>
      </Card>

    </div>
  );
}
