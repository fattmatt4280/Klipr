// Chat-to-edit for the Manual Editor: type a sentence, get an edit.
//
// Deterministic parse only (no AI generation, nothing invented). A sentence
// maps to ops the editor already has — the same model functions the toolbar
// uses (splitClip, move, newText, FORMATS). The chat never generates media,
// voiceover, captions or claims: captions come only from text already on
// the project (the scene's on-screen text once a Studio storyboard was
// assembled), and silences come only from the clip's own decoded audio.
//
// Supported intents (kept in sync with CHAT_EDIT_INTENTS below):
//   trim a clip to N seconds            "cut the scene to 2seconds" / "trim this scene to 3s"
//   cut N seconds off the end / start   "cut the last 2 seconds off clip 2"
//   split a clip                        "split clip 2 at 1.5s" / "split clip 1 in half"
//   speed a clip                        "speed up clip 1 to 1.5x" / "slow down clip 2"
//   add text to a clip                  "add text 'Dinner.' to scene 1"
//   delete a clip                       "delete clip 2"
//   duplicate a clip                    "duplicate clip 1"
//   move / reorder a clip               "move scene 2 first" / "move clip 1 to the end"
//   reframe the project                 "reframe for TikTok" / "make it square"
//   add captions                        "add captions" (uses existing script text only)
//   remove silences                     "cut the silences" (needs audio analysis first)
//
// "scene" and "shot" are aliases for "clip" in every intent, and cut /
// trim / shorten all map to trim. A duration may be glued to its unit
// ("2seconds", "2s", "1.5s") or bare when the intent is a duration
// ("cut the scene to 2"). When no clip is named — "the scene", "this
// scene", or no noun at all — the target defaults to the selected clip,
// else the clip under the playhead, else clip 1.
//
// Anything the parser cannot match is returned as `unrecognized` with the
// raw text echoed back — never guessed. Anything the applier cannot do is
// returned in `skipped` with a reason — never silently dropped.

import { z } from "zod";
import {
  FORMATS,
  MIN_LEN,
  clipLen,
  layout,
  move,
  newText,
  splitClip,
  uid,
  type Clip,
  type Project,
} from "./editor/model";

export type ClipRef = number | "all";

export type ChatEditOp =
  | { kind: "trim"; clip: number; clipLabel: string; toSeconds: number }
  | { kind: "cutEnd"; clip: number; clipLabel: string; seconds: number }
  | { kind: "cutStart"; clip: number; clipLabel: string; seconds: number }
  | { kind: "split"; clip: number; clipLabel: string; at: number | "half" }
  | { kind: "speed"; clip: number; clipLabel: string; speed: number }
  | { kind: "addText"; clip: number; clipLabel: string; text: string }
  | { kind: "deleteClip"; clip: number; clipLabel: string }
  | { kind: "duplicateClip"; clip: number; clipLabel: string }
  | { kind: "moveClip"; clip: number; clipLabel: string; to: number | "first" | "last" | "left" | "right" }
  | { kind: "reframe"; formatId: string; formatName: string }
  | { kind: "addCaptions"; clip: ClipRef; clipLabel: string }
  | { kind: "removeSilences"; clip: ClipRef; clipLabel: string };

// ---- AI fallback: strict schema + validator ----
//
// The chat-edit AI fallback (src/lib/chat-edit-ai.functions.ts) asks the
// model to parse sentences the deterministic parser couldn't match. Its
// output must mirror ChatEditOp exactly — same 12 kinds, same fields, no
// extras — and is checked twice: once on the server (against the project
// state the client sent) and once on the client (against the live project).
// Any single bad op discards the WHOLE batch; the sentences stay
// unrecognized and the deterministic ops still stand.

const clipLabelSchema = z.string().min(1).max(40);
const clipIndexSchema = z.number().int().min(0);

/** Strict zod mirror of ChatEditOp — the AI fallback's output schema. */
export const chatEditOpSchema = z.discriminatedUnion("kind", [
  z.object({ kind: z.literal("trim"), clip: clipIndexSchema, clipLabel: clipLabelSchema, toSeconds: z.number().positive() }).strict(),
  z.object({ kind: z.literal("cutEnd"), clip: clipIndexSchema, clipLabel: clipLabelSchema, seconds: z.number().positive() }).strict(),
  z.object({ kind: z.literal("cutStart"), clip: clipIndexSchema, clipLabel: clipLabelSchema, seconds: z.number().positive() }).strict(),
  z.object({ kind: z.literal("split"), clip: clipIndexSchema, clipLabel: clipLabelSchema, at: z.union([z.number().positive(), z.literal("half")]) }).strict(),
  z.object({ kind: z.literal("speed"), clip: clipIndexSchema, clipLabel: clipLabelSchema, speed: z.number().min(0.25).max(4) }).strict(),
  z.object({ kind: z.literal("addText"), clip: clipIndexSchema, clipLabel: clipLabelSchema, text: z.string().min(1).max(200) }).strict(),
  z.object({ kind: z.literal("deleteClip"), clip: clipIndexSchema, clipLabel: clipLabelSchema }).strict(),
  z.object({ kind: z.literal("duplicateClip"), clip: clipIndexSchema, clipLabel: clipLabelSchema }).strict(),
  z.object({ kind: z.literal("moveClip"), clip: clipIndexSchema, clipLabel: clipLabelSchema, to: z.union([z.number().int().min(0), z.literal("first"), z.literal("last"), z.literal("left"), z.literal("right")]) }).strict(),
  z.object({ kind: z.literal("reframe"), formatId: z.string().min(1).max(40), formatName: z.string().min(1).max(40) }).strict(),
  z.object({ kind: z.literal("addCaptions"), clip: z.union([clipIndexSchema, z.literal("all")]), clipLabel: clipLabelSchema }).strict(),
  z.object({ kind: z.literal("removeSilences"), clip: z.union([clipIndexSchema, z.literal("all")]), clipLabel: clipLabelSchema }).strict(),
]);

