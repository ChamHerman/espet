# ESPET Dashboard — Design System (DESIGN.MD)

**The single source of truth for the frontend's visual language.** Every UI
change to `espet-backend/src/` must follow these tokens — and **must update this
file in the same change** when a token, pattern, or component rule evolves
(mandated in AGENTS.md).

Implementation lives in: `src/global.css` (canvas, orbs, buttons, utilities),
`src/theme.tsx` (antd tokens + `ESPET_COLORS`), `src/ui.tsx` (glass primitives,
badges, layout), `src/components/` (GlassNav, SectionRail, StatusChips,
MarkdownField/SourceField), `static/index.html` (boot splash, favicon, fonts),
`static/cloud.html` (Cloud Gateway), `static/stt.html` (Mic & STT Tester),
`docs/ble_prov.html` (BLE Wi-Fi Provisioning, mirrored to `static/ble_prov.html`).
Built by `npm run build:app` → `static/vendor/app/` (cache-bust `?v=<hash>`
stamped automatically by the build — never bump it by hand).

---

## 1. Design language

- **Monochrome canvas**: black + white for every surface, tone, chart and
  accent — brightness, never hue. Exactly TWO chromatic exceptions:
  the **dim light-blue accent family** (primary buttons, checked toggles,
  selected segments/radio buttons, text selection) and **semantic status
  colors** (dimmed mint / red / yellow — see §2).
- Dark-first glassmorphism, density ~7/10: translucent white-on-black glass
  surfaces floating over a moving dimmed-white gradient canvas.
- Motion is springy but restrained; always progressive enhancement —
  `prefers-reduced-motion` disables orbs, springs, and pulses.
- Brand mark: `static/brand/espet_logo.png` (transparent-background robot badge —
  blends into the dark glass canvas). 46 px nav / 40 px Chat header / 128 px boot splash /
  favicon. Never pair a stroked `Icon` with a light Avatar gradient without
  setting a dark `color` — antd Avatar's default icon color is white.

## 2. Color tokens

### Canvas & glass

| Token | Value | Use |
|---|---|---|
| `--espet-bg` | `#050505` | Page background (near-black) |
| `--espet-elevated` | `#101010` | antd `colorBgContainer` |
| Glass fill | `rgba(255,255,255,0.055)` | cards, nav pill, dock (`blur(12-20px) saturate(1.1)`) |
| Glass soft | `rgba(255,255,255,0.035)` | inset wells, rows |
| Hairline border | `rgba(255,255,255,0.09-0.12)` | every glass edge |
| Top highlight | `inset 0 1px 0 rgba(255,255,255,0.1)` | nav/dock depth |
| Floating shadow | `0 10px 40px rgba(0,0,0,0.55)` | nav, dock, bubbles |
| Solid bubble fill | `#0b0b0b` | rail dots (opaque so the line stops at them) |

### Text ramp (pure neutral grays — no slate/blue tint)

| Token | Value | Use |
|---|---|---|
| text | `#f5f5f5` | primary |
| text-muted | `#a3a3a3` | secondary, labels |
| text-dim | `#737373` | hints, footer credit |
| on-active (dark) | `#050505` | icon on white-filled active bubble/chip |

### Semantic status tones (dimmed hues — the sanctioned exception)

Success / live / online / complete paths are **dimmed mint green**; failure /
offline / disconnected paths are **dimmed red**; warnings and anything needing
user attention are **dimmed yellow**; general / informational messages stay
glass black + white. Status text is always **Title Case** ("Not Connected",
"Backend Online", "Unsaved Changes").

| Meaning | Text/dot | Glass bg | Border |
|---|---|---|---|
| Success (live, online, done) | `#8fd9ae` mint | `rgba(143,217,174,0.10)` | `rgba(143,217,174,0.28)` |
| Warning / attention | `#e6cf94` yellow | `rgba(230,207,148,0.10)` | `rgba(230,207,148,0.28)` |
| Danger (failed, offline) | `#eda7a7` red | `rgba(237,167,167,0.10)` | `rgba(237,167,167,0.28)` |
| Neutral / general | `#d4d4d4` | `rgba(255,255,255,0.06)` | `rgba(255,255,255,0.12)` |

