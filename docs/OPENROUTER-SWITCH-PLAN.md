# Klipr: switch ALL AI usage from Lovable to OpenRouter — audit + plan

Prepared 2026-11-27. Lovable AI credits are tapped out (14.33 Run credits burned Nov 26; run-out forecast ~Dec 13, refill Dec 24).

## Bottom line

There is **no "bring your own key" switch** for Lovable's built-in AI — it always bills Lovable credits. The switch is a code change: **5 server files call Lovable's AI gateway, plus 1 file calls Parallel through Lovable's connector gateway.** The app's own credit ledger, Voicebox, auto-render, and Pixabay lanes need no change. OpenRouter account is live with **$13.10 balance** remaining — enough for text immediately, top up before heavy video use.

## How Lovable handles a custom provider (verified from Lovable's own docs)

- Lovable's built-in AI connector cannot use your own key. It always runs through Lovable and bills workspace credits. Lovable generates and manages `LOVABLE_API_KEY` per project; you never create it. Its default text model is `openai/gpt-6-astra` (a Lovable-hosted model — it does not exist on OpenRouter).
- To use your own key, the app must call the provider directly from server-side code, with the key stored as a **Lovable Secret** (More → Settings → Secrets; encrypted, injected into backend functions, never reaches the browser). The provider bills you; only the function's Cloud usage still hits Lovable credits.
- Klipr's AI calls already live in server-side code (TanStack `createServerFn` in `src/lib/*.functions.ts`, running on Lovable Cloud), so the pattern fits: swap the provider inside those functions and add an `OPENROUTER_API_KEY` secret. No architecture change.

**Dec 13 run-out nuance:** Lovable has ONE credit balance; "Run credits" is a reporting view (Cloud + AI gateway + Connector), not a separate balance. Switching AI to OpenRouter removes the **AI category** (the Nov 26 spike driver) and the Parallel **connector** burn, but **Cloud burn continues** (database, storage, compute for the server functions themselves). Baseline was 0.41/day vs the 14.33 spike day, so AI was the overwhelming driver — the switch should push the run-out well past the Dec 24 refill, but confirm the split in Lovable (More → Usage) before treating Dec 13 as solved. Building/editing via Lovable chat still burns Build credits; this switch doesn't touch that.

## Audit: every AI call site (verified in `fattmatt4280/screenshot-to-spark-0408`, main branch)

All 10 `src/lib/*.functions.ts` files read; all other `src/lib` files and key components/routes grepped for AI markers. No Supabase Edge Functions exist in the repo (`supabase/` has only `config.toml` + migrations). No client-side direct AI calls — components only call these server functions.

### Lovable AI gateway calls (8 call sites, 5 files)

| # | File / function | What it does | Lovable model + endpoint | App-credit cost |
|---|---|---|---|---|
| 1 | `src/lib/director.functions.ts` — `generateDirectorScript` | Director script from approved research (structured JSON: hooks, beats, VO, on-screen text, shots) | `openai/gpt-6-astra` via Vercel AI SDK `streamText` + `Output.object`, baseURL `https://ai.gateway.lovable.dev/v1`, `X-Lovable-AIG-Run-ID` fetch wrapper | 5 |
| 2 | `src/lib/breakdown.functions.ts` — `analyzeReference` | Reference-video breakdown from sampled frames (multimodal image input) | `openai/gpt-6-astra`, same SDK pattern | 5 |
| 3 | `src/lib/studio.functions.ts` — `analyzeBrandUrl` | Brand profile from a public website | `openai/gpt-6-astra` via shared `textModel()` helper | 3 |
| 4 | `src/lib/studio.functions.ts` — `generateConcepts` / `regenerateConcept` | 3–5 ad concepts / rewrite one concept | `openai/gpt-6-astra` via `textModel()` | 5 each |
| 5 | `src/lib/studio.functions.ts` — `generateSceneImage` | AI still for one scene | `openai/gpt-image-2.5-sunburst`, raw fetch `POST https://ai.gateway.lovable.dev/v1/images/generations`, 1024×1536, quality medium | 4 |
| 6 | `src/lib/studio.functions.ts` — `startSceneVideo` / `pollSceneVideo` | Animate a scene still into 3–6s video (first frame) | `google/gemini-omni-1.1-flash`, raw fetch `POST /videos`, 720p, 9:16/16:9; poll `/videos/{id}`; download `/videos/{id}/content` | 15 |
| 7 | `src/lib/ai-transition.functions.ts` — `startAiTransition` / `pollAiTransition` | Morph transition between two clips (first + last frame), 3–6s | `google/gemini-omni-1.1-flash`, same `/videos` shape | 15 |
| 8 | `src/lib/product-import.functions.ts` — `importProductLink` | TikTok Shop flow: fill video-ad template form from a product page | `openai/gpt-6-astra`, same SDK pattern | 3 |

