import { Button } from "antd";
import { useEffect, useRef, useState } from "react";
import { client, type RegistryPage, type RegistryServer } from "../api";
import { Badge, Card, useLayout } from "../ui";

const AVAILABILITY: Record<RegistryServer["availability"], string> = {
  remote: "Remote",
  local: "Local Package",
  setup: "Setup Required",
  unsupported: "Unsupported Transport",
};

export function RegistryExplore({
  search, installed, disabled, onAdd,
}: {
  search: string;
  installed: Set<string>;
  disabled: boolean;
  onAdd: (server: RegistryServer) => void;
}) {
  const { styles, cx } = useLayout();
  const [page, setPage] = useState<RegistryPage>();
  const [loading, setLoading] = useState(true);
  const [failure, setFailure] = useState<{ message: string; cursor?: string }>();
  const request = useRef<AbortController | null>(null);
  const term = search.trim();
  const shortSearch = term.length > 0 && [...term].length < 3;

  async function load(query: string, cursor?: string) {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setFailure(undefined);
    setLoading(true);
    try {
      const next = await client.registry(query, cursor, controller.signal);
      if (controller.signal.aborted) return;
      setPage((previous) => {
        if (!cursor || !previous) return next;
        const known = new Set(previous.servers.map((server) => server.name));
        return { ...next, stale: previous.stale || next.stale, servers: [
          ...previous.servers, ...next.servers.filter((server) => !known.has(server.name)),
        ] };
      });
    } catch (error) {
      if (!controller.signal.aborted) setFailure({ message: (error as Error).message, cursor });
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  useEffect(() => {
    setPage(undefined);
    setFailure(undefined);
    if (shortSearch) {
      setLoading(false);
      return;
    }
    setLoading(true);
    const timer = window.setTimeout(() => void load(term), term ? 250 : 0);
    return () => {
      window.clearTimeout(timer);
      request.current?.abort();
    };
  }, [term, shortSearch]);

  return (
    <section className={styles.stack} aria-label="MCP Registry results">
      <span className="espet-marketplace-source">
        <a href="https://registry.modelcontextprotocol.io/" target="_blank" rel="noreferrer">Official MCP Registry</a>
      </span>
      {shortSearch && <Card role="status">Enter at least 3 characters to search the registry.</Card>}
      {!shortSearch && page?.stale && <div role="status">Showing cached registry results.</div>}
      {!shortSearch && !!page?.servers.length && (
        <div className={cx(styles.grid, styles.cols2)}>
          {page.servers.map((server) => (
            <Card key={server.name} className="espet-marketplace-card espet-registry-card">
              <div className="espet-registry-identity">
                <div className="espet-registry-mark" aria-hidden="true">
                  {server.title.trim().slice(0, 1).toUpperCase() || "M"}
                </div>
                <div className="espet-registry-names">
                  <strong title={server.title}>{server.title}</strong>
                  <div className="espet-mono" title={server.name}>{server.name}</div>
                </div>
              </div>
              {server.description && <p className="espet-registry-description">{server.description}</p>}
              <div className="espet-marketplace-actions">
                <Badge tone={installed.has(server.name) ? "success" : "default"}>
                  {installed.has(server.name) ? "Installed" : AVAILABILITY[server.availability]}
                </Badge>
                {server.details_url && (
                  <Button href={server.details_url} target="_blank" rel="noreferrer" type="text">
                    Details
                  </Button>
                )}
                {server.endpoints.length > 0 && !installed.has(server.name) && (
                  <Button type="primary" disabled={disabled} onClick={() => onAdd(server)}
                          aria-label={`Add ${server.title}`}>
                    Add
                  </Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
      {!shortSearch && failure && (
        <Card role="alert">
          <p>{failure.message}</p>
          <Button onClick={() => void load(term, failure.cursor)}>Retry</Button>
        </Card>
      )}
      {!shortSearch && !page && loading && <Card role="status">Loading MCP directory…</Card>}
      {!shortSearch && page && !page.servers.length && !loading && !failure && (
        <Card>{page.next_cursor ? "No entries on this page." : "No registry services match your search."}</Card>
      )}
      {!shortSearch && page?.next_cursor && !failure && (
        <div className="espet-registry-more">
          <Button loading={loading} onClick={() => void load(term, page.next_cursor ?? undefined)}>
            Load more
          </Button>
        </div>
      )}
    </section>
  );
}