export interface ChatEditValidationContext {
  clipCount: number;
  /** Playback length in seconds per clip (index-aligned with the project). */
  clipLengths: number[];
  /** The raw sentences the AI was asked about (for the addText verbatim check). */
  rawSentences: string[];
}

export type ChatEditValidation =
  | { ok: true; ops: ChatEditOp[] }
  | { ok: false; error: string };

/**
 * Validate AI-produced ops against live project state. Checks, per op:
 * kind is one of the 12 (via the strict schema — extra keys rejected),
 * clip index in range ("all" only for addCaptions / removeSilences),
 * durations > 0 and within the clip's length, speed 0.25–4, formatId a
 * real format, and addText text copied word-for-word from a raw sentence.
 * Display-only fields (clipLabel, formatName) are normalized to canonical
 * values so preview chips can never show a label the AI invented.
 * Returns the normalized ops on success; on ANY bad op the whole batch
 * is rejected — never a partial apply.
 */
export function validateChatEditOps(input: unknown, ctx: ChatEditValidationContext): ChatEditValidation {
  if (!Array.isArray(input)) return { ok: false, error: "The AI answer wasn't a list of edits." };
  if (input.length === 0) return { ok: false, error: "The AI couldn't turn that into an edit." };
  if (input.length > 20) return { ok: false, error: "The AI returned too many edits at once." };
  const raw = ctx.rawSentences.map((s) => s.trim().replace(/\s+/g, " ")).join("\n");
  const ops: ChatEditOp[] = [];
  for (const rawOp of input) {
    const parsed = chatEditOpSchema.safeParse(rawOp);
    if (!parsed.success) return { ok: false, error: "The AI returned an edit in a shape I can't use." };
    const op = parsed.data;
    if (op.kind === "reframe") {
      const f = FORMATS.find((x) => x.id === op.formatId);
      if (!f) return { ok: false, error: `Unknown format "${op.formatId}".` };
      ops.push({ kind: "reframe", formatId: f.id, formatName: f.name });
      continue;
    }
    const clip = op.clip;
    if (clip !== "all" && clip >= ctx.clipCount) {
      return { ok: false, error: `Clip ${clip + 1} doesn't exist (only ${ctx.clipCount} clips).` };
    }
    const len = clip === "all" ? undefined : ctx.clipLengths[clip];
    if (clip !== "all" && (len === undefined || !(len > 0))) {
      return { ok: false, error: `Clip ${clip + 1} has no length to check against.` };
    }
    const label = clip === "all" ? "all clips" : `clip ${clip + 1}`;
    switch (op.kind) {
      case "trim":
        if (op.toSeconds > len!) return { ok: false, error: `Trim to ${op.toSeconds}s is longer than ${label} (${len!.toFixed(1)}s).` };
        ops.push({ ...op, clipLabel: label });
        break;
      case "cutEnd":
      case "cutStart":
        if (op.seconds > len!) return { ok: false, error: `Cutting ${op.seconds}s is longer than ${label} (${len!.toFixed(1)}s).` };
        ops.push({ ...op, clipLabel: label });
        break;
      case "split":
        if (op.at !== "half" && op.at >= len!) return { ok: false, error: `Can't split ${label} at ${op.at}s — the clip is only ${len!.toFixed(1)}s long.` };
        ops.push({ ...op, clipLabel: label });
        break;
      case "speed":
        ops.push({ ...op, clipLabel: label });
        break;
      case "addText": {
        const text = op.text.trim().replace(/\s+/g, " ");
        if (!text || !raw.includes(text)) return { ok: false, error: `The text "${text}" isn't in what you typed — the AI may have invented it.` };
        ops.push({ ...op, text, clipLabel: label });
        break;
      }
      case "deleteClip":
      case "duplicateClip":
        ops.push({ ...op, clipLabel: label });
        break;
      case "moveClip":
        if (typeof op.to === "number" && op.to >= ctx.clipCount) {
          return { ok: false, error: `Can't move to position ${op.to + 1} — there are only ${ctx.clipCount} clips.` };
        }
        ops.push({ ...op, clipLabel: label });
        break;
      case "addCaptions":
      case "removeSilences":
        ops.push({ ...op, clipLabel: label });
        break;
    }
  }
  return { ok: true, ops };
}