antd tokens mirror these in `theme.tsx` (`colorSuccess/colorWarning/colorError`
= the hues above, `colorInfo` stays gray `#d4d4d4`) so Badge dots, Alerts,
Switch danger buttons and toasts inherit them. Toast kinds: `toast(msg,
"success" | "error" | "info")` in `store.tsx` — in-progress messages are
`"info"` (neutral glass), never fake-green.

Non-status decoration (charts, trait tags, meta badges) remains monochrome —
chart palette `["#fafafa","#d4d4d4","#a3a3a3","#737373","#525252"]`.
**Dim light-blue accent family** (the only other hue):
- Primary button: gradient `rgba(96,165,250,0.22 → 147,197,253,0.14)`, border
  `rgba(147,197,253,0.35)`, text `#dbeafe`.
- Checked `Switch`: gradient `rgba(96,165,250,0.55 → 147,197,253,0.4)`
  (global CSS, `.ant-switch-checked`).
- Selected `Segmented` item / solid `Radio.Button`: bg
  `rgba(147,197,253,0.22)`, text `#dbeafe` (antd component tokens).
- Text selection `::selection`: `rgba(147,197,253,0.35)` + `#f0f7ff`.
No other hues, no slate/blue-tinted grays; never antd preset
`Tag color="blue"` etc.

## 3. Typography

| Role | Font | Notes |
|---|---|---|
| All UI + rendered content | **Outfit** (Google Fonts 300-700) | incl. markdown **previews** (Preview tab) |
| Raw markdown only | **JetBrains Mono** 13px | Edit-tab textareas, SourceField; antd `fontFamilyCode` |
| Technical values | JetBrains Mono via `.espet-mono` | versions, bytes, addresses, file names |

Rule: *if the user is looking at markdown source, it's mono; if they're reading
rendered content, it's Outfit.* Body `15px / 1.55`. No other fonts.

## 4. Layout

- Content column: max-width **1080 px**, centered, `padding 22px 22px 90px`.
- Floating nav pill: fixed `top 14px`, **centered with `width: fit-content`**
  (`left/right: 16px; margin-inline: auto`), height 70, radius 20 — brand +
  items only, no empty stretch, no status chips. Reserve space with
  `--espet-nav-h` (98 px desktop / 88 px mobile) — the GlassNav spacer, desktop
  Chat height, and section `scroll-margin-top` consume it.
  **Compact tier (820-1079 px)**: nav items render icon-only (`padding 8px 10px`;
  label text hidden, `aria-label`/`title` kept) so the pill's minimum content
  stays ≈430 px and can never paint past the glass. The bar also carries
  `min-width: 0; overflow: hidden` as a hard guarantee. Items are real
  `<button>`s with `aria-current="page"` and a 2 px focus ring.
- **Scroll owns `html`, never body**: `html { overflow-x: clip;
  overflow-y: auto }`, `body { overflow-x: clip }`, `#root { min-height: 100% }`
  (no `height: 100%`). Explicit html overflow stops body→viewport overflow
  propagation, so antd Modal's body scroll-lock can't reset `window.scrollY`
  (the "modal opens, page jumps to top" bug). Never `overflow-x: hidden`
  either (it would make body a scroll container and break `window.scrollY`).
- Lock the document while a dialog, image preview, select or picker popup is
  open. Keep the overlay scrollable and restore page scrolling on dismissal.
- **Desktop Chat**: fit the header, history and composer below the nav within
  the viewport. Omit the page footer; only the history scrolls.
