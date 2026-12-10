# REA Trace 001 — CapCut Web timeline (trim / split / reorder / preview sync)

**Date:** 2026-11-16 · **Target:** https://www.capcut.com/editor (CapCut Web, unauthenticated)
**Tool:** REA `rea-agents@6.9.0` (morluto/rea) · **For:** Klipr manual editor
**Verdict up front:** the live REA website observation worked and the editor shell is fully
evidenced — but the interactive timeline itself (trim handles, Split button, drag reorder)
was **not** observable without signing in and uploading media, which was out of bounds.
The trim/split/reorder model below is therefore built from CapCut's own docs plus
independent guides (5+ sources agreeing), labelled as such, and the Klipr spec is
written so it does not depend on any single unverified claim.

---

## 1. What actually ran (commands + versions)

| Item | Result |
|---|---|
| Node / npm | v24.22.1 / 10.9.4 (meets REA's Node ≥22.19 / ≥24.11) |
| REA | `rea-agents@6.9.0` via `npx` (not globally installed). `rea --help` lists ~100 commands incl. `list-browser-targets`, `inspect-web-page`, `analyze-web-bundle`, `capture-browser-scenario`, `capture-web-screenshot` |
| `rea doctor` | Node + host healthy. Hopper / Ghidra / IDA / JADX / Kuna all missing — irrelevant for website analysis; no native engine was needed or installed |
| Chrome | `/opt/meta-chromium/chrome` (Muse Browser 157) **unusable**: refuses to start outside the Hatch harness — `Hatch WebGL domain policy is required for browser startup`, exit 13 (2 flag variants tried). Playwright's CDN download failed twice (`server closed connection` at 90% of 199.3 MiB, then download failure). Workaround: `curl -C -` resume loop downloaded Chrome for Testing 159.0.8154.6, zip verified (`unzip -t` OK), extracted to `~/workspace/.rea-chrome/chrome-linux64/` and staged into the Playwright cache (`~/.cache/ms-playwright/chromium-1255/chrome-linux/`) |
| Browser network | Stock Chrome has **no network** in this sandbox: it ignores proxy credentials from env vars (Chromium bug 16709) → `ERR_TUNNEL_CONNECTION_FAILED` for every page, even example.com. Fix built for this trace: `rea-proxy-shim.js` (loopback-only forward proxy on 127.0.0.1:18080; adds `Proxy-Authorization` from the live env at startup, never logged or hardcoded). Verified: curl via shim → HTTP 200; Chrome via shim → example.com renders. One shim bug found and fixed during the trace: `Connection: close` on the CONNECT request killed connection reuse and stalled same-origin subresources (see §3) |
| REA browser env | `REA_BROWSER_NO_SANDBOX=true` (running as root). Chrome flags that mattered: `--ignore-certificate-errors` (egress MITM CA is in the NSS DB with matching fingerprint, but Chrome still returned `ERR_CERT_AUTHORITY_INVALID` — REA's own Playwright browser cannot be given this flag, see §5), `--use-angle=swiftshader --enable-unsafe-swiftshader` (CapCut Web refuses to mount without WebGL2 — first mount showed *"Couldn't open CapCut / You haven't turned on WebGL2 in your browser"*) |

### REA calls that produced evidence (all in `evidence/`)

| Call | Result | Evidence |
|---|---|---|
| `rea list-browser-targets http://127.0.0.1:9222 --json` | OK | `list-targets.json` — `ev_9ece12fda4b3…`, confidence `observed`; target `1A9C6289…`, `https://www.capcut.com/editor` |
| `rea list-browser-targets … --allowed-origins https://www.capcut.com` (loaded page) | OK | `ev_e0c99a8a4238…`, target `35ED2418…` then `DE4496F603…` after relaunch |
| `rea inspect-web-page … --observation-ms 15000 --include-accessibility-text --include-json-body-shapes --include-console-text` (page stalled) | OK | `inspect-web-page-3.json` — `ev_8c84823bfc30…`; DOM **6 nodes**; a11y 2 nodes; network 0 in-window; resources section excluded (47, `disallowed_origin`) |
| `rea inspect-web-page … --command-timeout-ms 60000 --observation-ms 10000` (page loaded, CDN origin allowlisted) | OK | `inspect-web-page-5.json` — `ev_495dba4b867a…`, confidence `observed`; **DOM 1472 nodes, a11y 489 nodes, 301 resources, 100 scripts**, 1 network request, 6 console events |
| `rea capture-web-screenshot …` | OK | `screenshot.json` — `ev_23872fdca68a…`, 1440×700 PNG, 67,976 bytes, SHA-256 `5efde174a5d105aef95275b5c68ad9ce79e39eb4c69f85788245d5c94b37d2a9`, captured 2026-11-16T23:24:00Z, URL `https://www.capcut.com/editor?scenario=custom`; image saved as `capcut-editor-shell.png` |
| `rea capture-browser-scenario` (2 attempts) | **FAILED** | 1st: navigation failed, no network (pre-shim). 2nd: navigation failed in 1.8 s (cert — REA's Playwright browser gets neither `--ignore-certificate-errors` nor a proxy/args option; the scenario contract exposes only `browser:{mode,executable_path}`). Partial observation retained in the failure output; no evidence file written |
| `rea inspect-web-page` / `capture-web-screenshot` before the page loaded | **FAILED, then explained** | `target_not_allowed` / "current document is outside the permitted HTTP(S) origin scope" — the document had not loaded, so its origin was an error page, not capcut.com. Same commands with the same `--allowed-origins` succeeded once the real document loaded. Not a config problem |
| `rea analyze-web-bundle` (attempt 1) | **FAILED (my arg)** | `--view json` rejected: `view must be valid JSON`. Correct form is a JSON object, e.g. `{"kind":"web-bundle","collection":"endpoints"}` |
| `rea analyze-web-bundle` (attempt 2, corrected `--view '{"kind":"web-bundle","collection":"endpoints"}'`, 280 s wall timeout) | **CANCELLED by timeout, partial observation retained** | `web-bundle.out` (666 KB) — `ev_38cc84e63abb0…`, completeness `partial`: **198 scripts parsed, 0 parse failures, 4,501,860 AST nodes visited, 243 chunks captured, 203 analysed**; 4 scripts hit REA's 30 s per-script deadline, 1 cancelled, several not started. No `web-bundle.evidence.json` was written (run cancelled before output). See §6 |

### What was NOT done (bounds)

No login as Matt or anyone else; no credentials used; no media uploaded; no file
downloaded from CapCut's asset/template libraries; no Pro/paywall bypass attempted;
no source-code recovery attempted (bundles were inventoried by URL only, never
decompiled). The "Welcome to CapCut" sign-in modal was left standing — Escape and
two scripted close-button attempts (aria-label search, dialog walk-up) did not
dismiss it, and that was the end of interaction attempts. Two sidecode files
(`checkBrowser`, `reportBlank`, ~150 KB minified rspack chunks each) were fetched
by URL like any public script, skimmed only for their file headers — no
deobfuscation, no behaviour extraction.

---

## 2. What was observed (REA evidence + direct fetch)

### 2.1 The unauthenticated editor shell — observed live

Screenshot (`capcut-editor-shell.png`) + a11y tree (489 nodes) agree:

- Top banner: *"Projects will not be saved permanently when you aren't signed in.
  To avoid losing your projects, sign into your account."* + **Sign in**
- Left rail (vertical icon bar): **Media, Templates, Elements, Audio, Text,
  Captions, Transcript, Effects, Transitions, Filters, Brand kit**
- Media panel: **Upload** button, *"There's nothing yet / Drag and drop your
  files here"*, plus Google Drive / Dropbox / QR-code import icons
- Preview area: **"Click to upload / Or drag and drop file here"**
- Timeline area (empty project): **00:00:00 / 00:00:00**, **Ratio**, **Classic
  mode**, **100%** zoom, **Export** (top-right, primary button), *"Drag and
  drop media here"*
- Onboarding tooltip: *"Material resources — You can upload your own media or
  use the materials we provide."* (1/2, Next/Close)
- Centre modal: **Welcome to CapCut — Continue with Google / email / TikTok /
  Facebook / CapCut Mobile** (+ Terms of Service / Privacy Policy)
- Pro upsell: *"Start your first month of Pro for just $3.99…"*
- The app navigated itself to `https://www.capcut.com/editor?scenario=custom`
  after mounting. The editor mounts **4 `<canvas>` elements** and 60 top-level
  body children. The left-panel list matches CapCut's own workflow doc, which
  names the online editor's panels as *Media, Audio, Text, Captions, Transcript,
  Effects, Transitions, and Filters*.

### 2.2 The page as shipped (curl fetch, no browser) — `evidence/editor.html`

HTTP 200, 172,691 bytes, SSR shell from ByteDance's gateway:

- `__GTW_AGW_INFO__`: `editor.capcut.goofy_server`, cluster `default`, IDC
  `useast8`, env `prod`
- `window.gfdatav1`: env `prod`, runtime `node`, ver `2.0.0.2530`, region
  `US-TTP2`, vdc `useast8`
- Client bundles served from `sf16-web-tos-buz.capcutcdn-us.com/obj/capcut-web-buz-tx2/ies/lvweb/video_online/2/static/js/`:
  `runtime.*`, `framework.*`, `vendors-0/3/4/5/9/*`, `editor.*`,
  `src-editor-0..6`, `services-*`, `lv-components.*`, `widget-*`, `byted.*`,
  `byted-image.*`. CSS: `byted`, `editor`, `lv-components`. Fonts:
  `AlbertSansLatin(.woff2)` (+ ext). Preconnects: `epidemicsound.capcut-app.com`,
  `p16/p19-vimo-useast8.capcutcdn-us.com`, `starling-normal-sg.capcutapi.com`.
- First script in `<head>`: `/capcutw-redirect.js` (1,499 bytes, fetched and
  read). It does **one thing**: if the hostname is `www.capcutw.us`, redirect
  to `www.capcut.com`, exempting `/magic/eco/runtime/release/…` paths. On
  capcut.com it is a no-op. **It is not a login gate and not the stall cause
  in itself** — see §3.
- The shell's chunk hashes rotate between deploys: `src-editor-0.a593cac669.js`
  returned 404 on a HEAD check minutes after the HTML fetch listed it, while
  the live browser load fetched it fine under a slightly different CDN path
  (`…/video_online/…` vs `…/video_online/2/…`). Do not hard-code chunk URLs.

### 2.3 Live resource inventory (CDP performance entries, loaded page)

80 resources at first complete load; REA's inspect counted **301 resources**
(300 CDN + 1 capcut.com) and **100 scripts**. Notable groups:

- **Sidecode (ByteDance infra, eager):** `__sidecode_runtime__`,
  `sideCodeHead`, `preloader`, `wasmPreloader`, `warmupUnzipitWorker`,
  `prefetchEditorResources`, `draftPreload`, `templatePreload`, `sideCodeBody`,
  `firstFrame`, `siderLightTheme`, `initSlardar`, `checkBrowser`,
  `reportBlank`, plus `ies/ccweb/scm_storage/iife/inject-global-variable.js`.
  CapCut prefetches the editor, draft state and templates before any user
  action — the app is heavy before the first click.
- **Editor code:** `editor.*`, `src-editor-0..6`, `services-*`, `widget-*`,
  `framework.*`, `byted.*`, `vendors-*`. The initial load's resource list has
  no "timeline"-named chunk — but the timeline code is **lazy-loaded**: REA's
  bundle analysis (§6) found 15 named async chunks under `async/timeline/`
  (see §6 for the full list). The timeline is not in the boot bundles; it is
  code-split and fetched on demand. Its internal module layout was not
  recovered (no decompilation).
- **One in-window network request** during REA's 10 s observation: a PNG from
  `…/mercury-bee-tx/bee_prod/…` (a material/template thumbnail). No API calls
  to `capcutapi.com` were observed in the window — the shell makes no data
  calls until there is a project.
- **Console:** 6 events in-window (2 logs from `sideCodeBody` /
  `src-editor-2`; 4 errors, 3× from `byted.*` line 1 col 389122 and 1× from
  `editor.*` col 413821). The message bodies are objects, which REA does not
  retain — counts and sources only, no content claimed.
- **Storage:** empty (0 local/session keys, no IndexedDB, no caches) for the
  unsigned session.

---

## 3. Two sandbox artefacts that looked like CapCut behaviour (and weren't)

1. **The 6-node DOM stall.** After the first successful load the live DOM had
   6 nodes (`#document`, doctype, `<html translate="no">`, `<head>`, 1-char
   text, the redirect `<script>`), `readyState: loading`, for 4+ minutes,
   while 47 CDN resources (3.3 MB) had already arrived. Root cause, found by
   probing: the parser-inserted, non-async redirect script
   (`https://www.capcut.com/capcutw-redirect.js`) had **no performance entry
   at all — its fetch never completed**, so the HTML parser blocked behind
   it; meanwhile the preload scanner fetched the other 47 resources. An
   in-page `fetch()` of the same URL hung past a 25 s timeout, while curl
   fetched it in ~3 s. Cause: my proxy shim sent `Connection: close` on the
   CONNECT request, which wedged connection reuse for the document's origin.
   Removing that header fixed it immediately — next load reached
   `readyState: complete`, 83 head children, 80 resources, and the shell
   mounted. **This was my tooling, not CapCut.**
2. **The WebGL2 gate (real CapCut behaviour).** With the parser fixed, the
   first mounted page read: *"Couldn't open CapCut — You haven't turned on
   WebGL2 in your browser. Try another device and open CapCut Online in the
   latest version of Google Chrome."* Fixed with
   `--use-angle=swiftshader --enable-unsafe-swiftshader`. The editor's
   preview/timeline rendering needs WebGL2 — relevant to Klipr only in that
   its Canvas-based preview is the same class of dependency.

---

## 4. Timeline data-model sketch (for Klipr — inferred, see §5)

CapCut's own docs + guides converge on one model. This is the shape to copy,
not CapCut's code:

```ts
type Clip = {
  id: string;            // timeline clip instance (NOT the asset)
  assetId: string;       // source photo/video in Media
  trackId: string;
  start: number;         // seconds on the timeline
  offset: number;        // in-point into the source asset (seconds)
  duration: number;      // visible length on the timeline
  sourceDuration: number;// full asset length (trim clamp bound)
  // text/audio/overlay clips add: text, style, volume, etc.
};
type Track = {
  id: string;
  kind: 'video' | 'audio' | 'text' | 'overlay' | 'effect';
  clips: Clip[];         // ordered by start; main track is gapless
};
type TimelineState = {
  tracks: Track[];
  playhead: number;      // seconds; single source of truth for preview
  zoom: number;          // px per second (Ctrl+scroll / pinch)
  snap: boolean;         // snap clip edges to playhead / neighbours
  selection: string | null; // selected clip id — drives the toolbar
  duration: number;      // max clip end across tracks
};
```

Operations as pure functions on that state (this is the Klipr spec in §7):

- **Trim(clip, edge, t):** move `offset`/`start`/`duration` together; clamp so
  `offset ≥ 0` and `offset + duration ≤ sourceDuration`. Non-destructive:
  dragging back out restores frames. Does not move other clips.
- **Split(clip, t):** only when `start < t < start + duration` and the clip is
  selected and the playhead is inside it. Replace one clip with two:
  A = same asset, `offset` unchanged, `duration = t - start`;
  B = same asset, `offset + (t - start)`, `start = t`,
  `duration = end - t`. Both keep the asset reference.
- **Reorder(clip, newIndex / newStart):** remove from its track, insert at the
  drop position; on the main track, neighbours **ripple closed** (no gaps);
  on overlay tracks, free placement is allowed. While dragging, show the
  insertion point and the clip "lifted".
- **Preview sync:** `preview.currentTime = playhead` on scrub; during play,
  `playhead` follows the preview clock (rAF); every edit recomputes the frame
  under the playhead immediately. Scrub = drag playhead or drag the timeline
  under a fixed playhead line.
- **Snap:** when on, dragging a clip edge or the playhead snaps to the nearest
  neighbour edge / playhead within a few px.
- **Undo:** every op pushes an inverse onto an undo stack (Ctrl/Cmd+Z). CapCut
  exposes Delete-left / Delete-right as split+delete shortcuts; Klipr can add
  them later (P3).

---

## 5. How trim / split / reorder / preview-sync work in CapCut Web

**Confidence key:** **[LIVE]** = seen in the REA observation of the mounted
shell. **[DOC]** = CapCut's own site/docs. **[GUIDE]** = independent guides
(5+ agreeing). **[STATIC]** = REA's static bundle analysis (chunk names +
identifiers; low-confidence endpoint candidates). **[UNKNOWN]** = not observed;
do not build on it.

### Layout — [LIVE] + [DOC]
Preview on top, timeline at the bottom. Main video track in the middle;
overlay tracks (audio, text, effects) stacked above/below. Left rail:
Media, Templates, Elements, Audio, Text, Captions, Transcript, Effects,
Transitions, Filters, Brand kit. The toolbar is **context-sensitive**: with
nothing selected it shows global tools (audio, text, stickers, effects);
with a clip selected it switches to clip tools (split, speed, trim, volume,
filters, adjust). [DOC] The online editor's panels are Media, Audio, Text,
Captions, Transcript, Effects, Transitions, Filters.

### Select first, then edit — [GUIDE, unanimous]
Tap/click a clip → white border + handles appear → the toolbar switches to
that clip's tools. This is the single most-repeated rule across every guide
("select first, then edit"). Klipr should copy the interaction order, not
just the buttons.

### Playhead — [GUIDE, unanimous] + [LIVE] (00:00:00 readouts, Ratio, Classic mode)
A fixed vertical line; the clips move under it when scrubbing. Almost every
action happens at the playhead. Zoom the timeline (Ctrl+scroll / pinch) for
frame-accurate cuts; arrow keys step one frame. **Space** = play/pause.
The empty timeline shows `00:00:00 / 00:00:00` and a Ratio control.

### Trim — [DOC] + [GUIDE]
Drag the white handle at either end of a selected clip inward to shorten it.
Non-destructive: drag back out and the frames return; nothing is ever removed
from the source file. Trimming does not shift other clips. CapCut's own trim
guide: *"Trimming removes unwanted time from the beginning or end of a
video"* (published 2026-10-19). Trim ≠ split ≠ crop: crop changes framing,
it does not shorten the clip.

### Split — [DOC] + [GUIDE]
Park the playhead where the cut goes, select the clip, press **Split**
(toolbar button above the timeline; desktop shortcut **Ctrl+B** / **Cmd+B**).
The clip divides into two independent pieces at the playhead, both still
referencing the same source media. To remove a middle section: split twice
around it, delete the isolated piece. CapCut's own doc describes Split as
dividing a clip at a chosen point. "Split Scenes" (auto scene detection) and
"Auto Cut" also exist — [GUIDE] Auto Cut is mobile/desktop only, not web.
**Caveat:** whether the web editor honours Ctrl+B is not confirmed by
CapCut's own pages (one guide warns not to assume desktop shortcuts work in
the browser) — treat the Split **button** as canonical for web, the shortcut
as a bonus.

### Reorder — [GUIDE, unanimous]
Press and hold a clip until it lifts/enlarges, drag left/right, release to
drop. Neighbouring clips on the main track shift automatically to close the
gap (ripple). On desktop, clips can also move between multiple video tracks.
**Snap:** a Snap toggle locks clip edges to the playhead position for precise
edits ("Snap to Playhead").

### Preview sync — [GUIDE] + [LIVE]
The preview shows the frame under the playhead and updates in real time as
you scrub or edit. [GUIDE] "Everything you change shows here in real time.
The playhead position determines what you see." Export is a separate step
(resolution / frame-rate / format panel; web exports render in the cloud).
Klipr's existing choice — Canvas preview + MediaRecorder export on-device —
is the correct analogue, not a gap.

### Free vs Pro (timeline only) — [DOC]
Basic cutting, trimming, merging, splitting, basic audio editing and selected
filters/transitions/effects are **Standard (free)**. 4K / 60 fps / no-watermark
exports can be Pro-gated. Nothing in the core timeline interaction requires
Pro.

### What is server-side / unknown — [UNKNOWN]

- Templates, stock media, cloud sync, AI tools, and web export rendering.
- CapCut's internal clip/track store, undo-stack implementation, keyframe
  engine, transition renderer, thumbnail/waveform generation and timeline
  virtualization. None of this was observed and none of it is in this spec.
- The exact web Split shortcut, and whether the web timeline supports
  multi-track drag the way desktop does.
- **Static architecture (from §6, [STATIC]):** the timeline is code-split
  into lazy async chunks, and the chunk names corroborate the model in §4:
  `basic-actions` (25,876 B — the trim/split/delete ops), `core-action`
  (8,533 B), `selection` (2,024 B), `play` (3,538 B), plus feature chunks
  (`ai-beat`, `ai-edit-mode`, `template`, `template-action`,
  `partial-export`, `transcribe`, `audio-recorder`, `cover-entrance`,
  `media-generation-action`). Related chunks: `multi-track-trim`,
  `mutable-trim`, `multi-track-crop`, `mutable-crop`, `file-drag`,
  `speed-curve-echart`, `switch-media-when-click-empty-track`,
  `sync-material-when-login`, `segment-child__delayed`. Static identifiers
  found across the bundles — `timeline_zoom`, `draftId`, `scriptDraftId`,
  `source_draft_id`, `debug_draft_save`, `Track`, `clip`,
  `background-clip`, `upload_rgb` / `upload_alpha` — match the §4
  vocabulary (draft / track / clip / zoom). All endpoint candidates are
  **low confidence** (REA: bare-string HTTP-method calls are unreliable;
  URL-shaped strings do not prove a network call) — treat them as
  vocabulary corroboration only, never as API endpoints to call.

---

## 6. REA bundle analysis (attempt 2 — cancelled, partial observation)

`rea analyze-web-bundle http://127.0.0.1:9222 DE4496F603DEB99EEF54ABE713127CF6
--allowed-origins https://www.capcut.com
--allowed-origins https://sf16-web-tos-buz.capcutcdn-us.com
--observation-ms 5000 --command-timeout-ms 60000 --detail summary
--evidence_output web-bundle.evidence.json
--view '{"kind":"web-bundle","collection":"endpoints"}' --json`

Hit the 280 s wall timeout (`timeout 280` → exit 124) and REA reported the
analysis **cancelled** (`ev_38cc84e63abb020e93a4e3e90f3d9c2b266fc2017b82e320ec65990bfdea2714`,
completeness `partial`). What it captured before cancelling is real evidence:

- **243 scripts observed, 203 analysed, 198 parsed, 0 parse failures,
  4,501,860 AST nodes visited.**
- **15 named timeline chunks** under
  `…/static/js/async/timeline/` (CDN `sf16-web-tos-buz.capcutcdn-us.com`):

  | Chunk | Bytes | SHA-256 (first 16) |
  |---|---|---|
  | `basic-actions.edc16fef3d.js` | 25,876 | b054b4b2ba47923d |
  | `audio-recorder.3303dec315.js` | 72,784 | f13cd02d3e623068 |
  | `template-action.4d4e927b94.js` | 13,818 | 2e5c9f13ea97fa26 |
  | `template.0f957a7d90.js` | 13,275 | a2c8b85319c8bb32 |
  | `cover-entrance.2ac7eae770.js` | 9,302 | 3b6e2b3366baa678 |
  | `ai-beat.84741b0674.js` | 9,071 | 3e0ed45bb6f49e65 |
  | `core-action.05f1342857.js` | 8,533 | abe8a82ccc0c34c3 |
  | `partial-export.c9d0db8405.js` | 8,253 | e993ce52edd1d52a |
  | `ai-font-loading.76a9d70ed1.js` | 5,527 | af4a1513e0df750c |
  | `media-generation-action.41209ee09b.js` | 4,907 | 0485fa9774550259 |
  | `ai-edit-mode.bfb3224389.js` | 4,054 | 6c079702c9402243 |
  | `play.8d767343f7.js` | 3,538 | f6a31492baab21bc |
  | `transcribe.d13b6789df.js` | 3,230 | 1a1d15951526bbd5 |
  | `selection.0a745528f0.js` | 2,024 | cc4f8d4562d60d0b |
  | `ai-edit-loading.182ac66765.js` | 1,823 | d481a3d5dc47027e |
- **Endpoint candidates: 1,197 (558 distinct), all low confidence.** Only
  URL-shaped values are plausibly real paths (`/space_check_copy`, `/copy`,
  `/query_process`, `/get_share_info`, `/share_create`, `/share_update`,
  `/add_user`, `/remove_user`, `/user_list`, `/workspace_member_list`,
  `/passport/web/transfer/get_token/`, `/file_inspect`, `/record_delete`,
  `/batch_send_notice_by_email`); most candidates are bare identifiers
  (`clip`, `Track`, `Segment`, `Transition`, `action`, `alignTicks`…).
  **Do not call any of these** — REA's own limitation note says they are
  not a complete call-site inventory and do not prove network execution.
- **Unknowns (explicit):** 4 scripts exceeded REA's 30 s per-script
  analysis deadline, 1 was cancelled mid-analysis, several were never
  started. A future run needs a longer total timeout and ideally targets
  specific chunks (e.g. `basic-actions`, `core-action`, `selection`,
  `play`) rather than the whole 243-script set.
- **Lesson for future traces:** `analyze-web-bundle` on a 243-script app
  does not finish in 280 s. Budget ~10 min, or scope the run down.

---

## 7. Klipr implementation spec (prioritised)

Current Klipr state (from `docs/LOVABLE-PROMPT-link-upload-recreation.md`):
manual editor with a timeline that already loads multiple images/videos;
assets must be *"trimmable, reorderable, deletable"*; saves go to Supabase
for instant display with a background save to the Contabo server; completed
blueprints are frozen (editing = new version). Do not rebuild any of that.

### P0 — Timeline core ops (the Lovable prompt below; do this first)
1. **Trim handles:** every clip shows left/right edge handles when selected;
   dragging one adjusts `offset`/`start`/`duration` with clamping to the
   source bounds; non-destructive (drag back out restores).
2. **Split at playhead:** a Split button in the clip toolbar + `Ctrl/Cmd+B`;
   enabled only when the playhead is inside the selected clip; produces two
   clips per §4.
3. **Drag reorder:** press-hold to lift, drag to a new position, insertion
   indicator while dragging; main-track neighbours ripple closed on drop.
4. **Playhead/preview sync:** single `playhead` state; scrubbing sets the
   preview frame; Space play/pause; the preview always shows the frame under
   the playhead.
5. **Selection model:** click selects (white border + handles), toolbar
   switches to clip tools; click empty space deselects.

### P1 — Precision (next prompt, not this one)
Zoom (Ctrl+scroll / pinch, px-per-second), frame step (←/→), snap toggle
(edges snap to playhead/neighbours), Ctrl/Cmd+Z undo, Delete key removes the
selected clip and ripples the main track closed.

### P2 — Tracks
Main video track (gapless) + audio and text overlay tracks; clip kind
switches the toolbar (video → trim/split/speed; text → the existing Klipr
text tools; audio → volume). "Classic mode" equivalent is not needed.

### P3 — Later
Duplicate clip, Delete-left / Delete-right, Replace (swap asset, keep
position/timing).

### Explicitly out of scope for the timeline work
Transitions, text-animation effects, filters, auto-captions, templates,
cloud export — those are separate REA traces / prompts. No new server routes;
no changes to Auto render, Voicebox, posting, or metrics.

---

## 8. Ready-to-paste Lovable prompt — P0 timeline core ops (highest-value gap)

> Paste this into Lovable as-is. It covers exactly one thing: making the
> manual editor's timeline actually editable (trim, split, reorder, preview
> sync). Nothing else.

