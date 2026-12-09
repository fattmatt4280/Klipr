# Lovable prompt — Klipr: Pain Point Director mode (pain-point research + real ad script)

> Relabeled 2026-11-30: this is the original Director, now **Pain Point
> Director**. The new sub-director is **Story Director** — see
> `~/workspace/klipr/docs/LOVABLE-PROMPT-klipr-director-story.md`.

Paste this into Lovable as-is. This adds ONE new mode to the Klipr
app: "Director". It does NOT rebuild the editor, the renderer, or
any server endpoint. The full director spec is
`~/workspace/klipr/docs/VIDEO-DIRECTOR.md` — follow it, do not
re-invent it. If anything in this prompt conflicts with that spec,
the spec wins.

## What Director is

A brief goes in. Deep pain-point research comes out, ranked on a
scorecard. Then a real ad script comes out, written from the
#1 pain theme in the audience's own words. Then that script goes
into Manual / Auto editor. No script without research. No
generation without Matt approving the script + the cost.

Formats: UGC ad, commercial-style, founder story, talking head,
and "other" (free text). Platforms: IG Reel / TikTok / Facebook,
9:16. Lengths: 8s / 15s / 25s / 60s.

## Step 0 — inspect first, do not guess (mandatory)

Before writing any Director code, inspect what actually exists
and report it in your reply:
- How the app already calls AI today (Lovable AI gateway /
  server function / Edge Function — exact file + function name).
  Director research + scripting MUST reuse that exact path.
  Do NOT invent a new AI provider, a new API key, or a new
  research endpoint. If the existing path cannot do live web
  search with citations, say so plainly and stop — do not fake
  research results.
- How projects / brands / assets are already stored (Supabase
  tables + Contabo `assets` / `projects` — exact names from the
  live code). Director briefs, scorecards, and scripts must save
  to the existing project record, not a new table, unless no
  project record exists — then say so first.
- How Manual / Auto editor already receives a script / shot list
  today, if it does at all. Director must hand off through that
  exact path. Do not build a second editor.
- Where the Klipr user token / brand are read from today
  (`kliprMediaFetch` / `KLIPR_API_TOKEN` server-side, session
  brand). Reuse that. Do NOT hardcode a token, do NOT put it in
  client code, do NOT log it.

If any of the above does not exist in the live code, say so and
stop — do not guess a research API, a storage table, or a
handoff path.

## What already exists (do not rebuild or break)

- Supabase integration (project qexvqansnxsohgpxhhvh); saves go
  to Supabase for instant display, background save to Contabo.
  Keep that split exactly as it is.
- Manual editor with timeline (trim / split / drag reorder /
  playhead-preview sync) — do not change it. Auto render,
  Voicebox, posting, metrics, templates, asset search, Pixabay,
  and Import from link (`POST /media/fetch`, shared helper
  `fetchLinkAsset` in `src/lib/link-fetch.ts`) — do not change
  any of them.
- Auth/token handling stays as it is. Do not invent new Contabo
  server endpoints.

## Feature — Director mode, in 3 steps (with hard gates)

Add a "Director" tab / mode next to Manual / Auto, at the top
level of the app (not buried in a settings page).

### Step 1 — Brief (gate: no research without a complete brief)

One form, all fields required unless marked optional:
- Brand (current brand, read-only, from session)
- Product / offer (exact name, price, link, what it does)
- Audience (who, where they are, what they already believe)
- Platform (IG Reel / TikTok / Facebook) + Length (8s / 15s /
  25s / 60s) + Format (UGC / Commercial / Founder story /
  Talking head / Other)
- Goal (one: clicks / follows / bookings / sales / signups)
- CTA (exact words, link, offer, deadline)
- Cost ceiling for generation (number, $ — confirm before any
  paid generation; default to $0 ffmpeg demo for tests)
- Constraints (free text — e.g. BBP for tattoo footage,
  own-content only, no real-person likeness without consent)

If a required field is empty, the "Start research" button stays
disabled and the missing field is highlighted. Do NOT guess the
offer, the price, or the CTA.

### Step 2 — Pain-point research + scorecard (gate: no script without an approved scorecard)

On "Start research", run the research through the existing AI
path (Step 0) and show the results in the app, with sources:

**Pain-point mining — free public sources only.**
Collect 30-50 raw pain points, then cluster into 5-8 themes.
Sources, in order: Google search (targeted queries with
"frustrated" / "struggle" / "hate" / "wish" / "can't" /
"problem", plus `site:reddit.com`, `site:quora.com`, forums);
Reddit threads (relevant subreddits, Top all-time + past year
and Hot, post AND top comments, with subreddit, upvotes,
comment count, date); other free public forums (Quora, niche
forums, public Facebook groups read-only, Amazon / shop reviews,
YouTube + TikTok comments, People Also Ask). No paid tools, no
login-required scrapers, no private groups. If a source cannot
be opened / linked, it does not count — do not cite it.

For each raw point capture: verbatim quote (their words, not a
paraphrase), source link, subreddit / forum, thread title, date,
upvotes / likes / comment count, who said it, and what they
already tried. A theme with one quote is an anecdote, not a
theme — it does not drive the script.

