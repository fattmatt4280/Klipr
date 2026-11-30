/** Credit price list for every paid AI / infrastructure action (browser-safe so buttons can show costs). */
export const CREDIT_COSTS = {
  voice_sentence: 2,
  voice_clone: 10,
  voice_clone_preview: 1,
  ai_transition: 15,
  reference_breakdown: 5,
  social_fetch: 2,
  product_import: 3,
  auto_render: 20,
  studio_brand: 3,
  studio_concepts: 5,
  studio_scene_image: 4,
  studio_scene_video: 15,
  director_research: 25,
  director_script: 5,
  // Matt-approved 2026-11-27: 5 credits per chat-edit AI fallback call
  // (one batched call per Edit click, only when the deterministic parser
  // leaves sentences unrecognized). Refunded when the AI fails or its ops
  // don't validate — see charged() in ledger.server.ts.
  chat_edit_ai: 5,
  // GUESS — no price existed for a Train chat turn. Text-only, smaller than
  // a full breakdown (5) or a script (5). Matt to approve before it matters.
  train_chat: 2,
  // FREE FOR NOW — the server enqueues swap/clip jobs with credit_cost 0
  // and Matt has NOT approved a price for either lane. Do NOT charge for
  // swaps or clips until he approves a price; swapCost()/clipCutCost()
  // return 0 and the proxy skips opening a credit hold entirely (the
  // ledger rejects non-positive amounts — see assertCreditAmount).
  // Was the unapproved proposal (spec §4): 15 per swap (up to 15s, the
  // FLUX input cap), +5 per extra chunk.
  swap: 0,
  swap_extra_chunk: 0,
  // FREE FOR NOW — same as above. Was the unapproved proposal: 5 credits
  // per short the Clipping lane produces.
  clip_cut: 0,
} as const;

/** Sentences in a script; at least 1 for any non-empty text. */
export function sentenceCount(text: string): number {
  const parts = text.split(/(?<=[.!?…])\s+|\n+/).map((s) => s.trim()).filter((s) => /[\p{L}\p{N}]/u.test(s));
  return Math.max(1, parts.length);
}

export const speechCost = (text: string) => sentenceCount(text) * CREDIT_COSTS.voice_sentence;

/** Swap price for a source of the given length. FLUX caps input at 15s, so the
 * worker splits longer clips into 15s chunks and stitches; each extra chunk
 * costs swap_extra_chunk. Unknown duration charges the base price only.
 * FREE FOR NOW (swap = 0, swap_extra_chunk = 0): returns 0 until Matt
 * approves a price. */
export function swapCost(durationSeconds?: number | null): number {
  const chunks = durationSeconds && durationSeconds > 0 ? Math.max(1, Math.ceil(durationSeconds / 15)) : 1;
  return CREDIT_COSTS.swap + CREDIT_COSTS.swap_extra_chunk * (chunks - 1);
}

/** Clipping price: one clip_cut charge per short produced.
 * FREE FOR NOW (clip_cut = 0): returns 0 until Matt approves a price. */
export function clipCutCost(shorts: number): number {
  return CREDIT_COSTS.clip_cut * Math.max(0, Math.floor(shorts));
}
