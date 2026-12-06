/* Tools — MCP tools discovered from the backend's connected servers.
   client-side search + category filter, schema viewer modal. */

import { Input, Modal, Pagination, Segmented, Switch } from "antd";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { client } from "../api";
import { Icon, type IconName } from "../components/Icon";
import { useApp } from "../store";
import { Badge, Card, useIsMobile } from "../ui";
import type { McpTool } from "../types";

type Cat = "custom" | "github" | "lucid" | "all" | "gmail" | "calendar" | "docs" | "drive" | "system";

function toolCategory(name: string): Exclude<Cat, "all"> {
  if (name.startsWith("custom-")) return "custom";
  if (name.startsWith("github__")) return "github";
  if (name.startsWith("lucid__")) return "lucid";
  if (/gmail|thread|draft|message|label/.test(name)) return "gmail";
  if (/event|calendar|time/.test(name)) return "calendar";
  if (/doc|document/.test(name)) return "docs";
  if (/file|drive/.test(name)) return "drive";
  return "system";
}

const CAT_ICON: Record<Exclude<Cat, "all">, IconName> = {
  custom: "box",
  github: "box",
  lucid: "book",
  gmail: "send",
  calendar: "calendar",
  docs: "book",
  drive: "database",
  system: "cpu",
};

type ToolDetailView = "description" | "schema";

function ToolCard({ tool, onOpen }: { tool: McpTool; onOpen: (view: ToolDetailView) => void }) {
  const category = toolCategory(tool.name);
  const description = tool.description || "No description provided.";
  const previewRef = useRef<HTMLParagraphElement>(null);
  const [overflow, setOverflow] = useState(false);

  useLayoutEffect(() => {
    const preview = previewRef.current!;
    // CSS clamps on first paint; measuring only controls the Read more action.
    const measure = () => setOverflow(preview.scrollHeight > preview.clientHeight);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(preview);
    document.fonts.addEventListener("loadingdone", measure);
    return () => {
      observer.disconnect();
      document.fonts.removeEventListener("loadingdone", measure);
    };
  }, [description]);

  return (
    <article className="espet-tool-card espet-glass-hover">
      <div className="espet-tool-card-heading">
        <span className="espet-tool-card-name espet-mono" title={tool.name}>{tool.name}</span>
        <Badge className="espet-tool-provider" title={tool.server_label ?? category}>
          <Icon name={CAT_ICON[category]} size={13} />
          <span>{tool.server_label ?? category}</span>
        </Badge>
      </div>
      <p ref={previewRef} className="espet-tool-description">{description}</p>
      <div className="espet-tool-card-actions">
        {overflow && (
          <button type="button" className="espet-mini-btn" onClick={() => onOpen("description")}>
            Read more
          </button>
        )}
        <button type="button" className="espet-mini-btn" onClick={() => onOpen("schema")}>
          <Icon name="info" size={14} /> Schema
        </button>
      </div>
    </article>
  );
}