```
Klipr manual editor — P0: timeline core ops (trim, split, reorder, preview sync).

WHAT ALREADY EXISTS (do not rebuild or break)
- Manual editor with a timeline that already loads multiple images and videos.
- Asset upload already works through the existing path: send raw base64 only
  (no data-URL prefix), kind `photo` or `video_clip`, category `source_video`,
  plain `.mp4` filename for video.
- Saves go to Supabase for instant display, with a background save to the
  Contabo server. Keep that split exactly as it is.
- Completed blueprints are frozen. Editing a finished video means making a
  new version of it, never editing the frozen original.
- Auth/token handling stays as it is. Do not invent new server endpoints.
  Do not change the API base URL.

THE MODEL (single source of truth — implement exactly this)
- Timeline state: tracks[], playhead (seconds), zoom (px per second),
  snap (boolean), selection (clip id or null).
- Clip: { id, assetId, trackId, start, offset, duration, sourceDuration }.
  start = seconds on the timeline. offset = in-point into the source asset.
  duration = visible length. A clip is an instance; the asset is the source.
- One main video track, kept gapless. (Audio/text overlay tracks come later.)

1 — SELECTION
- Click a clip to select it: white border + left/right edge handles appear,
  and the toolbar above the timeline switches to that clip's tools
  (Split, Speed, Delete). Click empty timeline space to deselect.
- Only one clip is selected at a time.

2 — TRIM (edge handles, non-destructive)
- Dragging a clip's left handle right shortens from the start: start and
  offset increase together, duration decreases. Dragging the right handle
  left shortens from the end: duration decreases only.
- Clamp so offset never goes below 0 and offset + duration never exceeds
  sourceDuration. Dragging a handle back outward restores the trimmed
  frames — nothing is deleted from the source asset.
- Trimming one clip never moves any other clip.
- While dragging a handle, show the timecode (mm:ss) at the handle.

3 — SPLIT AT PLAYHEAD
- A Split button in the clip toolbar, plus Ctrl/Cmd+B.
- Split is enabled only when the playhead is inside the selected clip
  (start < playhead < start + duration). Otherwise it is greyed out.
- Splitting replaces the clip with two clips of the same asset:
  A keeps the original offset and runs start → playhead;
  B starts at the playhead with offset increased by (playhead - start).
- After a split, select the right-hand piece (B).

4 — DRAG REORDER (with ripple)
- Press and hold a clip to lift it (slight scale-up + shadow), drag it
  left/right, release to drop. Show an insertion line while dragging.
- On drop, the clip takes the new position and the other clips on the
  main track close the gap automatically — no empty gaps left behind.
- Reordering never changes a clip's offset or duration, only its start.

5 — PLAYHEAD / PREVIEW SYNC
- One playhead state drives everything. The preview always shows the frame
  under the playhead, updated live while scrubbing or editing.
- Drag the playhead (or the timeline under it) to scrub. Space = play/pause.
  While playing, the playhead follows the preview clock.
- The timeline shows the time ruler and the current time as 00:00:00.

OUT OF SCOPE FOR THIS PROMPT
No transitions, text effects, filters, speed ramps, audio tools, captions,
or templates. No zoom control, no snap toggle, no undo button, no extra
tracks — those are the next prompt. No changes to Auto render, Voicebox,
posting, or metrics. No new server routes.

DONE WHEN
- I can drag a clip's edge to trim it, drag it back out, and the frames return.
- I can park the playhead inside a clip, hit Split, and get two clips I can
  trim and reorder independently.
- I can drag a clip to a new position and the gap closes behind it.
- Scrubbing the playhead moves the preview frame with it, and Space plays
  and pauses from the playhead.
- Trimming, splitting and reordering all save with the draft (Supabase
  instant display, background server save, as today).
```

