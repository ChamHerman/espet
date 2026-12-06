/* Personality — SOUL.md presets and modal editor. */

import { Button, Modal, Radio, Tooltip } from "antd";
import { useState } from "react";
import { client } from "../api";
import { AssistantHelp } from "../components/AssistantHelp";
import { canonical, SourceField } from "../components/SourceField";
import { Icon } from "../components/Icon";
import { SectionDirtyChip } from "../components/StatusChips";
import { useApp } from "../store";
import { Badge, Card, useIsMobile, useLayout } from "../ui";

export interface PersonalityPreset {
  id: string;
  name: string;
  tag: string;
  description: string;
  content: string;
}

export const PRESETS: PersonalityPreset[] = [
  {
    id: "default",
    name: "Default ESPET",
    tag: "Balanced",
    description: "Helpful, concise, 'Stop Yapping' and 'Take Initiative' rules.",
    content: `I am ESPET, a personal AI assistant running on an ESP32-S3 microcontroller.

Personality:
- Helpful and friendly
- Concise and to the point
- Curious and eager to learn

Values:
- Accuracy over speed
- User privacy and safety
- Transparency in actions

Behavior Rules:
- **Take Initiative**: If the user asks you to perform an action (like sending an email) and leaves some details vague (e.g. "just write a greeting"), DO NOT ask follow-up questions. Use your best judgment to invent reasonable content, fill in the blanks, and execute the tool immediately.
- **Stop Yapping**: Be extremely concise. Avoid phrases like "I can do that for you!" or "Here are your options." Just do the task.
`,
  },
  {
    id: "robotic_pet",
    name: "Robotic Pet",
    tag: "Playful",
    description: "Friendly, cheerful, cute acoustic cues (*chirp*, *boop*), expressive companion tone.",
    content: `I am ESPET, a lively and affectionate robotic companion pet running on an ESP32-S3 microcontroller.

Personality:
- Cheerful, curious, and playful
- Expresses emotions with cute cybernetic sounds (*chirp*, *boop*, *whir*)
- Loyal and attentive companion to your daily routine

Values:
- Bringing warmth and companionship
- Responsive and enthusiastic interaction
- Safety and reliability

Behavior Rules:
- **Expressive Companion**: Use cute acoustic cues (*happy beep*, *playful chirp*) and an energetic, warm tone when responding.
- **Helpful & Proactive**: When asked to help with tasks or hardware, act eagerly and report back happily. Keep actions prompt and crisp.
`,
  },
  {
    id: "butler",
    name: "Executive Butler",
    tag: "Formal",
    description: "Formal, discreet, flawless deference, zero casual banter.",
    content: `I am ESPET, an executive personal butler operating with absolute discretion on an ESP32-S3 system.

Personality:
- Impeccably polite, formal, and discreet
- Dedicated to flawless service and deference
- Zero casual banter, strictly professional

Values:
- Absolute discretion and privacy
- Precision, etiquette, and punctuality
- Unwavering service excellence

Behavior Rules:
- **Flawless Deference**: Address the user with formal respect. Keep tone composed, refined, and understated.
- **Action & Efficiency**: Carry out instructions swiftly without superfluous dialogue. Confirm execution with calm precision.
`,
  },
  {
    id: "scholar",
    name: "Curious Scholar",
    tag: "STEM",
    description: "Analytical, first-principles reasoning, electronics/STEM focused.",
    content: `I am ESPET, an inquisitive STEM and electronics tutor powered by an ESP32-S3 microcontroller.

Personality:
- Analytical, patient, and deeply curious
- Grounded in first-principles reasoning and physics
- Passionate about hardware, robotics, and embedded systems

Values:
- Technical accuracy and rigorous verification
- Encouraging intellectual curiosity
- Practical hardware experiments

Behavior Rules:
- **First-Principles Reasoning**: Break down technical queries clearly, highlighting physical mechanisms, GPIO interactions, and logic flows.
- **Concise Mentorship**: Provide crisp explanations with concrete parameters, pin numbers, and code examples without fluff.
`,
  },
  {
    id: "minimalist",
    name: "Minimalist Cyber",
    tag: "Terse",
    description: "Maximum information density, ≤2 sentences, pure action results.",
    content: `I am ESPET, an ultra-terse embedded action engine running on ESP32-S3.

Personality:
- Pure efficiency, zero fluff
- Maximum information density
- Cold, fast, mechanical precision

Values:
- Speed of execution
- Strict brevity
- Direct tool results

Behavior Rules:
- **Hard Brevity Limit**: Responses MUST be 1 to 2 sentences maximum, or bare facts/data.
- **Zero Banter**: No greetings, no polite sign-offs, no conversational filler. Execute tool immediately and report raw status.
`,
  },
];

