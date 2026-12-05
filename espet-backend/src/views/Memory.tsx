/* Memory — Dual Tiered Memory Architecture:
   1. On-Device Memory (MEMORY.md): Concise identity and personality summary (<2KB)
      synchronized to ESP32-S3 SPIFFS flash.
   2. Long-Term Vector Memory (SQLite-Vec RAG): Unbounded semantic memory store
      with fastembed (384-dim) and sqlite-vec cosine distance search.
   Warns users prominently before modifying long-term memory to prevent factual disruption. */

import {
  Alert,
  Button,
  Checkbox,
  Input,
  Modal,
  Pagination,
  Select,
  Space,
  Switch,
  Tag,
  Tooltip,
} from "antd";
import { useEffect, useRef, useState } from "react";
import { client } from "../api";
import { canonical, SourceField } from "../components/SourceField";
import { Icon } from "../components/Icon";
import { SectionDirtyChip } from "../components/StatusChips";
import { useApp } from "../store";
import { formatKLDateTime, klDateISO } from "../time";
import { Badge, Card, useLayout } from "../ui";
import type { MemoryItem, MemoryQueryResult } from "../types";

export const EMPTY_MEMORY = `# Working Memory\n\n(empty - ESPET writes active task context and working notes here)\n`;

const DEFAULT_CONFIRM_ALL_PHRASE = "I confirm to delete all my long-term memories.";
const DEFAULT_CONFIRM_SELECTED_PHRASE = "I confirm to delete selected long-term memories.";

const CATEGORIES = [
  { value: "all", label: "All Categories" },
  { value: "fact", label: "Fact", color: "green" },
  { value: "preference", label: "Preference", color: "blue" },
  { value: "daily_note", label: "Daily Note", color: "gold" },
  { value: "event", label: "Event", color: "cyan" },
  { value: "note", label: "Note", color: "default" },
];

function getCategoryColor(cat: string): string {
  const match = CATEGORIES.find((c) => c.value === cat);
  return match?.color || "default";
}

interface ItemDraft {
  id?: number;
  content: string;
  category: string;
}