- Section rail (Assistant page): fixed right 14, vertical center;
  solid 36 px bubbles (32 px mobile) on a 2 px white gradient line passing
  through their centres; label pill collapsed to zero width except the active
  bubble, slides open on hover — the rail never crowds content. Active/hover
  label is `max-width: min(180px, 42vw)` on an **opaque** surface
  (`rgba(10,10,12,0.92)` + 1 px hairline + shadow), so the word never sits on
  the page. The nav container itself is `pointer-events: none` (bubble and
  label too; only the dot is `auto`), so the whole rail box — including the
  expanded label column — passes clicks through to the card underneath.
  Labels hide entirely below **1024 px**.
- **Status chips**: no persistent dock or nav chips. "Unsaved Changes" shows on
  the **container being edited** (card header), never in the nav.
- Radius scale: 999 (pills/chips) · 20-22 (nav, modal) · 16 (cards, frames) ·
  12-14 (inputs, sections; antd `borderRadius: 14`).
- Spacing: card padding 20, stacks 18-30, grids 16.
- **Settings forms**: never one narrow column under a full-width card. Group
  fields under an 11 px uppercase section label with a hairline rule, and lay
  the fields out in the shared `cols2` grid (collapses to one column at the
  820 px breakpoint). Label 12 px `#a3a3a3` above the control, hint 12 px
  `#737373` under it; the card's Save button sits right-aligned on its own row.
- Control height: global `controlHeight: 40` — inputs, selects, segmented and
  buttons all share one 40 px middle size (so `addonBefore` groups line up
  with their Save button); small controls use `controlHeightSM`.
- Breakpoints: single nav breakpoint at **820 px** (top pill ↔ brand pill +
  bottom dock); the top pill switches to icon-only items at **1080 px** and the
  rail drops labels at **1024 px**; below **400 px** dock items narrow to
  `min-width: 46px; padding 6px 8px` so six tabs fit a 360 px screen; content
  grids collapse at 720/860.
- **Mobile Chat**: Put the compact brand bar, conversation, composer, and
  dock in one safe-area-aware column fitted to the visible viewport. Only
  the conversation history scrolls. Anchor the dock to the layout viewport
  behind the keyboard, never hide it on focus. The composer follows the visible
  viewport. Hide the brand bar at visible heights of 260 px or less.
- **Mobile Assistant**: Center the content with equal 30 px gutters. The
  section rail sits 6 px from the right edge; its dots can overlap card
  edges but stay clear of the controls. Use 12 px card padding for Personality, User
  Profile, Working Memory, Long-Term Memory and Scheduled Jobs. File names and
  unsaved status may wrap together below the card title.

## 5. Motion (`motion` — "motion/react")

- Nav: spring entrance (`stiffness 260, damping 22`), scroll shrink
  `scale 0.97`, active pill magic-move via shared `layoutId`.
- Items: hover `scale 1.05 / y -1`, tap `0.94`; brand wiggle `scale 1.12
  rotate -4`.
- Buttons: hover lift `translateY(-2) scale(1.02)` (cubic-bezier
  `.34,1.56,.64,1`), press `0.98`.
- Orbs: 4 dimmed-white radials, closed multi-waypoint viewport paths, 60-95 s.
- Reduced motion: springs → `duration: 0`; orbs/pulses off.

## 6. Components

The BLE provisioning page uses separate Wi-Fi and Backend cards. Both groups
are disabled until ESPET pairs. **Save & Connect** submits the settings together.
Both cards stay visible during recovery. The Wi-Fi hint explains how to reuse saved
credentials. Leaving the backend field blank preserves the saved URL. The
**Use automatic LAN discovery** checkbox explicitly clears it and disables the URL
input. For older backend-only firmware the Wi-Fi card explains why editing is disabled.

### Mobile Cloud and Chat

- **Cloud**: Keep field labels and live status visible. Move section and field
  help into adjacent info buttons that work on tap and keyboard focus. Keep
  Hybrid Mode help to the left of the adjacent Reload and **Save & Restart**
  buttons on one row at 320 px. Desktop keeps the full labels and inline help.