### Not Lovable AI — no change needed

- **`src/lib/director.functions.ts` — `startDirectorResearch` / `pollDirectorResearch`**: research via Parallel, `POST https://connector-gateway.lovable.dev/parallel/v1/tasks/runs` with `LOVABLE_API_KEY` + `X-Connection-Api-Key: PARALLEL_API_KEY`. This is Parallel's own API (free tier Fast) proxied through Lovable's gateway — **not an LLM call, no OpenRouter equivalent**. Per Lovable's docs, Parallel via their gateway counts as **connector usage billed through Lovable credits**, so it also burns the shared balance. Fix: point it at Parallel directly (`api.parallel.ai`, same key) — removes the gateway dependency and the connector burn. Open question: whether the gateway keeps working when Lovable credits hit zero — if not, this becomes required, not optional.
- **`src/lib/voicebox.functions.ts` + `src/lib/voice-queue.functions.ts`**: Voicebox on Contabo (`voicebox.dreamwebworkz.com`, `VOICEBOX_SECRET`) — self-hosted Qwen TTS + ElevenLabs v4. Already off Lovable.
- **`src/lib/klipr.functions.ts`**: proxy to Contabo Klipr API (`KLIPR_API_BASE`, `KLIPR_API_TOKEN`); `startAutoRender` is FFmpeg on the VPS. No AI.
- **`src/lib/pexels.functions.ts`**: Pixabay stock search (`PIXABAY_API_KEY`). No AI.
- **`src/lib/credits/credits.functions.ts`**: balance reads only.
- **`src/lib/chat-edit.ts`**: deterministic parser only — header says "no AI generation." The approved 5-credit AI fallback is **not built and not in the app**; when built, build it against OpenRouter from day one (it was designed around the same Vercel AI SDK pattern).
- **Character Swap**: not implemented in the app (no swap/FLUX files anywhere in the repo) — it's manual CLI via OpenRouter today. Nothing to switch.

### Shared plumbing that goes away per lane
- `src/lib/ai/run-id.server.ts` — `X-Lovable-AIG-Run-ID` tracking, Lovable-only. Delete from text lanes.
- `LOVABLE_API_KEY` reads in all 5 files above; `Lovable-API-Key` / `X-Lovable-AIG-SDK` headers; OpenAI-specific `providerOptions` (`forceReasoning`, `reasoningEffort: "low"`, `reasoningSummary: "auto"`, `include: ["reasoning.encrypted_content"]`) — drop or remap on OpenRouter.
- 402 error strings ("Out of AI credits — add more in Settings → Plans & credits") need rewording for OpenRouter (402 = insufficient OpenRouter credits; 429 = rate limit / key daily limit).

## OpenRouter account state (verified live 2026-11-27 via the connector)

- **Key exists and works.** Daily key limit $50, **$43.90 remaining today**, resets 2026-11-28 00:00 UTC. (Key value never printed anywhere.)
- **Balance: $13.10 remaining** (`total_credits` 115 − `total_usage` 101.90). Down from ~$19.56 on Nov 23 — ~$6.46 spent since, matching the Nov 26–27 video work.
- **Video models live on OpenRouter now** (`GET /api/v1/videos/models`): `google/gemini-omni-1.1-flash` + `1.2-flash`, `alibaba/wan-3.0` + `wan-3.0-prime`, `bytedance/seedance-2.5` / `2.5-flash` / `2.0-fast` / `2.0-mini`, `black-forest-labs/flux-video-edit`, `google/veo-3.1` / `veo-3.1-fast` / `veo-3.1-lite`, `minimax/hailuo-3`, `runway/gen-4.5`. **Kling is gone** (delisted Nov 22, confirmed absent).

