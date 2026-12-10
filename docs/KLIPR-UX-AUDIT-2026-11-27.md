# Klipr — UX Audit, 2026-11-27

Read-only code + flow audit. No code changed, no live app tested in a browser — this is what the app's own screens and routes say, walked like a first-time user on an iPhone.

Audit base: `~/workspace/screenshot-to-spark-0408`, branch `feature/liquid-glass-ui` at the time of the audit. Note: `git diff main...HEAD` was empty (HEAD is the main base, 57c8a90); the working tree had uncommitted Liquid Glass changes in 5 files only (`src/styles.css`, `src/components/ui/button.tsx`, `src/components/ui/card.tsx`, `src/components/klipr.tsx`, `src/routes/__root.tsx`). Those are visual only. All routes and flows below are unchanged by them.

Spec checked against: `~/workspace/klipr/docs/Klipr-Product-Spec.md` — "Chat is home", "a new user has a finished video within five minutes", "thumb-friendly", "plain language", "fewer decisions, suggest don't ask".

## The 5-minute test — verdict: NO

Matt cannot get a finished video in 5 minutes today, and the app does not show him how to.

The fastest path in the app is Create → Auto: pick 3–6 photos, pick a style, type a CTA word, tap "Make video", wait for the server render, then share it by hand. That path only works if he already has photos in Assets, already knows what a CTA word is, and already knows Auto is the fast path and Manual / Director / Studio are not. There is no guided sample project, no "make your first video" button, no chat home screen, and no sample photos. First open is a Setup screen, then a second sign-in, then 7 tabs with no "start here".

Realistic first-time cost: 10–20 minutes if everything works, longer if he tries Director or Studio first — Director research alone takes 2–10 minutes before any video exists.

## The core job, mapped

There is no ONE obvious path. There are at least five starting points that all claim to make a video:

| Path | What it actually does | Time to a video |
|---|---|---|
| Create → Auto | Pick 3–6 photos, server renders a photo-motion video | Minutes, if photos are already in Assets |
| Create → Manual | Full CapCut-style editor, on-device | As long as editing takes |
| Director | Brief → 2–10 min pain-point research → scorecard → script → send to editor | 30+ min, and still no video until Studio + Editor |
| Studio → campaign → concepts → scenes → Assemble | AI concepts, scene images/video, then converts to an editor project | 30+ min, several credit charges |
| Templates | Fill in a 13-field product form, "Render prompts" — gives you text prompts to copy, not a video | Never, by itself |

Create Auto is the only path that ends in a finished video in one screen. Everything else is planning, research, or prompts. The app never says that.

## First run

1. First open: the root gate (`src/routes/__root.tsx`, `Gate`) shows a spinner, then `ConnectScreen` (`src/components/connect.tsx`) if there is no server token. It says "Setup", "Klipr server is online", "Your access code is kept safely on the server — nothing to type here", and a big button "Connect + load brands". Then pick a brand from a list, tap "Continue". Or tap the small underlined "Skip for now".
2. Then most screens show a second sign-in: `AccountGate` (`src/components/account.tsx`) — email + password, Supabase, "New here? Create an account". This is a different account from the server token in step 1, and nothing explains that.
3. Then the app lands on `/create` (index redirects there, `src/routes/index.tsx`). No welcome, no tour, no sample project, no "your first video" card.
4. Brand setup is split in two places: the session brand picked at Setup (Klipr API brands), and Studio brand profiles (`src/routes/studio.index.tsx`, 8 fields: name, description, audience, benefits, features, colors, tone, CTA). Director tries to match them by name. Nothing explains which brand matters where, and changing one does not change the other.

What can go wrong on first run: server offline ("Klipr server didn't answer" — no fix offered), no brands found ("Connected, but no brands were found" — no fix offered), Supabase sign-in fails (raw Supabase error text shown), email confirmation link required on sign-up with no reminder of which email was used.

