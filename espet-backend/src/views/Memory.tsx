/* Memory — Dual Tiered Memory Architecture:
   1. On-Device Memory (MEMORY.md): Concise identity and personality summary (<2KB)
      synchronized to ESP32-S3 SPIFFS flash.
   2. Long-Term Vector Memory (SQLite-Vec RAG): Unbounded semantic memory store
      with fastembed (384-dim) and sqlite-vec cosine distance search.
   Warns users prominently before modifying long-term memory to prevent factual disruption. */

import MarkdownPreview from "../components/MarkdownPreview";
import {
  Alert,
  Button,
  Checkbox,
  Input,
  Modal,
  Pagination,
  Select,
  Switch,
  Tag,
  Tooltip,
} from "antd";
import { useEffect, useRef, useState } from "react";
import { client } from "../api";
import { AssistantHelp } from "../components/AssistantHelp";
import { canonical, SourceField } from "../components/SourceField";
import { Icon } from "../components/Icon";
import { SectionDirtyChip } from "../components/StatusChips";
import { useApp } from "../store";
import { formatKLDateTime, klDateISO } from "../time";
import { Card, useIsMobile, useLayout } from "../ui";
import type { MemoryItem, MemoryQueryResult } from "../types";

export const EMPTY_MEMORY = `# Working Memory\n\n(empty - ESPET writes active task context and working notes here)\n`;

const DEFAULT_CONFIRM_ALL_PHRASE = "I confirm to delete all my long-term memories.";
const DEFAULT_CONFIRM_SELECTED_PHRASE = "I confirm to delete selected long-term memories.";

const CATEGORIES = [
  { value: "all", label: "All Categories" },
  { value: "fact", label: "Fact", color: "green" },
  { value: "preference", label: "Preference", color: "blue" },
  { value: "event", label: "Event", color: "cyan" },
  { value: "note", label: "Note" },
];

function categoryLabel(category: string): string {
  return CATEGORIES.find(({ value }) => value === category)?.label
    ?? (category === "action" ? "Action" : category === "daily_note" ? "Daily Note" : category);
}

function categoryColor(category: string) {
  if (category === "daily_note") return "gold";
  return category === "action" ? "purple" : CATEGORIES.find(({ value }) => value === category)?.color;
}

interface ItemDraft {
  id?: number;
  content: string;
  category: string;
}

