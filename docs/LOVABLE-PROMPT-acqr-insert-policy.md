# Lovable prompt — ACQR events INSERT policy (acqr_events)

Paste this into Lovable after merging `feature/acqr-posting-loop`. It is the
one schema change the ACQR posting loop needs before signups and activations
start flowing into the Studio dashboard.

---

Add an INSERT policy on the `acqr_events` table so a signed-in user can write
their own attribution rows. The Klipr app's server functions
(`src/lib/acqr.functions.ts`: `recordAcqrSignup`, `recordAcqrActivation`)
upsert rows with `user_id` taken from verified auth claims — never from
client input — and dedup on `event_id` (`signup_<user_id>` for a signup,
`activated_<user_id>` for a first swap/render). Until this policy exists,
both functions answer `{ ok: false, reason: "no-insert-policy" }` and the
app carries on; nothing else breaks.

SQL (run in the Supabase SQL editor for project qexvqansnxsohgpxhhvh):

```sql
-- Authenticated users may insert their OWN acqr_events rows only.
create policy "acqr_events_insert_own"
  on public.acqr_events
  for insert
  to authenticated
  with check (user_id = auth.uid());
```

Do NOT add an UPDATE or DELETE policy — rows are immutable, deduped by
`event_id` with `ignoreDuplicates`. Do NOT touch the existing SELECT policy
(the dashboard reads its own rows).

Verify after running it: in the app, open a link with `?acqr=ugc-test-x-fattmatt444`,
reload, then check `select event, acqr from acqr_events where event = 'signup_completed'`
shows one row for your user. Then complete one swap and check an `activated`
row appears for the same tag.

---

## Server companion (NOT Lovable — Contabo, needs a Termius deploy)

The swap post card now sends `acqr_tag` (and a real `render_id` + a unique
`cta_keyword`) with the "I posted it" log call (`POST /external_posts` →
`record_external_post` in `app/step6.py`). The server must:

1. Accept and store `acqr_tag` on the external post row (the column already
   exists in the Supabase schema — `external_posts.acqr_tag`).
2. Accept brandless swap posts: UGC swaps have no brand, so file them under
   the per-user "Default" brand the same way `/swap` already does — do not
   400 on a missing `brand_id` when `source` is `swap_ugc` and `render_id`
   is present and belongs to the caller.

Until that lands, the log call still records the post (tag in the caption)
but the `acqr_tag` field is dropped server-side — the dashboard's per-tag
funnel then counts signups/activations by tag, while the post row itself
has no tag attached.