export function ToolsView({ catalogVersion }: { catalogVersion: number }) {
  const { toast } = useApp();
  const mobile = useIsMobile();
  const [wrapSchema, setWrapSchema] = useState(true);
  const [tools, setTools] = useState<McpTool[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [cat, setCat] = useState<Cat>("all");
  // Client-side pagination over the filtered catalog
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(24);
  const [detail, setDetail] = useState<{
    tool: McpTool;
    view: ToolDetailView;
  } | null>(null);

  useEffect(() => {
    let alive = true;
    client
      .tools()
      .then((d) => alive && setTools(d.tools || []))
      .catch((e) => alive && toast((e as Error).message, "error"))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalogVersion]);

  const filtered = (tools || []).filter((t) => {
    const s = q.toLowerCase();
    const matchSearch =
      !s ||
      t.name.toLowerCase().includes(s) ||
      t.server_label?.toLowerCase().includes(s) ||
      (t.description || "").toLowerCase().includes(s);
    const matchCat = cat === "all" || toolCategory(t.name) === cat;
    return matchSearch && matchCat;
  });

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize);

  // Clamp the page after the result set shrinks (search/category/page-size change)
  // so a slice past the end cannot render an empty grid.
  useEffect(() => {
    const lastPage = Math.max(1, Math.ceil(filtered.length / pageSize));
    setPage((current) => Math.min(current, lastPage));
  }, [filtered.length, pageSize]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <Card>
        <div
          style={{
            display: "flex",
            gap: 14,
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: 16,
          }}
        >
          <Input.Search
            allowClear
            placeholder="Search tools…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            style={{ maxWidth: 320 }}
          />
          <div className="espet-tool-categories">
          <Segmented
            value={cat}
            onChange={(v) => setCat(v as Cat)}
            options={[
              { label: "All", value: "all" },
              { label: "Gmail", value: "gmail" },
              { label: "Calendar", value: "calendar" },
              { label: "Docs", value: "docs" },
              { label: "Drive", value: "drive" },
              { label: "System", value: "system" },
              { label: "GitHub", value: "github" },
              { label: "Lucidchart", value: "lucid" },
              { label: "Custom", value: "custom" },
            ]}
          />
          </div>
        </div>

        {loading ? (
          <div style={{ color: "#737373", padding: 40, textAlign: "center" }}>
            Loading tools…
          </div>
        ) : filtered.length ? (
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill,minmax(min(280px,100%),1fr))",
              gap: 12,
            }}
          >
            {paged.map((tool) => (
              <ToolCard key={tool.name} tool={tool} onOpen={(view) => setDetail({ tool, view })} />
            ))}
          </div>
        ) : (
          <div style={{ color: "#737373", padding: 40, textAlign: "center" }}>
            No tools match your search.
          </div>
        )}

        {filtered.length > pageSize && (
          <div className={`espet-pagination${mobile ? " espet-tool-pagination" : ""}`}>
            <Pagination
              current={page}
              pageSize={pageSize}
              total={filtered.length}
              size={mobile ? "small" : undefined}
              simple={mobile ? { readOnly: true } : undefined}
              showSizeChanger={{ getPopupContainer: () => document.body }}
              pageSizeOptions={[12, 24, 48, 96]}
              showTotal={(total, [start, end]) => mobile ? (
                <span aria-label={`${start}–${end} of ${total} tools`}>{start}–{end} / {total}</span>
              ) : `${start}–${end} of ${total} tools`}
              // Page and page-size changes arrive through the same callback;
              // a size change restarts at page 1.
              onChange={(nextPage, nextSize) => {
                setPageSize(nextSize);
                setPage(nextSize !== pageSize ? 1 : nextPage);
              }}
            />
          </div>
        )}
      </Card>

      <Modal
        title={<span className="espet-mono espet-tool-detail-title">{detail?.tool.name}</span>}
        open={!!detail}
        footer={null}
        onCancel={() => setDetail(null)}
        width={640}
      >
        {detail?.view === "description" ? (
          <p className="espet-tool-full-description">{detail.tool.description}</p>
        ) : (
          <>
          {mobile && detail && (
            <label className="espet-tool-schema-control">
              Wrap lines
              <Switch size="small" checked={wrapSchema} onChange={setWrapSchema} aria-label="Wrap lines" />
            </label>
          )}
          <pre
            className={`espet-mono${mobile && wrapSchema ? " espet-tool-schema-wrap" : ""}`}
            style={{
              margin: 0,
              padding: 14,
              borderRadius: 12,
              background: "rgba(8,8,9,0.6)",
              border: "1px solid rgba(255,255,255,0.07)",
              maxHeight: "60vh",
              overflow: "auto",
              fontSize: 12.5,
              color: "#d4d4d4",
            }}
          >
            {JSON.stringify(detail?.tool.input_schema || {}, null, 2)}
          </pre>
          </>
        )}
      </Modal>
    </div>
  );
}
