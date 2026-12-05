import { Alert, Button, Form, Input, Modal, Pagination, Segmented, Select } from "antd";
import { useEffect, useState } from "react";
import { client, type IntegrationId, type IntegrationStatus, type RegistryServer } from "../api";
import { useApp } from "../store";
import { Badge, Card, useLayout } from "../ui";
import { RegistryExplore } from "./RegistryExplore";

type CustomConnection = { name: string; endpoint: string; token?: string };
type Tab = "browse" | "installed";

const FEATURED_DESCRIPTION: Partial<Record<IntegrationId, string>> = {
  github: "Read and update repositories, issues, and pull requests.",
  lucid: "Search, create, and edit diagrams in your Lucid workspace.",
};

export function IntegrationsView({ onChange }: { onChange: () => void }) {
  const { toast } = useApp();
  const { styles, cx } = useLayout();
  const [providers, setProviders] = useState<IntegrationStatus[]>();
  const [tab, setTab] = useState<Tab>("browse");
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState<IntegrationId | "add">();
  const [authorizingLucid, setAuthorizingLucid] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [githubOpen, setGithubOpen] = useState(false);
  const [token, setToken] = useState("");
  const [exploreOpen, setExploreOpen] = useState(false);
  const [registrySearch, setRegistrySearch] = useState("");
  const [customOpen, setCustomOpen] = useState(false);
  const [customError, setCustomError] = useState("");
  const [registrySelection, setRegistrySelection] = useState<RegistryServer>();
  const [customForm] = Form.useForm<CustomConnection>();
  const [disconnect, setDisconnect] = useState<IntegrationStatus>();
  // Client-side pagination over the filtered provider list
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(6);

  function load() {
    setLoadError("");
    return client.integrations()
      .then(({ integrations }) => setProviders(integrations))
      .catch((error: Error) => setLoadError(error.message));
  }

  useEffect(() => {
    void load();
    const url = new URL(window.location.href);
    const lucid = url.searchParams.get("lucid_mcp");
    if (lucid) {
      url.searchParams.delete("lucid_mcp");
      window.history.replaceState(null, "", url);
      if (lucid === "connected") setTab("installed");
      toast(lucid === "connected" ? "Lucidchart connected" : "Lucidchart authorization failed",
        lucid === "connected" ? "success" : "error");
    }
  }, []);

  async function update(
    id: IntegrationId | "add",
    request: () => Promise<{ integrations: IntegrationStatus[] }>,
    onError?: (message: string) => void,
  ) {
    setBusy(id);
    try {
      const response = await request();
      setProviders(response.integrations);
      onChange();
      return true;
    } catch (error) {
      const message = (error as Error).message;
      if (onError) onError(message);
      else toast(message, "error");
      await load();
      onChange();
      return false;
    } finally {
      setBusy(undefined);
    }
  }

  async function authorizeLucid() {
    setBusy("lucid");
    setAuthorizingLucid(true);
    try {
      const { url } = await client.authorizeLucid();
      window.location.assign(url);
    } catch (error) {
      toast((error as Error).message, "error");
      setBusy(undefined);
      setAuthorizingLucid(false);
    }
  }

  function closeGitHub() {
    setGithubOpen(false);
    setToken("");
  }

  function openCustom(server?: RegistryServer) {
    setRegistrySelection(server);
    setCustomError("");
    customForm.resetFields();
    if (server) {
      setExploreOpen(false);
      customForm.setFieldsValue({ name: server.title, endpoint: server.endpoints[0] });
    }
    setCustomOpen(true);
  }

  function closeCustom() {
    setCustomOpen(false);
    setRegistrySelection(undefined);
    setCustomError("");
    customForm.resetFields();
  }

  function showInstalled() {
    setTab("installed");
    setSearch("");
  }

  async function addCustom(values: CustomConnection) {
    setCustomError("");
    const connected = await update("add", () => client.connectCustomMcp({
      name: values.name.trim(),
      endpoint: values.endpoint.trim(),
      token: values.token?.trim() ?? "",
      registry_name: registrySelection?.name,
    }), setCustomError);
    if (connected) {
      closeCustom();
      showInstalled();
    }
  }

  const term = search.trim().toLowerCase();
  const matching = providers?.filter((provider) => {
    const visible = tab === "browse" ? provider.kind === "featured"
      : provider.kind === "custom" || provider.connected || !!provider.error;
    const searchable = [provider.name, provider.host, FEATURED_DESCRIPTION[provider.id]].join(" ").toLowerCase();
    return visible && searchable.includes(term);
  });
  const paged = matching?.slice((page - 1) * pageSize, page * pageSize);

  // Clamp the page after the result set shrinks (search/filter/page-size change)
  // so a slice past the end cannot render an empty grid.
  useEffect(() => {
    const lastPage = Math.max(1, Math.ceil((matching?.length || 0) / pageSize));
    setPage((current) => Math.min(current, lastPage));
  }, [matching?.length, pageSize]);

  return (
    <div className={styles.stack}>
      <div className="espet-marketplace-toolbar">
        <Segmented<Tab>
          aria-label="MCP Marketplace"
          value={tab}
          onChange={(value) => { setTab(value); setSearch(""); }}
          options={[{ label: "Browse", value: "browse" }, { label: "Installed", value: "installed" }]}
        />
        <Input
          allowClear
          aria-label="Search MCP services"
          placeholder="Search MCP services…"
          className="espet-marketplace-search"
          value={search}
          maxLength={100}
          onChange={(event) => setSearch(event.target.value)}
        />
        <div className="espet-marketplace-toolbar-actions">
          <Button type="primary" disabled={!!busy} onClick={() => openCustom()}>
            Add custom MCP
          </Button>
          <Button disabled={!!busy} onClick={() => setExploreOpen(true)}>Explore</Button>
        </div>
      </div>
      {tab === "browse" && matching?.length ? <h3 className="espet-marketplace-heading">Featured</h3> : null}
      {loadError ? (
        <Card role="alert">
          <p>{loadError}</p>
          <Button onClick={() => void load()}>Retry</Button>
        </Card>
      ) : !matching ? <Card role="status">Loading MCP services…</Card>
        : matching.length ? (
          <>
          <div className={cx(styles.grid, styles.cols2)}>
            {paged?.map((provider) => (
              <Card key={provider.id} className="espet-marketplace-card">
                <div className={styles.cardHead}>
                  <div className={styles.cardTitle}>{provider.name}</div>
                  <Badge tone={provider.connected ? "success" : provider.error ? "warning" : "default"}>
                    {provider.connected ? "Connected" : provider.error ? "Needs Attention" : "Not Connected"}
                  </Badge>
                </div>
                <p className={styles.cardSub}>
                  {provider.kind === "custom" ? provider.host : FEATURED_DESCRIPTION[provider.id]}
                </p>
                {provider.connected && (
                  <p>{provider.tool_count} available {provider.tool_count === 1 ? "tool" : "tools"}</p>
                )}
                {provider.error && <p role="status">{provider.error}</p>}
                <div className="espet-marketplace-actions">
                  {tab === "browse" && provider.connected ? (
                    <Button onClick={showInstalled}>View installed</Button>
                  ) : provider.kind === "featured" && !provider.connected && (
                    <Button
                      type="primary"
                      disabled={!!busy}
                      loading={provider.id === "lucid" && authorizingLucid}
                      onClick={() => provider.id === "github" ? setGithubOpen(true) : void authorizeLucid()}
                    >
                      {provider.error ? "Reconnect" : "Add"}
                    </Button>
                  )}
                  {tab === "installed" && (
                    <>
                      <Button
                        disabled={!!busy}
                        onClick={() => void update(provider.id, () => client.refreshIntegration(provider.id))}
                      >
                        Refresh Tools
                      </Button>
                      <Button disabled={!!busy} onClick={() => setDisconnect(provider)}>
                        Disconnect
                      </Button>
                    </>
                  )}
                </div>
              </Card>
            ))}
          </div>
          {matching.length > pageSize && (
            <div className="espet-pagination">
              <Pagination
                current={page}
                pageSize={pageSize}
                total={matching.length}
                showSizeChanger={{ getPopupContainer: () => document.body }}
                pageSizeOptions={[6, 12, 24]}
                showTotal={(total, range) => `${range[0]}–${range[1]} of ${total} services`}
                onChange={(nextPage, nextSize) => {
                  setPageSize(nextSize);
                  setPage(nextSize !== pageSize ? 1 : nextPage);
                }}
              />
            </div>
          )}
          </>
        ) : tab === "installed" ? (
          <Card>
            {term ? "No MCP services match your search."
              : "No MCP services connected. Browse the catalog or add a custom MCP."}
          </Card>
        ) : null}
      <Modal
        title="Explore MCP Registry"
        open={exploreOpen}
        onCancel={() => setExploreOpen(false)}
        footer={null}
        width={860}
        destroyOnHidden
      >
        <div className="espet-registry-modal">
          <Input
            allowClear
            aria-label="Search MCP Registry"
            placeholder="Search MCP Registry…"
            value={registrySearch}
            maxLength={100}
            onChange={(event) => setRegistrySearch(event.target.value)}
          />
          <div className="espet-registry-modal-results">
            <RegistryExplore
              search={registrySearch}
              disabled={!!busy}
              installed={new Set(providers?.flatMap((provider) => provider.registry_name ? [provider.registry_name] : []))}
              onAdd={openCustom}
            />
          </div>
        </div>
      </Modal>
      <Modal
        title="Connect GitHub"
        open={githubOpen}
        onCancel={closeGitHub}
        closable={!busy}
        cancelButtonProps={{ disabled: !!busy }}
        confirmLoading={busy === "github"}
        okText="Connect"
        okButtonProps={{ disabled: !token.trim() }}
        onOk={async () => {
          if (await update("github", () => client.connectGithub(token.trim()))) {
            closeGitHub();
            showInstalled();
          }
        }}
      >
        <label htmlFor="github-pat">Personal access token</label>
        <Input.Password
          id="github-pat"
          autoComplete="off"
          value={token}
          disabled={!!busy}
          onChange={(event) => setToken(event.target.value)}
        />
        <p>Give the token access to the repositories and actions you want ESPET to use.</p>
      </Modal>
      <Modal
        title={registrySelection ? `Add ${registrySelection.title}` : "Add custom MCP"}
        open={customOpen}
        forceRender
        onCancel={() => {
          if (registrySelection) setExploreOpen(true);
          closeCustom();
        }}
        closable={busy !== "add"}
        mask={{ closable: busy !== "add" }}
        keyboard={busy !== "add"}
        cancelButtonProps={{ disabled: busy === "add" }}
        confirmLoading={busy === "add"}
        okText="Add server"
        onOk={() => customForm.submit()}
      >
        <Form form={customForm} layout="vertical" onFinish={addCustom} disabled={busy === "add"}>
          <Form.Item name="name" label="Service name" rules={[{ required: true, whitespace: true }]}>
            <Input maxLength={80} placeholder="Team knowledge base" />
          </Form.Item>
          <Form.Item
            name="endpoint"
            label="MCP endpoint"
            extra={registrySelection?.details_url ? (
              <a href={registrySelection.details_url} target="_blank" rel="noreferrer">Provider connection and authentication details</a>
            ) : "Use a public HTTPS Streamable HTTP endpoint."}
            rules={[{ required: true, whitespace: true }]}
          >
            {registrySelection ? (
              <Select options={registrySelection.endpoints.map((endpoint) => ({ label: endpoint, value: endpoint }))} />
            ) : <Input type="url" maxLength={2048} placeholder="https://example.com/mcp" />}
          </Form.Item>
          <Form.Item name="token" label="Bearer token (optional)">
            <Input.Password maxLength={4096} autoComplete="off" />
          </Form.Item>
          <p className={styles.sectionNote}>
            ESPET can use all tools the server returns, with the permissions granted by this connection.
          </p>
          {customError && <Alert type="error" title={customError} />}
        </Form>
      </Modal>
      <Modal
        title={disconnect ? "Disconnect " + disconnect.name : ""}
        open={!!disconnect}
        onCancel={() => setDisconnect(undefined)}
        closable={!busy}
        cancelButtonProps={{ disabled: !!busy }}
        confirmLoading={!!busy}
        okText="Disconnect"
        onOk={async () => {
          if (disconnect && await update(disconnect.id, () => client.disconnectIntegration(disconnect.id))) {
            setDisconnect(undefined);
          }
        }}
      >
        <p>ESPET will remove the saved credentials and lose access to this service’s tools.</p>
      </Modal>
    </div>
  );
}
