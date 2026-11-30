# ACQR activation events — destination-side spec (SPEC ONLY, do not build here)

**Status:** Spec — 2026-11-28. Klipr side (tagging + dashboard read) is
built on branch `feature/acqr-loop`; this document is the contract the
destination products implement in their own repos, under their own
go-ahead. **The loop is NOT complete until this side exists.**

## The one rule

Activation events are written by the DESTINATION product (FridgeSpy,
Budder Buddy, Blue Dream Budder, Squid Ink), never by Klipr. Klipr
tags the post, carries the tag into the link, and reads the events
back. A destination that never writes events is invisible in the
dashboard no matter how many tagged posts point at it.

## Row shape — `public.acqr_events` (one row per event)

Copied from FridgeSpy's table (audit 2026-11-13), which is the
reference implementation. The Klipr-side table is created by
`LOVABLE-PROMPT-acqr-schema.md` with this exact shape.

| Column | Type | Meaning |
|---|---|---|
| `id` | uuid PK | Surrogate key |
| `event_id` | text UNIQUE | Dedup key — see below |
| `user_id` | uuid, nullable | The user the event belongs to. Present on EVERY row, free users included |
| `acqr` | text | Campaign tag WITHOUT `?acqr=`, e.g. `ugc-budder-jar-01-clip-savage`. Last-touch: the tag on the link the user signed up from |
| `event` | text | One of the event names below |
| `source` | text, nullable | `utm_source` when known, else `'attributed'` |
| `meta` | jsonb | UTM fields (`utm_medium`, `utm_campaign`, `captured_at`) + event-specific detail |
| `created_at` | timestamptz | When the event happened |

**Dedup:** `event_id` is unique; writers upsert on it and treat a
unique violation as "already recorded". Convention:

- signup: `signup_<user_id>`
- activation: `<event>_<user_id>` (e.g. `first_item_added_<user_id>`)
- purchase: `purchase_<transactionId>`

**Write path:** server-side only — DB trigger or service-role server
function. Never trust a client-supplied `user_id` (FridgeSpy's
`reconcileOAuthAttribution` derives it from verified auth claims).
Failures must never break signup or purchase: swallow the error, log
it, keep the user moving (FridgeSpy's OAuth reconcile does exactly
this).

**Free users need an attribution row too.** FridgeSpy's
`acqr_attributions` table is backfilled only by the Paddle webhook at
purchase time, so any reporting that joins it silently excludes every
free user. The `signup_completed` row in `acqr_events` is the
free-user record — it is written for every signup, paid or free, and
is the row the dashboard counts. Do not gate event writes on paid
status.

**Never overwrite the visitor's tag.** FridgeSpy's demo-reminder flow
hardcodes `DEMO-001` and overwrites whatever campaign brought the
visitor (audit finding A) — that campaign becomes unmeasurable past
email capture. A destination must carry the visitor's actual tag
through every step (demo, reminder email, OAuth redirect) and never
substitute a hardcoded one.

**First-touch vs last-touch:** `acqr_events.acqr` is last-touch (the
tag on the signup link wins). If a destination also keeps a first-touch
store, campaign reporting must pick one source and say so — do not
mix them silently.

## Event names

| Event | Meaning |
|---|---|
| `signup_completed` | Account created from a tagged link |
| `first_item_added` | First item / entry created |
| `first_recipe_generated` | First recipe generated |
| `cook_session_started` | A guided Cook With Me session started |
| `cook_session_completed` | A guided Cook With Me session finished |
| `daily_driver_used` | Daily Driver briefing delivered / used |
| `trial_started` | Trial started |
| `activated` | Activation threshold met (see FridgeSpy: 5 items + one action) |
| `purchase_completed` | Paid purchase (Paddle/Stripe webhook) |

## Per destination

### FridgeSpy — concrete list (from the Nov 13 audit)

Already written today: `signup_completed` (DB trigger on email
signup + OAuth reconcile server function, all three signup paths
carry `?acqr=`) and `purchase_completed` (Paddle webhook).

Missing — this is the work:

1. `first_item_added` — exists in `activity_log` (`receipt.functions.ts`), never written to `acqr_events`. Write the row when the first item lands.
2. `first_recipe_generated` — exists in `activity_log` (`recipes.server.ts`), never in `acqr_events`.
3. `cook_session_started` — MISSING entirely. Only completion-adjacent kinds exist (`cooked-guided`, `cooked`). Add a start event with a session id so start → completion can be matched.
4. `cook_session_completed` — PARTIAL. `cooked-guided` is written but has no session id, step, or duration. Promote it to a real `acqr_events` row carrying the session id.
5. `daily_driver_used` — opt-in state exists; briefing delivery / interaction is unverified in code. Confirm what "used" means, then write the row on delivery or first interaction — pick one, document it.
6. `trial_started` — derivable from `subscriptions.status='trialing'` but no event exists. Write it when the trial starts.
7. `activated` — MISSING. FridgeSpy's activation is 5 items + one action; no flag or event exists anywhere. Define it once (count items + check `activity_log`), write it once per user.

FridgeSpy's CRM dashboard already joins `user_attribution` +
`activity_log` + `items` + `subscriptions` into a 7-step funnel — it
must be extended to read `acqr_events` so the funnel splits by ACQR
experiment ID instead of only by `utm_campaign`.

### Budder Buddy / Blue Dream Budder / Squid Ink — pattern, list TBD

Same row shape, same write-path rules, same free-user rule. The
concrete activation list is the destination owner's to name before
building — do not invent product-specific events here. Minimum viable
list per destination:

- `signup_completed` (from the tagged link — reuse FridgeSpy's
  capture pattern: snippet/localStorage → signup metadata → trigger
  or reconcile function)
- one first-meaningful-use event (the destination's equivalent of
  "first item" — first order, first saved item, first booking step)
- `activated` (the destination's own threshold, defined in one place)
- `purchase_completed` (payment webhook; Squid Ink: deposit taken)

Each destination documents its list in its own repo before writing
code, the same way FridgeSpy's list above comes from its audit.

## What "done" looks like (per destination)

1. Tagged signup writes `signup_completed` (verified live: sign up
   from `?acqr=<tag>`, confirm the row).
2. Each activation above writes its row exactly once per user
   (`event_id` dedup verified by triggering twice).
3. Free users appear in `acqr_events` — a free signup with no purchase
   still has its `signup_completed` row.
4. Klipr's Studio dashboard shows the tag with signups / activations /
   purchases (not just reach) — that is the moment the tracking claim
   stops being empty for that destination.
5. No hardcoded tag anywhere in the destination's demo / reminder /
   OAuth paths (the DEMO-001 lesson).

## Explicitly not this spec

- Klipr never writes `acqr_events` and never calls a destination's
  write path.
- No RNKR / MRKTR handoff exists in FridgeSpy (audit item 7 — zero
  matches repo-wide). If a handoff is wanted, it is a separate design,
  not part of the activation-event work.
- GA4 custom events are out of scope — FridgeSpy's `track()` has zero
  call sites; all funnel reporting comes from Supabase.
