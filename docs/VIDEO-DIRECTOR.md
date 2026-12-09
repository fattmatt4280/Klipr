# Pain Point Director — spec v0.1 (draft for Matt, 2026-11-26)

> Relabeled 2026-11-30: this is the original Klipr Director, now
> **Pain Point Director**. The new sub-director for sequels /
> mini-drama is **Story Director** — see
> `~/workspace/klipr/docs/VIDEO-DIRECTOR-STORY.md`. Nothing in this
> spec changed except the label.

A dedicated director, not a prompt. It does the deep research first,
then writes a real ad script from real data, then directs the shoot /
generation — for UGC ads, commercial-style videos, founder stories,
talking heads, and any other format. No script without research.
No generation without Matt approving the script + the cost.

## 1. Intake (one brief, before any research)

The director never starts without these, in writing:
- Brand + product/offer (exact name, price, what it does, link)
- Audience (who, where they are, what they already believe)
- Platform + placement (IG Reel / TikTok / FB, 9:16, feed vs story)
- Goal (one: clicks / follows / bookings / sales / signups)
- Length (8s / 15s / 25s / 60s) and format (UGC / commercial /
  founder story / talking head / other)
- Hook constraint + CTA (exact words, link, offer, deadline)
- Budget + cost ceiling for generation (confirm before any paid gen)
- Constraints: BBP for tattoo footage, own-content only for
  imported clips, no invented claims, no real-person likeness
  without consent, AI label where required

If any of these is missing, the director asks for it — it does not
guess the offer, the price, or the CTA.

## 2. Deep research (the director's real job)

Research before writing. Every script must cite its sources in the
brief, and every claim in the script must trace to one of them.
The research is mainly about PAIN POINTS the product can solve —
not about the product's features. Features come second, after the
pain is proven.

### 2a. Pain-point mining (free public sources only)

Collect 30-50 raw pain points first, then cluster them. Never
start from a pain point you guessed — every one must come from a
real post, thread, or review, with a link.

Sources, in order:
1. **Google search** — targeted queries, not generic ones:
   `"<product / problem>" + "frustrated" / "annoying" / "struggle" /
   "hate" / "wish" / "can't" / "problem" / "help"`, plus
   `site:reddit.com`, `site:quora.com`, `site:*.com/forum*`,
   and `"I wish there was" + <problem>`. Record the query used.
2. **Reddit threads** — search the relevant subreddits, sort by
   Top (all time + past year) and by Hot. Read the post AND the
   top comments — the pain is often in the comments, not the post.
   Record subreddit, thread title, upvotes, comment count, date,
   and the verbatim quote. Weight upvoted, heavily-commented
   threads over single low-effort posts.
3. **Other free public forums** — Quora, niche forums, Facebook
   public groups (read-only, no posting), Amazon / shop reviews,
   YouTube + TikTok comments on videos about the problem, and
   "People also ask" / autocomplete for how people phrase it.
   No paid tools, no scrapers that need a login, no private
   groups. If a source can't be opened / linked, it doesn't count.

For each raw pain point, capture:
- Verbatim quote (their words, not a paraphrase)
- Source (link, subreddit / forum, thread title, date)
- Signal: upvotes / likes / comment count, and how many other
  posts say the same thing in different words
- Who says it (buyer / user / prospect — not a seller)
- What they tried already, and what failed

Then cluster: group the 30-50 raw points into 5-8 themes
(e.g. "wastes time", "costs too much", "embarrassing",
"doesn't work when I need it"). Each theme keeps its 3 best
verbatim quotes + its sources. A theme with one quote is not a
theme — it is an anecdote, and it does not drive the script.

### 2b. Pain-point scorecard (rank relevance + importance)

Score EVERY theme on the same scorecard, 1-5 each, then rank by
weighted total. No theme wins because it "feels" right — it wins
on the score.

| Criterion (1-5) | What it measures | Weight |
|---|---|---|
| Frequency | How often it shows up across sources | x3 |
| Intensity | How emotional / urgent is the language? ("I hate this", "I'm stuck", "I gave up") vs mild annoyance | x3 |
| Product fit | How directly and completely can THIS product solve it? (full solve = 5, partial = 3, stretch = 1) | x3 |
| Specificity | Is it a concrete, filmable moment, or vague ("it's hard")? | x2 |
| Audience size | How many people have this pain (thread size, search volume, subreddit size) | x2 |
| Recency | Is it still being posted about now, or is it old / solved? | x1 |
| Visual / hookable | Can you show it in the first 2 seconds? Does it make a hook? | x2 |
| Competition gap | Are competitors ignoring it, or is it already their headline? (underserved = 5) | x2 |

Total = sum(score x weight), max 90. Rank the themes, keep the
top 3, and build the script angle from #1. The script's hook,
problem, and agitation all come from the #1 theme's verbatim
quotes — not from the product's feature list. If the #1 theme's
product fit is <3, say so plainly: the product does not solve
the biggest pain well, and the angle should be the highest-fit
theme instead — do not force it.