- **Chat**: Use a single connection row with a 12 px status chip and labeled
  36 px icon buttons, a short 12 px notice, and 13 px message text with 24 px
  avatars. The composer stays visible below history; use 16 px input text to
  prevent focus zoom and allow up to two rows before the input scrolls.

### Personality & Behavior

The radio group selects a preset without saving it. Keep the active badge on
the saved preset and place one primary **Apply** button at the bottom right
of the card, enabled only when the selection differs from the saved preset.
Each row keeps its own **Preview & Edit** action.
Preset names have no parenthesized qualifiers; the trait badge communicates
the type. On mobile keep the radio, name, trait and pencil action on one row.
The trait opens the description on tap or focus; a check on the saved trait
replaces the separate active badge, and the section info carries the
instructions. Desktop keeps inline descriptions and the full active badge.

### User Profile, Scheduled Jobs, and Skills

Keep Reset to default, Revert, and Save in a single right-aligned profile
footer row on mobile, using tighter horizontal button padding. Put the
count and the New job or New skill action on a row below their respective titles.
Scheduled Jobs renders a compact `.espet-quiet-banner` status strip below its
subtitle (amber border/tint when active, neutral glass otherwise) with a
`Configure` button linking to `#device`, and displays a `Quiet Hours` warning
badge on job rows whose latest run was skipped by quiet hours.

### Device settings

Place the speaker volume slider below Speaker voice. Use a labeled native
range input with the monochrome accent, a 40 px control height, and the
current percentage beside the label. Save the value with Device settings.

Place the camera-button destination in Device settings. Use the standard
Select control for Web Chat, Telegram, or both. Show the bound Telegram chat
selector when Telegram is included. Save both values with Device settings.

Place **Quiet hours** (`#sec-quiet-hours`) below Sync, audio & camera using the
four-field `cols2` grid (`minmax(0, 1fr)`, collapsing to one column at
`720 px`): a 40 px glass-soft toggle row (`.espet-quiet-toggle` with `<Switch>`
and wrapped label) paired with a Title Case semantic `Badge` (`Active Now` /
`Scheduled` / `Off`), a behavior mode `Select` (`Mute all proactive alerts` /
`Mute speaker & OLED only`), and 24-hour `HH:mm` start/end `TimePicker`s
(`inputReadOnly` on mobile, immediate `onSelect` feedback, and inline dimmed-red
validation when start and end match). Save all four values with Device settings.

### System summaries

At 720 px and below, stack Messaging channels and What the device pulls in
one column that fits at 320 px. Place the Cloud Gateway action below the
Messaging channels heading and each badge below its description. Wrap channel
names instead of truncating them. Keep sync labels and values side by side
and wrap long values within the card. Above 720 px, keep the summary cards
side by side and the messaging action and badges inline.

### MCP Marketplace cards

Home → MCP Marketplace uses glass cards in a two-column grid that stacks
on mobile. Browse and Installed share a segmented control and search field.
Cards show the service, connection status, and discovered tool count.
Add and Add custom MCP use the primary button treatment. Adding a custom
service uses a modal with labeled name, endpoint, and masked token fields.
Refresh Tools and Disconnect use secondary buttons, and Disconnect opens
a confirmation modal. The Tools catalog supports searching by provider.

Browse keeps curated providers under Featured. The Explore button sits beside
Add custom MCP and opens a modal with a dedicated search field and scrollable
registry results. Registry cards show the published title, namespace, short
description, compatibility badge, and available actions. Load more continues
the current search. Add prefills the connection modal with the service and
its compatible remote endpoints.

Tools catalog cards use fixed rows for the tool name, description, and actions.
Names can span two lines. Descriptions are clamped to three lines from first
paint, including during pagination. When the preview is clipped, Read more
appears beside Schema and opens the full description in a modal.

### Working Memory

Render the scratchpad as a read-only Markdown preview in the card. Keep raw
Markdown in the editor modal, opened by **Edit Working Memory** with a pencil icon.
On mobile the button reads **Edit**, with the pencil and full accessible name;
line and byte counts can wrap independently of the action.
The mobile editor footer keeps **Clear**, **Revert**, and **Save** on one row.