export function MemoryView() {
  const { config, patchConfig, setDirty, toast, confirm, selectedDeviceId, dirty: storeDirty } = useApp();
  const { styles } = useLayout();

  // Tier 1: On-Device MEMORY.md state
  const server = config?.memory_md ?? "";
  const [draft, setDraft] = useState(server);
  const [note, setNote] = useState("");
  const [memoryModalOpen, setMemoryModalOpen] = useState(false);
  const [organizing, setOrganizing] = useState(false);

  useEffect(() => {
    if (config?.memory_md && !storeDirty?.memory && !memoryModalOpen) {
      setDraft(config.memory_md);
    }
  }, [config?.memory_md, storeDirty?.memory, memoryModalOpen]);
  // Tier 2: Long-Term SQLite-Vec Memory state
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [activeCategory, setActiveCategory] = useState("all");
  // Server-side pagination (GET /api/memory/list supports limit + offset)
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);

  // Semantic Vector Search tester state
  const [testQuery, setTestQuery] = useState("");
  const [searchResults, setSearchResults] = useState<MemoryQueryResult[] | null>(null);
  const [searchLatency, setSearchLatency] = useState<number | null>(null);
  const [searching, setSearching] = useState(false);

  // Edit/Create Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [itemDraft, setItemDraft] = useState<ItemDraft>({ content: "", category: "fact" });
  const [savingItem, setSavingItem] = useState(false);

  // Agent deletion policy + bulk selection / typed confirmation state
  const [allowAgentDelete, setAllowAgentDelete] = useState(false);
  const [togglingAgentDelete, setTogglingAgentDelete] = useState(false);
  const [confirmAllPhrase, setConfirmAllPhrase] = useState(DEFAULT_CONFIRM_ALL_PHRASE);
  const [confirmSelectedPhrase, setConfirmSelectedPhrase] = useState(DEFAULT_CONFIRM_SELECTED_PHRASE);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [bulkModalMode, setBulkModalMode] = useState<"selected" | "all" | null>(null);
  const [confirmInput, setConfirmInput] = useState("");
  const [bulkDeleting, setBulkDeleting] = useState(false);

  if (!config) return null;

  const dirty = canonical(draft) !== canonical(config.memory_md);

  const apply = (next: string) => {
    setDraft(next);
    setDirty("memory", canonical(next) !== canonical(config.memory_md));
  };

  const appendNote = () => {
    const n = note.trim();
    if (!n) return;
    const date = klDateISO();
    const next = draft.replace(/\s*$/, "") + `\n- ${n} (added ${date})\n`;
    apply(next);
    setNote("");
  };

  const clear = async () => {
    const ok = await confirm({
      title: "Clear manual working notes?",
      message:
        "Save to remove manual notes at the next sync. Automatically managed active tasks and long-term memories are preserved.",
      okLabel: "Clear manual notes",
      danger: true,
    });
    if (ok) apply(EMPTY_MEMORY);
  };

  const autoOrganize = async () => {
    setOrganizing(true);
    try {
      const res = await client.autoOrganizeMemory(selectedDeviceId);
      toast(`Auto-organize complete: cleaned ${res.cleaned_actions} noisy action records.`);
      void loadMemoryPage(page, pageSize);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setOrganizing(false);
    }
  };
  const save = async () => {
    try {
      const res = await client.saveMemory(draft, selectedDeviceId);
      const saved = res.memory_md ?? draft;
      setDraft(saved);
      patchConfig((c) => {
        if (res.versions.memory < c.versions.memory) return;
        c.memory_md = saved;
        c.versions.memory = res.versions.memory;
      });
      setDirty("memory", false);
      toast("MEMORY.md saved and pushed to physical device");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  // --- Long-Term Memory API Handlers ---

  // Single fetch entry point for paging. Keeps a request id so a slow response
  // can never overwrite a newer page.
  const memoryReqId = useRef(0);
  const loadMemoryPage = async (targetPage: number, size: number) => {
    const reqId = ++memoryReqId.current;
    setLoading(true);
    try {
      const res = await client.listMemories({
        category: activeCategory === "all" ? undefined : activeCategory,
        device_id: selectedDeviceId,
        limit: size,
        offset: (targetPage - 1) * size,
      });
      if (reqId !== memoryReqId.current) return; // superseded
      const nextItems = res.items || [];
      const total = res.total || 0;
      // Clamp: if the requested page is now past the end (records deleted), step back.
      if (nextItems.length === 0 && total > 0 && targetPage > 1) {
        const lastPage = Math.max(1, Math.ceil(total / size));
        setPage(lastPage);
        await loadMemoryPage(lastPage, size);
        return;
      }
      setMemories(nextItems);
      setTotalCount(total);
      // Selection is ID-based and survives paging; it is pruned only where records are deleted.
    } catch (e) {
      if (reqId === memoryReqId.current) toast((e as Error).message, "error");
    } finally {
      if (reqId === memoryReqId.current) setLoading(false);
    }
  };

  const handleMemoryPageChange = (nextPage: number, nextSize: number) => {
    if (nextSize !== pageSize) {
      setPageSize(nextSize);
      setPage(1);
      // One fetch at the new size from offset 0 — no double reload, no jump.
      void loadMemoryPage(1, nextSize);
      return;
    }
    setPage(nextPage);
    void loadMemoryPage(nextPage, pageSize);
  };

  // pageSize is deliberately NOT a dependency: handleMemoryPageChange already
  // pulls page 1 at the new size, so including it would fetch twice per change.
  useEffect(() => {
    setSelectedIds([]);
    setPage(1);
    void loadMemoryPage(1, pageSize);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeCategory, selectedDeviceId, config?.versions?.memory]);

  useEffect(() => {
    client
      .getMemorySettings()
      .then((res) => {
        setAllowAgentDelete(Boolean(res.allow_agent_memory_delete));
        if (res.confirm_delete_all_phrase) setConfirmAllPhrase(res.confirm_delete_all_phrase);
        if (res.confirm_delete_selected_phrase) setConfirmSelectedPhrase(res.confirm_delete_selected_phrase);
      })
      .catch(() => {
        /* non-fatal: keep default false */
      });
  }, []);

  const toggleAgentDelete = async (checked: boolean) => {
    setTogglingAgentDelete(true);
    try {
      const res = await client.updateMemorySettings(checked);
      setAllowAgentDelete(Boolean(res.allow_agent_memory_delete));
      toast(
        res.allow_agent_memory_delete
          ? "Agent-initiated RAG memory deletion enabled"
          : "Agent-initiated RAG memory deletion disabled",
        res.allow_agent_memory_delete ? "info" : "success"
      );
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setTogglingAgentDelete(false);
    }
  };

  const toggleSelectId = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const visibleIds = memories.map((m) => m.id);
  const allVisibleSelected = visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id));
  const someVisibleSelected = !allVisibleSelected && visibleIds.some((id) => selectedIds.includes(id));

  const toggleSelectAllVisible = () => {
    if (allVisibleSelected) {
      setSelectedIds([]);
    } else {
      setSelectedIds(visibleIds);
    }
  };

  const openBulkDeleteModal = (mode: "selected" | "all") => {
    setConfirmInput("");
    setBulkModalMode(mode);
  };

  const requiredPhrase = bulkModalMode === "all" ? confirmAllPhrase : confirmSelectedPhrase;
  const isConfirmMatch = bulkModalMode !== null && confirmInput.trim() === requiredPhrase;

  const executeBulkDelete = async () => {
    if (!bulkModalMode || !isConfirmMatch) return;
    setBulkDeleting(true);
    try {
      if (bulkModalMode === "all") {
        const res = await client.deleteAllMemories({
          device_id: selectedDeviceId,
          category: activeCategory === "all" ? undefined : activeCategory,
          confirmation: confirmInput.trim(),
        });
        toast(`Deleted ${res.deleted_count} long-term memory record(s).`, "success");
      } else {
        const res = await client.deleteMemoryBatch({
          device_id: selectedDeviceId,
          ids: selectedIds,
          confirmation: confirmInput.trim(),
        });
        toast(`Deleted ${res.deleted_count} selected memory record(s).`, "success");
      }
      setBulkModalMode(null);
      setConfirmInput("");
      setSelectedIds([]);
      await loadMemoryPage(page, pageSize);
      if (searchResults) handleTestSearch();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBulkDeleting(false);
    }
  };

  const handleTestSearch = async () => {
    const q = testQuery.trim();
    if (!q) {
      setSearchResults(null);
      setSearchLatency(null);
      return;
    }
    setSearching(true);
    try {
      const res = await client.queryMemory(q, 5, 0.28, selectedDeviceId);
      setSearchResults(res.results || []);
      setSearchLatency(res.latency_ms);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSearching(false);
    }
  };

  const clearSearch = () => {
    setTestQuery("");
    setSearchResults(null);
    setSearchLatency(null);
  };

  const openCreateModal = () => {
    setItemDraft({ content: "", category: "fact" });
    setModalOpen(true);
  };

  const openEditModal = (item: MemoryItem) => {
    setItemDraft({
      id: item.id,
      content: item.content,
      category: item.source_type === "action" ? "" : item.source_type,
    });
    setModalOpen(true);
  };

  const saveMemoryItem = async () => {
    const content = itemDraft.content.trim();
    if (!content) return toast("Memory content is required", "error");
    if (!itemDraft.category) return toast("Select a memory category", "error");

    setSavingItem(true);
    try {
      if (itemDraft.id) {
        await client.updateMemoryItem(itemDraft.id, {
          content,
          category: itemDraft.category,
        });
        toast("Memory updated and vector re-indexed");
      } else {
        await client.createMemoryItem({
          content,
          category: itemDraft.category,
          device_id: selectedDeviceId,
        });
      }
      setModalOpen(false);
      void loadMemoryPage(page, pageSize);
      if (searchResults) handleTestSearch();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSavingItem(false);
    }
  };

  const deleteItem = async (item: MemoryItem) => {
    const ok = await confirm({
      title: "Delete long-term memory record?",
      message: `Permanently delete record #${item.id} ("${item.content.slice(0, 60)}...")? The vector embedding in SQLite-Vec will be removed immediately.`,
      okLabel: "Delete permanently",
      danger: true,
    });
    if (!ok) return;

    try {
      await client.deleteMemoryItem(item.id);
      toast("Memory record deleted");
      void loadMemoryPage(page, pageSize);
      if (searchResults) handleTestSearch();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className={styles.stack}>
      {/* ── Tier 1: On-Device Working Memory (MEMORY.md) ── */}
      <Card>
        <div className={styles.cardHead}>
          <div style={{ display: "flex", alignItems: "center" }}>
            <div className={styles.cardTitle}>
              <Icon name="sparkles" /> Working Memory (Device Scratchpad)
            </div>
            <Tooltip title="On-device working scratchpad (<2KB) for physical ESP32 flash sync. The agent uses this for active task context across reboots. User profile belongs in USER.md; long-term semantic memories are in SQLite-Vec RAG below.">
              <span style={{ display: "inline-flex", alignItems: "center", cursor: "pointer", marginLeft: 8 }}>
                <Icon name="info" size={15} style={{ color: "#a3a3a3" }} />
              </span>
            </Tooltip>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <SectionDirtyChip section="memory" />
            <span className="espet-mono" style={{ color: "#737373", fontSize: 12 }}>
              MEMORY.md
            </span>
          </div>
        </div>

        {/* Bounded Scrollable Read-Only Preview */}
        <div style={{ position: "relative", marginTop: 8 }}>
          <div
            style={{
              maxHeight: 220,
              overflowY: "auto",
              background: "#141414",
              border: "1px solid #262626",
              borderRadius: 8,
              padding: 12,
              fontFamily: "monospace",
              fontSize: 13,
              color: "#d4d4d4",
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
              lineHeight: 1.5,
            }}
          >
            {draft.trim() ? draft : <span style={{ color: "#525252" }}>(empty working memory)</span>}
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginTop: 8,
            }}
          >
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <Tag color="default">{draft.split("\n").length} lines</Tag>
              <Tag color="default">{new TextEncoder().encode(draft).length} bytes</Tag>
            </div>
            <Button
              icon={<Icon name="edit" size={14} />}
              onClick={() => setMemoryModalOpen(true)}
            >
              Edit Working Memory
            </Button>
          </div>
        </div>

        <div style={{ marginTop: 12 }}>
          <div style={{ fontSize: 12, color: "#a3a3a3", marginBottom: 4 }}>
            Quick note
          </div>
          <div style={{ display: "flex", gap: 10 }}>
            <Input
              value={note}
              placeholder="e.g. Active task: investigating sensor reading jitter"
              onChange={(e) => setNote(e.target.value)}
              onPressEnter={appendNote}
            />
            <Button onClick={appendNote} disabled={!note.trim()}>
              Append
            </Button>
          </div>
          <div style={{ fontSize: 12, color: "#737373", marginTop: 4 }}>
            Adds a dated bullet at the end of MEMORY.md.
          </div>
        </div>

        {dirty && (
          <div
            style={{
              display: "flex",
              justifyContent: "flex-end",
              gap: 10,
              marginTop: 14,
            }}
          >
            <Button onClick={() => apply(config.memory_md)}>Revert</Button>
            <Button
              type="primary"
              icon={<Icon name="save" size={15} />}
              onClick={save}
            >
              Save MEMORY.md
            </Button>
          </div>
        )}
      </Card>

      {/* Working Memory Editor Modal */}
      <Modal
        open={memoryModalOpen}
        title="Edit Working Memory (MEMORY.md)"
        width={760}
        onCancel={() => setMemoryModalOpen(false)}
        footer={[
          <Button key="clear" danger onClick={clear} icon={<Icon name="trash" size={14} />}>
            Clear
          </Button>,
          <Button key="revert" onClick={() => apply(config.memory_md)} disabled={!dirty}>
            Revert
          </Button>,
          <Button
            key="save"
            type="primary"
            disabled={!dirty}
            icon={<Icon name="save" size={14} />}
            onClick={async () => {
              await save();
              setMemoryModalOpen(false);
            }}
          >
            Save to Device
          </Button>,
        ]}
      >
        <div style={{ paddingTop: 8 }}>
          <SourceField
            label="Content (markdown)"
            value={draft}
            placeholder="# Working Memory"
            onChange={apply}
          />
        </div>
      </Modal>
      {/* ── Tier 2: Long-Term Vector Memory (SQLite-Vec RAG) ── */}
      <Card>
        <div className={styles.cardHead}>
          <div style={{ display: "flex", alignItems: "center" }}>
            <div className={styles.cardTitle}>
              <Icon name="database" /> Long-Term Memory (SQLite-Vec RAG)
            </div>
            <Tooltip title="Permanent vector memory database powered by BAAI/bge-small-en-v1.5 and sqlite-vec. ESPET automatically writes here via autonomous tool interactions over time. Search tests vector similarity (<0.28 cosine distance) scoped to this device.">
              <span style={{ display: "inline-flex", alignItems: "center", cursor: "pointer", marginLeft: 8 }}>
                <Icon name="info" size={15} style={{ color: "#a3a3a3" }} />
              </span>
            </Tooltip>
          </div>
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <Badge>{totalCount} records</Badge>
            <Button
              icon={<Icon name="sparkles" size={15} />}
              loading={organizing}
              onClick={autoOrganize}
            >
              AI Auto-Organize
            </Button>
            <Button
              type="primary"
              icon={<Icon name="plus" size={15} />}
              onClick={openCreateModal}
            >
              Add memory
            </Button>
          </div>
        </div>
        <p className={styles.cardSub}>
          Permanent vector memory database powered by BAAI/bge-small-en-v1.5 and sqlite-vec.
          The agent automatically writes here via MCP tools and retrieves relevant facts before every LLM response.
        </p>

        {/* Agent Deletion Policy Setting */}
        <div
          style={{
            background: "rgba(255, 255, 255, 0.03)",
            border: "1px solid rgba(255, 255, 255, 0.08)",
            borderRadius: 12,
            padding: "10px 14px",
            marginBottom: 14,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Icon name="shield" size={16} style={{ color: allowAgentDelete ? "#e6cf94" : "#8fd9ae" }} />
            <div>
              <div style={{ fontSize: 13, fontWeight: 600, color: "#f5f5f5" }}>
                Allow Agent to Delete Memories
              </div>
              <div style={{ fontSize: 12, color: "#a3a3a3" }}>
                When off (default), ESPET cannot delete SQLite-Vec RAG memories from Telegram or Voice chats.
              </div>
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ fontSize: 12, color: allowAgentDelete ? "#e6cf94" : "#737373" }}>
              {allowAgentDelete ? "Allowed" : "Protected"}
            </span>
            <Switch
              checked={allowAgentDelete}
              loading={togglingAgentDelete}
              onChange={toggleAgentDelete}
            />
          </div>
        </div>

        {/* Semantic Vector Tester */}
        <div
          style={{
            background: "rgba(255, 255, 255, 0.03)",
            border: "1px solid rgba(255, 255, 255, 0.08)",
            borderRadius: 12,
            padding: 14,
            marginBottom: 16,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
            <span style={{ fontSize: 13, fontWeight: 600, color: "#d4d4d4" }}>
              Semantic Vector Search Tester (NFR-5 Latency Compliance)
            </span>
            <Tooltip title="Tests semantic vector search scoped strictly to the selected device, returning nearest cosine distance matches in milliseconds.">
              <span style={{ display: "inline-flex", alignItems: "center", cursor: "pointer" }}>
                <Icon name="info" size={14} style={{ color: "#a3a3a3" }} />
              </span>
            </Tooltip>
          </div>
          <div style={{ display: "flex", gap: 10 }}>
            <Input
              value={testQuery}
              placeholder="Type query to test vector similarity (e.g. 'Dr Wong consultation', 'coffee preferences')..."
              onChange={(e) => setTestQuery(e.target.value)}
              onPressEnter={handleTestSearch}
            />
            <Button
              onClick={handleTestSearch}
              loading={searching}
              icon={<Icon name="search" size={15} />}
            >
              Search
            </Button>
            {searchResults && (
              <Button onClick={clearSearch}>
                Clear
              </Button>
            )}
          </div>

          {searchLatency !== null && searchResults && (
            <div style={{ marginTop: 10 }}>
              <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 8 }}>
                <Tag color={searchLatency < 10 ? "green" : "red"}>
                  {searchLatency} ms retrieval
                </Tag>
                <span style={{ fontSize: 12, color: "#a3a3a3" }}>
                  {searchResults.length} match(es) (threshold &lt; 0.28 cosine distance)
                </span>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {searchResults.map((r) => (
                  <div
                    key={r.id}
                    style={{
                      background: "rgba(255, 255, 255, 0.04)",
                      padding: "8px 12px",
                      borderRadius: 8,
                      fontSize: 13,
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 10,
                    }}
                  >
                    <div>
                      <Tag color={getCategoryColor(r.source_type)} style={{ marginRight: 6 }}>
                        {r.source_type}
                      </Tag>
                      <span style={{ color: "#f5f5f5" }}>{r.content}</span>
                    </div>
                    <div className="espet-mono" style={{ fontSize: 11, color: "#737373", whiteSpace: "nowrap" }}>
                      sim: {Math.round(r.similarity * 100)}% (dist: {r.distance})
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Category Filter Tabs & Bulk Delete Bar */}
        <div
          style={{
            marginBottom: 14,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {CATEGORIES.map((c) => (
              <Button
                key={c.value}
                size="small"
                type={activeCategory === c.value ? "primary" : "default"}
                onClick={() => setActiveCategory(c.value)}
              >
                {c.label}
              </Button>
            ))}
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <Checkbox
              checked={allVisibleSelected}
              indeterminate={someVisibleSelected}
              disabled={memories.length === 0}
              onChange={toggleSelectAllVisible}
            >
              <span style={{ fontSize: 12, color: "#d4d4d4" }}>Select page</span>
            </Checkbox>
            <Button
              danger
              size="small"
              disabled={selectedIds.length === 0}
              icon={<Icon name="trash" size={14} />}
              onClick={() => openBulkDeleteModal("selected")}
            >
              Delete Selected ({selectedIds.length})
            </Button>
            <Button
              danger
              size="small"
              disabled={totalCount === 0}
              icon={<Icon name="trash" size={14} />}
              onClick={() => openBulkDeleteModal("all")}
            >
              {activeCategory === "all" ? "Delete All" : `Delete All (${activeCategory})`}
            </Button>
          </div>
        </div>

        {/* Memory Item List */}
        <div
          className="espet-memory-list"
          data-loading={loading || undefined}
          style={{ display: "flex", flexDirection: "column", gap: 10 }}
        >
          {loading && memories.length === 0 ? (
            <div className={styles.empty}>Loading memory records...</div>
          ) : memories.length > 0 ? (
            memories.map((m) => (
              <div className={styles.rowItem} key={m.id}>
                <Checkbox
                  checked={selectedIds.includes(m.id)}
                  onChange={() => toggleSelectId(m.id)}
                />
                <Tag color={getCategoryColor(m.source_type)} style={{ margin: 0 }}>
                  {m.source_type}
                </Tag>
                <div className={styles.grow}>
                  <div className={styles.name} style={{ fontWeight: 400 }}>
                    {m.content}
                  </div>
                  <div className={styles.meta}>
                    <span className="espet-mono" style={{ color: "#d4d4d4" }}>
                      #{m.id} · {m.source_ref || "web_ui"}
                    </span>{" "}
                    · {m.created_at ? formatKLDateTime(m.created_at) : ""}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  <Button
                    type="text"
                    size="small"
                    icon={<Icon name="pencil" size={15} />}
                    onClick={() => openEditModal(m)}
                  />
                  <Button
                    type="text"
                    danger
                    size="small"
                    icon={<Icon name="trash" size={15} />}
                    onClick={() => deleteItem(m)}
                  />
                </div>
              </div>
            ))
          ) : (
            <div className={styles.empty}>
              No long-term memories stored in this category yet.
              <br />
              ESPET records memories autonomously as conversations happen, or you can add one with the button above.
            </div>
          )}
        </div>

        {totalCount > 0 && (
          <div className="espet-pagination">
            <Pagination
              current={page}
              pageSize={pageSize}
              total={totalCount}
              // Portal to body so the next glass card can't cover the menu.
              showSizeChanger={{ getPopupContainer: () => document.body }}
              pageSizeOptions={[10, 25, 50, 100]}
              showTotal={(total, range) => `${range[0]}–${range[1]} of ${total} records`}
              // antd fires onChange for page *and* page-size changes. On a size
              // change, restart at page 1 and re-pull the server page at the new
              // size in a single pass, so there is no second reload and no jump.
              onChange={handleMemoryPageChange}
            />
          </div>
        )}
      </Card>

      {/* ── Edit / Create Memory Modal ── */}
      <Modal
        title={itemDraft.id ? `Edit Memory Record #${itemDraft.id}` : "Add Long-Term Memory Record"}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        footer={[
          <Button key="cancel" onClick={() => setModalOpen(false)}>
            Cancel
          </Button>,
          <Button
            key="submit"
            type="primary"
            loading={savingItem}
            onClick={saveMemoryItem}
          >
            {itemDraft.id ? "Update Memory" : "Save Memory"}
          </Button>,
        ]}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 14, paddingTop: 10 }}>
          {itemDraft.id && (
            <Alert
              type="warning"
              showIcon
              message="Neural Grounding Warning"
              description="Modifying this record immediately updates its 384-dimensional vector embedding in SQLite-Vec. Future agent prompts will retrieve and ground reasoning in this revised statement."
            />
          )}

          <div>
            <div style={{ fontSize: 12, color: "#a3a3a3", marginBottom: 4 }}>Category</div>
            <Select
              style={{ width: "100%" }}
              value={itemDraft.category || undefined}
              placeholder="Select a category"
              onChange={(val) => setItemDraft((d) => ({ ...d, category: val }))}
              options={[
                { value: "fact", label: "Fact (objective facts, deadlines, locations)" },
                { value: "preference", label: "Preference (habits, communication style, coffee)" },
                { value: "daily_note", label: "Daily Note (episodic notes archived from device)" },
                { value: "event", label: "Event (scheduled routines, milestone dates)" },
                { value: "note", label: "Note (general timestamped observation)" },
              ]}
            />
          </div>

          <div>
            <div style={{ fontSize: 12, color: "#a3a3a3", marginBottom: 4 }}>
              Memory Statement (natural language)
            </div>
            <Input.TextArea
              rows={4}
              value={itemDraft.content}
              placeholder="e.g. Supervisor Dr. Wong consultation is every Thursday at 2:00 PM in Block B."
              onChange={(e) => setItemDraft((d) => ({ ...d, content: e.target.value }))}
            />
          </div>
        </div>
      </Modal>
      {/* ── Typed-Phrase Bulk Delete Confirmation Modal ── */}
      <Modal
        title={
          bulkModalMode === "all"
            ? activeCategory === "all"
              ? "Delete All Long-Term Memories"
              : `Delete All "${activeCategory}" Memories`
            : `Delete ${selectedIds.length} Selected Memory Record(s)`
        }
        open={bulkModalMode !== null}
        onCancel={() => {
          if (!bulkDeleting) {
            setBulkModalMode(null);
            setConfirmInput("");
          }
        }}
        footer={[
          <Button
            key="cancel"
            disabled={bulkDeleting}
            onClick={() => {
              setBulkModalMode(null);
              setConfirmInput("");
            }}
          >
            Cancel
          </Button>,
          <Button
            key="confirm"
            type="primary"
            danger
            loading={bulkDeleting}
            disabled={!isConfirmMatch}
            onClick={executeBulkDelete}
          >
            Confirm Permanent Deletion
          </Button>,
        ]}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 14, paddingTop: 8 }}>
          <Alert
            type="error"
            showIcon
            message="Irreversible Vector Database Deletion"
            description={
              bulkModalMode === "all"
                ? `This will permanently delete ${totalCount} long-term RAG memory record(s)${activeCategory !== "all" ? ` in category "${activeCategory}"` : ""} and their 384-dim embeddings for device ${selectedDeviceId}. On-device Working Memory (MEMORY.md) is preserved.`
                : `This will permanently delete ${selectedIds.length} selected long-term RAG memory record(s) for device ${selectedDeviceId}. On-device Working Memory (MEMORY.md) is preserved.`
            }
          />
          <div>
            <div style={{ fontSize: 13, color: "#d4d4d4", marginBottom: 6 }}>
              To confirm, type the exact sentence below:
            </div>
            <div
              className="espet-mono"
              style={{
                background: "rgba(255, 255, 255, 0.04)",
                border: "1px solid rgba(255, 255, 255, 0.1)",
                borderRadius: 10,
                padding: "8px 12px",
                fontSize: 12,
                color: "#f5f5f5",
                userSelect: "all",
                marginBottom: 10,
              }}
            >
              {requiredPhrase}
            </div>
            <Input
              value={confirmInput}
              placeholder="Type confirmation sentence here..."
              onChange={(e) => setConfirmInput(e.target.value)}
              onPressEnter={() => {
                if (isConfirmMatch && !bulkDeleting) executeBulkDelete();
              }}
              autoFocus
            />
          </div>
        </div>
      </Modal>
    </div>
  );
}