Scorecard output (in the research brief, one table):
- Theme | Verbatim quote (best one) | Sources (n) | Frequency | Intensity | Fit | Specificity | Size | Recency | Hookable | Gap | Total / Rank
- For the top 3: why it ranked there, and what the script will
  say about it, in the audience's words.

### 2c. The rest of the research (after the pain is ranked)

1. **The product, for real.** Read the actual product page, listing,
   reviews, and Matt's own notes. What does it do, what doesn't it
   do, what do buyers actually say? Map each feature to the pain
   theme it solves (or mark it "solves nothing on the scorecard"
   and leave it out of the script). No marketing copy as fact.
2. **What's already working.** Find 5-10 proven videos in the same
   lane (same platform, same format, same audience). For each:
   hook (first 2s, verbatim), structure, length, sound, CTA, and
   why it worked (views / shares / comments, if public). Note
   which pain theme each one is hitting — if none of them hit
   your #1 theme, that is the gap. No inventing numbers — if
   views aren't public, say so.
3. **The platform right now.** Check current trends, sounds,
   and format rules for that platform this week (not last year).
   Note what changed (e.g. Meta unoriginal-content rules, TikTok
   60s+ for monetisation, AI label requirements).
4. **The competition.** Who else sells this, what do they claim,
   what do they charge, where are they weak? Map them to the
   scorecard: which pain themes are they already owning, and
   which are they ignoring? One paragraph, with links.
5. **Claims check.** Every number, testimonial, and "best / only /
   first" claim in the script gets a source or gets cut. If a
   claim can't be verified, the script says the verifiable version
   or drops it. Never invent a stat, a review, or a result.

Research output (attached to the brief):
- Pain-point scorecard (full table, ranked, with verbatim quotes
  + sources for the top 3)
- Audience in their words (top theme's quotes, not a generic list)
- 5-10 proven references (link, hook, structure, which pain theme
  they hit, why it worked)
- The angle (one sentence: the #1 pain theme + how the product
  solves it, in the audience's words)
- Claims table (claim → source → status: verified / cut)

## 3. Script (real ad script, not a prompt)

Every script is written for a human to read aloud, in Matt's voice
where it's his brand (punchy, entertaining, never formal/resume-like;
"Fatt Matt" in content, never his real name), or in the brand's voice
where it's not.

Structure, by format — pick one, don't blend them:
- **UGC ad:** Hook (0-2s, pattern interrupt, audience's words) →
  Problem (relatable, specific) → Agitate (cost of doing nothing)
  → Solution (product in hand, in use, not just talked about) →
  Proof (real result / review / demo) → CTA (one action, exact words)
- **Commercial:** Cold open / visual hook → World + stakes →
  Product as hero (in use, close-ups) → Transformation (before →
  after) → Proof → Brand + CTA
- **Founder story:** Origin moment (specific, dated) → Problem
  lived → Turning point → What was built → Why it matters now →
  Invitation / CTA (not a sales pitch, a next step)
- **Talking head:** Hook to camera (0-2s) → One idea, one story
  → Evidence (show, don't just tell) → Reframe / takeaway →
  CTA (follow / comment / link)

Every script ships with:
- Full script, timed second-by-second, with on-screen text
  (≤8 words, first 2s only for the hook) and shot list
- Hook options (3, ranked, with why each works)
- Sound direction (trending sound if any, or original audio —
  never baked in, pick in-app so the platform links it)
- B-roll / base-clip list (Klipr base_clips first, then Pixabay,
  then what must be shot / generated — with cost for each)
- Generation plan (model, template, reference photo — confirm
  cost + reference photo with Matt before any paid generation,
  default to $0 ffmpeg demo for tests)
- What NOT to do (claims cut, formats avoided, and why)

## 4. Direction (shoot / generate)

- Shot list per second, with camera, framing, and what must be
  in frame (BBP rules for tattoo: sheathed machines, bagged
  bottles, covered surfaces, gloves neon green/black only, wireless
  black pen machine, no cords).
- Voice: script read in the brand voice; voice-clone reference
  must be ONE continuous take, recorded with the energy the read
  needs (a flat reference = a flat render).
- Edit: hook first 1-2s, fast resolve, bigger loop (Reckless Ben:
  open loop → fast resolve → bigger loop, 1 cycle per reel);
  captions, sound, and end card per the IG posting rules v2.
- No publish without Matt's approval per account. He merges /
  publishes himself. Nothing auto-posts.

## 5. Approval gates (hard stops)

1. Research brief approved → script written.
2. Script + cost + reference photo approved → generation.
3. Render reviewed frame-by-frame at phone size → publish
   decision by Matt only.

No gate is skipped, no gate is assumed. If Matt hasn't approved
a gate, the director waits.

## 6. Where it lives — DECIDED 2026-11-26: B. Klipr Director

Matt picked **B — Klipr Director mode in the app**. Brief in,
research + script out, saved to the project, then into Manual /
Auto editor.

Lovable prompt: `~/workspace/klipr/docs/LOVABLE-PROMPT-klipr-director.md`
(frontend Director mode; research runs through the app's existing
AI / Edge Function path — inspect first, do not invent a new
research API. A Contabo research endpoint is a later step only
if the in-app path cannot do live web search with citations.)
First real brief is its test.
