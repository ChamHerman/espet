/* App shell: provider stack (lobe/antd theme → antd App context → store),
   hash router with an unsaved-changes guard, glass nav, page header, and the
   Suspense-lazy view outlet. Views are code-split so editor/chart chunks load
   only when opened. */

import { App as AntdApp, Button, Card as AntdCard, Flex, Spin } from "antd";
import { createStyles } from "antd-style";
import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from "react";
import { GradientBackground } from "./components/GradientBackground";
import { GlassNav } from "./components/GlassNav";
import { parseRoute, viewMeta } from "./routes";
import { StoreProvider, useApp } from "./store";
import { AppProviders } from "./theme";
import { useIsMobile } from "./ui";

const views: Record<string, React.ComponentType<{ section?: string }>> = {
  overview: lazy(() => import("./views/Home").then((m) => ({ default: m.HomeView }))),
  cloud: lazy(() => import("./views/Cloud").then((m) => ({ default: m.CloudView }))),
  chat: lazy(() => import("./views/Chat").then((m) => ({ default: m.ChatView }))),
  camera: lazy(() => import("./views/Camera").then((m) => ({ default: m.CameraView }))),
  assistant: lazy(() => import("./views/AssistantPage").then((m) => ({ default: m.AssistantPage }))),
  system: lazy(() => import("./views/SystemPage").then((m) => ({ default: m.SystemPage }))),
};

const useS = createStyles(({ css }) => ({
  shell: css`
    position: relative;
    z-index: 1;
    min-height: 100dvh;
    display: flex;
    flex-direction: column;
  `,
  desktopChatShell: css`
    height: 100dvh;
    overflow: clip;
  `,
  mobileChatShell: css`
    position: fixed;
    inset-inline: 0;
    top: var(--chat-viewport-top, 0px);
    height: var(--chat-viewport-height, 100dvh);
    min-height: 0;
    overflow: clip;
    gap: 6px;
    padding:
      max(6px, env(safe-area-inset-top, 0px))
      max(10px, env(safe-area-inset-right, 0px))
      max(6px, calc(88px + env(safe-area-inset-bottom, 0px) - var(--chat-covered-bottom, 0px)))
      max(10px, env(safe-area-inset-left, 0px));
    container: mobile-chat / size;
  `,
  content: css`
    flex: 1 1 auto;
    width: 100%;
    max-width: 1080px;
    margin: 0 auto;
    padding: 22px 22px 90px;
  `,
  mobileAssistantContent: css`
    @media (max-width: 819px) {
      && {
        padding-inline: 30px;
      }
    }
  `,
  chatContent: css`
    flex: 1 1 0;
    min-height: 0;
    min-width: 0;
    display: flex;
    flex-direction: column;
    padding: 0 22px 10px;
    @media (max-width: 819px) {
      padding: 0;
    }
  `,
  head: css`
    margin-bottom: 18px;
    h1 {
      margin: 0;
      font-size: 1.35rem;
      font-weight: 700;
      letter-spacing: -0.2px;
    }
    p {
      margin: 4px 0 0;
      color: #a3a3a3;
      font-size: 0.9rem;
      max-width: 720px;
    }
  `,
  footer: css`
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 12px;
    padding: 26px 22px 30px;
    font-size: 12px;
    letter-spacing: 0.5px;
    background: none;
    border: none;
  `,
  footBrand: css`
    color: #a3a3a3;
    font-weight: 600;
  `,
  footSep: css`
    color: #3f3f46;
  `,
}));

