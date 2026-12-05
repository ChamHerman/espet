/* Assistant — one scroll page stacking the agent-shaping sections in order:
   Personality → Profile → Memory → Schedule → Skills. The section views are
   reused unchanged (their own cards, dirty tracking and save flows all work);
   the right-side bubble rail tracks scroll position and deep-links sections. */

import { useEffect, useState } from "react";
import { Button, Tag, Tooltip } from "antd";
import { client } from "../api";
import { Icon } from "../components/Icon";
import { SectionRail } from "../components/SectionRail";
import { ASSISTANT_PAGE } from "../routes";
import { useApp } from "../store";
import { formatKLTime } from "../time";
import { Card, useLayout } from "../ui";
import { PersonalityView } from "./Personality";
import { ProfileView } from "./Profile";
import { MemoryView } from "./Memory";
import { ScheduleView } from "./Schedule";
import { SkillsView } from "./Skills";

export function DeviceSyncBar() {
  const { styles } = useLayout();
  const {
    selectedDeviceId,
    devices,
    refreshDevices,
    loadConfig,
    toast,
  } = useApp();
  const [syncing, setSyncing] = useState(false);

  const currentDev = devices.find((d) => d.device_id === selectedDeviceId);

  const onSyncNow = async () => {
    if (!selectedDeviceId) return;
    setSyncing(true);
    try {
      const res = await client.syncNow(selectedDeviceId);
      await loadConfig(selectedDeviceId);
      await refreshDevices();
      toast(
        res.pushed
          ? `Real-time sync frame pushed to device ${selectedDeviceId}`
          : `Device ${selectedDeviceId} is offline; update saved to backend`
      );
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <Card>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 12,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div className={styles.cardTitle} style={{ margin: 0 }}>
            <Icon name="cpu" size={18} /> Target ESPET Device
          </div>
          <Tooltip title="The dashboard uses the latest ESPET device when it loads. Assistant settings and Sync Now use this device.">
            <span style={{ display: "inline-flex", alignItems: "center", cursor: "pointer", marginLeft: 4 }}>
              <Icon name="info" size={15} style={{ color: "#a3a3a3" }} />
            </span>
          </Tooltip>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          {selectedDeviceId ? (
            <span className="espet-mono" style={{ fontWeight: 500 }}>
              {selectedDeviceId}
            </span>
          ) : (
            <Tag style={{ margin: 0 }}>Device unavailable</Tag>
          )}

          {currentDev && (
            <Tag color={currentDev.online ? "success" : "default"} style={{ margin: 0 }}>
              {currentDev.online ? "Online" : "Offline"} · {currentDev.last_seen ? formatKLTime(currentDev.last_seen) : "Never"}
            </Tag>
          )}

          <Button
            type="primary"
            icon={<Icon name="refresh" size={14} />}
            disabled={!selectedDeviceId}
            loading={syncing}
            onClick={onSyncNow}
          >
            Sync Now
          </Button>
        </div>
      </div>
    </Card>
  );
}
export function AssistantPage({ section }: { section?: string }) {
  /* clicking "Assistant" again (hash → #assistant) returns to the top */
  useEffect(() => {
    if (!section) window.scrollTo({ top: 0, behavior: "smooth" });
  }, [section]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 30 }}>
      <SectionRail page="assistant" items={ASSISTANT_PAGE.items} initial={section} />
      <section id="sec-device-sync" className="espet-section">
        <DeviceSyncBar />
      </section>
      <section id="sec-personality" className="espet-section">
        <PersonalityView />
      </section>
      <section id="sec-profile" className="espet-section">
        <ProfileView />
      </section>
      <section id="sec-memory" className="espet-section">
        <MemoryView />
      </section>
      <section id="sec-schedule" className="espet-section">
        <ScheduleView />
      </section>
      <section id="sec-skills" className="espet-section">
        <SkillsView />
      </section>
    </div>
  );
}
