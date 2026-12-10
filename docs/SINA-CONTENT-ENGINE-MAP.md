# Sina's content-engine → Dajavue map

Source: Big Sina (@sina.growthtech) TikTok "how to ORGANICALLY SCALE A COMPANY with AI AGENTS" (91s, 4,569 plays) + his public structure at aiforsavages.fyi — `~/sina/content-engine` + `CLAUDE.md`.
Mapped Dec 6, 2026. No build yet — this is the map only.

## Sina at a glance

One folder, one agent, file-based rules. A run = one slot in a brand's
`schedule.yaml` = one skill, one piece of content, adapted for each account.
Cron triggers the agent → it queries an LLM Wiki → creates with a skill →
posts via Posterract → records it in a content ledger → learns from analytics.

Loop in his words: 1) agent creates, 2) agent posts via Posterract,
3) content sells the offer.

## Side-by-side

| Sina | Dajavue today | Verdict |
|---|---|---|
| `~/sina/content-engine/CLAUDE.md` — master rules, read first every session; key check, run procedure, what the agent may change | No single master file. Rules live in code + prompts: `app/server.py`, Director prompts, template recipes, `docs/Klipr-Product-Spec.md` (agent: one agent wraps every tool, persistent memory, 2 checkpoints — approve plan, approve final video) | Gap — would be a new `DAJAVUE.md` / run-rules doc, not a rewrite of the agent |
| `brands/<brand>/BRAND.md` — voice, business facts | `Brand` row: name, brand kit, voice guide, business facts, default avatar / voice / scenes / CTA. Built via brand import walkthrough (keep / edit / swap / Idk) | Already have it — DB row, not a .md file |
| `brands/<brand>/accounts/<account>.md` — per-account style file, wins over agent habits | `Social connection` row: platform, OAuth token, verified owner. Per-account style lives as `Style profile rule` per brand, not per account | Partial gap — no per-account style file. Sina's rule ("style file wins") is worth copying |
| `brands/<brand>/schedule.yaml` — slots; a run is one slot | Nothing. Publish Once spec has `Publish job` + `Publish target` with `scheduled_at`, but Publish Once is PARKED (Nov 27: clean up first, publish-worthy content first) | Biggest gap — no schedule, no cron-triggered runs |
| `skills/<skill>/SKILL.md` — one instruction file per skill | `video_templates` table: slug, name, template_body, placeholders, source_entry, cost. Plus swap lanes (separate from general templates) | Same idea, different shape. Sina = instruction file; Dajavue = JSON recipe + model prompt |
| UGC Skill | UGC lane — character swap into a proven video (FLUX Video Edit, $0.03/s, text-described character only, no image refs) | Direct match |
| Character Skill | Character Swap engine, proven Nov 29 (Mila into @hannahbentley Mellow Sleep video) | Direct match |
| Trending News Skill / `trending-news-character` | No direct skill. Closest: Viral lane (recreate proven formats) + Director research (30–50 raw pain points → 5–8 themes → script) | Gap — trending-news skill doesn't exist as a lane |
| Multiple Talking Characters | No equivalent | New skill if wanted |
| `content/<brand>/<YYYY-MM-DD>/<HH-MM>-<skill>/` — `meta.yaml` + media + `caption.md` (base caption) | `Project` (brief, template, inputs, EDL, render status) + `Render` (file path, credits, cost) + `Post` | Already have it — DB rows, not a folder. Sina's `meta.yaml` = Project + Render + `acqr_events` |
| `posting/API.md` — post via Posterract, fresh idempotency key per request | Posterract equivalent = Publish Once (parked) + TikTok draft endpoint `POST /tiktok/draft` (built Nov 30, NOT deployed) + `app/tiktok_draft.py`. IG/FB first in Publish Once v1 (one Meta OAuth covers both) | Gap — distribution exists as spec + a draft endpoint, not a live Posterract |
| `logs/<YYYY-MM>.md` — one line per post | `external_posts` + `metric_snapshots` (views, likes, comments, shares, saves, reach, follows, profile visits, avg watch time, completion rate, hours since post) + `Credit ledger` | Dajavue is stronger here — real tables, not a markdown log |
| LLM Wiki — knowledge base for IG, TikTok, YouTube Long/Shorts, X, LinkedIn, Threads | No wiki. Closest: brand import (site/socials → kit/voice/facts), reference-video library (20–30 refs per template, trait breakdown), Director pain-point research | Partial — knowledge exists, scattered across three places |
| VPS + cron + Postgres backend | VPS already hosts app / DB / storage / job queue / FFmpeg, no GPU, generation via APIs as queued jobs (`app/queue.py`, `app/worker.py`: vision analyze, render, ffmpeg_effect, media_fetch) | Same hosting shape. Cron-triggered agent runs are the missing piece |
| Posterract analytics → content-type scorecard | ACQR: tag stored at signup for all users, activation = first completed swap/render, Studio dashboard reads `acqr_events`, posting package = caption + hashtags + tag as plain text. Shop sales explicitly unverified (stay in Seller Center) | Dajavue is stronger on conversion (post → signup → activation); Sina is stronger on per-post / per-platform content scoring |

## Honesty rules — direct carry-over

Sina's `CLAUDE.md` honesty section maps 1:1 to Dajavue's existing guardrails:

- `202 Accepted` / "scheduled" is not "live" → Publish Once: worker verifies the live URL, records it; a destination that fails stays failed with the platform's reason, never silently marked posted.
- Never retry a 4xx blindly, never claim it went out → same.
- If a skill cannot finish (no footage, blocked source, tool missing), stop the run, say why, do not post a half-made piece → Dajavue: no generation until plan is complete and brief approved; Director gates (research → script → editor).
- Agent may change only `content/` and `logs/`; nothing under `brands/`, `skills/`, `scripts/` unless asked → Dajavue: RLS from day one, templates are library content, brand kit changes only via the walkthrough.

## What NOT to copy

Sina's autopilot. His cron fires, agent creates, agent posts, no human in the loop.

That violates Matt's locked rules:
- Nothing publishes without approval, per destination. Manual approval stays until auto-create-post is trusted and very repeatable.
- Publish Once / Workflows / Autopilot parked Nov 27 until the app is cleaned up and generating publish-worthy content.
- Dajavue's two checkpoints (approve plan, approve final video) stay.

Copy the structure, not the autonomy. A Sina-style run in Dajavue would still stop at both checkpoints — schedule proposes, Matt approves, then it posts.

## The 3 gaps, in order

1. **Schedule** — no `schedule.yaml` equivalent. Smallest version: a draft queue of slots (brand + time + skill/lane), agent proposes the run, Matt approves, then it executes. No cron auto-post until the Publish Once gate is met.
2. **Per-account style files** — one style file per account, not per brand. Shyftd.ink vs fattmatt.sr vs FridgeSpy already differ in voice; the account file is where that difference should live, and it should win over agent habits (Sina's rule).
3. **Trending-news skill** — no lane that watches trending news and turns it into a character video. Viral lane + Director research cover the research half; the skill that turns a news item into a finished piece is missing.

## First-user brands (from the spec)

Shyftd.ink, fattmatt.sr, FridgeSpy, Budder Buddy, The Quiet Discipline (TBD).
In Sina terms, each gets a `brands/<brand>/` folder: `BRAND.md` (= Brand row), `schedule.yaml` (gap #1), `accounts/<account>.md` (gap #2).