### Long-Term Memory

Keep the card title and add/cleanup actions in the header. Place search and
the deletion permission together above the category filters, followed by a
separate selection and deletion toolbar. Put explanatory copy behind labelled
info buttons that work on hover, focus, and tap. Memory rows lead with the
statement, with a labeled category tag and timestamp below; omit internal
source names. Use green for Fact, blue for Preference, gold for Daily Note,
cyan for Event, and purple for legacy Action. Keep Note and unknown categories
neutral. Use the same colors in search results.
Daily Note is an archive badge, not a filter or a category offered for new memories.

On mobile put **Add memory** beside **Manage**, with a trailing chevron pointing
down when collapsed and up when expanded. Keep cleanup, the
agent deletion permission and bulk deletion in Manage. Keep search in an inset
with results below the input, then **Browse memories** with categories,
selection, and records. Keep **Delete (N)** with the selection controls.
Use a dark checkmark on a light-blue fill for selected memories and a dark
dash for a partially selected page.
Use compact pagination with a short range and the size selector.

### Pagination

Long-Term Memory, MCP Marketplace, and the Tools catalog all end with a
centered `Pagination` footer (`.espet-pagination`, 16 px top margin). Memory
always renders its footer once it has any records, so the controls are
discoverable on a short list; Marketplace and Tools hide theirs until the
result set exceeds one page. Portal the page-size dropdown to `document.body`
so it stays above adjacent glass cards without a custom stacking override.
Memory pages on the server
(25 per page default, 10/25/50/100 selectable, `showTotal` reads
"N–M of T records"); Marketplace pages client-side at 6 per page
(6/12/24) and Tools at 24 per page (12/24/48/96). Changing a category, tab,
search term, or page size returns to page 1. Memory selection is ID-based and
persists across pages. “Select All” toggles only the current
page's rows. Use antd's `Pagination` as-is — never hand-roll page controls.
On mobile Home, use compact previous/current/next controls and an abbreviated
range (`N–M / T`) alongside the size selector on one row.

Pagination must never jump. Its `onChange` fires for page *and* page-size
changes; a size change resets to page 1 and re-pulls once, and a stale response
can never overwrite a newer one. While Memory fetches, the previous rows stay in
place at 45% opacity (`.espet-memory-list[data-loading]`) instead of being
replaced by a "Loading…" placeholder, so the card keeps its height and the
footer stays put.

- **Sign-in**: Center a single glass card on the standard canvas, with the
  ESPET mark, a labeled password input, and a dim-blue primary button. Show
  sign-in errors inside the card. Place Sign out in the top glass bar on
  mobile dashboard pages and in the footer on desktop. On scrolling pages,
  leave enough space after the final content to clear the dock and safe area.
- **Card** (`ui.tsx`): glass fill + hairline + radius 16; `hover` prop adds the
  lift + brighter border.
- **Badge/Chip**: pill, 13 px, semantic tone (`ui.tsx` `Badge` tone
  `default/success/warning/danger`; 12 px meta badges). **`StatusChip`**
  (`StatusChips.tsx`): the 13 px glass pill (7/15 padding) for live status —
  built-in semantic dot, optional `pulse`; Title Case text. **`SectionDirtyChip`**:
  yellow pulsing "Unsaved Changes" chip rendered in the edited card's header
  (sections `soul/profile/memory/device`).
- **Primary button**: antd/lobe `Button type="primary"` — global CSS paints the
  dim-blue gradient; never hand-roll a colored button.
- **Assistant device sync**: Show the automatically assigned device ID in
  monospace text beside its status tag and the standard Sync Now button.
  Disable Sync Now while the target is unavailable.
- **Toggles & selection**: checked `Switch`, selected `Segmented` item and
  solid `Radio.Button` all take the dim-blue accent family (§2); selection
  states must never be grey-with-white-text. Switch labels keep an 8 px gap.