export function MemoryView() {
  const { config, patchConfig, setDirty, toast, confirm, selectedDeviceId, dirty: storeDirty } = useApp();
  const { styles } = useLayout();
  const mobile = useIsMobile();
  const [managementOpen, setManagementOpen] = useState(false);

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

  const cleanUpMemories = async () => {
    const ok = await confirm({
      title: "Clean up long-term memory?",
      message: "This permanently removes old tool execution records from long-term memory.",
      okLabel: "Clean up",
      danger: true,
    });
    if (!ok) return;
    setOrganizing(true);
    try {
      const res = await client.autoOrganizeMemory(selectedDeviceId);
      const count = res.cleaned_actions;
      if (count > 0) setSelectedIds([]);
      toast(count ? `Removed ${count} old tool execution ${count === 1 ? "record" : "records"}.` : "Nothing to clean up.");
      void loadMemoryPage(page, pageSize);
      if (searchResults) void handleTestSearch();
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
          ? "ESPET can now delete long-term memories"
          : "Long-term memories are protected from ESPET deletion",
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

  const toggleSelectAllVisible = (checked: boolean) => {
    const pageIds = new Set(visibleIds);
    setSelectedIds((prev) => {
      const otherPages = prev.filter((id) => !pageIds.has(id));
      return checked ? otherPages.concat(visibleIds) : otherPages;
    });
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

  const cleanUp = (
    <Button icon={<Icon name="sparkles" size={15} />} loading={organizing} onClick={cleanUpMemories}>
      Clean up
    </Button>
  );
  const deletionPermission = (
    <div className="espet-assistant-memory-permission">
      <div className="espet-assistant-memory-label">
        <span id="allow-memory-deletion-label">Allow ESPET to delete memories</span>
        <AssistantHelp
          label="About memory deletion permissions"
          title="Off by default. When off, ESPET cannot delete long-term memories from Telegram or voice chats. You can still delete memories here."
        />
      </div>
      <Switch
        aria-labelledby="allow-memory-deletion-label"
        size="small"
        checked={allowAgentDelete}
        loading={togglingAgentDelete}
        onChange={toggleAgentDelete}
      />
    </div>
  );
  const deleteAll = (
    <Button
      danger
      size="small"
      disabled={loading || totalCount === 0}
      icon={<Icon name="trash" size={14} />}
      onClick={() => openBulkDeleteModal("all")}
    >
      {activeCategory === "all" ? "Delete all memories" : `Delete all in ${categoryLabel(activeCategory)}`}
    </Button>
  );

  return (
    <div className={styles.stack}>
      {/* ── Tier 1: On-Device Working Memory (MEMORY.md) ── */}
      <Card className="espet-assistant-card">
        <div className={`${styles.cardHead} espet-assistant-file-head`}>
          <div className="espet-assistant-file-title">
            <div className={styles.cardTitle}>
              <Icon name="sparkles" /> Working Memory (Device Scratchpad)
            </div>
            <Tooltip title="On-device working scratchpad (<2KB) for physical ESP32 flash sync. The agent uses this for active task context across reboots. User profile belongs in USER.md; long-term semantic memories are in SQLite-Vec RAG below.">
              <span style={{ display: "inline-flex", alignItems: "center", cursor: "pointer", marginLeft: 8 }}>
                <Icon name="info" size={15} style={{ color: "#a3a3a3" }} />
              </span>
            </Tooltip>
          </div>
          <div className="espet-assistant-file-meta">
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
              color: "#d4d4d4",
              wordBreak: "break-word",
              lineHeight: 1.5,
            }}
          >
            {draft.trim() ? (
              <MarkdownPreview>{draft}</MarkdownPreview>
            ) : (
              <span style={{ color: "#737373" }}>(empty working memory)</span>
            )}
          </div>
          <div className="espet-assistant-scratchpad-footer">
            <div className="espet-assistant-scratchpad-counts">
              <Tag color="default">{draft.split("\n").length} lines</Tag>
              <Tag color="default">{new TextEncoder().encode(draft).length} bytes</Tag>
            </div>
            <Tooltip title={mobile ? "Edit Working Memory" : null} trigger={["hover", "focus"]}>
              <Button
                className="espet-assistant-scratchpad-edit"
                aria-label="Edit Working Memory"
                icon={<Icon name="pencil" size={14} />}
                onClick={() => setMemoryModalOpen(true)}
              >
                {mobile ? "Edit" : "Edit Working Memory"}
              </Button>
            </Tooltip>
          </div>
        </div>

        <div style={{ marginTop: 12 }}>
          <div style={{ fontSize: 12, color: "#a3a3a3", marginBottom: 4 }}>
            Quick note
          </div>
          <div style={{ display: "flex", gap: 10 }}>
            <Input
              style={{ minWidth: 0 }}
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
        footer={(
          <div className="espet-assistant-action-group espet-assistant-memory-editor-actions">
            <Button danger onClick={clear} icon={<Icon name="trash" size={14} />}>
              Clear
            </Button>
            <Button onClick={() => apply(config.memory_md)} disabled={!dirty}>
              Revert
            </Button>
            <Button
              type="primary"
              disabled={!dirty}
              icon={<Icon name="save" size={14} />}
              onClick={async () => {
                await save();
                setMemoryModalOpen(false);
              }}
            >
              {mobile ? "Save" : "Save to Device"}
            </Button>
          </div>
        )}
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
      <Card className="espet-assistant-card">
        <div className={`${styles.cardHead} espet-assistant-memory-head`}>
          <div className={styles.cardTitle}>
            <Icon name="database" /> Long-Term Memory
            <AssistantHelp
              label="About long-term memory"
              title="ESPET can save memories as you chat and recall relevant ones in future replies. Memories are stored and searched by meaning using SQLite-Vec and BAAI/bge-small-en-v1.5."
            />
          </div>
          <div className="espet-assistant-action-group">
            {!mobile && cleanUp}
            <Button
              type="primary"
              icon={<Icon name="plus" size={15} />}
              onClick={openCreateModal}
            >
              Add memory
            </Button>
            {mobile && (
              <Button
                aria-label="Manage memories"
                aria-expanded={managementOpen}
                aria-controls="long-term-memory-management"
                icon={<Icon name="chevronDown" size={14} aria-hidden="true" style={{ transform: managementOpen ? "rotate(180deg)" : undefined }} />}
                iconPlacement="end"
                onClick={() => setManagementOpen((open) => !open)}
              >
                Manage
              </Button>
            )}
          </div>
        </div>

        {mobile && (
          <div
            role="region"
            aria-label="Manage memories"
            id="long-term-memory-management"
            className="espet-assistant-memory-management"
            hidden={!managementOpen}
          >
            {cleanUp}
            {deletionPermission}
            {deleteAll}
          </div>
        )}

        <div className="espet-assistant-memory-search">
          <div className="espet-assistant-memory-search-head">
            <div className="espet-assistant-memory-label">
              <label htmlFor="long-term-memory-search">
                Search memories
              </label>
              <AssistantHelp
                label="About memory search"
                title="Finds up to five memories by meaning for the selected device. The search uses a cosine distance threshold of 0.28 and reports retrieval time in milliseconds."
              />
            </div>
            {!mobile && deletionPermission}
          </div>
          <div className="espet-assistant-memory-search-controls">
            <Input
              id="long-term-memory-search"
              value={testQuery}
              placeholder="e.g. Coffee preferences"
              onChange={(e) => setTestQuery(e.target.value)}
              onPressEnter={handleTestSearch}
            />
            <Button
              className={mobile ? "espet-assistant-icon-action" : undefined}
              aria-label="Search"
              onClick={handleTestSearch}
              loading={searching}
              icon={<Icon name="search" size={15} />}
            >
              {!mobile && "Search"}
            </Button>
            {searchResults && (
              <Button className="espet-assistant-memory-clear" onClick={clearSearch}>
                Clear
              </Button>
            )}
          </div>

          {searchLatency !== null && searchResults && (
            <div style={{ marginTop: 10 }}>
              <div className={styles.meta} role="status" style={{ marginBottom: 8 }}>
                {searchResults.length} {searchResults.length === 1 ? "match" : "matches"} · {searchLatency} ms
              </div>
              <div style={{ display: "grid", gap: 6 }}>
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
                    <div style={{ minWidth: 0, overflowWrap: "anywhere" }}>
                      <Tag color={categoryColor(r.source_type)} style={{ marginRight: 6 }}>{categoryLabel(r.source_type)}</Tag>
                      <span style={{ color: "#f5f5f5" }}>{r.content}</span>
                    </div>
                    <div className="espet-mono" style={{ fontSize: 11, color: "#737373", whiteSpace: "nowrap" }}>
                      {Math.round(r.similarity * 100)}% match
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {mobile && <h3 className="espet-assistant-browse-heading">Browse memories</h3>}
        <div
          className="espet-assistant-memory-categories"
          aria-label="Memory categories"
          role="group"
          style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}
        >
          {CATEGORIES.map((c) => (
            <Button
              key={c.value}
              size="small"
              type={activeCategory === c.value ? "primary" : "default"}
              aria-pressed={activeCategory === c.value}
              onClick={() => setActiveCategory(c.value)}
            >
              {c.label}
            </Button>
          ))}
        </div>

        <div
          style={{
            padding: "8px 0",
            marginBottom: 8,
            borderTop: "1px solid rgba(255, 255, 255, 0.09)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
            flexWrap: "wrap",
          }}
        >
          <Checkbox
            title="Select all memories on this page"
            checked={allVisibleSelected}
            indeterminate={someVisibleSelected}
            disabled={loading || memories.length === 0}
            onChange={(e) => toggleSelectAllVisible(e.target.checked)}
          >
            <span style={{ fontSize: 13, color: "#d4d4d4" }}>Select All</span>
          </Checkbox>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            {selectedIds.length > 0 && (
              <Button
                danger
                size="small"
                disabled={loading}
                icon={<Icon name="trash" size={14} />}
                onClick={() => openBulkDeleteModal("selected")}
              >
                Delete ({selectedIds.length})
              </Button>
            )}
            {!mobile && deleteAll}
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
                  aria-label={`Select memory ${m.id}`}
                  disabled={loading}
                  checked={selectedIds.includes(m.id)}
                  onChange={() => toggleSelectId(m.id)}
                />
                <div className={styles.grow}>
                  <div className={styles.name} title={m.content}>
                    {m.content}
                  </div>
                  <div className={styles.meta} style={{ display: "flex", alignItems: "center", gap: "2px 6px", flexWrap: "wrap" }}>
                    <Tag color={categoryColor(m.source_type)} style={{ margin: 0 }}>{categoryLabel(m.source_type)}</Tag>
                    {m.created_at && <time dateTime={m.created_at}>{formatKLDateTime(m.created_at)}</time>}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  <Button
                    type="text"
                    size="small"
                    aria-label={`Edit memory ${m.id}`}
                    icon={<Icon name="pencil" size={15} />}
                    onClick={() => openEditModal(m)}
                  />
                  <Button
                    type="text"
                    danger
                    size="small"
                    aria-label={`Delete memory ${m.id}`}
                    icon={<Icon name="trash" size={15} />}
                    onClick={() => deleteItem(m)}
                  />
                </div>
              </div>
            ))
          ) : (
            <div className={styles.empty}>
              {activeCategory === "all" ? "No long-term memories yet." : "No memories in this category."}
            </div>
          )}
        </div>

        {totalCount > 0 && (
          <div className="espet-pagination espet-assistant-memory-pagination">
            <Pagination
              current={page}
              pageSize={pageSize}
              total={totalCount}
              size={mobile ? "small" : undefined}
              simple={mobile ? { readOnly: true } : undefined}
              // Portal to body so the next glass card can't cover the menu.
              showSizeChanger={{ getPopupContainer: () => document.body }}
              pageSizeOptions={[10, 25, 50, 100]}
              showTotal={(total, [start, end]) => mobile ? (
                <span aria-label={`${start}–${end} of ${total} records`}>{start}–{end} / {total}</span>
              ) : `${start}–${end} of ${total} records`}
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
                ...(itemDraft.category === "daily_note" ? [{ value: "daily_note", label: "Daily Note (archived from device)" }] : []),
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
              : `Delete all in ${categoryLabel(activeCategory)}`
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
                ? `This will permanently delete ${totalCount} long-term memories${activeCategory !== "all" ? ` in ${categoryLabel(activeCategory)}` : ""}. Working memory is preserved.`
                : `This will permanently delete ${selectedIds.length} selected long-term memories. Working memory is preserved.`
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