export interface ChatParseResult {
  ops: ChatEditOp[];
  /** Sentences the parser could not match — echoed back verbatim. */
  unrecognized: string[];
  empty: boolean;
}

export interface ApplyResult {
  project: Project;
  applied: string[];
  skipped: { op: ChatEditOp; reason: string }[];
}

/** One silence span in seconds, within the decoded audio. */
export interface SilenceRange {
  start: number;
  end: number;
}

/** One proposed cut, in clip-local playback seconds (0..clipLen). */
export interface SilenceCut {
  clipId: string;
  start: number;
  end: number;
}

export const CHAT_EDIT_INTENTS: { name: string; example: string }[] = [
  { name: "Trim a clip", example: "cut the scene to 2 seconds" },
  { name: "Cut seconds off the end", example: "cut the last 2 seconds off this scene" },
  { name: "Split a clip", example: "split this scene at 1.5s" },
  { name: "Speed a clip", example: "speed up this scene to 1.5x" },
  { name: "Add text", example: "add text 'Dinner.' to scene 1" },
  { name: "Delete a clip", example: "delete this scene" },
  { name: "Duplicate a clip", example: "duplicate this scene" },
  { name: "Move a clip", example: "move scene 2 first" },
  { name: "Reframe", example: "reframe for TikTok" },
  { name: "Add captions", example: "add captions" },
  { name: "Remove silences", example: "cut the silences" },
];

// Scene-worded examples, including a second trim phrasing — the live
// failure was "Cut the scene to 2seconds", which the v1 examples never showed.
export const CHAT_EDIT_EXAMPLES = [...CHAT_EDIT_INTENTS.map((i) => i.example), "trim this scene to 3s"];

/** A duration: number + optional unit, glued or spaced — "2", "2s", "2sec", "2seconds", "2 seconds", "1.5s". */
const DUR = String.raw`(\d+(?:\.\d+)?)\s*(?:seconds|second|secs|sec|s)?`;
/** Same, but the unit is required — for "make this scene 3 seconds", which has no "to". */
const DUR_UNITED = String.raw`(\d+(?:\.\d+)?)\s*(?:seconds|second|secs|sec|s)\b`;
const ORDINALS: Record<string, number> = { first: 0, second: 1, third: 2, fourth: 3, fifth: 4, sixth: 5, seventh: 6, eighth: 7, ninth: 8, tenth: 9 };