- **Markdown fields — ONE unified editor**: `SourceField` (components/
  SourceField.tsx) everywhere. "Content (markdown)" caption above small
  antd Tabs **Edit | Preview** (Edit default): Edit = exact-byte JetBrains Mono
  textarea (16/14 padding, mono 13px), Preview = shared `MarkdownPreview`
  in Outfit (13px, 1.45 line height, compact heading scale and block margins).
  Working Memory uses the same preview; chat messages are unchanged.
  Live byte counter with `byteLimit`. `canonical()` lives here too. No
  Segmented "View/Edit" anywhere.
- **Switch + label**: never a bare text node next to `<Switch />` — wrap the
  label: `<Switch />{" "}<span style={{ marginLeft: 8 }}>Label</span>` (or a
  flex row with gap, as `rowItem` does).
- **SectionRail**: see §4.
- **Chat media / photo bubbles**: Images rendered inside message bubbles via antd `<Image />` with `maxHeight: 340`, `borderRadius: 12`, hairline border `rgba(255,255,255,0.12)`, and dark well background `rgba(0,0,0,0.35)`; native lightbox preview with zoom/rotate controls on click.
- **Camera face HUD overlay**: In `CameraView`, when Live and `AI Overlay` (`processed` mode) are active, a pointer-events-none vector overlay aligns to the `object-fit: contain` image rect inside `.frame` and renders corner-bracket bounding boxes + frosted glass pill labels (`180ms ease-out` position smoothing) using semantic status hues (`#8fd9ae` mint for `Owner`, `#e6cf94` yellow for `Unknown Face`, `#d4d4d4` neutral for unregistered `Face`) and hand-gesture bounding boxes (`#93c5fd` dim-blue accent for mapped `Victory`/`Thumb_Up` actions, `#d4d4d4` neutral otherwise).
- **StatusChips**: `StatusChip` (glass pill primitive) + `SectionDirtyChip`
  (per-card unsaved alert). Nothing status-related in the nav.
- **Footer**: plain text only — no background, no border. Centered — brand
  `#a3a3a3` · separator `#3f3f46` · credit `#737373`.
- **Toasts/confirms**: antd `App` context + store `toast(msg, kind)` /
  `confirm()` only; kind = success (mint) / error (red) / info (glass).

## 7. Wording

- The product is **ESPET** everywhere user-facing (copy, defaults, persona).
- **MimiClaw appears only as the footer credit.** Never introduce it as a label.
- Voice: direct, second person, no marketing fluff.

## 8. Honesty rules

- No fake data: charts render only from real endpoints/localStorage samples;
  unavailable device features (e.g. the camera endpoint until firmware ships
  it) show a clear offline state, never a placeholder frame.
- Destructive actions go through `confirm()` (or exact typed-sentence confirmation modals for batch/bulk RAG vector deletion); dirty state guards navigation.

Device settings previews the wake phrase and offers pronunciation suggestions in the standard Select for names outside the English pronunciation dictionary.

The Camera page keeps stream state and view controls visible. Frame rate and orientation use defaults without dashboard controls or readouts. When sleep/quiet hours are active, replace the readiness pill with a single `Quiet Hours` warning `StatusChip` showing the active window (`Quiet Hours · HH:MM–HH:MM`).

Home places the full-width Owner Face Profile card immediately below the welcome card. It uses the standard card, status badge, and button styles. The photo preview sits beside the controls on desktop and above them on narrow screens.
On mobile, fit the whole photo inside a compact centered preview, move the
instructions to a focusable info tooltip, and keep the available actions in
one row. The MCP category rail shows part of the next category as a swipe cue
without obscuring it with a fade. Tool schemas wrap long lines by default on
mobile and offer a “Wrap lines” toggle above the code.

Home's Get started checklist uses the server's configuration status for the
Cloud Gateway & LLM step. Show the check mark when configured and the Set up
button when settings are missing. Dashboard Chat uses the cloud connection,
so the checklist and Device settings omit the browser-local device address.
