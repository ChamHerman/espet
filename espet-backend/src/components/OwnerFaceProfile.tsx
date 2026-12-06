import { Button, Space, Tooltip } from "antd";
import { createStyles } from "antd-style";
import { useEffect, useRef, useState } from "react";
import { client, ownerFacePreviewUrl, type OwnerFaceStatus, uploadOwnerFace } from "../api";
import { useApp } from "../store";
import { Badge, Card, useIsMobile, useLayout } from "../ui";
import { Icon } from "./Icon";

const OWNER_PHOTO_HELP = "Upload one clear front-facing owner photo. Live camera matching and rotated photo uploads stay on this computer.";

const useS = createStyles(({ css }) => ({
  ownerEnrollRow: css`
    display: grid;
    grid-template-columns: 96px 1fr;
    gap: 14px;
    align-items: center;
    @media (max-width: 819px) {
      grid-template-columns: minmax(0, 1fr);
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
    @media (max-width: 819px) {
      width: min(100%, 132px);
      height: 112px;
      justify-self: center;
      object-fit: contain;
    }
  `,
  actions: css`
    justify-content: center;
    width: 100%;
    & .ant-btn.ant-btn-sm {
      height: 32px;
      padding-inline: 8px;
      font-size: 13px;
    }
  `,
}));

export function OwnerFaceProfile({ deviceId }: { deviceId: string }) {
  const { styles } = useS();
  const { styles: layout } = useLayout();
  const { toast } = useApp();
  const mobile = useIsMobile();
  const [ownerFace, setOwnerFace] = useState<OwnerFaceStatus | null>(null);
  const [ownerPreviewRev, setOwnerPreviewRev] = useState(Date.now());
  const ownerFileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    client.ownerFaceStatus(deviceId).then(setOwnerFace).catch(() => undefined);
  }, [deviceId]);

  return (
    <Card>
      <div className={layout.cardHead}>
        <div className={layout.cardTitle}>
          <Icon name="camera" /> Owner Face Profile
          {mobile && (
            <Tooltip title={OWNER_PHOTO_HELP} trigger={["hover", "focus", "click"]}>
              <Button type="text" size="small" aria-label="Owner photo information" icon={<Icon name="info" size={14} />} />
            </Tooltip>
          )}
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
          {!mobile && (
            <div style={{ color: "#a3a3a3", fontSize: 13, marginBottom: 10 }}>
              {OWNER_PHOTO_HELP}
            </div>
          )}
          <input
            ref={ownerFileRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            hidden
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
          <Space wrap={!mobile} size={mobile ? 6 : undefined} className={mobile ? styles.actions : undefined}>
            <Button type="primary" size={mobile ? "small" : undefined} aria-label="Upload Owner Photo" onClick={() => ownerFileRef.current?.click()} icon={<Icon name="camera" size={14} />}>
              {mobile ? "Upload" : "Upload Owner Photo"}
            </Button>
            {ownerFace?.enrolled && (
              <Button
                danger
                size={mobile ? "small" : undefined}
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
              size={mobile ? "small" : undefined}
              aria-label="Test Detection"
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
              {mobile ? "Test" : "Test Detection"}
            </Button>
          </Space>
        </div>
      </div>
    </Card>
  );
}