## Each main screen, in one sentence

- **Create (`/create`)** — Make a video from photos, Auto (server) or Manual (editor). Next action: pick photos. Confusing: two modes in one screen, a collapsed "Reference breakdown" section, a template section, and AssetLockChips all above the photo picker; "Fluffer / Reveal / Process" styles have no explanation.
- **Director (`/director`)** — Research real audience pain, score it, write an ad script. Next action: fill in a 10-field brief. Confusing: it is research and writing only — no video is made here, and that is only stated in small grey text.
- **Studio (`/studio`)** — Brands, campaigns, and AI concepts. Next action: "New campaign" (disabled until a brand exists) or "New brand" (8-field form). Confusing: "Generated videos" here are just rows of text with an ID, not playable videos.
- **Build (`/build`)** — Reusable building blocks: Templates, Characters, Scenes, Props, Outfits, Voices. Next action: tap a tile. Confusing: it overlaps Templates tab, Library, and Voices — three places to manage the same kind of thing.
- **Assets (`/library`)** — Your photos and videos in folders. Next action: "Add photos". Confusing: two upload paths ("Add photos" and "Photo dump"), tattoo-only folder names as the default categories, and a tiny delete button on every tile.
- **Templates (`/templates`)** — Proven motion templates, filled from a product link. Next action: paste a product link and tap "Fill". Confusing: "Render prompts" produces copy-paste text, not a video, and "Use this template" silently replaces your current manual edit after a browser confirm dialog.
- **Videos (`/videos`)** — Finished Auto renders. Next action: tap one to watch/share. Confusing: no thumbnails, just a play icon and the CTA word as the title.
- **Creations (`/creations`)** — Saved manual exports and voiceovers. Next action: download or "Use for post". Confusing: this is the second "finished videos" list — Auto renders live in Videos, manual exports live here.
- **Editor (Manual mode in Create)** — Timeline editor with clips, text, music, effects, chat-to-edit. Next action: add a clip. Confusing: ~30 toolbar icons, no tour, no labels on most of them.
- **Post (`/post`)** — Only reachable after an editor export: save/share the file, then log where you posted it by hand. Next action: "I posted it". Confusing: Klipr does not post anything — "we'll track it" is just a manual log entry.

## Ranked findings

### P0 — blocks a first video, or makes Matt give up

**P0-1. No onboarding, no sample, no "start here".** No guided sample project, no chat home (spec says chat is home; the app opens to `/create`), no first-run checklist. A new user lands on a screen with a mode switch, a template library, a reference breakdown, a photo picker, styles, a CTA field, and asset locks — with no order that says "do this first". Fix: one "Make your first video" card on first open that runs Create Auto with sample photos and a pre-filled CTA.

**P0-2. Two sign-ins and two brand systems.** Server token gate at first open, then Supabase email/password on most tabs, then Studio brands that are separate from the session brand. Sign-out is also in two places (header menu, and "Sign out of my media" at the bottom of Assets). Fix: one sign-in, one brand picker, shown once; hide the second gate behind it.

**P0-3. Create Auto — the fastest path — is silently blocked.** "Make video" stays disabled until 3–6 photos are picked (exact count if a template is chosen) AND a CTA word is typed, but the button gives no reason when disabled. Photos must already be in Assets; the empty state just says "Add photos in Assets first". "CTA word" is never explained on the screen ("People comment or DM this word" is the only hint, under the field). Fix: show the missing step on the disabled button ("Pick 3 photos" / "Add a CTA word"), and let the user add photos from inside Create.

**P0-4. Director → Studio → Editor is a maze with no map.** Director brief (10 fields) → research (2–10 min, polling every 8s) → scorecard (5–8 themes × 8 criteria, each scored 1–5 by hand) → approve → script → "Send to editor" → Studio campaign → concepts → scenes → "Assemble" → Manual Editor → export → Post. No progress map, no "you are here", no saved resume state surfaced — returning to a half-finished Director project means re-reading the scorecard to remember where you were. Fix: one progress strip across the whole chain (Brief → Research → Script → Edit → Export → Post) that is visible on every step.