## OpenRouter equivalents + verified pricing (live from `/api/v1/models` and `/api/v1/videos/models`)

### Text lanes (sites 1–4, 8) → `google/gemini-2.5-flash`
- $0.30/1M input, $2.50/1M output. A Director script call ≈ 5–8k tokens in + 2–3k out ≈ **under $0.01/call**. Breakdown/concepts/brand/import calls are smaller, ~$0.005–0.02/call. Cheapest alternates verified: `google/gemini-2.5-flash-lite` ($0.10/$0.40 per 1M), `openai/gpt-4o-mini` ($0.15/$0.60), `deepseek/deepseek-chat-v3.1` ($0.25/$0.95).
- Change shape: same `@ai-sdk/openai` + `ai` packages, `baseURL: https://openrouter.ai/api/v1`, `apiKey: process.env["OPENROUTER_API_KEY"]`, model `google/gemini-2.5-flash`, drop Lovable headers + run-id fetch. Keep `provider.responses()` (OpenRouter supports `/v1/responses`) with `Output.object` structured outputs — gemini-2.5-flash supports structured outputs — but if Responses proves flaky, fall back to `provider.chat()` (one-line change). Multimodal frame input in `analyzeReference` works the same way (image input supported). **Each lane needs one live test** — do not assume identical output quality.

### Image lane (site 5) → `google/gemini-2.5-flash-image` (Nano Banana)
- ~**$0.039/image** at 1024px (verified per-token price `image_output: $0.00003`/token × ~1290 tokens). Lovable's `openai/gpt-image-2.5-sunburst` does not exist on OpenRouter. Different look — test one scene image before committing. Note: image generation via chat completions with image output, not the `/images/generations` endpoint — the request code changes, not just the model string.

### Video lanes (sites 6–7) → keep the same model, rewrite the API mapping
- **`google/gemini-omni-1.1-flash` is on OpenRouter** — same model, same first_frame + last_frame support, 3–10s, 720p/1080p/4K, audio. **$0.10136/s at 720p with audio** → 5s = **$0.51**, 6s = **$0.61**. Alternates verified: `alibaba/wan-3.0` 720p $0.10/s (5s = $0.50, 2–30s, first/last frame, audio); `google/veo-3.1-fast` 720p w/ audio $0.10/s (4/6/8s only); `black-forest-labs/flux-video-edit` $0.03/s (edit-only, no audio). Seedance 2.5 is token-priced and **rejects real-person reference images** — wrong pick for these lanes (real tattoo frames).
- The API shape differs and must be rewritten (not a baseURL swap): Lovable `POST /videos {model, input:[text, image], response_format:{type:"video", resolution, duration:"5s", aspect_ratio}}` → OpenRouter `POST /api/v1/videos {model, prompt, duration: 5, aspect_ratio, resolution, frame_images:[{frame_type:"first_frame", image_url:"data:…"}]}` → `{id, polling_url}`; poll `GET /api/v1/videos/{id}`; download `GET /api/v1/videos/{id}/content?index=0`. The poll → download flow is conceptually identical. **Reference implementation already exists locally:** `~/workspace/custom-connectors/custom.legacy-openrouter/bin/openrouter_video.py` (submit/poll/download) — use it as the spec. Verify OpenRouter's exact status strings at build time.

### Monthly cost at current (single-user) usage
Text ≈ pennies (~$1/mo even at 100 calls). Image ~$0.04 each. Video ~$0.50–0.61/clip → 20 clips/mo ≈ $10–12. **Realistic month: ~$5–15 on OpenRouter.** The $13.10 balance covers roughly a month of light use; the $50/day key limit allows ~100 clips/day — not a constraint for one user, but it would be if the app ever gets multiple users.

## Switch plan (in order)