function readRoute(): { view: string; section?: string } {
  return parseRoute(location.hash.replace(/^#/, "") || "overview");
}

function SignOutForm() {
  return (
    <form action="/logout" method="post">
      <Button type="text" size="small" htmlType="submit">Sign out</Button>
    </form>
  );
}

function Shell() {
  const { styles, cx } = useS();
  const { anyDirty, clearAllDirty, confirm } = useApp();
  const [route, setRoute] = useState(readRoute);
  const dirtyRef = useRef(anyDirty);
  dirtyRef.current = anyDirty;

  // initial + manual hash edits
  useEffect(() => {
    if (!location.hash) location.replace("#overview");
    const on = () => setRoute(readRoute());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  const navigate = (next: string) => {
    const target = parseRoute(next);
    if (target.view === route.view && target.section === route.section) return;
    if (dirtyRef.current) {
      confirm({
        title: "Unsaved changes",
        message: "You have unsaved edits on this page. Leave anyway?",
        okLabel: "Discard & leave",
        danger: true,
      }).then((ok) => {
        if (ok) {
          clearAllDirty();
          location.hash = next;
        }
      });
    } else {
      location.hash = next;
    }
  };

  const meta = viewMeta(route.view);
  const mobile = useIsMobile();
  const mobileCloud = mobile && route.view === "cloud";
  const chat = route.view === "chat";
  const mobileChat = mobile && chat;
  const shellRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const shell = shellRef.current;
    const viewport = window.visualViewport;
    if (!mobile || !shell) return;
    let width = window.innerWidth;
    let restingHeight = window.innerHeight;

    let frame = 0;
    const syncViewport = () => {
      frame = 0;
      if (viewport && viewport.scale !== 1) return;
      const height = window.innerHeight;
      // In resizing WebViews, keep the last unoccluded layout height while typing.
      // A width change starts a new baseline (rotation or split-screen).
      if (window.innerWidth !== width || !document.activeElement?.matches("input, textarea, [contenteditable=true]")) {
        restingHeight = height;
      }
      width = window.innerWidth;
      const dockOffset = Math.max(0, restingHeight - height);
      shell.style.setProperty("--dock-layout-loss", `${dockOffset}px`);
      if (mobileChat) {
        const top = Math.max(0, viewport?.offsetTop ?? 0);
        const visible = viewport?.height ?? height;
        shell.style.setProperty("--chat-viewport-height", `${visible}px`);
        shell.style.setProperty("--chat-viewport-top", `${top}px`);
        shell.style.setProperty("--chat-covered-bottom", `${Math.max(0, height + dockOffset - visible - top)}px`);
      }
    };
    const scheduleSync = () => {
      if (!frame) frame = requestAnimationFrame(syncViewport);
    };

    syncViewport();
    window.addEventListener("resize", scheduleSync);
    viewport?.addEventListener("resize", scheduleSync);
    viewport?.addEventListener("scroll", scheduleSync);
    return () => {
      window.removeEventListener("resize", scheduleSync);
      viewport?.removeEventListener("resize", scheduleSync);
      viewport?.removeEventListener("scroll", scheduleSync);
      shell.style.removeProperty("--dock-layout-loss");
      shell.style.removeProperty("--chat-covered-bottom");
      cancelAnimationFrame(frame);
      shell.style.removeProperty("--chat-viewport-height");
      shell.style.removeProperty("--chat-viewport-top");
    };
  }, [mobile, mobileChat]);

  const View = views[route.view] ?? views.overview;

  return (
    <div className={cx(styles.shell, chat && (mobile ? styles.mobileChatShell : styles.desktopChatShell))} ref={shellRef}>
      <GradientBackground />
      <GlassNav current={route.view} onNavigate={navigate} mobileAction={mobile ? <SignOutForm /> : undefined} />
      <main
        className={cx(styles.content, chat && styles.chatContent, route.view === "assistant" && styles.mobileAssistantContent)}
        id="view-root"
        style={mobile && !mobileChat ? { paddingBottom: "calc(96px + env(safe-area-inset-bottom, 0px))" } : undefined}
      >
        {!chat && (
          <header className={styles.head}>
            <h1>{meta.title}</h1>
            {!mobileCloud && <p>{meta.subtitle}</p>}
          </header>
        )}
        <Suspense
          fallback={
            <AntdCard style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.1)" }}>
              <Flex justify="center" style={{ padding: 48 }}>
                <Spin tip="Loading…" size="large" />
              </Flex>
            </AntdCard>
          }
        >
          <View section={route.section} />
        </Suspense>
      </main>
      {!mobile && !chat && (
        <footer className={styles.footer}>
          <span className={styles.footBrand}>ESPET Control Center</span>
          <span className={styles.footSep}>·</span>
          <SignOutForm />
        </footer>
      )}
    </div>
  );
}

export function App() {
  return (
    <AppProviders>
      <AntdApp>
        <StoreProvider>
          <Shell />
        </StoreProvider>
      </AntdApp>
    </AppProviders>
  );
}
