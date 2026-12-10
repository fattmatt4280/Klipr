# Lovable prompt — Dajavue: schedule schema (schedule_slots + schedule_runs)

Paste this into Lovable as-is. It adds the database pieces the Schedule
slice needs. It changes NOTHING in the UI and deploys nothing — the app
code that reads these already exists on branch
`feature/dajavue-schedule-v1` (`src/lib/schedule.ts`, `src/routes/schedule.tsx`)
and today stores runs in localStorage (`dajavue.schedule.runs.v1`), so this
prompt is safe to paste before or after that branch merges. Switching the
store from localStorage to these tables is a small follow-up code change,
NOT this prompt.

## Why

The Schedule slice (Sina gap #1, spec `SINA-SCHEDULE-DRAFT.md`) is 7 pilot
slots a week — ClipSavage Mon/Wed/Fri, FridgeSpy Tue/Sat, Shyftd.ink
Thu/Sun — each proposing a run that stops at Checkpoint 1 (Matt approves
the plan) and Checkpoint 2 (Matt approves the final video). Nothing
auto-posts, ever. Today the slot definition is a typed constant in the
app (`SCHEDULE_SLOTS` in `src/lib/schedule.ts`) and runs live on one
device. These tables make slots and runs real, shared, per-account data —
so a run proposed on Matt's phone is visible in Lovable, and so the
later cron slice can propose runs server-side.

## What already exists (do not rebuild or break)

- `studio_brands`, `external_posts`, `metric_snapshots`, `acqr_events`
  exist (ACQR schema prompt `LOVABLE-PROMPT-acqr-schema.md`).
- `schedule_slots`, `schedule_runs`, `schedule_run_destinations`,
  `schedule_run_history` do NOT exist yet — this prompt creates them.
- The app code tolerates them missing: the Schedule page reads
  localStorage and shows the 7 slots from its constant. Do not change
  that code in this prompt.
- Do NOT hand-edit `supabase/migrations/` or `drizzle/` — use Lovable's
  normal schema flow for everything below, and regenerate the Supabase
  types afterwards so the new tables appear in
  `src/integrations/supabase/types.ts`.

## Changes

### 1. New table `public.schedule_slots`

One row per pilot slot. The seed rows below are the 7 slots from
`SINA-SCHEDULE-DRAFT.md` — times are America/Chicago, evenings because
that's when Matt is free.

```sql
CREATE TABLE public.schedule_slots (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL,
  slot_key text NOT NULL,
  brand_name text NOT NULL,
  brand_id uuid NULL,
  day smallint NOT NULL CHECK (day BETWEEN 0 AND 6),
  time_ct text NOT NULL,
  lane text NOT NULL CHECK (lane IN ('ugc', 'product', 'viral', 'clipping')),
  accounts jsonb NOT NULL DEFAULT '[]'::jsonb,
  idea_source text NOT NULL DEFAULT '',
  character text NULL,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, slot_key)
);
CREATE INDEX schedule_slots_user_id_idx ON public.schedule_slots (user_id);
```

- `day`: 0 = Sunday … 6 = Saturday, in America/Chicago.
- `time_ct`: "HH:MM" 24-hour, America/Chicago, e.g. "19:00".
- `accounts`: `[{"platform": "tiktok", "handle": "clip.savage421"}]`.
  Platform is `tiktok` | `instagram`.
- `brand_id` is nullable: link it to `studio_brands` when the brand
  exists there; `brand_name` is the display name either way.
- Seed the 7 pilot rows (replace `<user-id>` with the owner's id; the
  app's slot ids are the `slot_key` values):

```sql
INSERT INTO public.schedule_slots (user_id, slot_key, brand_name, day, time_ct, lane, accounts, idea_source, character) VALUES
  ('<user-id>', 'clipsavage-mon-viral', 'ClipSavage', 1, '19:00', 'viral',
   '[{"platform": "tiktok", "handle": "clip.savage421"}]'::jsonb, 'Proven AI-baby format / base-clip link', NULL),
  ('<user-id>', 'clipsavage-wed-product', 'ClipSavage', 3, '19:00', 'product',
   '[{"platform": "tiktok", "handle": "clip.savage421"}]'::jsonb, 'Shop product + high-ranking third-party video', NULL),
  ('<user-id>', 'clipsavage-fri-viral', 'ClipSavage', 5, '19:00', 'viral',
   '[{"platform": "tiktok", "handle": "clip.savage421"}]'::jsonb, 'Proven format, character swap if it fits', NULL),
  ('<user-id>', 'fridgespy-tue-ugc', 'FridgeSpy', 2, '19:00', 'ugc',
   '[{"platform": "instagram", "handle": "fridge.spy"}, {"platform": "tiktok", "handle": "fridge.spy"}]'::jsonb, 'Mila swap into a proven kitchen/food video', 'Mila Bennett'),
  ('<user-id>', 'fridgespy-sat-viral', 'FridgeSpy', 6, '11:00', 'viral',
   '[{"platform": "instagram", "handle": "fridge.spy"}, {"platform": "tiktok", "handle": "fridge.spy"}]'::jsonb, 'Talking-head / recipe format', NULL),
  ('<user-id>', 'shyftd-thu-viral', 'Shyftd.ink', 4, '19:00', 'viral',
   '[{"platform": "instagram", "handle": "@shyftd.ink"}]'::jsonb, 'Tattoo-reveal format, finished work only', NULL),
  ('<user-id>', 'shyftd-sun-clipping', 'Shyftd.ink', 0, '11:00', 'clipping',
   '[{"platform": "instagram", "handle": "@shyftd.ink"}]'::jsonb, 'Cut a session / long-form into shorts', NULL);
```

- Do NOT seed fattmatt.sr, Budder Buddy, The Quiet Discipline, or Alina
  Noire. Queued means queued (fattmatt.sr + Budder Buddy start after the
  pilot proves out; Alina is deliberately out of this schedule).

### 2. New table `public.schedule_runs`

One row per slot occurrence. A run is proposed, then moves only when
Matt taps it: proposed → plan-approved → built → video-approved →
posted, or failed at any step before posted.

```sql
CREATE TABLE public.schedule_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL,
  slot_id uuid NOT NULL REFERENCES public.schedule_slots (id) ON DELETE CASCADE,
  run_at timestamptz NOT NULL,
  status text NOT NULL DEFAULT 'proposed'
    CHECK (status IN ('proposed', 'plan-approved', 'built', 'video-approved', 'posted', 'failed')),
  plan jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (slot_id, run_at)
);
CREATE INDEX schedule_runs_user_id_idx ON public.schedule_runs (user_id);
CREATE INDEX schedule_runs_slot_id_idx ON public.schedule_runs (slot_id);
```

- `UNIQUE (slot_id, run_at)`: one run per slot per occurrence — a
  duplicate proposal is a bug, not a second run.
- `plan`: `{"lane": "ugc", "idea_source": "…", "character": "Mila Bennett",
  "source_note": "…", "caption_draft": "…"}`. Same shape as the app's
  `ScheduleRun.plan` (`src/lib/schedule.ts`).
- `updated_at` moves on every status change. No trigger required if the
  app writes it; add one if Lovable's flow prefers it.

### 3. New table `public.schedule_run_destinations`

One row per destination account on a run. This is where the honesty
rule lives: a destination is "posted" only with a live URL.

```sql
CREATE TABLE public.schedule_run_destinations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id uuid NOT NULL REFERENCES public.schedule_runs (id) ON DELETE CASCADE,
  platform text NOT NULL CHECK (platform IN ('tiktok', 'instagram')),
  handle text NOT NULL,
  status text NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'posted', 'failed')),
  live_url text NULL,
  error text NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (run_id, platform, handle)
);
CREATE INDEX schedule_run_destinations_run_id_idx ON public.schedule_run_destinations (run_id);
```

- `live_url` is NULL until the post is actually live. "Scheduled" is
  not live — no row may be marked `posted` without a live URL.
- `error` carries the platform's reason when a destination fails. A
  failed destination stays failed; it is never silently flipped to
  posted.

### 4. New table `public.schedule_run_history`

Append-only log of status transitions, so a run can always say why it
stopped.

```sql
CREATE TABLE public.schedule_run_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id uuid NOT NULL REFERENCES public.schedule_runs (id) ON DELETE CASCADE,
  status text NOT NULL,
  note text NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX schedule_run_history_run_id_idx ON public.schedule_run_history (run_id);
```

### 5. Row Level Security

```sql
ALTER TABLE public.schedule_slots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.schedule_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.schedule_run_destinations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.schedule_run_history ENABLE ROW LEVEL SECURITY;
```

- Authenticated users can SELECT / INSERT / UPDATE / DELETE rows where
  `user_id = auth.uid()` on `schedule_slots` and `schedule_runs`.
- `schedule_run_destinations` and `schedule_run_history`: the same
  owner check, via the parent run — `EXISTS (SELECT 1 FROM
  public.schedule_runs r WHERE r.id = run_id AND r.user_id = auth.uid())`.
- Unlike `acqr_events` (server-written only), the app itself proposes
  and advances runs, so the app needs write access here — scoped to the
  owner's rows only, never anyone else's.

## Verify (in Lovable, after applying)

1. `SELECT * FROM public.schedule_slots;` returns the 7 pilot rows, no
   others.
2. `SELECT * FROM public.schedule_runs LIMIT 1;` returns zero rows, no
   error. Same for `schedule_run_destinations` and
   `schedule_run_history`.
3. Insert-then-delete a test run is NOT needed — the Schedule page's
   "No runs yet" state is the expected UI until the first run is
   proposed. Confirm the Schedule page still loads and shows the 7
   slots.
4. Confirm the generated Supabase types now include `schedule_slots`,
   `schedule_runs`, `schedule_run_destinations`, and
   `schedule_run_history`, and `npx tsc --noEmit` is clean.

## Out of scope (do not do in this prompt)

- No UI changes, no new routes, no new server functions.
- No switch of the app store from localStorage to these tables — that
  is a follow-up code change on the schedule branch, after this lands.
- No cron trigger, no auto-proposal, no auto-post. Runs are proposed
  from the app by Matt; the cron slice comes later, and auto-post never
  comes (Publish Once stays parked).
- No publishing changes. Posting still goes through the existing lane
  post card / draft endpoints.
- Do not seed any slots beyond the 7 pilot rows, and do not claim the
  schedule is live anywhere in copy until the first run is proposed.