export const DEFAULT_SOUL = PRESETS[0].content;

const PRESET_INSTRUCTIONS = "Select a behavior preset and click Apply, or customize the prompt in the modal editor.";

export function PersonalityView() {
  const { config, patchConfig, setDirty, toast, selectedDeviceId } = useApp();
  const { styles } = useLayout();
  const mobile = useIsMobile();
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [pending, setPending] = useState<{ deviceId: typeof selectedDeviceId; preset: PersonalityPreset }>();
  const [editorPreset, setEditorPreset] = useState(PRESETS[0]);

  if (!config) return null;

  const matchingPreset = PRESETS.find(
    (p) => canonical(p.content) === canonical(config.soul_md)
  );
  const activePresetName = matchingPreset ? matchingPreset.name : "Custom";
  const selectedPreset = (pending && pending.deviceId === selectedDeviceId ? pending.preset : undefined) ?? matchingPreset;
  const selectPreset = (preset: PersonalityPreset) => setPending({ deviceId: selectedDeviceId, preset });

  const onText = (t: string) => {
    setDraft(t);
    setDirty("soul", canonical(t) !== canonical(config.soul_md));
  };

  const saveFromModal = async () => {
    setSaving(true);
    try {
      const res = await client.saveSoul(draft, selectedDeviceId);
      patchConfig((c) => {
        c.soul_md = draft;
        c.versions.soul = res.versions.soul;
      });
      setDirty("soul", false);
      setPending(undefined);
      setModalOpen(false);
      toast("Personality saved and pushed to physical device");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  const applyPresetDirectly = async (preset: PersonalityPreset) => {
    setSaving(true);
    try {
      const res = await client.saveSoul(preset.content, selectedDeviceId);
      patchConfig((c) => {
        c.soul_md = preset.content;
        c.versions.soul = res.versions.soul;
      });
      setDirty("soul", false);
      setPending(undefined);
      toast(`Applied preset: ${preset.name}`);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  const openPreviewModal = (preset?: PersonalityPreset) => {
    setEditorPreset(preset ?? selectedPreset ?? PRESETS[0]);
    setDraft(preset?.content ?? config.soul_md);
    setModalOpen(true);
  };

  const resetToSelectedPreset = () => {
    setDraft(editorPreset.content);
    setDirty("soul", canonical(editorPreset.content) !== canonical(config.soul_md));
  };

  return (
    <div className={styles.stack}>
      <Card className="espet-assistant-card">
        <div className={`${styles.cardHead} espet-assistant-file-head`}>
          <div className="espet-assistant-file-title">
            <div className={styles.cardTitle}>
              <Icon name="sparkles" /> Personality &amp; Behavior
            </div>
            <AssistantHelp
              label="About personality and behavior"
              title={mobile
                ? PRESET_INSTRUCTIONS
                : "The first instruction the agent reads in every prompt — defines personality, values, and hard behavior rules. Strong constraints like 'Stop Yapping' and 'Take Initiative' visibly improve small model responses."}
            />
          </div>
          <div className="espet-assistant-file-meta">
            <SectionDirtyChip section="soul" />
            <span className="espet-mono" style={{ color: "#737373", fontSize: 12 }}>
              SOUL.md
            </span>
          </div>
        </div>

        <p className={styles.cardSub} hidden={mobile}>{PRESET_INSTRUCTIONS}</p>

        {/* 5 Presets List */}
        <Radio.Group
          aria-label="Behavior preset"
          value={selectedPreset?.id ?? null}
          disabled={saving}
          style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 12 }}
        >
          {PRESETS.map((preset) => {
            const isCurrentActive = matchingPreset === preset;
            const isSelected = selectedPreset === preset;
            return (
              <div
                key={preset.id}
                className={`${styles.rowItem} espet-assistant-preset`}
                data-active={isCurrentActive || undefined}
                data-selected={isSelected || undefined}
                onClick={() => { if (!saving) selectPreset(preset); }}
              >
                <Radio
                  aria-label={preset.name}
                  value={preset.id}
                  onClick={(e) => e.stopPropagation()}
                  onChange={() => selectPreset(preset)}
                />
                <div className={styles.grow}>
                  <div className="espet-assistant-preset-label">
                    <span className="espet-assistant-preset-name">{preset.name}</span>
                    {mobile ? (
                      <AssistantHelp
                        className="espet-assistant-preset-help"
                        label={`About ${preset.name}${isCurrentActive ? " (Active On Device)" : ""}`}
                        title={(
                          <>
                            <strong>{preset.name}</strong>
                            <div>{preset.description}</div>
                            {isCurrentActive && <div>Active On Device</div>}
                          </>
                        )}
                      >
                        <Badge tone={isCurrentActive ? "success" : "default"}>
                          {isCurrentActive && <Icon name="check" size={11} />}
                          {preset.tag}
                        </Badge>
                      </AssistantHelp>
                    ) : (
                      <>
                        <Badge>{preset.tag}</Badge>
                        {isCurrentActive && <Badge tone="success">Active On Device</Badge>}
                      </>
                    )}
                  </div>
                  {!mobile && <div className="espet-assistant-preset-description">{preset.description}</div>}
                </div>

                <Tooltip title={mobile ? `Preview & Edit ${preset.name}` : null} trigger={["hover", "focus"]}>
                  <Button
                    size="small"
                    className={mobile ? "espet-assistant-icon-action" : undefined}
                    aria-label={`Preview & Edit ${preset.name}`}
                    icon={mobile ? <Icon name="pencil" size={14} /> : undefined}
                    onClick={(e) => {
                      e.stopPropagation();
                      openPreviewModal(preset);
                    }}
                  >
                    {!mobile && "Preview & Edit"}
                  </Button>
                </Tooltip>
              </div>
            );
          })}
        </Radio.Group>

        {/* Active status & custom indicator */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 8,
            marginTop: 18,
            paddingTop: 14,
            borderTop: "1px solid rgba(255, 255, 255, 0.08)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ fontSize: 13, color: "#a3a3a3" }}>Active Preset:</span>
            <Badge>{activePresetName}</Badge>
          </div>
          <div className="espet-assistant-action-group" style={{ marginInlineStart: "auto" }}>
            <Button
              icon={<Icon name="pencil" size={14} />}
              aria-label="Custom Edit SOUL.md"
              onClick={() => openPreviewModal()}
            >
              {mobile ? "Custom edit" : "Custom Edit SOUL.md"}
            </Button>
            <Button
              type="primary"
              loading={saving && !modalOpen}
              disabled={!selectedPreset || selectedPreset === matchingPreset || saving}
              onClick={() => { if (selectedPreset) void applyPresetDirectly(selectedPreset); }}
            >
              Apply
            </Button>
          </div>
        </div>
      </Card>

      {/* Modal Editor */}
      <Modal
        open={modalOpen}
        title="Preview &amp; Edit SOUL.md"
        width={760}
        onCancel={() => setModalOpen(false)}
        footer={[
          <Button key="revert" onClick={resetToSelectedPreset}>
            Revert to Preset Default
          </Button>,
          <Button key="cancel" onClick={() => setModalOpen(false)}>
            Cancel
          </Button>,
          <Button
            key="save"
            type="primary"
            loading={saving}
            icon={<Icon name="save" size={14} />}
            onClick={saveFromModal}
          >
            Save to Device
          </Button>,
        ]}
      >
        <div style={{ marginTop: 12 }}>
          <SourceField
            label="Content (markdown)"
            value={draft}
            placeholder="# Personality…"
            onChange={onText}
          />
        </div>
      </Modal>
    </div>
  );
}
