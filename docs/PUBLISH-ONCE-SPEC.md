# Klipr — Publish Once Spec (v1)

Nov 27, 2026 · draft, not approved · PARKED for the future — Matt, Nov 27: clean up the app first and get the workflow generating publish-worthy content first; Publish Once / Workflows / Autopilot only after that.

## Why

Socialaize's whole pitch is "post once, publish everywhere, on autopilot."
Klipr already has the harder half — reference-driven scripts (Director),
brand kits, templates, chat-to-edit — but no way to get a finished render
out to more than one place without doing it by hand in each app.

Publish Once is that missing half: one approved render becomes the right
version for each connected account, goes out on a schedule, and reports
back with a live link. It is a distribution feature, not a generation
feature. It does not change how a video is made.

## What v1 does

1. **Connect accounts.** Per brand, per platform, through the platform's
   official OAuth login. No scraping, no shared logins, no posting to an
   account the user has not connected themselves.
2. **Adapt per platform.** One render + one caption draft becomes a
   per-platform version: caption length and hashtags, title, aspect,
   and format (Reel vs feed video vs Short). The user sees each version
   before anything goes out.
3. **Schedule.** Post now, or pick a time per destination. One queue for
   the whole brand, with drag to reschedule.
4. **Publish + verify.** A worker publishes each destination, then checks
   the live post exists and records its URL. A destination that fails
   stays failed with the platform's reason — it is never silently marked
   as posted.
5. **Report back.** Every publish lands in the project's history with the
   live link, and the link carries the project's ACQR tag so a signup or
   purchase can be traced back to the video that drove it.

## Platforms

- **v1: Instagram + Facebook first.** One Meta OAuth flow covers both,
  Matt's accounts are IG/FB-first, and Meta's APIs support scheduling.
- **v2: TikTok + YouTube.** Different auth, different upload rules,
  different caption/title handling.
- **Later: X, LinkedIn.** Only if a brand actually asks for them.

## Guardrails (locked unless Matt says otherwise)

- **Nothing publishes without approval.** Every publish is a draft until
  Matt taps approve, per destination. This is his standing rule.
- **Auto-publish is opt-in per workflow, default off.** It only exists
  inside Workflows (the next slice), never on a one-off publish.
  Matt DOES want auto-create-post in the future — gated on trust and a
  very repeatable process, not a date. Until that gate is met, approval
  stays manual.
- **Tokens are per-user, encrypted, refreshable.** A revoked token
  disables that destination and says so plainly; it never blocks the
  other destinations.
- **Official APIs only.** If a platform has no publishing API for a
  format, Klipr says so and offers copy-and-post instead of faking it.
- **No fake numbers.** Views/likes/saves start at zero and come from
  the platform. Nothing is seeded.

## Data model (new tables, same RLS rules as the rest of Klipr)

| Entity | Key fields |
| --- | --- |
| Social connection | brand_id, platform, account handle, OAuth token (encrypted), token expiry, status |
| Publish job | project_id, render_id, status (draft / scheduled / publishing / published / failed), scheduled_at |
| Publish target | job_id, platform, account, caption, hashtags, title, aspect, status, live_url, error |
| Publish history | project_id, platform, live_url, published_at, acqr tag |

## Flow

1. Render approved in the editor (existing approval gate, unchanged).
2. User picks destinations for that render. Klipr shows the adapted
   caption + format for each, editable per destination.
3. User picks now or a time per destination, then approves.
4. Worker publishes in order, verifies each live URL, writes history.
5. Failures surface in the job with the platform's error and a retry
   button. Retries never double-post: a target with a live URL is done.

## Cost

Publishing and scheduling cost nothing in AI credits — no generation
happens here. Generation (Director, scripts, b-roll, voiceover) keeps
its existing credit costs. Show the cost before spending, as everywhere
else in Klipr.

## Out of scope for v1

- Workflows / Autopilot (repeatable scheduled generation) — next slice,
  builds on this one.
- Analytics dashboard — v2, once live URLs and platform stats exist.
- X / LinkedIn publishing.
- Auto-replying to comments or DMs.
- Any change to how videos are generated, scripted, or edited.

## Acceptance tests (before Matt calls it done)

1. Connect a real IG + FB account in the Lovable app, publish one
   finished render to both from a single approval, and open both live
   URLs from inside Klipr.
2. Schedule a post for a later time; it goes out at that time, not early.
3. Disconnect one account mid-queue: the other still publishes, the
   disconnected one fails loudly with a clear reason.
4. A failed publish never shows as published, and retry does not
   double-post.
5. Lovable's own tests do not count as verification — Matt (or a live
   run on his connected accounts) confirms each of the above.

## Open decisions for Matt

1. **Platform order:** IG + FB first, or TikTok first?
2. **Caption rules:** per-brand defaults (hashtag count, first-comment
   hashtags on IG, link-in-bio CTA) — set once per brand, or edit every
   time?
3. **Auto-publish:** keep default off, or allow it for one trusted brand
   once v1 is proven?
4. **Build route:** Lovable prompt (like Director) or build in git?