/** "clip 2", "scene 2", "the second clip", "the last scene", "this clip". Null when no clip is named. */
function clipRef(text: string, clipCount: number, selectedIndex?: number): { index: number; label: string } | null {
  const m = /(clip|scene|shot)\s+(\d+)(?!\s*(?:seconds|second|secs|sec|s)\b)/i.exec(text);
  if (m) return { index: Number(m[2]) - 1, label: `${m[1]!.toLowerCase()} ${Number(m[2])}` };
  const ord = /(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+(clip|scene|shot)/i.exec(text);
  if (ord) return { index: ORDINALS[ord[1]!.toLowerCase()]!, label: `${ord[1]!.toLowerCase()} ${ord[2]!.toLowerCase()}` };
  if (/(last|final)\s+(clip|scene|shot)/i.test(text)) {
    const noun = /(last|final)\s+(clip|scene|shot)/i.exec(text)![2]!.toLowerCase();
    return { index: clipCount - 1, label: `last ${noun}` };
  }
  if (/(this|selected|current)\s+(clip|scene|shot)/i.test(text) || /\bthis one\b/i.test(text)) {
    const noun = /(this|selected|current)\s+(clip|scene|shot)/i.exec(text)?.[2]?.toLowerCase() ?? "clip";
    if (selectedIndex !== undefined && selectedIndex >= 0) return { index: selectedIndex, label: `this ${noun}` };
    return null;
  }
  return null;
}

/**
 * Default target when no clip is named ("the scene", "this scene" with
 * nothing selected, or no noun at all): the selected clip first, else the
 * clip under the playhead, else clip 1. Null only when there are no clips.
 */
function defaultTarget(clipCount: number, selectedIndex?: number, playheadIndex?: number): { index: number; label: string } | null {
  if (selectedIndex !== undefined && selectedIndex >= 0 && selectedIndex < clipCount) return { index: selectedIndex, label: `clip ${selectedIndex + 1}` };
  if (playheadIndex !== undefined && playheadIndex >= 0 && playheadIndex < clipCount) return { index: playheadIndex, label: `clip ${playheadIndex + 1}` };
  if (clipCount > 0) return { index: 0, label: "clip 1" };
  return null;
}

/** Named clip when given, else the default target above. */
function resolveTarget(text: string, clipCount: number, selectedIndex?: number, playheadIndex?: number): { index: number; label: string } | null {
  return clipRef(text, clipCount, selectedIndex) ?? defaultTarget(clipCount, selectedIndex, playheadIndex);
}

function parseSeconds(token: string | undefined): number | null {
  if (token === undefined) return null;
  const n = Number(token);
  return Number.isFinite(n) && n > 0 ? n : null;
}

/** Parse one sentence into ops (usually 0 or 1). Returns null when it matches nothing. */
function parseSentence(sentence: string, clipCount: number, selectedIndex?: number, playheadIndex?: number): ChatEditOp | null {
  const s = sentence.trim().replace(/\s+/g, " ");
  if (!s) return null;
  const ref = clipRef(s, clipCount, selectedIndex);
  // Default target for clip intents with no named clip: selected, else
  // playhead, else clip 1. Resolved lazily per intent so "add captions"
  // / "remove silences" keep their all-clips default.
  const target = () => resolveTarget(s, clipCount, selectedIndex, playheadIndex);

  // Remove silences — check before generic "cut", which it contains.
  if (/(remove|cut|trim|delete|kill)\b.*\b(silence|silences|quiet|dead air)\b/i.test(s)) {
    return { kind: "removeSilences", clip: ref ? ref.index : "all", clipLabel: ref ? ref.label : "all clips" };
  }
  // Captions — before "add text", which it is not.
  if (/\b(add|create|make|generate)\b.*\b(captions?|subtitles?)\b/i.test(s) || /^\s*caption\b/i.test(s)) {
    return { kind: "addCaptions", clip: ref ? ref.index : "all", clipLabel: ref ? ref.label : "all clips" };
  }
  // Reframe — no clip involved.
  const fmt = /(tiktok|reels?|shorts?|vertical|9:16|9x16|square|1:1|1x1|portrait|4:5|feed|landscape|youtube|16:9|widescreen|horizontal)/i.exec(s);
  if (/\b(reframe|format|convert|make it|crop)\b/i.test(s) && fmt) {
    const w = fmt[1]!.toLowerCase();
    const id =
      w === "square" || w === "1:1" || w === "1x1" ? "square"
      : w === "portrait" || w === "4:5" || w === "feed" ? "igpost"
      : w === "landscape" || w === "youtube" || w === "16:9" || w === "widescreen" || w === "horizontal" ? "youtube"
      : "tiktok";
    const f = FORMATS.find((x) => x.id === id)!;
    return { kind: "reframe", formatId: f.id, formatName: f.name };
  }
  // Add text — quoted text is required, so we never guess what it should say.
  const quoted = /add\s+text\s+["']([^"']+)["']/i.exec(s);
  if (quoted) {
    const t = target();
    if (!t) return null;
    return { kind: "addText", clip: t.index, clipLabel: t.label, text: quoted[1]!.trim() };
  }
  // Split.
  if (/\bsplit\b/i.test(s)) {
    const t = target();
    if (!t) return null;
    const half = /\bin half\b/i.test(s);
    const at = parseSeconds(new RegExp(`at\\s+${DUR}`, "i").exec(s)?.[1]);
    if (half) return { kind: "split", clip: t.index, clipLabel: t.label, at: "half" };
    if (at !== null) return { kind: "split", clip: t.index, clipLabel: t.label, at };
    return null;
  }
  // Speed.
  const speedM = /(?:speed\s+up|slow\s+down|set\s+(?:the\s+)?speed\s+of)\b.*?(?:to\s+)?(\d+(?:\.\d+)?)\s*x\b/i.exec(s);
  if (/speed/i.test(s) && speedM) {
    const t = target();
    if (!t) return null;
    return { kind: "speed", clip: t.index, clipLabel: t.label, speed: Number(speedM[1]) };
  }
  if (/speed\s+up\b/i.test(s)) {
    const t = target();
    if (t) return { kind: "speed", clip: t.index, clipLabel: t.label, speed: 2 };
  }
  if (/slow\s+down\b/i.test(s)) {
    const t = target();
    if (t) return { kind: "speed", clip: t.index, clipLabel: t.label, speed: 0.5 };
  }
  // Trim to a length: "cut the scene to 2seconds", "trim clip 1 to 3s",
  // "shorten clip 2 to 4s", "set clip 1 to 4 seconds", "make this scene
  // 3 seconds", "cut the scene to 2" (bare number — seconds implied).
  const trimTo =
    new RegExp(`(?:cut|trim|shorten|make|set)\\b.*\\bto\\s+${DUR}`, "i").exec(s) ??
    new RegExp(`(?:make|set)\\b.*?${DUR_UNITED}`, "i").exec(s);
  if (trimTo) {
    const secs = parseSeconds(trimTo[1]);
    const t = target();
    if (!t || secs === null) return null;
    return { kind: "trim", clip: t.index, clipLabel: t.label, toSeconds: secs };
  }
  // Cut N seconds off the end / start.
  const cutEnd = new RegExp(`(?:cut|trim|remove)\\b.*\\b(?:last|final)\\s+${DUR}`, "i").exec(s);
  if (cutEnd) {
    const secs = parseSeconds(cutEnd[1]);
    const t = target();
    if (!t || secs === null) return null;
    return { kind: "cutEnd", clip: t.index, clipLabel: t.label, seconds: secs };
  }
  const cutOffEnd = new RegExp(`(?:cut|trim|remove)\\s+${DUR}\\s+off\\s+(?:the\\s+)?end`, "i").exec(s);
  if (cutOffEnd) {
    const secs = parseSeconds(cutOffEnd[1]);
    const t = target();
    if (!t || secs === null) return null;
    return { kind: "cutEnd", clip: t.index, clipLabel: t.label, seconds: secs };
  }
  const cutOffStart = new RegExp(`(?:cut|trim|remove)\\s+${DUR}\\s+off\\s+(?:the\\s+)?(?:start|beginning|front)`, "i").exec(s);
  if (cutOffStart) {
    const secs = parseSeconds(cutOffStart[1]);
    const t = target();
    if (!t || secs === null) return null;
    return { kind: "cutStart", clip: t.index, clipLabel: t.label, seconds: secs };
  }
  const cutFirst = new RegExp(`(?:cut|trim|remove)\\b.*\\b(?:first|start)\\s+${DUR}`, "i").exec(s);
  if (cutFirst) {
    const secs = parseSeconds(cutFirst[1]);
    const t = target();
    if (!t || secs === null) return null;
    return { kind: "cutStart", clip: t.index, clipLabel: t.label, seconds: secs };
  }
  // Delete.
  if (/^(delete|remove)\b/i.test(s) && !/silence/i.test(s)) {
    const t = target();
    if (!t) return null;
    return { kind: "deleteClip", clip: t.index, clipLabel: t.label };
  }
  // Duplicate.
  if (/\b(duplicate|copy)\b/i.test(s)) {
    const t = target();
    if (!t) return null;
    return { kind: "duplicateClip", clip: t.index, clipLabel: t.label };
  }
  // Move / reorder.
  if (/\bmove\b/i.test(s)) {
    const t = target();
    if (!t) return null;
    if (/\b(first|to the (start|front|beginning))\b/i.test(s)) return { kind: "moveClip", clip: t.index, clipLabel: t.label, to: "first" };
    if (/\b(last|to the end)\b/i.test(s)) return { kind: "moveClip", clip: t.index, clipLabel: t.label, to: "last" };
    if (/\bleft\b/i.test(s)) return { kind: "moveClip", clip: t.index, clipLabel: t.label, to: "left" };
    if (/\bright\b/i.test(s)) return { kind: "moveClip", clip: t.index, clipLabel: t.label, to: "right" };
    const pos = new RegExp(`to\\s+position\\s+(\\d+)`, "i").exec(s) ?? new RegExp(`to\\s+(\\d+)(?:st|nd|rd|th)?\\b`, "i").exec(s);
    if (pos) return { kind: "moveClip", clip: t.index, clipLabel: t.label, to: Math.max(0, Number(pos[1]) - 1) };
    return null;
  }
  return null;
}

/**
 * Parse chat input into edit ops. Sentences split on newlines, semicolons
 * and "and then". `selectedIndex` resolves "this clip"; `playheadIndex`
 * is the clip under the playhead. A clip intent with no named clip
 * defaults to the selected clip, else the playhead clip, else clip 1.
 */
export function parseChatEdit(input: string, clipCount: number, selectedIndex?: number, playheadIndex?: number): ChatParseResult {
  const sentences = input
    .split(/\r?\n|;|\s+and then\s+/i)
    .map((x) => x.trim().replace(/[.]+$/, ""))
    .filter(Boolean);
  if (!sentences.length) return { ops: [], unrecognized: [], empty: true };
  const ops: ChatEditOp[] = [];
  const unrecognized: string[] = [];
  for (const sentence of sentences) {
    const op = parseSentence(sentence, clipCount, selectedIndex, playheadIndex);
    if (op) ops.push(op);
    else unrecognized.push(sentence);
  }
  return { ops, unrecognized, empty: false };
}

/** Plain-English description of one op, for the preview chips. */
export function describeOp(op: ChatEditOp): string {
  switch (op.kind) {
    case "trim": return `Trim ${op.clipLabel} to ${op.toSeconds}s`;
    case "cutEnd": return `Cut the last ${op.seconds}s off ${op.clipLabel}`;
    case "cutStart": return `Cut the first ${op.seconds}s off ${op.clipLabel}`;
    case "split": return op.at === "half" ? `Split ${op.clipLabel} in half` : `Split ${op.clipLabel} at ${op.at}s`;
    case "speed": return `Set ${op.clipLabel} speed to ${op.speed}×`;
    case "addText": return `Add text "${op.text}" to ${op.clipLabel}`;
    case "deleteClip": return `Delete ${op.clipLabel}`;
    case "duplicateClip": return `Duplicate ${op.clipLabel}`;
    case "moveClip": return `Move ${op.clipLabel} ${op.to === "first" ? "first" : op.to === "last" ? "last" : op.to === "left" ? "left" : op.to === "right" ? "right" : `to position ${op.to + 1}`}`;
    case "reframe": return `Reframe to ${op.formatName}`;
    case "addCaptions": return op.clip === "all" ? "Add captions to all clips" : `Add captions to ${op.clipLabel}`;
    case "removeSilences": return op.clip === "all" ? "Remove silences from all clips" : `Remove silences from ${op.clipLabel}`;
  }
}

// ---- applier ----

export interface ApplyOptions {
  /** Override for caption source text. Default: the project's existing
   *  on-screen text items overlapping the clip's span (a Studio storyboard's
   *  on_screen_text lands there via scenesToProject). Return null when the
   *  clip has no script text — the op is then skipped, never invented. */
  scriptText?: (clip: Clip, index: number, project: Project) => string | null;
  /** Precomputed silence cuts (from audio analysis in the preview step).
   *  A removeSilences op with no cuts here is skipped, not guessed. */
  silenceCuts?: SilenceCut[];
}

const clipAt = (p: Project, i: number) => (i >= 0 && i < p.clips.length ? p.clips[i]! : undefined);

/** Script text for a clip: override first, else on-screen text overlapping its span. */
function scriptTextFor(p: Project, index: number, opts: ApplyOptions): string | null {
  const clip = clipAt(p, index);
  if (!clip) return null;
  const fromProvider = opts.scriptText?.(clip, index, p);
  if (fromProvider !== undefined && fromProvider !== null) return fromProvider.trim() || null;
  if (opts.scriptText) return null; // provider given and had nothing — do not fall back
  const span = layout(p.clips).find((l) => l.clip.id === clip.id);
  if (!span) return null;
  const hit = p.texts.filter((x) => x.start < span.end && x.end > span.start);
  return hit.length ? hit.map((x) => x.text).join(" ").trim() || null : null;
}

function captionItem(p: Project, clipIndex: number, text: string) {
  const span = layout(p.clips).find((l) => l.clip.id === p.clips[clipIndex]!.id);
  if (!span) return null;
  const x = newText(span.start, span.end);
  x.text = text;
  x.start = span.start;
  x.end = span.end;
  x.size = 64;
  x.animIn = "pop";
  x.animOut = "fade";
  x.base = { ...x.base, y: 0.32 };
  return x;
}

/**
 * Apply parsed ops to a project. Pure: returns a new Project (or the same
 * object when nothing applied) plus what was applied and what was skipped
 * with a reason. Every op goes through the existing model functions, so
 * the result is undoable through the editor's normal history path.
 */
export function applyChatEdit(project: Project, ops: ChatEditOp[], opts: ApplyOptions = {}): ApplyResult {
  let p = project;
  const applied: string[] = [];
  const skipped: { op: ChatEditOp; reason: string }[] = [];
  const skip = (op: ChatEditOp, reason: string) => skipped.push({ op, reason });

  for (const op of ops) {
    if (op.kind === "reframe") {
      const f = FORMATS.find((x) => x.id === op.formatId);
      if (!f) { skip(op, `Unknown format "${op.formatId}".`); continue; }
      if (p.format === f.id) { skip(op, `Already ${f.name}.`); continue; }
      p = { ...p, format: f.id, width: f.w, height: f.h };
      applied.push(describeOp(op));
      continue;
    }
    if (op.kind === "addCaptions") {
      const targets = op.clip === "all" ? p.clips.map((_, i) => i) : [op.clip];
      let any = false;
      for (const i of targets) {
        const clip = clipAt(p, i);
        if (!clip) { skip(op, op.clip === "all" ? "" : `Clip ${i + 1} doesn't exist (only ${p.clips.length} clips).`); continue; }
        const text = scriptTextFor(p, i, opts);
        if (!text) { skip(op, `No script text for captions on clip ${i + 1}.`); continue; }
        const span = layout(p.clips).find((l) => l.clip.id === clip.id);
        // Only an item that already looks like a caption (size 64, same
        // text, same span) counts — the source on-screen text itself is not one.
        const exists = span && p.texts.some((x) => x.text === text && x.size === 64 && Math.abs(x.start - span.start) < 0.01 && Math.abs(x.end - span.end) < 0.01);
        if (exists) { skip(op, `Captions already exist for clip ${i + 1}.`); continue; }
        const item = captionItem(p, i, text);
        if (!item) { skip(op, `Couldn't place captions for clip ${i + 1}.`); continue; }
        p = { ...p, texts: [...p.texts, item] };
        any = true;
      }
      if (any) applied.push(describeOp(op));
      continue;
    }
    if (op.kind === "removeSilences") {
      const cuts = (opts.silenceCuts ?? []).filter((c) => {
        if (op.clip === "all") return true;
        const clip = clipAt(p, op.clip);
        return clip ? c.clipId === clip.id : false;
      });
      if (!cuts.length) {
        skip(op, op.clip === "all" ? "No silences found, or audio analysis hasn't run yet." : "No silences found for that clip, or audio analysis hasn't run yet.");
        continue;
      }
      const before = p;
      const r = applySilenceCuts(p, cuts);
      p = r.project;
      if (p !== before) applied.push(`${describeOp(op)} — ${r.removed} cut${r.removed === 1 ? "" : "s"}, ${r.removedSeconds.toFixed(1)}s removed`);
      else skip(op, "No silences found.");
      continue;
    }

    // Clip-targeted ops.
    const clip = clipAt(p, op.clip);
    if (!clip) { skip(op, `Clip ${op.clip + 1} doesn't exist (only ${p.clips.length} clips).`); continue; }
    const len = clipLen(clip);

    switch (op.kind) {
      case "trim": {
        if (op.toSeconds >= len) { skip(op, `${op.clipLabel} is already ${len.toFixed(1)}s or shorter.`); break; }
        const target = Math.max(MIN_LEN, Math.min(op.toSeconds, (clip.srcDur - clip.in) / clip.speed));
        p = { ...p, clips: p.clips.map((c) => (c.id === clip.id ? { ...c, out: c.in + target * c.speed } : c)) };
        applied.push(describeOp(op));
        break;
      }
      case "cutEnd": {
        const keep = Math.max(MIN_LEN, len - op.seconds);
        if (keep >= len) { skip(op, `${op.clipLabel} is only ${len.toFixed(1)}s long.`); break; }
        p = { ...p, clips: p.clips.map((c) => (c.id === clip.id ? { ...c, out: c.in + keep * c.speed } : c)) };
        applied.push(describeOp(op));
        break;
      }
      case "cutStart": {
        const cut = Math.min(op.seconds, len - MIN_LEN);
        if (cut <= 0) { skip(op, `${op.clipLabel} is only ${len.toFixed(1)}s long.`); break; }
        p = {
          ...p,
          clips: p.clips.map((c) =>
            c.id === clip.id
              ? { ...c, in: c.in + cut * c.speed, keyframes: c.keyframes.filter((k) => k.t >= cut).map((k) => ({ ...k, t: k.t - cut })) }
              : c,
          ),
        };
        applied.push(describeOp(op));
        break;
      }
      case "split": {
        const at = op.at === "half" ? len / 2 : op.at;
        const r = splitClip(clip, at);
        if (!r) { skip(op, `Can't split ${op.clipLabel} at ${at.toFixed(1)}s — too close to an edge.`); break; }
        p = { ...p, clips: p.clips.flatMap((c) => (c.id === clip.id ? r : [c])) };
        applied.push(describeOp(op));
        break;
      }
      case "speed": {
        if (op.speed < 0.25 || op.speed > 4) { skip(op, `Speed ${op.speed}× is out of range (0.25×–4×).`); break; }
        p = { ...p, clips: p.clips.map((c) => (c.id === clip.id ? { ...c, speed: op.speed } : c)) };
        applied.push(describeOp(op));
        break;
      }
      case "addText": {
        const span = layout(p.clips).find((l) => l.clip.id === clip.id);
        if (!span) { skip(op, `Couldn't place text for ${op.clipLabel}.`); break; }
        const x = newText(span.start, span.end);
        x.text = op.text;
        x.start = span.start;
        x.end = span.end;
        x.size = 84;
        x.base = { ...x.base, y: 0.28 };
        p = { ...p, texts: [...p.texts, x] };
        applied.push(describeOp(op));
        break;
      }
      case "deleteClip": {
        p = { ...p, clips: p.clips.filter((c) => c.id !== clip.id) };
        applied.push(describeOp(op));
        break;
      }
      case "duplicateClip": {
        const copy: Clip = { ...clip, id: uid() };
        p = {
          ...p,
          clips: p.clips.flatMap((c) => (c.id === clip.id ? [c, copy] : [c])),
        };
        applied.push(describeOp(op));
        break;
      }
      case "moveClip": {
        const from = p.clips.findIndex((c) => c.id === clip.id);
        const to = op.to === "first" ? 0 : op.to === "last" ? p.clips.length - 1 : op.to === "left" ? from - 1 : op.to === "right" ? from + 1 : op.to;
        if (to === from) { skip(op, `${op.clipLabel} is already there.`); break; }
        p = { ...p, clips: move(p.clips, from, Math.max(0, Math.min(p.clips.length - 1, to))) };
        applied.push(describeOp(op));
        break;
      }
    }
  }
  return { project: p, applied, skipped: skipped.filter((s) => s.reason) };
}

// ---- silence detection (pure) ----

/** Default silence knobs: quieter than -34dB, lasting at least 0.5s. */
export const SILENCE_DEFAULTS = { threshold: 0.02, minDuration: 0.5, windowSeconds: 0.02, hopSeconds: 0.01 } as const;

/**
 * Find silent spans in decoded audio samples (mono or first channel).
 * Windows the audio, marks windows under `threshold` RMS as silent, merges
 * neighbours, and drops spans shorter than `minDuration`. Short blips of
 * sound inside a silence do not break it when they last under 0.15s.
 */
export function findSilences(
  samples: Float32Array,
  sampleRate: number,
  opts: { threshold?: number; minDuration?: number; windowSeconds?: number; hopSeconds?: number } = {},
): SilenceRange[] {
  const threshold = opts.threshold ?? SILENCE_DEFAULTS.threshold;
  const minDuration = opts.minDuration ?? SILENCE_DEFAULTS.minDuration;
  const win = Math.max(1, Math.round((opts.windowSeconds ?? SILENCE_DEFAULTS.windowSeconds) * sampleRate));
  const hop = Math.max(1, Math.round((opts.hopSeconds ?? SILENCE_DEFAULTS.hopSeconds) * sampleRate));
  if (samples.length < win || sampleRate <= 0) return [];
  const silent: boolean[] = [];
  for (let start = 0; start + win <= samples.length; start += hop) {
    let sum = 0;
    for (let i = start; i < start + win; i++) sum += samples[i]! * samples[i]!;
    silent.push(Math.sqrt(sum / win) < threshold);
  }
  // Merge silent windows, tolerating sound blips under 0.15s.
  const gapWindows = Math.max(1, Math.round(0.15 / (hop / sampleRate)));
  const ranges: SilenceRange[] = [];
  let i = 0;
  while (i < silent.length) {
    if (!silent[i]) { i++; continue; }
    let j = i;
    while (j < silent.length) {
      if (silent[j]) { j++; continue; }
      // Look ahead: a short burst of sound does not end the silence.
      let k = j;
      while (k < silent.length && !silent[k] && k - j < gapWindows) k++;
      if (k < silent.length && silent[k]) { j = k; continue; }
      break;
    }
    const start = (i * hop) / sampleRate;
    const end = Math.min(samples.length / sampleRate, ((j - 1) * hop + win) / sampleRate);
    if (end - start >= minDuration) ranges.push({ start: Math.round(start * 100) / 100, end: Math.round(end * 100) / 100 });
    i = Math.max(j, i + 1);
  }
  return ranges;
}

/**
 * Turn silence ranges (sample-time seconds) into per-clip cut ranges in
 * clip-local playback seconds. Ranges outside the clip are dropped.
 */
export function proposeSilenceCuts(
  samples: Float32Array,
  sampleRate: number,
  clipId: string,
  clipIn: number,
  clipSpeed: number,
  clipLenSeconds: number,
  opts?: { threshold?: number; minDuration?: number },
): SilenceCut[] {
  return findSilences(samples, sampleRate, opts)
    .map((r) => {
      const start = (r.start - clipIn) / clipSpeed;
      const end = (r.end - clipIn) / clipSpeed;
      return { clipId, start: Math.max(0, start), end: Math.min(clipLenSeconds, end) };
    })
    .filter((c) => c.end - c.start >= (opts?.minDuration ?? SILENCE_DEFAULTS.minDuration) * 0.8);
}

/**
 * Apply silence cuts to a project. Each cut goes through splitClip +
 * delete: an internal cut splits at the end, then at the start, and the
 * middle piece is deleted; a cut touching the start or end splits once
 * and deletes the outer piece. Returns the new project and what was cut.
 */
export function applySilenceCuts(
  project: Project,
  cuts: SilenceCut[],
): { project: Project; removed: number; removedSeconds: number } {
  let p = project;
  let removed = 0;
  let removedSeconds = 0;
  const byClip = new Map<string, SilenceCut[]>();
  for (const c of cuts) {
    const list = byClip.get(c.clipId) ?? [];
    list.push(c);
    byClip.set(c.clipId, list);
  }
  for (const [clipId, list] of byClip) {
    // Latest first, so earlier splits don't shift later cut positions.
    const sorted = [...list].sort((a, b) => b.start - a.start);
    for (const cut of sorted) {
      const clip = p.clips.find((c) => c.id === clipId);
      if (!clip) continue;
      const len = clipLen(clip);
      const s = Math.max(0, Math.min(cut.start, len));
      const e = Math.max(0, Math.min(cut.end, len));
      if (e - s < 0.05) continue;
      if (s <= MIN_LEN) {
        // Cut touches the start: split at the end, drop the head.
        const r = splitClip(clip, e);
        if (!r) continue;
        p = { ...p, clips: p.clips.flatMap((c) => (c.id === clip.id ? [r[1]] : [c])) };
      } else if (e >= len - MIN_LEN) {
        // Cut touches the end: split at the start, drop the tail.
        const r = splitClip(clip, s);
        if (!r) continue;
        p = { ...p, clips: p.clips.flatMap((c) => (c.id === clip.id ? [r[0]] : [c])) };
      } else {
        const r1 = splitClip(clip, e);
        if (!r1) continue;
        const r2 = splitClip(r1[0], s);
        if (!r2) continue;
        // r2[1] is the silent middle — delete it, keep head + tail.
        p = { ...p, clips: p.clips.flatMap((c) => (c.id === clip.id ? [r2[0], r1[1]] : [c])) };
      }
      removed++;
      removedSeconds += e - s;
    }
  }
  return { project: p, removed, removedSeconds: Math.round(removedSeconds * 100) / 100 };
}

/** Decode a clip's audio to samples on-device (browser only). */
export async function decodeClipAudio(url: string): Promise<{ samples: Float32Array; sampleRate: number }> {
  if (typeof window === "undefined" || typeof window.AudioContext === "undefined") {
    throw new Error("Audio decoding needs a browser.");
  }
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Couldn't fetch the clip audio (${res.status}).`);
  const buf = await res.arrayBuffer();
  const ctx = new AudioContext();
  try {
    const decoded = await ctx.decodeAudioData(buf);
    return { samples: new Float32Array(decoded.getChannelData(0)), sampleRate: decoded.sampleRate };
  } finally {
    void ctx.close();
  }
}