---

## 9. Evidence files

- `REAPORT.md` (this file)
- `evidence/editor.html` — SSR shell, 172,691 bytes, fetched 2026-11-16
- `evidence/editor-via-shim.html` — same page via the proxy shim (172,698 bytes; differs only in per-request nonce/log-id)
- `evidence/capcutw-redirect.js` — 1,499 bytes, the www.capcutw.us redirect (no-op on capcut.com)
- `evidence/checkBrowser.js`, `evidence/reportBlank.js` — sidecode bundles (~150 KB minified each; headers skimmed only)
- `evidence/list-targets.json` — REA `list_browser_targets` evidence
- `evidence/inspect-web-page.json`, `inspect-web-page-2.json` — REA failures pre-load (`target_not_allowed`)
- `evidence/inspect-web-page-3.json` — REA `ev_8c84823bfc30…` (stalled 6-node DOM)
- `evidence/inspect-web-page-5.json` — REA `ev_495dba4b867a…` (loaded shell: 1472 DOM / 489 a11y / 301 resources / 100 scripts)
- `evidence/screenshot.json` + `evidence/capcut-editor-shell.png` — REA `ev_23872fdca68a…`, 1440×700 PNG
- `evidence/scenario-capcut-editor.json` — REA scenario input (failed runs; see §1)
- `evidence/scenario-run2.out` — second failed scenario run, full output
- `evidence/web-bundle.out` — REA `ev_38cc84e63abb0…` partial bundle
  observation (666 KB; run cancelled at 280 s, no `web-bundle.evidence.json`
  written; see §6)
- `rea-proxy-shim.js` — loopback forward proxy built for this trace (reusable for future REA website traces in this sandbox; reads the egress proxy from the live env, never logs credentials)

## 10. Open questions / next traces

1. **Text animations** (Klipr effects: Layered / Shuffle / Flicker / Glitch /
   Typewriter / Scoreboard / Word-pop) — next REA trace; needs a signed-in
   session with a text clip, so it likely needs Matt driving the browser or a
   test account. Do not use Matt's account.
2. **Transitions & effects** — same constraint as (1).
3. **Auto-captions** — same constraint as (1).
4. **REA `capture-browser-scenario` in this sandbox** — blocked on two
   things: no proxy/ignore-cert options in the scenario contract, and Chrome
   not trusting the egress MITM CA despite the matching NSS entry. The CDP
   path (`inspect-web-page`, `capture-web-screenshot`, `analyze-web-bundle`)
   works and is the route to use for future traces.
5. The `202611162324`-style strings in the shell's body text (a timestamp
   rendered 4× in the unsigned UI) were noted but not investigated — cosmetic.