**Scorecard — rank every theme 1-5, weighted, no vibes.**
Show one table, editable by Matt (he can change a score, the
total re-ranks live):

| Criterion | Weight |
|---|---|
| Frequency (how often it shows up) | x3 |
| Intensity (emotional / urgent language) | x3 |
| Product fit (how directly this product solves it) | x3 |
| Specificity (concrete, filmable moment?) | x2 |
| Audience size | x2 |
| Visual / hookable (showable in first 2s?) | x2 |
| Competition gap (underserved?) | x2 |
| Recency (still posted about now?) | x1 |

Total out of 90. Rank the themes, keep the top 3, build the
angle from #1. If #1's product fit is <3, show a plain warning:
"This product does not solve the biggest pain well — use the
highest-fit theme instead." Do not force it.

Also in Step 2, show: the product mapped to the pain themes
(each feature → theme it solves, or "solves nothing on the
scorecard" and left out), 5-10 proven reference videos in the
same lane (link, hook verbatim, structure, which pain theme
they hit, why it worked — views only if public, otherwise say
so), competition mapped to the scorecard (which themes they own
/ ignore), and a claims table (claim → source → verified / cut).
Every number in the research must have a link or be marked
unverified. Never invent a stat, a review, or a result.

**Gate:** Matt taps "Approve research" on the scorecard (or
edits it first). Until then, Step 3 stays locked.

### Step 3 — Script + direction (gate: no generation without script + cost approval)

On approved research, generate the script through the existing
AI path, in the format picked in Step 1:

- **UGC ad:** Hook (0-2s, audience's words) → Problem →
  Agitate → Solution (product in hand, in use) → Proof (real
  result / review / demo) → CTA (one action, exact words)
- **Commercial:** Cold open / visual hook → World + stakes →
  Product as hero (in use, close-ups) → Transformation →
  Proof → Brand + CTA
- **Founder story:** Origin moment (specific, dated) → Problem
  lived → Turning point → What was built → Why it matters now →
  Invitation / CTA
- **Talking head:** Hook to camera (0-2s) → One idea, one story
  → Evidence (show, don't tell) → Reframe / takeaway → CTA

Script output, all in the app, editable by Matt:
- Full script, timed second-by-second, with on-screen text
  (≤6 words, hook text first 2s only) and a shot list
- 3 hook options, ranked, with why each works (from the #1
  pain theme's verbatim quotes)
- Sound direction (trending sound if any, or original audio —
  never baked in, pick in-app so the platform links it)
- B-roll / base-clip list (Klipr `base_clips` first, then
  Pixabay, then what must be shot / generated — with cost)
- Generation plan (model, template, reference photo — with the
  cost ceiling from Step 1 shown next to it)
- What NOT to do (claims cut, formats avoided, and why)

Voice: punchy, entertaining, never formal/resume-like. For
Matt's brands, "Fatt Matt" in content, never his real name.
For other brands, that brand's voice.

**Gate:** Matt taps "Approve script" — then, and only then,
a "Send to editor" button appears. It hands the approved script
+ shot list to Manual / Auto editor through the existing handoff
path (Step 0). No auto-generation, no auto-publish, no render
starts from Director itself.

Save the brief + scorecard + approved script to the project
record (Step 0), so it can be reopened, edited, and re-used.
Show the saved Director projects in a list, with brand, format,
date, and status (Brief / Research / Script approved / In editor).

## Out of scope for this prompt

- No new Contabo server endpoints, no new Supabase tables
  (unless Step 0 proves no project record exists — then say so
  first), no new AI provider or API key, no paid research tools.
- No changes to Manual / Auto editor, Auto render, Voicebox,
  posting, metrics, templates, asset search, Pixabay, or
  Import from link (except the existing handoff into the editor).
- No generation inside Director, no auto-publish, no removal
  of the approval gates, no open-to-any-link mode, no invented
  claims / stats / reviews.
- No new text effects, transitions, filters, or audio tools.
- No token storage changes, no new auth flow.

## Done when

- Director tab exists next to Manual / Auto, with Brief →
  Research → Script steps, gates enforced (Step 3 locked until
  research approved, "Send to editor" hidden until script
  approved).
- A complete brief for a real product (use FridgeSpy as the
  test brief if no other is given) produces a scorecard with
  5-8 themes, each with verbatim quotes + source links, ranked
  by the weighted total, top 3 kept, #1 driving the angle.
- The script for that brief follows the picked format, is timed
  second-by-second, has 3 ranked hooks, a shot list, sound
  direction, B-roll list, and a generation plan with cost shown.
- Every claim in the research + script has a source link or is
  marked unverified / cut. No invented stat, review, or result
  appears anywhere.
- The approved script hands off to Manual / Auto editor through
  the existing path, and the brief + scorecard + script are
  saved to the project and reopenable.
- All existing tests pass, with new tests for the scorecard
  ranking (weights, total out of 90, re-rank on edit) and for
  the gates (Step 3 locked, send-to-editor hidden until approval).
- Existing uploads, timeline, Supabase display, background
  server save, Import from link, and reference analysis all
  still work exactly as before.
