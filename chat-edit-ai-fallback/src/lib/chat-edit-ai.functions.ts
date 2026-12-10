import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";
import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";
import { CREDIT_COSTS } from "@/lib/credits/pricing";
import { chatEditOpSchema, validateChatEditOps } from "./chat-edit";

// NOTE on the AI path: the repo's AI lanes all go through OpenRouter
// (src/lib/ai/openrouter.server.ts, google/gemini-2.5-flash). The old
// Lovable gateway helper (ai.gateway.lovable.dev + run-id.server.ts) was
// deleted with the OpenRouter switch, so this follows the same
// openRouterTextModel + streamText + Output.object shape as
// analyzeReference in breakdown.functions.ts.

const INSTRUCTIONS = `You are Klipr's chat-to-edit parser for the Manual video editor. Convert the user's sentences into edit operations on the timeline clips.

Rules:
- Only use the 12 operation kinds in the schema. Never invent text, durations, or clip numbers the sentences don't imply.
- Clip numbers in the sentences are 1-based ("clip 2" = clip index 1). clipLabel is "clip N" with the 1-based number.
- addText: copy the text word-for-word from the sentence — never paraphrase or invent wording.
- Durations are in seconds. Speed is 0.25 to 4.
- A sentence you cannot map to an operation: leave it out, and leave its number out of "understood". Never guess.
- Return ops only — no explanation, no extra fields.`;

const chatEditAiInput = z.object({
  /** The sentences the deterministic parser couldn't match, in order. */
  sentences: z.array(z.string().min(1).max(500)).min(1).max(10),
  /** Timeline clips, index-aligned: duration is playback seconds. */
  clips: z.array(z.object({
    duration: z.number().positive().max(3600),
    kind: z.enum(["video", "photo"]),
  })).min(1).max(60),
  selectedIndex: z.number().int().min(0).max(59).optional(),
  playheadIndex: z.number().int().min(0).max(59).optional(),
  /** On-screen text already in the project (context for captions/text only). */
  onScreenTexts: z.array(z.string().max(200)).max(60).optional(),
});

const chatEditAiOutput = z.object({
  ops: z.array(chatEditOpSchema),
  /** 1-based indexes into `sentences` that the ops came from. */
  understood: z.array(z.number().int().min(1).max(10)),
});

/**
 * Ask the AI to parse sentences the deterministic parser couldn't match.
 * One batched call per Edit click, project state only — no PII, brand or
 * media. 5 credits (CREDIT_COSTS.chat_edit_ai, Matt-approved 2026-11-27);
 * refunded when the AI fails or its ops don't validate. There is NO
 * per-project/day cap on fallback calls — a cap is a decision Matt can
 * still make before shipping.
 */
export const askChatEditAi = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((i: unknown) => chatEditAiInput.parse(i))
  .handler(async ({ data, context }) => (await import("@/lib/credits/ledger.server")).charged({ userId: context.userId, amount: CREDIT_COSTS.chat_edit_ai, operation: "chat_edit_ai" }, async () => {
    const { openRouterTextModel } = await import("./ai/openrouter.server");
    const model = openRouterTextModel();
    if (!model) return { ok: false as const, error: "AI isn’t configured yet." };
    const { streamText, Output } = await import("ai");
    const clipLines = data.clips.map((c, i) => `clip ${i + 1}: ${c.kind}, ${c.duration.toFixed(1)}s`).join("\n");
    const prompt = [
      "Sentences (in order):",
      ...data.sentences.map((s, i) => `${i + 1}. "${s}"`),
      "",
      `Timeline (${data.clips.length} clips):`,
      clipLines,
      ...(data.selectedIndex !== undefined ? [`Selected clip: clip ${data.selectedIndex + 1}`] : []),
      ...(data.playheadIndex !== undefined ? [`Clip under the playhead: clip ${data.playheadIndex + 1}`] : []),
      ...(data.onScreenTexts?.length ? [`On-screen text already in the project: ${data.onScreenTexts.map((t) => `"${t}"`).join(", ")}`] : []),
    ].join("\n");
    let out: z.infer<typeof chatEditAiOutput>;
    try {
      const res = streamText({
        model,
        instructions: INSTRUCTIONS,
        prompt,
        output: Output.object({ schema: chatEditAiOutput }),
        // Fail fast rather than hang on a stalled provider call: the
        // client also races at 30s, so the server always answers first
        // and a timeout refunds instead of charging for unseen ops.
        abortSignal: AbortSignal.timeout(25000),
      } as any);
      out = (await res.output) as any;
    } catch (e: any) {
      const status = e?.statusCode ?? e?.status;
      console.error("askChatEditAi failed", status, e?.responseBody ?? e?.message);
      if (status === 402) return { ok: false as const, error: "Out of OpenRouter credits — top up at openrouter.ai." };
      if (status === 429) return { ok: false as const, error: "OpenRouter daily key limit reached — wait a bit and try again." };
      return { ok: false as const, error: `The AI couldn't parse that${status ? ` (${status})` : ""}. Try again.` };
    }
    const validated = validateChatEditOps(out.ops, {
      clipCount: data.clips.length,
      clipLengths: data.clips.map((c) => c.duration),
      rawSentences: data.sentences,
    });
    if (!validated.ok) return { ok: false as const, error: validated.error };
    const understood = [...new Set(out.understood)].filter((n) => n >= 1 && n <= data.sentences.length);
    return { ok: true as const, ops: validated.ops, understood };
  }));