**P0-5. No credit balance, no dollar cost, no preview before spending.** Buttons show a cost ("Start research · 25 credits", "Write script · 5 credits", "Generate 3 concepts · 5 credits") but there is no balance anywhere in the app, no dollar value for a credit, and no total before a multi-step flow. Create Auto never shows its cost at all (pricing list says `auto_render: 20` credits, `src/lib/credits/pricing.ts`). A user can burn 25 credits on research and only then learn the script, scenes, and video each cost more. Fix: show balance in the header and the full cost of the next step on every paid button.

**P0-6. The Manual Editor is CapCut-complex with no guide.** `src/components/editor/Editor.tsx` is 1,084 lines with ~30 toolbar icons (split, speed, keyframes, segmenter, AI transition, silence-cut, shot search, chat-edit, storyboard/timeline toggle). No first-run tour, no labels on most tools, and destructive actions use raw browser dialogs (`window.confirm("Replace the current manual edit…")`, `window.confirm("Start a new draft? …will be replaced")`). Fix: hide advanced tools behind one "More" sheet, label the 5 core tools, and replace confirm dialogs with an in-app undo.

**P0-7. Finished videos live in two places, and posting is manual.** Auto renders are in Videos (`/videos`), manual exports are in Creations (`/creations`), and Studio's "Generated videos" is a third text-only list. Posting is never done by Klipr: the Post screen asks the user to post by hand and then log it ("I posted it"). Fix: one "My videos" list for every finished video, with the same watch / share / log-posted actions on each.

### P1 — confusing, but workable

**P1-1. Tab labels don't match what they do.** 7 tabs: Build, Assets, Create, Templates, Studio, Director, Creations. "Build" and "Templates" overlap, "Studio" and "Director" both plan videos, "Create" holds both Auto and Manual, "Videos" is not a tab at all (only reachable from Creations' "Auto renders" section or after a render). Fix: 4 tabs — Create, Library, Studio, My videos — and move Director inside Studio.

**P1-2. Jargon on screen.** "credits" with no dollar value, "ACQR" ("Campaign performance will appear here once ACQR is connected", Studio), "Supabase" ("No templates came back from Supabase for this account. Try signing out and back in", Templates), "CTA keyword" (Videos/Post logging), "blueprint / render_id / serverId" in error details. Fix: replace every user-facing instance with plain words, and hide technical details behind "Details" only where they already are.

**P1-3. Library has two upload paths and tattoo-only folders.** "Add photos" (one folder at a time) vs "Photo dump — add a whole gallery" (label every photo, with a category dropdown per photo). Default folders are tattoo categories (`src/lib/api.ts` CATEGORIES), which makes no sense for FridgeSpy or Budder Buddy. No search anywhere in the app. Fix: one upload button, folders named by the user, add search to Assets.

**P1-4. Templates give you text, not a video.** The Templates tab's main action is "Render prompts" — it renders copy-paste shot prompts, and "Use this template" drops those prompts into the Manual Editor as a blank project. A user expecting a video gets homework. Fix: label it "Get shot prompts" and show "this does not make a video" on the card.

**P1-5. Reference Breakdown is buried and unexplained.** In Create, it is a collapsed section under the template area. It asks the user to attest ownership (checkbox, no plain-language explanation of why) and to upload or link a reference video, then produces a saved template. Nothing says when to use it or what it costs (5 credits). Fix: move it out of Create into Templates, with one line saying what it is for.

**P1-6. Errors show the API, not the fix.** `ErrorNote` (`src/components/klipr.tsx`) shows "POST /projects → 500" style details, and several flows use raw `alert()` / `prompt()` / `confirm()` (folder creation, delete, move failures in Library; video open failures in the Editor). Several errors have no next step at all ("Klipr server didn't answer", "Connected, but no brands were found"). Fix: every error gets one plain sentence plus one button that fixes or retries it.

