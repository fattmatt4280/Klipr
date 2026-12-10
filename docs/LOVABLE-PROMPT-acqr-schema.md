# Lovable prompt — Klipr: ACQR schema (acqr_tag + acqr_events table)

Paste this into Lovable as-is. It adds the two database pieces the ACQR
loop needs. It changes NOTHING in the UI and deploys nothing — the app
code that reads these already exists on branch `feature/acqr-loop`
(`src/lib/acqr.ts`, `src/components/acqr-dashboard.tsx`) and handles
both pieces missing gracefully, so this prompt is safe to paste before
or after that branch merges.

## Why

Klipr's swap lanes (spec `SWAP-LANES-SPEC.md` §6) track a video through
signup → activation → purchase — that is the differentiator over
Higgsfield/OpenArt, which end at the download. Today Klipr has no ACQR
loop at all: no tag field, no events table, and the Studio page says
tracking is coming. This prompt adds the schema; the destination apps
(FridgeSpy, Budder Buddy, Blue Dream Budder, Squid Ink) write the
activation events later, per `ACQR-ACTIVATION-EVENTS-SPEC.md` — that is
a separate job in each destination repo, NOT this prompt.

## What already exists (do not rebuild or break)

- `external_posts` and `metric_snapshots` tables exist (in the generated
  Supabase types). Posts are written by the Contabo Klipr API
  (`POST /external_posts`); the app reads posts + snapshots through the
  Supabase client.
- `acqr_events` does NOT exist yet — this prompt creates it.
- `external_posts` has NO `acqr_tag` column yet — this prompt adds it.
- The app code already tolerates both missing: `fetchAcqrPerformance`
  retries the posts read without `acqr_tag` on error 42703 and treats a
  missing `acqr_events` table (42P01) as "not connected", showing the
  honest empty state. Do not change that code.
- Do NOT hand-edit `supabase/migrations/` or `drizzle/` — use Lovable's
  normal schema flow for everything below, and regenerate the Supabase
  types afterwards so `acqr_events` appears in
  `src/integrations/supabase/types.ts`.

## Changes

### 1. `acqr_tag` on `external_posts`

```sql
ALTER TABLE public.external_posts ADD COLUMN acqr_tag text;
CREATE INDEX external_posts_acqr_tag_idx ON public.external_posts (acqr_tag);
```

- Nullable, no default — every existing row stays NULL, which the app
  reads as "untagged". The tag format is fixed in `src/lib/acqr.ts`:
  `?acqr=<lane>-<video-slug>-<page>`, e.g.
  `ugc-budder-jar-01-clip-savage`. Lane is `ugc` | `product` | `viral`.
- NOTE: the Contabo server's `record_external_post` does not accept
  `acqr_tag` yet — it will ignore the field until its own update (a
  separate Termius/server job). Adding the column here does not break
  the server: its INSERT lists its columns explicitly and will keep
  working with the new column NULL.

### 2. New table `public.acqr_events`

Row shape copied from FridgeSpy's `acqr_events` (audit
`~/workspace/fridgespy-growth/acqr-audit-2026-11-13.md`), so the
destination-side writers and this dashboard agree:

```sql
CREATE TABLE public.acqr_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id text NOT NULL UNIQUE,
  user_id uuid NULL,
  acqr text NOT NULL,
  event text NOT NULL,
  source text NULL,
  meta jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX acqr_events_acqr_idx ON public.acqr_events (acqr);
CREATE INDEX acqr_events_user_id_idx ON public.acqr_events (user_id);
CREATE INDEX acqr_events_event_idx ON public.acqr_events (event);
```

- `event_id` is the dedup key: `signup_<user_id>` for signups,
  `purchase_<transactionId>` for purchases, `<event>_<user_id>` for
  activations. Writers upsert on it (unique violation = already
  recorded).
- `acqr` is the campaign tag WITHOUT the `?acqr=` prefix, e.g.
  `ugc-budder-jar-01-clip-savage`. It is last-touch: the tag on the
  link the user signed up from.
- `event` is one of: `signup_completed`, `first_item_added`,
  `first_recipe_generated`, `cook_session_started`,
  `cook_session_completed`, `daily_driver_used`, `trial_started`,
  `activated`, `purchase_completed`.
- `user_id` is present on EVERY row, free users included — free users
  must have an attribution row too (FridgeSpy's `acqr_attributions`
  table is payment-only and silently excludes free users; do not repeat
  that here).
- `meta` carries the UTM fields (`utm_medium`, `utm_campaign`,
  `captured_at`) and event-specific detail. No PII beyond what the
  destination already stores.

### 3. Row Level Security

```sql
ALTER TABLE public.acqr_events ENABLE ROW LEVEL SECURITY;
```

- Authenticated users can SELECT rows where `user_id = auth.uid()`.
- No browser INSERT/UPDATE/DELETE policy: events are written only by
  the destination products' server-side code (trigger / service-role
  function, same as FridgeSpy's `handle_new_user()` trigger and
  `reconcileOAuthAttribution`). The Klipr app never writes this table.
- `external_posts.acqr_tag`: keep the table's existing RLS as-is; the
  new column inherits it. Confirm the signed-in owner can SELECT their
  own posts (the dashboard reads them through the Supabase client) —
  if the current policy blocks that read, add an owner-read policy
  rather than opening the table.

## Verify (in Lovable, after applying)

1. `SELECT * FROM public.acqr_events LIMIT 1;` returns zero rows, no error.
2. `SELECT acqr_tag FROM public.external_posts LIMIT 1;` returns NULLs, no error.
3. Insert-then-delete a test row is NOT needed — the dashboard's
   "not connected" state is the expected UI until the first tagged post
   goes live. Confirm the Studio page still shows "Tracking connects
   once the first tagged post goes live" and no error.
4. Confirm the generated Supabase types now include `acqr_events` and
   `external_posts.acqr_tag`, and `npx tsc --noEmit` is clean.

## Out of scope (do not do in this prompt)

- No UI changes, no new routes, no new server functions.
- No destination-side event writers — those live in the FridgeSpy /
  Budder Buddy / Blue Dream Budder / Squid Ink repos (see
  `ACQR-ACTIVATION-EVENTS-SPEC.md`).
- No Contabo server change (`record_external_post` accepting `acqr_tag`
  is a separate Termius job).
- Do not claim tracking works anywhere in copy — the site still says
  tracking is coming until the loop is live end-to-end.