1. **Secrets (Matt, 2 min, his hands only):** In Lovable, More → Settings → Secrets, add `OPENROUTER_API_KEY`. He creates a **dedicated key** in the OpenRouter dashboard for Klipr (separate from any other key, so it can be revoked/rotated independently) and pastes it into Lovable's secure Secrets form — never in chat, never in code. The Contabo server needs no key for this (its manual CLI already uses the stored connector credential); the Lovable app needs its own secret.
2. **Top up OpenRouter (Matt, his call, recommended now):** $20 top-up before video testing — $13.10 will stall mid-month if video work picks up.
3. **One shared provider module (build first, Matt's go-ahead):** new `src/lib/ai/openrouter.server.ts` — OpenRouter `createOpenAI` provider + a thin `submitVideo/pollVideo/downloadVideo` client mirroring `openrouter_video.py`. Every lane uses it; no lane talks to OpenRouter directly. This is the only new file.
4. **Text lanes first (lowest risk, cheapest to test):** Director script → reference breakdown → studio brand/concepts/regen → product import. Mechanical change per file (baseURL + model + drop Lovable headers/run-id/reasoning options). Live-test each with one real call.
5. **Image lane:** `generateSceneImage` → Nano Banana. Test one scene image for look/quality.
6. **Video lanes (biggest change):** rewrite `startSceneVideo`/`pollSceneVideo` and `startAiTransition`/`pollAiTransition` request/response mapping to OpenRouter `/api/v1/videos`. Keep `google/gemini-omni-1.1-flash` (same model, lowest risk). Test one transition + one scene video end to end.
7. **Parallel lane (optional now, required if the Lovable gateway dies at zero credits):** change base URL from `connector-gateway.lovable.dev/parallel` to Parallel's own API (`api.parallel.ai`), same `PARALLEL_API_KEY`. No model/logic change.
8. **Error strings + ledger:** reword 402/429 messages for OpenRouter ("top up at openrouter.ai", "daily key limit reached"). The app's internal credit ledger (`CREDIT_COSTS`, `charged()`/`openHold()` with refund on failure) **stays as-is** — it's internal accounting, not Lovable billing; no re-pricing needed now.
9. **Check the Usage split (Matt, 1 min):** Lovable More → Usage, confirm the AI category is the dominant Run-credit driver — that confirms the Dec 13 forecast actually moves.

## What breaks or degrades

- **Text model changes** (`gpt-6-astra` → `gemini-2.5-flash`): tone/quality may differ. The Director's `validateScript` gate still catches outline-shaped output, but run one live A/B (same brief, both models) before committing — script quality is the biggest factor in video quality.
- **Image model changes** (`gpt-image-2.5-sunburst` → Nano Banana): different look; test one image.
- **Video API rewrite**: same model, but request/response mapping is new code — needs the live test in step 6.
- **Run-ID tracking** (`X-Lovable-AIG-Run-ID`) disappears — Lovable-only, no loss.
- **If Lovable credits hit zero before the switch**, the Parallel gateway lane may also break (unverified), and in-app AI returns 402 — the switch is the fix, but there's no fallback to preserve. Switching lane-by-lane is still safer than a big bang.
- **No new Contabo server endpoint is needed for any lane.** The Contabo server has no video-generation endpoint and needs none — the Lovable app's server functions call OpenRouter directly. (A Contabo proxy would only be needed if Matt later wants video generation to bypass Lovable Cloud entirely, which is a separate decision.)

## Needs Matt's explicit go-ahead before building

- The code change itself (Lovable prompt or git branch — he merges; the GitHub token can't create PRs).
- Adding the `OPENROUTER_API_KEY` secret (his hands, his key).
- The $20 OpenRouter top-up.
- A dedicated Klipr key in the OpenRouter dashboard (recommended, not required — the existing key works, but its $50/day limit and shared use are worth a dedicated key).
- Live-testing each lane after the switch (he's the only tester; Lovable can't sign in as him).

## Couldn't verify (stated plainly, not guessed)

- The exact Lovable Run-credit split (AI vs Cloud vs Connector) for his workspace — only visible in Lovable's Usage view; determines how far the Dec 13 forecast actually moves.
- Whether the Parallel connector gateway keeps working with zero Lovable credits.
- OpenRouter's exact video-job status strings (`pending`/`processing`/`completed`/`failed` assumed from the CLI — verify at build time).
- Whether `provider.responses()` on OpenRouter behaves identically to Lovable's gateway for `gemini-2.5-flash` structured outputs — needs the live test in step 4; `provider.chat()` is the fallback.
- GitHub code search returned 0 results for every query (token can't use code search), so the audit was done by reading all 10 server-function files and grepping the remaining lib/component/route files by hand — if a call site hides in a file that wasn't read, it wasn't found by search. The files checked are listed above; the highest-risk ones (all `*.functions.ts`) were read in full.
