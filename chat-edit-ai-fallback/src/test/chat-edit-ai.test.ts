import { describe, it, expect } from "vitest";
import { chatEditOpSchema, validateChatEditOps, type ChatEditValidationContext } from "@/lib/chat-edit";

const ctx: ChatEditValidationContext = {
  clipCount: 3,
  clipLengths: [10, 8, 6],
  rawSentences: ["slow-mo the intro", "add text 'Dinner.' to scene 1", "make it square"],
};

const good = [
  { kind: "trim", clip: 0, clipLabel: "clip 1", toSeconds: 3 },
  { kind: "cutEnd", clip: 1, clipLabel: "clip 2", seconds: 2 },
  { kind: "cutStart", clip: 1, clipLabel: "clip 2", seconds: 1 },
  { kind: "split", clip: 0, clipLabel: "clip 1", at: 5 },
  { kind: "speed", clip: 0, clipLabel: "clip 1", speed: 0.5 },
  { kind: "addText", clip: 0, clipLabel: "clip 1", text: "Dinner." },
  { kind: "deleteClip", clip: 2, clipLabel: "clip 3" },
  { kind: "duplicateClip", clip: 0, clipLabel: "clip 1" },
  { kind: "moveClip", clip: 1, clipLabel: "clip 2", to: "first" },
  { kind: "reframe", formatId: "square", formatName: "Square" },
  { kind: "addCaptions", clip: "all", clipLabel: "all clips" },
  { kind: "removeSilences", clip: 0, clipLabel: "clip 1" },
];

describe("chatEditOpSchema", () => {
  it("accepts one op of every kind", () => {
    for (const op of good) expect(chatEditOpSchema.safeParse(op).success).toBe(true);
  });

  it("rejects an unknown kind and any extra key", () => {
    expect(chatEditOpSchema.safeParse({ kind: "filter", clip: 0, clipLabel: "clip 1" }).success).toBe(false);
    expect(chatEditOpSchema.safeParse({ ...good[0], surprise: true }).success).toBe(false);
    expect(chatEditOpSchema.safeParse({ kind: "trim", clip: 0, clipLabel: "clip 1" }).success).toBe(false);
  });

  it("rejects out-of-range speed at the schema level", () => {
    expect(chatEditOpSchema.safeParse({ kind: "speed", clip: 0, clipLabel: "clip 1", speed: 5 }).success).toBe(false);
    expect(chatEditOpSchema.safeParse({ kind: "speed", clip: 0, clipLabel: "clip 1", speed: 0.1 }).success).toBe(false);
    expect(chatEditOpSchema.safeParse({ kind: "speed", clip: 0, clipLabel: "clip 1", speed: 4 }).success).toBe(true);
  });
});

describe("validateChatEditOps", () => {
  it("accepts a valid batch and normalizes display labels", () => {
    const r = validateChatEditOps(good, ctx);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.ops).toHaveLength(12);
    // "clip 1" stays; a made-up label gets normalized to the canonical one.
    const relabeled = validateChatEditOps(
      [{ kind: "trim", clip: 1, clipLabel: "the second scene thing", toSeconds: 2 }],
      ctx,
    );
    expect(relabeled.ok).toBe(true);
    if (relabeled.ok) expect(relabeled.ops[0]).toMatchObject({ clip: 1, clipLabel: "clip 2" });
    // Reframe name is normalized to the format's real name.
    const reframed = validateChatEditOps(
      [{ kind: "reframe", formatId: "square", formatName: "Sq." }],
      ctx,
    );
    expect(reframed.ok).toBe(true);
    if (reframed.ok) expect(reframed.ops[0]).toMatchObject({ formatId: "square", formatName: "Square 1:1" });
  });

  it("discards the WHOLE batch on any single bad op — never a partial apply", () => {
    const oneBad = [...good, { kind: "trim", clip: 9, clipLabel: "clip 10", toSeconds: 2 }];
    const r = validateChatEditOps(oneBad, ctx);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.error).toMatch(/doesn't exist/);
  });

  it("rejects a clip index out of range", () => {
    const r = validateChatEditOps([{ kind: "deleteClip", clip: 3, clipLabel: "clip 4" }], ctx);
    expect(r.ok).toBe(false);
  });

  it("rejects 'all' for a clip-targeted op", () => {
    const r = validateChatEditOps([{ kind: "trim", clip: "all", clipLabel: "all clips", toSeconds: 2 }], ctx);
    expect(r.ok).toBe(false);
  });

  it("rejects durations that are zero or longer than the clip", () => {
    expect(validateChatEditOps([{ kind: "trim", clip: 0, clipLabel: "clip 1", toSeconds: 0 }], ctx).ok).toBe(false);
    expect(validateChatEditOps([{ kind: "trim", clip: 0, clipLabel: "clip 1", toSeconds: 11 }], ctx).ok).toBe(false);
    expect(validateChatEditOps([{ kind: "trim", clip: 0, clipLabel: "clip 1", toSeconds: 10 }], ctx).ok).toBe(true);
    expect(validateChatEditOps([{ kind: "cutEnd", clip: 2, clipLabel: "clip 3", seconds: 7 }], ctx).ok).toBe(false);
    expect(validateChatEditOps([{ kind: "split", clip: 0, clipLabel: "clip 1", at: 10 }], ctx).ok).toBe(false);
    expect(validateChatEditOps([{ kind: "split", clip: 0, clipLabel: "clip 1", at: "half" }], ctx).ok).toBe(true);
  });

  it("rejects addText whose wording isn't verbatim in what was typed", () => {
    const invented = validateChatEditOps([{ kind: "addText", clip: 0, clipLabel: "clip 1", text: "Order now!" }], ctx);
    expect(invented.ok).toBe(false);
    const verbatim = validateChatEditOps([{ kind: "addText", clip: 0, clipLabel: "clip 1", text: "Dinner." }], ctx);
    expect(verbatim.ok).toBe(true);
  });

  it("rejects a move to a position past the last clip and an unknown format", () => {
    expect(validateChatEditOps([{ kind: "moveClip", clip: 0, clipLabel: "clip 1", to: 3 }], ctx).ok).toBe(false);
    expect(validateChatEditOps([{ kind: "moveClip", clip: 0, clipLabel: "clip 1", to: 2 }], ctx).ok).toBe(true);
    expect(validateChatEditOps([{ kind: "reframe", formatId: "imax", formatName: "IMAX" }], ctx).ok).toBe(false);
  });

  it("rejects empty, non-array, and oversized input", () => {
    expect(validateChatEditOps([], ctx).ok).toBe(false);
    expect(validateChatEditOps({ kind: "trim" }, ctx).ok).toBe(false);
    expect(validateChatEditOps(Array.from({ length: 21 }, () => good[0]), ctx).ok).toBe(false);
  });
});