**P1-7. Long jobs give no safe way to leave.** Auto render polls every 3s forever with no timeout and a full-screen "Making your video…" block; scene video polls every 5s up to 120 times (10 min) with only "The video is taking too long. Check Assets later" at the end; Director research is the only one that says "You can leave this page; it picks up when you come back". Fix: every long job gets a background state, a progress %, and a "we'll tell you when it's done" path.

**P1-8. No help, no search, no undo outside the Editor.** No help screen, no FAQ, no tooltips, no search in Assets / Templates / Creations. Undo exists only inside the Manual Editor (60-step history); everywhere else a tap is final, including deletes (browser confirm only). Fix: add one Help entry in the header menu and undo for delete/archive actions.

### P2 — polish

**P2-1. The 7-tab bar is cramped.** `src/components/klipr.tsx` TabBar uses 7 columns with `text-xs` labels and 24px icons; the active tab is only a color change. Fix: fewer tabs (see P1-1) and a bolder active state.

**P2-2. Small tap targets.** Score buttons in Director are 28px, the Library delete button is 32px, Director pills are `py-1.5`. Spec says thumb-friendly. Fix: minimum 44px on every tappable control.

**P2-3. Videos list has no thumbnails.** Just a play icon and the CTA word as the title (`src/routes/videos.index.tsx`). Two videos with the same CTA word look identical. Fix: show the first frame as a thumbnail.

**P2-4. Studio "Generated videos" shows an ID, not a video.** A mono `ID <uuid>` line with format/duration text and no play button (`src/routes/studio.index.tsx`). Fix: link each row to the video in Creations.

**P2-5. Post screen promises tracking it does not do.** "Post logged — we'll track it" — there is no analytics pull; it is a manual log row. Fix: change the copy to "Logged — add the link so you can find it later".

**P2-6. Feedback is icon-only and easy to miss.** On the video page, thumbs-up is an icon with no label, thumbs-down opens a panel; the other chips ("I posted it", "+1 inquiry") are the only ones with words. Fix: label every feedback chip.

## What's missing that a new user would expect

- A first-run walkthrough or sample project (spec promises it; it does not exist in code — no "sample", "tutorial", "onboarding", or "help" screen was found; the only "example" is a paste-script example inside a Studio concept).
- Search (Assets, Templates, Creations, videos).
- A credit balance and a dollar cost before generating.
- A preview before spending credits (Auto render has no preview step).
- In-app publishing (posting is manual + log-it-yourself; Publish Once is parked, correctly, until the generation workflow works).
- Undo for deletes/archives outside the Editor.
- A Help entry point anywhere in the app.

## Recommended first 5 fixes, in order

1. **One "Make your first video" flow.** First open → sample photos + pre-filled CTA → Create Auto → finished video. This alone fixes the 5-minute test. (Fixes P0-1, P0-3.)
2. **One sign-in, one brand.** Merge the server gate and the Supabase gate into a single sign-in, and make Studio brands and the session brand the same picker. (Fixes P0-2.)
3. **Show the cost and the balance everywhere.** Header balance, full step cost on every paid button, and the Auto render cost on "Make video". (Fixes P0-5.)
4. **One "My videos" list.** Merge Videos + Creations + Studio generated-videos into one list with thumbnails and the same actions. (Fixes P0-7, P2-3, P2-4.)
5. **A progress strip for Director → Studio → Editor.** Brief → Research → Script → Edit → Export → Post, visible on every step, with resume state. (Fixes P0-4.)

Do not start with a visual refresh alone: the Liquid Glass work in progress changes how the app looks, but none of the P0s above are visual — they are "where do I start, what does this cost, and where did my video go".

## Counts

- P0: 7
- P1: 8
- P2: 6
- Total: 21 findings
