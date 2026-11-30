import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "@tanstack/react-router";
import {
  Plus, Type, Music2, RectangleVertical, Download, Play, Pause, Undo2, Redo2, Diamond, Scissors, Gauge, Blend, SlidersHorizontal,
  Palette, Move, Eraser, Volume2, FlipHorizontal, Copy, Trash2, ChevronLeft, ChevronRight, X, Pencil, CaseSensitive, Sparkles, ZoomIn, ZoomOut, Share2, Send,
  Maximize2, Minimize2, LayoutGrid, List, MessageSquareText,
  Search,
} from "lucide-react";
import {
  FILTER_PRESETS, FONTS, FORMATS, SPEEDS, TEXT_ANIMS, TRANSITIONS, MIN_LEN, clipLen, fmtTime, layout, move, newClip, newProject, newText, setXform,
  splitClip, toggleKeyframe, totalLen, uid, xformAt, type Clip, type Project, type TextItem, type Xform,
} from "@/lib/editor/model";
import { Engine, probeAudio, probeVideo } from "@/lib/editor/engine";
import { ShotSearch } from "./shot-search";
import { StoryboardView } from "./StoryboardView";
import { clipFrame } from "@/lib/editor/edge-frames";
import { parseChatEdit, applyChatEdit, decodeClipAudio, proposeSilenceCuts, describeOp, validateChatEditOps, CHAT_EDIT_EXAMPLES, type ChatParseResult, type SilenceCut } from "@/lib/chat-edit";
import { askChatEditAi } from "@/lib/chat-edit-ai.functions";
import { startAiTransition, pollAiTransition } from "@/lib/ai-transition.functions";
import { uploadMedia } from "@/lib/media-store";
import { editorDraft, exportStore } from "@/lib/editor/store";
import { loadSegmenter } from "@/lib/editor/segment";
import { shareMp4 } from "@/lib/api";
import { Spinner, TabBar } from "@/components/klipr";
import { SaveCreation } from "@/components/save-creation";
import { ImportLinkModal, type Imported } from "@/components/import-link";
import { Link2 } from "lucide-react";

type Sel = { type: "clip" | "text" | "music"; id: string } | null;
type Hist = { past: Project[]; present: Project; future: Project[] };

const COLORS = ["#ffffff", "#000000", "#c6ff3d", "#ff3d6e", "#ffd400", "#3dd6ff", "#a35bff", "#ff8a00"];

export function Editor({ modeSwitch }: { modeSwitch: ReactNode }) {
  const navigate = useNavigate();
  const [h, setH] = useState<Hist>(() => ({ past: [], present: editorDraft.project ?? newProject(), future: [] }));
  const p = h.present;
  const last = useRef({ tag: "", at: 0 });
  const update = useCallback((fn: (p: Project) => Project, tag = "") => {
    setH((h) => {
      const next = fn(h.present);
      if (next === h.present) return h;
      const now = Date.now();
      const merge = tag && last.current.tag === tag && now - last.current.at < 900;
      last.current = { tag, at: now };
      return merge ? { ...h, present: next } : { past: [...h.past.slice(-60), h.present], present: next, future: [] };
    });
  }, []);
  const undo = () => setH((h) => (h.past.length ? { past: h.past.slice(0, -1), present: h.past[h.past.length - 1]!, future: [h.present, ...h.future] } : h));
  const redo = () => setH((h) => (h.future.length ? { past: [...h.past, h.present], present: h.future[0]!, future: h.future.slice(1) } : h));
  useEffect(() => void (editorDraft.project = p), [p]);

  const [sel, setSel] = useState<Sel>(null);
  const [panel, setPanel] = useState<string | null>(null);
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [full, setFull] = useState(false);
  const [pps, setPps] = useState(60);
  const [sheet, setSheet] = useState<"format" | "export" | "search" | null>(null);
  const [picking, setPicking] = useState(false);
  const [segMsg, setSegMsg] = useState("");
  const [view, setView] = useState<"timeline" | "storyboard">("timeline");
  const [chatInput, setChatInput] = useState("");
  const [chatPreview, setChatPreview] = useState<{
    result: ChatParseResult;
    silenceCuts: SilenceCut[];
    analyzing: boolean;
    notes: string;
    done: { applied: string[]; skipped: string[] } | null;
    /** The AI fallback is in flight — Apply stays disabled until it answers. */
    askingAi: boolean;
    /** Indexes into result.ops that came from the AI (shown with an AI tag). */
    aiOpIndexes: number[];
  } | null>(null);
  const total = totalLen(p);
  const L = useMemo(() => layout(p.clips), [p.clips]);

  // ---- engine ----
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const eng = useRef<Engine | null>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const progScroll = useRef(false);
  const ppsRef = useRef(pps);
  ppsRef.current = pps;

  useEffect(() => {
    const e = new Engine(canvasRef.current!, p);
    eng.current = e;
    e.onTime = (tt) => {
      setT(tt);
      if (e.playing && scroller.current) {
        progScroll.current = true;
        scroller.current.scrollLeft = tt * ppsRef.current;
      }
    };
    e.onEnd = () => setPlaying(false);
    return () => e.destroy();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => eng.current?.setProject(p), [p]);

  // preview canvas size from stage box + project aspect
  const [box, setBox] = useState({ w: 200, h: 356 });
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const fit = () => {
      const r = el.getBoundingClientRect();
      const a = p.width / p.height;
      let w = r.width, hh = r.width / a;
      if (hh > r.height) { hh = r.height; w = hh * a; }
      setBox({ w: Math.floor(w), h: Math.floor(hh) });
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, [p.width, p.height]);
  useEffect(() => {
    // Light preview: ~1.5x the on-screen size, long edge capped at 960px. Export still renders full size.
    const want = box.w * Math.min(1.5, window.devicePixelRatio || 1);
    const cap = (960 * p.width) / Math.max(p.width, p.height);
    const w = Math.max(240, Math.round(Math.min(want, cap, p.width)));
    eng.current?.setPreviewSize(w, Math.round((w * p.height) / p.width));
  }, [box.w, p.width, p.height]);

  const seek = (tt: number) => {
    eng.current?.seek(tt);
    if (scroller.current) { progScroll.current = true; scroller.current.scrollLeft = tt * pps; }
  };
  const togglePlay = () => {
    const e = eng.current;
    if (!e) return;
    if (e.playing) { e.pause(); setPlaying(false); } else { e.play(); setPlaying(e.playing); }
  };
  useEffect(() => { if (scroller.current) { progScroll.current = true; scroller.current.scrollLeft = t * pps; } }, [pps]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---- selection helpers ----
  const selClip = sel?.type === "clip" ? p.clips.find((c) => c.id === sel.id) : undefined;
  const selClipStart = selClip ? L.find((l) => l.clip.id === selClip.id)?.start ?? 0 : 0;
  const selText = sel?.type === "text" ? p.texts.find((x) => x.id === sel.id) : undefined;
  const patchClip = (id: string, fn: (c: Clip) => Clip, tag = "") => update((p) => ({ ...p, clips: p.clips.map((c) => (c.id === id ? fn(c) : c)) }), tag);
  const patchText = (id: string, fn: (x: TextItem) => TextItem, tag = "") => update((p) => ({ ...p, texts: p.texts.map((x) => (x.id === id ? fn(x) : x)) }), tag);
  const localT = selClip ? t - selClipStart : selText ? t - selText.start : 0;
  const curXform: Xform | null = selClip ? xformAt(selClip.base, selClip.keyframes, localT) : selText ? xformAt(selText.base, selText.keyframes, localT) : null;
  const setXf = (patch: Partial<Xform>, tag: string) => {
    if (selClip) patchClip(selClip.id, (c) => setXform(c, localT, patch), tag);
    else if (selText) patchText(selText.id, (x) => setXform(x, localT, patch), tag);
  };
  const kfItem = selClip ?? selText;
  const onKf = !!kfItem?.keyframes.some((k) => Math.abs(k.t - localT) < 0.06);
  const select = (s: Sel) => { setSel(s); setPanel(null); };

  // ---- adding media ----
  const fileRef = useRef<HTMLInputElement>(null);
  const musicRef = useRef<HTMLInputElement>(null);
  const [adding, setAdding] = useState(false);
  const addFiles = async (files: FileList | File[] | null) => {
    if (!files?.length) return;
    setAdding(true);
    const out: Clip[] = [];
    const failed: string[] = [];
    for (const f of Array.from(files)) {
      const url = URL.createObjectURL(f);
      const isVid = f.type.startsWith("video") || /\.(mov|mp4|m4v|webm|3gp|mkv)$/i.test(f.name);
      try {
        if (isVid) {
          const { dur, thumb } = await probeVideo(url);
          out.push({ ...newClip("video", url, f.name, dur), thumb });
        } else if (f.type.startsWith("image") || /\.(jpe?g|png|webp|gif|heic)$/i.test(f.name)) out.push({ ...newClip("photo", url, f.name, 0), thumb: url });
      } catch { failed.push(f.name); URL.revokeObjectURL(url); }
    }
    setAdding(false);
    if (failed.length) alert(`${failed.length} video${failed.length > 1 ? "s" : ""} couldn't be opened in this browser. Try saving it as "Most Compatible" (H.264) or a shorter clip.`);
    if (!out.length) return;
    // insert after the clip under the playhead
    const at = p.clips.length ? (L.findIndex((l) => t < l.end) + 1 || p.clips.length) : 0;
    update((p) => ({ ...p, clips: [...p.clips.slice(0, at), ...out, ...p.clips.slice(at)] }));
  };
  // ---- AI transition clip (generated between two clips) ----
  const [aiT, setAiT] = useState<{ msg: string; busy: boolean; err?: boolean } | null>(null);
  const makeAiTransition = async (a: Clip) => {
    const i = p.clips.findIndex((c) => c.id === a.id);
    const b = p.clips[i + 1];
    if (!b || aiT?.busy) return;
    try {
      setAiT({ busy: true, msg: "Reading the end and start frames…" });
      const [first, last] = await Promise.all([clipFrame(a, "end"), clipFrame(b, "start")]);
      setAiT({ busy: true, msg: "AI is creating the transition (about 1–2 min)…" });
      const s = await startAiTransition({ data: { first, last, vertical: p.height >= p.width, seconds: 4 } });
      if (!s.ok) throw new Error(s.error);
      let b64 = "";
      for (let n = 0; n < 72 && !b64; n++) {
        await new Promise((r) => setTimeout(r, 6000));
        const r = await pollAiTransition({ data: { id: s.id, hold: s.hold } });
        if (r.status === "failed") throw new Error(r.error);
        if (r.status === "done") b64 = r.videoBase64;
        else setAiT({ busy: true, msg: `AI is creating the transition${r.progress ? ` (${Math.round(r.progress)}%)` : ""}…` });
      }
      if (!b64) throw new Error("The AI took too long. Try again.");
      const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
      const file = new File([bytes], `ai-transition-${Date.now()}.mp4`, { type: "video/mp4" });
      const url = URL.createObjectURL(file);
      const { dur, thumb } = await probeVideo(url);
      const clip: Clip = { ...newClip("video", url, "AI transition", dur), thumb, transition: "cut" };
      update((p) => {
        const at = p.clips.findIndex((c) => c.id === a.id);
        if (at < 0) return p;
        const clips = p.clips.map((c) => (c.id === a.id ? { ...c, transition: "cut" as const } : c));
        return { ...p, clips: [...clips.slice(0, at + 1), clip, ...clips.slice(at + 1)] };
      });
      uploadMedia(file, "ai_transitions").catch(() => {});
      setAiT({ busy: false, msg: "Added the AI transition between your clips. It's also saved in Assets." });
    } catch (e) {
      setAiT({ busy: false, err: true, msg: (e as Error).message || "Couldn't make the AI transition." });
    }
  };

  const addMusic = async (files: FileList | null) => {
    const f = files?.[0];
    if (!f) return;
    const url = URL.createObjectURL(f);
    const dur = await probeAudio(url);
    update((p) => ({ ...p, music: { src: url, name: f.name, volume: 0.8, offset: 0, srcDur: dur, fadeOut: true } }));
    select({ type: "music", id: "music" });
  };
  const [linkOpen, setLinkOpen] = useState(false);
  const onImported = async (r: Imported) => {
    await uploadMedia(r.file, r.format === "audio" ? "music" : "source_video").catch(() => {});
    if (r.format === "video") return void (await addFiles([r.file]));
    const url = URL.createObjectURL(r.file);
    const dur = r.duration ?? (await probeAudio(url));
    update((p) => ({ ...p, music: { src: url, name: r.file.name, volume: 0.8, offset: 0, srcDur: dur, fadeOut: true } }));
    select({ type: "music", id: "music" });
  };
  const addText = () => {
    const x = newText(Math.min(t, Math.max(0, total - 0.5)), total || 3);
    update((p) => ({ ...p, texts: [...p.texts, x] }));
    setSel({ type: "text", id: x.id });
    setPanel("edit");
  };

  // ---- clip actions ----
  const split = () => {
    if (!selClip) return;
    const r = splitClip(selClip, t - selClipStart);
    if (!r) return;
    update((p) => ({ ...p, clips: p.clips.flatMap((c) => (c.id === selClip.id ? r : [c])) }));
    setSel({ type: "clip", id: r[1].id });
  };
  const del = () => {
    if (sel?.type === "clip") update((p) => ({ ...p, clips: p.clips.filter((c) => c.id !== sel.id) }));
    if (sel?.type === "text") update((p) => ({ ...p, texts: p.texts.filter((c) => c.id !== sel.id) }));
    if (sel?.type === "music") update((p) => ({ ...p, music: null }));
    select(null);
  };
  const dup = () => {
    if (selClip) {
      const c = { ...selClip, id: uid() };
      update((p) => { const i = p.clips.findIndex((x) => x.id === selClip.id); return { ...p, clips: [...p.clips.slice(0, i + 1), c, ...p.clips.slice(i + 1)] }; });
      setSel({ type: "clip", id: c.id });
    }
    if (selText) {
      const x = { ...selText, id: uid(), base: { ...selText.base, y: selText.base.y + 0.06 } };
      update((p) => ({ ...p, texts: [...p.texts, x] }));
      setSel({ type: "text", id: x.id });
    }
  };
  const nudge = (d: number) => {
    if (!selClip) return;
    update((p) => { const i = p.clips.findIndex((c) => c.id === selClip.id); return { ...p, clips: move(p.clips, i, i + d) }; });
  };

  // ---- chat-to-edit: parse a sentence into ops, preview, then apply ----
  // Parser first, always. Only sentences the deterministic parser leaves
  // unrecognized go to the AI fallback (one batched call, 5 credits,
  // refunded when it fails or its ops don't validate). AI ops are merged
  // into the same preview chips + Apply/Cancel + history path, tagged AI.
  // Any AI failure — timeout, 402/429, bad ops — leaves the deterministic
  // ops standing: no retry, no partial apply.
  const runChatParse = async () => {
    const raw = chatInput.trim();
    if (!raw || chatPreview?.askingAi) return;
    const selectedIndex = sel?.type === "clip" ? p.clips.findIndex((c) => c.id === sel.id) : undefined;
    // Clip under the playhead — the parser's fallback target when no clip
    // is named and nothing is selected ("the scene" with no selection).
    const playheadIndex = L.findIndex((l) => t >= l.start && t < l.end);
    const result = parseChatEdit(raw, p.clips.length, selectedIndex, playheadIndex >= 0 ? playheadIndex : undefined);
    let ops = result.ops;
    let unrecognized = result.unrecognized;
    let aiOpIndexes: number[] = [];
    let aiNote = "";
    if (result.unrecognized.length > 0) {
      setChatPreview({ result, silenceCuts: [], analyzing: false, notes: "", done: null, askingAi: true, aiOpIndexes: [] });
      try {
        // 30s client-side race; the server aborts at 25s, so it always
        // answers first and a timeout refunds instead of charging for
        // ops the user never saw.
        const ai = await Promise.race([
          askChatEditAi({
            data: {
              sentences: result.unrecognized,
              clips: p.clips.map((c) => ({ duration: clipLen(c), kind: c.kind })),
              ...(selectedIndex !== undefined ? { selectedIndex } : {}),
              ...(playheadIndex >= 0 ? { playheadIndex } : {}),
              onScreenTexts: p.texts.map((x) => x.text),
            },
          }),
          new Promise<never>((_, reject) => setTimeout(() => reject(new Error("AI timed out.")), 30000)),
        ]);
        if (ai.ok && ai.ops.length > 0) {
          // Client-side re-check against the live project — same validator
          // the server ran, never trust the wire.
          const checked = validateChatEditOps(ai.ops, {
            clipCount: p.clips.length,
            clipLengths: p.clips.map((c) => clipLen(c)),
            rawSentences: result.unrecognized,
          });
          if (checked.ok) {
            aiOpIndexes = checked.ops.map((_, k) => ops.length + k);
            ops = [...ops, ...checked.ops];
            const used = new Set(ai.understood ?? []);
            unrecognized = result.unrecognized.filter((_, i) => !used.has(i + 1));
          } else {
            aiNote = "The AI's answer didn't check out — showing what I understood.";
          }
        } else if (!ai.ok) {
          aiNote = "Couldn't ask the AI — showing what I understood.";
        }
      } catch {
        aiNote = "Couldn't ask the AI — showing what I understood.";
      }
    }
    const merged: ChatParseResult = { ops, unrecognized, empty: result.empty };
    const needsSilence = merged.ops.some((o) => o.kind === "removeSilences");
    setChatPreview({ result: merged, silenceCuts: [], analyzing: needsSilence, notes: aiNote, done: null, askingAi: false, aiOpIndexes });
    if (!needsSilence) return;
    const cuts: SilenceCut[] = [];
    const notes: string[] = [];
    for (const op of merged.ops) {
      if (op.kind !== "removeSilences") continue;
      const targets = op.clip === "all" ? p.clips : p.clips[op.clip] ? [p.clips[op.clip]!] : [];
      for (const clip of targets) {
        if (clip.kind !== "video") { notes.push(`"${clip.name}" is a photo — no audio to check.`); continue; }
        try {
          const { samples, sampleRate } = await decodeClipAudio(clip.src);
          cuts.push(...proposeSilenceCuts(samples, sampleRate, clip.id, clip.in, clip.speed, clipLen(clip)));
        } catch {
          notes.push(`Couldn't read audio from "${clip.name}".`);
        }
      }
    }
    if (!cuts.length) notes.push("No silences found in the audio.");
    const allNotes = [aiNote, notes.join(" ")].filter(Boolean).join(" ");
    setChatPreview((prev) => (prev ? { ...prev, silenceCuts: cuts, analyzing: false, notes: allNotes } : prev));
  };
  const applyChatPreview = () => {
    if (!chatPreview) return;
    const { project: next, applied, skipped } = applyChatEdit(p, chatPreview.result.ops, { silenceCuts: chatPreview.silenceCuts });
    if (next !== p) update(() => next);
    setChatPreview((prev) => (prev ? { ...prev, done: { applied, skipped: skipped.map((s) => s.reason) } } : prev));
  };

  // ---- preview gestures: drag to move, pinch to scale/rotate ----
  const ptrs = useRef(new Map<number, { x: number; y: number }>());
  const gest = useRef<{ kind: "text" | "clip"; id: string; start: Xform; lt: number; p0: Map<number, { x: number; y: number }>; d0: number; a0: number } | null>(null);
  const lastTap = useRef(0);
  const toCanvas = (e: React.PointerEvent) => {
    const r = canvasRef.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
  };
  const pinchInfo = (m: Map<number, { x: number; y: number }>) => {
    const [a, b] = [...m.values()];
    if (!a || !b) return { d: 0, a: 0 };
    const ar = p.width / p.height;
    return { d: Math.hypot((a.x - b.x) * ar, a.y - b.y), a: (Math.atan2(a.y - b.y, (a.x - b.x) * ar) * 180) / Math.PI };
  };
  const onStageDown = (e: React.PointerEvent) => {
    const pt = toCanvas(e);
    const cv = canvasRef.current!;
    if (picking && selClip) {
      // eyedropper: sample unkeyed color under the finger
      const en = eng.current!;
      const was = selClip.key.on;
      en.setProject({ ...p, clips: p.clips.map((c) => (c.id === selClip.id ? { ...c, key: { ...c.key, on: false } } : c)) });
      const px = cv.getContext("2d")!.getImageData(Math.floor(pt.x * cv.width), Math.floor(pt.y * cv.height), 1, 1).data;
      const hex = "#" + [px[0], px[1], px[2]].map((v) => (v ?? 0).toString(16).padStart(2, "0")).join("");
      void was;
      patchClip(selClip.id, (c) => ({ ...c, key: { ...c.key, on: true, color: hex } }));
      setPicking(false);
      return;
    }
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    ptrs.current.set(e.pointerId, pt);
    if (ptrs.current.size === 1) {
      const bx = [...(eng.current?.boxes ?? [])].reverse().find((b) => {
        const x = pt.x * cv.width, y = pt.y * cv.height;
        return x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h;
      });
      let target: { kind: "text" | "clip"; id: string } | null = null;
      if (bx) {
        target = { kind: "text", id: bx.id };
        if (sel?.id !== bx.id) setSel({ type: "text", id: bx.id });
        const now = Date.now();
        if (now - lastTap.current < 300) setPanel("edit");
        lastTap.current = now;
      } else {
        const under = L.find((l) => t >= l.start && t < l.end) ?? L[L.length - 1];
        if (selClip) target = { kind: "clip", id: selClip.id };
        else if (under && sel?.type !== "text") { target = { kind: "clip", id: under.clip.id }; }
        else if (sel?.type === "text") { select(null); }
      }
      if (target) {
        const it = target.kind === "text" ? p.texts.find((x) => x.id === target!.id) : p.clips.find((c) => c.id === target!.id);
        if (!it) return;
        const st = target.kind === "text" ? (it as TextItem).start : L.find((l) => l.clip.id === it.id)?.start ?? 0;
        gest.current = { ...target, start: xformAt(it.base, it.keyframes, t - st), lt: t - st, p0: new Map(ptrs.current), d0: 0, a0: 0 };
      }
    } else if (gest.current) {
      const info = pinchInfo(ptrs.current);
      const g = gest.current;
      const it = g.kind === "text" ? p.texts.find((x) => x.id === g.id) : p.clips.find((c) => c.id === g.id);
      if (it) g.start = xformAt(it.base, it.keyframes, g.lt);
      g.p0 = new Map(ptrs.current);
      g.d0 = info.d;
      g.a0 = info.a;
    }
  };
  const onStageMove = (e: React.PointerEvent) => {
    if (!ptrs.current.has(e.pointerId)) return;
    ptrs.current.set(e.pointerId, toCanvas(e));
    const g = gest.current;
    if (!g) return;
    const patch: Partial<Xform> = {};
    if (ptrs.current.size >= 2 && g.d0 > 0) {
      const info = pinchInfo(ptrs.current);
      patch.scale = Math.max(0.1, Math.min(8, g.start.scale * (info.d / g.d0)));
      patch.rot = g.start.rot + (info.a - g.a0);
    } else {
      const a = g.p0.get(e.pointerId);
      const b = ptrs.current.get(e.pointerId);
      if (!a || !b) return;
      patch.x = g.start.x + (b.x - a.x);
      patch.y = g.start.y + (b.y - a.y);
      if (Math.abs(patch.x) < 0.015) patch.x = 0; // snap to center
      if (Math.abs(patch.y) < 0.015) patch.y = 0;
    }
    if (g.kind === "text") patchText(g.id, (x) => setXform(x, g.lt, patch), "gest" + g.id);
    else patchClip(g.id, (c) => setXform(c, g.lt, patch), "gest" + g.id);
  };
  const onStageUp = (e: React.PointerEvent) => {
    ptrs.current.delete(e.pointerId);
    if (ptrs.current.size === 0) gest.current = null;
    else if (gest.current) { gest.current.p0 = new Map(ptrs.current); gest.current.d0 = 0; const g = gest.current; const it = g.kind === "text" ? p.texts.find((x) => x.id === g.id) : p.clips.find((c) => c.id === g.id); if (it) g.start = xformAt(it.base, it.keyframes, g.lt); }
  };

  // ---- timeline scroll = scrub ----
  const onScroll = () => {
    if (progScroll.current) { progScroll.current = false; return; }
    const e = eng.current;
    if (!e || !scroller.current) return;
    if (e.playing) { e.pause(); setPlaying(false); }
    e.seek(scroller.current.scrollLeft / pps);
  };

  // ---- trim + reorder ----
  const drag = useRef<{ mode: "l" | "r" | "tl" | "tr" | "order"; id: string; x0: number; c0: any } | null>(null);
  const pressTimer = useRef<number | undefined>(undefined);
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const stop = (ev: TouchEvent) => { if (drag.current) ev.preventDefault(); };
    el.addEventListener("touchmove", stop, { passive: false });
    return () => el.removeEventListener("touchmove", stop);
  }, []);
  const startHandle = (mode: "l" | "r" | "tl" | "tr", id: string, c0: any) => (e: React.PointerEvent) => {
    e.stopPropagation();
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    drag.current = { mode, id, x0: e.clientX, c0 };
  };
  const onDragMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const ds = (e.clientX - d.x0) / pps;
    if (d.mode === "l" || d.mode === "r") {
      const c0 = d.c0 as Clip;
      const ss = ds * c0.speed;
      const c1 = d.mode === "r"
        ? { ...c0, out: Math.min(c0.srcDur, Math.max(c0.in + MIN_LEN * c0.speed, c0.out + ss)) }
        : c0.kind === "photo" ? { ...c0, out: Math.min(c0.srcDur, Math.max(MIN_LEN, c0.out - ss)) }
        : { ...c0, in: Math.max(0, Math.min(c0.out - MIN_LEN * c0.speed, c0.in + ss)) };
      const at = layout(p.clips).find((l) => l.clip.id === d.id);
      if (at && eng.current) { if (eng.current.playing) { eng.current.pause(); setPlaying(false); } eng.current.seek(d.mode === "l" ? at.start + 0.01 : Math.max(at.start, at.start + clipLen(c1) - 0.03)); }
      patchClip(d.id, (c) => {
        if (d.mode === "r") return { ...c, out: Math.min(c0.srcDur, Math.max(c0.in + MIN_LEN * c0.speed, c0.out + ss)) };
        if (c0.kind === "photo") return { ...c, out: Math.min(c0.srcDur, Math.max(MIN_LEN, c0.out - ss)) };
        return { ...c, in: Math.max(0, Math.min(c0.out - MIN_LEN * c0.speed, c0.in + ss)) };
      }, "trim" + d.id);
    } else if (d.mode === "tl" || d.mode === "tr") {
      const x0 = d.c0 as TextItem;
      const nt = d.mode === "tl" ? Math.max(0, Math.min(x0.end - 0.3, x0.start + ds)) : Math.max(x0.start + 0.3, x0.end + ds);
      if (eng.current) { if (eng.current.playing) { eng.current.pause(); setPlaying(false); } eng.current.seek(d.mode === "tl" ? nt + 0.01 : nt - 0.03); }
      patchText(d.id, (x) => d.mode === "tl"
        ? { ...x, start: Math.max(0, Math.min(x0.end - 0.3, x0.start + ds)) }
        : { ...x, end: Math.max(x0.start + 0.3, x0.end + ds) }, "ttrim" + d.id);
    } else if (d.mode === "order") {
      const inner = scroller.current?.firstElementChild as HTMLElement | null;
      if (!inner) return;
      const pad = scroller.current!.clientWidth / 2;
      const tt = (e.clientX - inner.getBoundingClientRect().left - pad) / pps;
      update((p) => {
        const from = p.clips.findIndex((c) => c.id === d.id);
        const lay = layout(p.clips.filter((c) => c.id !== d.id));
        let to = lay.findIndex((l) => tt < (l.start + l.end) / 2);
        if (to < 0) to = lay.length;
        return to === from ? p : { ...p, clips: move(p.clips, from, to) };
      }, "order" + d.id);
    }
  };
  const onDragEnd = () => { drag.current = null; clearTimeout(pressTimer.current); };
  const startReorder = (c: Clip) => (e: React.PointerEvent) => {
    e.stopPropagation();
    try { (e.target as HTMLElement).setPointerCapture(e.pointerId); } catch { /* ignore */ }
    drag.current = { mode: "order", id: c.id, x0: e.clientX, c0: c };
    navigator.vibrate?.(15);
  };

  // ---- export ----
  const [exp, setExp] = useState<{ prog: number } | null>(null);
  const [result, setResult] = useState<{ blob: Blob; ext: string; url: string } | null>(null);
  const [expErr, setExpErr] = useState("");
  const doExport = async () => {
    setExpErr("");
    setSheet(null);
    setExp({ prog: 0 });
    try {
      const r = await eng.current!.export(p.width, p.height, (prog) => setExp({ prog }));
      setResult({ ...r, url: URL.createObjectURL(r.blob) });
      if (editorDraft.studio) void import("@/lib/studio-store").then((m) => m.recordCreative(editorDraft.studio!, p.format, totalLen(p))).catch((e) => console.error("creative DNA", e));
    } catch (e) {
      if ((e as Error).message !== "cancelled") setExpErr((e as Error).message || "Export failed");
    } finally {
      setExp(null);
      setPlaying(false);
    }
  };
  const fileName = (ext: string) => `klipr-${p.format}-${new Date().toISOString().slice(0, 10)}.${ext}`;
  const download = (r: { blob: Blob; ext: string }) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(r.blob);
    a.download = fileName(r.ext);
    a.click();
  };

  const fmtName = FORMATS.find((f) => f.id === p.format)?.name ?? `${p.width}×${p.height}`;
  const pad = "50%";

  return (
    <div className="fixed inset-0 z-40 mx-auto flex max-w-lg flex-col bg-background pt-[env(safe-area-inset-top)]">
      {/* top bar */}
      <div className="flex items-center gap-2 px-3 py-2">
        <div className="w-36">{modeSwitch}</div>
        <button onClick={() => setSheet("format")} className="ml-auto flex h-9 items-center gap-1 rounded-full bg-secondary px-3 text-xs font-semibold">
          <RectangleVertical className="h-4 w-4" /> {fmtName}
        </button>
        <button disabled={!p.clips.length} onClick={() => setSheet("export")} className="flex h-9 items-center gap-1 rounded-full bg-primary px-4 text-sm font-bold text-primary-foreground disabled:opacity-40">
          Export
        </button>
      </div>

      {/* preview */}
      <div className={full ? "fixed inset-0 z-50 bg-background" : "relative mx-3 min-h-0 flex-1"}>
      <div ref={stageRef} className={full ? "absolute inset-x-0 top-[calc(env(safe-area-inset-top)+3.5rem)] bottom-[calc(env(safe-area-inset-bottom)+5rem)]" : "absolute inset-0"}>
        <div className="absolute inset-0 grid place-items-center">
          <div style={{ width: box.w, height: box.h }} className="relative overflow-hidden rounded-lg bg-card">
            <canvas
              ref={canvasRef}
              aria-label="Video preview"
              className={`h-full w-full touch-none ${picking ? "cursor-crosshair" : ""}`}
              onPointerDown={onStageDown}
              onPointerMove={onStageMove}
              onPointerUp={onStageUp}
              onPointerCancel={onStageUp}
            />
            {!p.clips.length && (
              <button onClick={() => fileRef.current?.click()} className="absolute inset-0 flex flex-col items-center justify-center gap-3 text-center">
                <span className="grid h-16 w-16 place-items-center rounded-full bg-primary text-primary-foreground shadow-glow">{adding ? <Spinner /> : <Plus className="h-8 w-8" />}</span>
                <span className="px-4 text-sm font-semibold">Add photos & videos</span>
              </button>
            )}
            {picking && <div className="pointer-events-none absolute inset-x-0 top-2 mx-auto w-fit rounded-full bg-background/80 px-3 py-1 text-xs">Tap the color to remove</div>}
            {!full && p.clips.length > 0 && (
              <button aria-label="Full screen" onClick={() => setFull(true)} className="absolute right-2 top-2 grid h-9 w-9 place-items-center rounded-full bg-background/70 backdrop-blur">
                <Maximize2 className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </div>
      {full && (
        <>
          <button aria-label="Exit full screen" onClick={() => setFull(false)} className="absolute right-3 top-[calc(env(safe-area-inset-top)+0.5rem)] grid h-11 w-11 place-items-center rounded-full bg-secondary">
            <Minimize2 className="h-5 w-5" />
          </button>
          <div className="absolute inset-x-0 bottom-[calc(env(safe-area-inset-bottom)+1rem)] flex items-center justify-center gap-4">
            <span className="font-mono text-xs text-muted-foreground">{fmtTime(t)} / {fmtTime(total)}</span>
            <button aria-label={playing ? "Pause" : "Play"} onClick={togglePlay} className="grid h-14 w-14 place-items-center rounded-full bg-primary text-primary-foreground">
              {playing ? <Pause className="h-6 w-6" /> : <Play className="h-6 w-6" />}
            </button>
          </div>
        </>
      )}
      </div>

      {/* transport */}
      <div className="flex items-center gap-1 px-2 py-1">
        <IconBtn label="Undo" onClick={undo} disabled={!h.past.length}><Undo2 className="h-5 w-5" /></IconBtn>
        <IconBtn label="Redo" onClick={redo} disabled={!h.future.length}><Redo2 className="h-5 w-5" /></IconBtn>
        <span className="flex-1 whitespace-nowrap text-center font-mono text-[11px] text-muted-foreground">{fmtTime(t)} / {fmtTime(total)}</span>
        <button aria-label={playing ? "Pause" : "Play"} onClick={togglePlay} className="grid h-11 w-11 place-items-center rounded-full bg-secondary">
          {playing ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5" />}
        </button>
        <span className="flex-1" />
        <IconBtn label="Keyframe" disabled={!kfItem} onClick={() => {
          if (selClip) patchClip(selClip.id, (c) => toggleKeyframe(c, localT));
          else if (selText) patchText(selText.id, (x) => toggleKeyframe(x, localT));
        }}>
          <Diamond className={`h-5 w-5 ${onKf ? "fill-primary text-primary" : ""}`} />
        </IconBtn>
        <IconBtn label="Zoom out" onClick={() => setPps((v) => Math.max(20, v / 1.4))}><ZoomOut className="h-4 w-4" /></IconBtn>
        <IconBtn label="Zoom in" onClick={() => setPps((v) => Math.min(240, v * 1.4))}><ZoomIn className="h-4 w-4" /></IconBtn>
      </div>

      {/* chat-to-edit + view toggle */}
      <div className="px-3 pb-1">
        <div className="flex items-center gap-2">
          <div className="flex min-w-0 flex-1 items-center gap-2 rounded-full border border-border bg-secondary px-3">
            <MessageSquareText className="h-4 w-4 shrink-0 text-muted-foreground" />
            <input
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") void runChatParse(); }}
              placeholder='Edit by typing — e.g. "cut the silences"'
              aria-label="Edit by typing a sentence"
              className="h-9 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
            <button onClick={() => void runChatParse()} disabled={!chatInput.trim() || chatPreview?.askingAi} className="shrink-0 text-xs font-bold text-primary disabled:opacity-40">Edit</button>
          </div>
          <div className="flex shrink-0 rounded-full border border-border">
            <button aria-label="Timeline view" onClick={() => setView("timeline")} className={`grid h-9 w-9 place-items-center rounded-full ${view === "timeline" ? "bg-primary text-primary-foreground" : ""}`}><List className="h-4 w-4" /></button>
            <button aria-label="Storyboard view" onClick={() => setView("storyboard")} className={`grid h-9 w-9 place-items-center rounded-full ${view === "storyboard" ? "bg-primary text-primary-foreground" : ""}`}><LayoutGrid className="h-4 w-4" /></button>
          </div>
        </div>
        {chatPreview && (
          <div className="mt-2 rounded-xl border border-border bg-card p-3">
            {chatPreview.done ? (
              <>
                {chatPreview.done.applied.length > 0 && <p className="text-sm font-semibold">Applied: {chatPreview.done.applied.join(" · ")}</p>}
                {chatPreview.done.skipped.length > 0 && <p className="mt-1 text-xs text-muted-foreground">Skipped: {chatPreview.done.skipped.join(" ")}</p>}
                {!chatPreview.done.applied.length && <p className="text-sm">Nothing applied. Try one of the examples below.</p>}
                <button onClick={() => { setChatPreview(null); setChatInput(""); }} className="mt-2 min-h-10 rounded-full bg-primary px-4 text-sm font-bold text-primary-foreground">Done</button>
              </>
            ) : (
              <>
                {chatPreview.result.ops.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {chatPreview.result.ops.map((op, i) => (
                      <span key={i} className="rounded-full bg-secondary px-3 py-1 text-xs font-semibold">{describeOp(op)}{chatPreview.aiOpIndexes.includes(i) && <span className="ml-1 rounded-full bg-primary/20 px-1.5 text-[10px] font-bold text-primary">AI</span>}</span>
                    ))}
                  </div>
                ) : chatPreview.askingAi ? (
                  <p className="text-sm">Asking AI…</p>
                ) : (
                  <p className="text-sm">I didn't understand that. Try one of these:</p>
                )}
                {chatPreview.result.unrecognized.length > 0 && (
                  <p className="mt-1 text-xs text-muted-foreground">Didn't understand: {chatPreview.result.unrecognized.map((u) => `"${u}"`).join(", ")}</p>
                )}
                {chatPreview.askingAi && <p className="mt-1 text-xs text-muted-foreground">Asking AI…</p>}
                {chatPreview.analyzing && <p className="mt-1 text-xs text-muted-foreground">Analyzing audio for silences…</p>}
                {!chatPreview.analyzing && chatPreview.silenceCuts.length > 0 && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    {chatPreview.silenceCuts.length} silence cut{chatPreview.silenceCuts.length === 1 ? "" : "s"}:{" "}
                    {chatPreview.silenceCuts.map((c) => {
                      const clip = p.clips.find((x) => x.id === c.clipId);
                      return `${clip?.name ?? "clip"} ${c.start.toFixed(1)}s–${c.end.toFixed(1)}s`;
                    }).join(", ")}
                  </p>
                )}
                {chatPreview.notes && <p className="mt-1 text-xs text-muted-foreground">{chatPreview.notes}</p>}
                {chatPreview.result.ops.length === 0 && (
                  <p className="mt-1 text-xs text-muted-foreground">Examples: {CHAT_EDIT_EXAMPLES.slice(0, 4).join(" · ")}</p>
                )}
                <div className="mt-2 flex gap-2">
                  <button onClick={applyChatPreview} disabled={!chatPreview.result.ops.length || chatPreview.analyzing || chatPreview.askingAi} className="min-h-10 rounded-full bg-primary px-4 text-sm font-bold text-primary-foreground disabled:bg-muted disabled:text-muted-foreground disabled:opacity-100">Apply</button>
                  <button onClick={() => setChatPreview(null)} className="min-h-10 rounded-full bg-secondary px-4 text-sm font-semibold">Cancel</button>
                </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* timeline / storyboard */}
      {view === "timeline" ? (
      <div className="relative">
        <div className="pointer-events-none absolute inset-y-0 left-1/2 z-20 w-0.5 -translate-x-1/2 bg-foreground" />
        <div ref={scroller} onScroll={onScroll} onPointerMove={onDragMove} onPointerUp={onDragEnd} onPointerCancel={onDragEnd}
          className="no-scrollbar overflow-x-auto overflow-y-hidden" style={{ touchAction: "pan-x" }}>
          <div className="relative py-1" style={{ width: `calc(${total * pps}px + 100%)`, paddingLeft: pad, paddingRight: pad }}>
            {/* ruler */}
            <div className="relative h-4 text-[9px] text-muted-foreground">
              {Array.from({ length: Math.ceil(total) + 1 }, (_, i) => i).filter((i) => pps >= 40 || i % 2 === 0).map((i) => (
                <span key={i} className="absolute" style={{ left: i * pps }}>{i}s</span>
              ))}
            </div>
            {/* clips */}
            <div className="flex h-14">
              {L.map(({ clip: c }, i) => {
                const on = sel?.id === c.id;
                const w = clipLen(c) * pps;
                return (
                  <div key={c.id} className="relative h-full shrink-0" style={{ width: w }}>
                    <button
                      onClick={() => (on ? select(null) : select({ type: "clip", id: c.id }))}
                      className={`h-full w-full overflow-hidden rounded-md border-2 ${on ? "border-primary" : "border-transparent"}`}
                      style={{ backgroundImage: c.thumb ? `url("${c.thumb}")` : undefined, backgroundSize: "auto 100%", backgroundRepeat: "repeat-x", touchAction: "pan-x" }}
                    >
                      <span className="absolute bottom-0.5 left-1 rounded bg-background/70 px-1 text-[9px]">{clipLen(c).toFixed(1)}s{c.speed !== 1 ? ` · ${c.speed}x` : ""}</span>
                      {c.keyframes.map((k, j) => (
                        <Diamond key={j} className="absolute top-0.5 h-2.5 w-2.5 -translate-x-1/2 fill-primary text-primary" style={{ left: k.t * pps }} />
                      ))}
                    </button>
                    {on && (
                      <>
                        <span onPointerDown={startHandle("l", c.id, c)} className="absolute inset-y-0 -left-1 z-10 w-4 touch-none rounded-l-md bg-primary" aria-label="Trim start" />
                        <span onPointerDown={startHandle("r", c.id, c)} className="absolute inset-y-0 -right-1 z-10 w-4 touch-none rounded-r-md bg-primary" aria-label="Trim end" />
                        <span onPointerDown={startReorder(c)} aria-label="Drag to move clip" className="absolute left-1/2 top-1/2 z-10 grid h-7 w-9 -translate-x-1/2 -translate-y-1/2 touch-none place-items-center rounded-md bg-primary text-[11px] font-bold text-primary-foreground shadow">⇆</span>
                      </>
                    )}
                    {i < L.length - 1 && (
                      <button aria-label="Transition" onClick={() => { setSel({ type: "clip", id: c.id }); setPanel("transition"); }}
                        className="absolute -right-3 top-1/2 z-10 grid h-6 w-6 -translate-y-1/2 place-items-center rounded-md border border-border bg-background text-[9px] font-bold">
                        {c.transition === "cut" ? "|" : c.transition[0]!.toUpperCase()}
                      </button>
                    )}
                  </div>
                );
              })}
              {!!p.clips.length && (
                <button aria-label="Add media" onClick={() => fileRef.current?.click()} className="ml-2 grid h-14 w-14 shrink-0 place-items-center rounded-md bg-secondary"><Plus className="h-5 w-5" /></button>
              )}
            </div>
            {/* text lane */}
            <div className="relative mt-1 h-7">
              {p.texts.map((x) => {
                const on = sel?.id === x.id;
                return (
                  <div key={x.id} className="absolute inset-y-0" style={{ left: x.start * pps, width: Math.max(12, (x.end - x.start) * pps) }}>
                    <button onClick={() => (on ? select(null) : select({ type: "text", id: x.id }))}
                      className={`flex h-full w-full items-center gap-1 overflow-hidden rounded-md px-2 text-[10px] font-semibold ${on ? "bg-primary text-primary-foreground" : "bg-accent text-accent-foreground"}`}>
                      <Type className="h-3 w-3 shrink-0" /><span className="truncate">{x.text}</span>
                    </button>
                    {on && (
                      <>
                        <span onPointerDown={startHandle("tl", x.id, x)} className="absolute inset-y-0 -left-1.5 w-3 touch-none rounded bg-foreground" />
                        <span onPointerDown={startHandle("tr", x.id, x)} className="absolute inset-y-0 -right-1.5 w-3 touch-none rounded bg-foreground" />
                      </>
                    )}
                  </div>
                );
              })}
            </div>
            {/* music lane */}
            <div className="relative mt-1 h-7">
              {p.music && (
                <button onClick={() => select(sel?.type === "music" ? null : { type: "music", id: "music" })}
                  className={`absolute inset-y-0 left-0 flex items-center gap-1 overflow-hidden rounded-md px-2 text-[10px] font-semibold ${sel?.type === "music" ? "bg-primary text-primary-foreground" : "bg-secondary"}`}
                  style={{ width: Math.max(40, Math.min(total, p.music.srcDur ? p.music.srcDur - p.music.offset : total) * pps) }}>
                  <Music2 className="h-3 w-3 shrink-0" /><span className="truncate">{p.music.name}</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
      ) : (
        <StoryboardView
          project={p}
          selectedId={sel?.id ?? null}
          onSelect={(id) => select({ type: "clip", id })}
          onDelete={(id) => {
            update((q) => ({ ...q, clips: q.clips.filter((c) => c.id !== id) }));
            if (sel?.id === id) select(null);
          }}
          onDuplicate={(id) => {
            const c = p.clips.find((x) => x.id === id);
            if (!c) return;
            const copy = { ...c, id: uid() };
            update((q) => {
              const i = q.clips.findIndex((x) => x.id === id);
              return { ...q, clips: [...q.clips.slice(0, i + 1), copy, ...q.clips.slice(i + 1)] };
            });
            setSel({ type: "clip", id: copy.id });
          }}
          onMove={(id, d) => update((q) => {
            const i = q.clips.findIndex((c) => c.id === id);
            return i < 0 ? q : { ...q, clips: move(q.clips, i, i + d) };
          })}
          onSeek={(s) => seek(s)}
        />
      )}

      {/* tools / panels */}
      <div className="border-t border-border">
        {panel ? (
          <div className="max-h-[38vh] overflow-y-auto px-3 pb-3">
            <div className="sticky top-0 z-10 flex items-center justify-between bg-background py-2">
              <span className="text-sm font-bold capitalize">{panel}</span>
              <button aria-label="Close panel" onClick={() => setPanel(null)} className="grid h-8 w-8 place-items-center rounded-full bg-secondary"><X className="h-4 w-4" /></button>
            </div>
            {selClip && panel === "speed" && (
              <Row>{SPEEDS.map((s) => <Pill key={s} on={selClip.speed === s} onClick={() => patchClip(selClip.id, (c) => ({ ...c, speed: s }))}>{s}x</Pill>)}</Row>
            )}
            {selClip && panel === "transition" && (
              <>
                <Row>{TRANSITIONS.map((tr) => <Pill key={tr} on={selClip.transition === tr} onClick={() => patchClip(selClip.id, (c) => ({ ...c, transition: tr }))}>{tr}</Pill>)}</Row>
                {selClip.transition !== "cut" && <Slider label="Length" value={selClip.transDur} min={0.2} max={1.5} step={0.1} fmt={(v) => v.toFixed(1) + "s"} onChange={(v) => patchClip(selClip.id, (c) => ({ ...c, transDur: v }), "td")} />}
                <button className="mt-2 text-xs text-primary underline" onClick={() => update((p) => ({ ...p, clips: p.clips.map((c) => ({ ...c, transition: selClip.transition, transDur: selClip.transDur })) }))}>Apply to all</button>
                {p.clips.findIndex((c) => c.id === selClip.id) < p.clips.length - 1 && (
                  <div className="mt-3 rounded-xl border border-border p-3">
                    <p className="text-sm font-semibold">AI transition clip</p>
                    <p className="mt-1 text-xs text-muted-foreground">AI looks at this clip's last frame and the next clip's first frame, then makes a 4s shot that morphs between them. Uses AI credits.</p>
                    <button disabled={aiT?.busy} onClick={() => makeAiTransition(selClip)} className="mt-2 w-full rounded-lg bg-primary px-3 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-50">
                      {aiT?.busy ? "Working…" : "Generate AI transition"}
                    </button>
                    {aiT && <p className={`mt-2 text-xs ${aiT.err ? "text-destructive" : "text-muted-foreground"}`}>{aiT.msg}</p>}
                  </div>
                )}
              </>
            )}
            {selClip && panel === "adjust" && (
              <>
                <Slider label="Brightness" value={selClip.brightness} min={30} max={170} onChange={(v) => patchClip(selClip.id, (c) => ({ ...c, brightness: v }), "b")} />
                <Slider label="Contrast" value={selClip.contrast} min={30} max={170} onChange={(v) => patchClip(selClip.id, (c) => ({ ...c, contrast: v }), "c")} />
                <Slider label="Saturation" value={selClip.saturation} min={0} max={200} onChange={(v) => patchClip(selClip.id, (c) => ({ ...c, saturation: v }), "s")} />
                <button className="mt-2 text-xs text-muted-foreground underline" onClick={() => patchClip(selClip.id, (c) => ({ ...c, brightness: 100, contrast: 100, saturation: 100 }))}>Reset</button>
              </>
            )}
            {selClip && panel === "looks" && (
              <div className="grid grid-cols-4 gap-2">
                {FILTER_PRESETS.map((f) => (
                  <button key={f.id} onClick={() => patchClip(selClip.id, (c) => ({ ...c, look: f.id }))} className={`overflow-hidden rounded-lg border-2 ${selClip.look === f.id ? "border-primary" : "border-transparent"}`}>
                    <div className="aspect-square bg-cover bg-center" style={{ backgroundImage: selClip.thumb ? `url("${selClip.thumb}")` : undefined, filter: f.css || undefined }} />
                    <div className="py-1 text-[10px]">{f.name}</div>
                  </button>
                ))}
              </div>
            )}
            {(selClip || selText) && panel === "transform" && curXform && (
              <>
                <p className="mb-1 text-xs text-muted-foreground">{kfItem?.keyframes.length ? "Changes save to the keyframe at the playhead." : "Tip: tap ◆ to add keyframes and animate these."}</p>
                {selClip && <Row><Pill on={!selClip.fill} onClick={() => patchClip(selClip.id, (c) => ({ ...c, fill: false }))}>Show whole</Pill><Pill on={!!selClip.fill} onClick={() => patchClip(selClip.id, (c) => ({ ...c, fill: true }))}>Fill frame</Pill></Row>}
                <Slider label="Scale" value={curXform.scale} min={0.2} max={4} step={0.01} fmt={(v) => v.toFixed(2) + "x"} onChange={(v) => setXf({ scale: v }, "xs")} />
                <Slider label="Position X" value={curXform.x} min={-1} max={1} step={0.01} fmt={(v) => v.toFixed(2)} onChange={(v) => setXf({ x: v }, "xx")} />
                <Slider label="Position Y" value={curXform.y} min={-1} max={1} step={0.01} fmt={(v) => v.toFixed(2)} onChange={(v) => setXf({ y: v }, "xy")} />
                <Slider label="Rotate" value={curXform.rot} min={-180} max={180} fmt={(v) => Math.round(v) + "°"} onChange={(v) => setXf({ rot: v }, "xr")} />
                <Slider label="Opacity" value={curXform.opacity} min={0} max={1} step={0.01} fmt={(v) => Math.round(v * 100) + "%"} onChange={(v) => setXf({ opacity: v }, "xo")} />
                <button className="mt-2 text-xs text-muted-foreground underline" onClick={() => setXf({ scale: 1, x: 0, y: 0, rot: 0, opacity: 1 }, "")}>Reset</button>
              </>
            )}
            {selClip && panel === "cutout" && (
              <>
                <label className="flex min-h-11 items-center justify-between text-sm">
                  Remove background
                  <input type="checkbox" className="h-5 w-5 accent-[var(--primary)]" checked={selClip.key.on} onChange={(e) => patchClip(selClip.id, (c) => ({ ...c, key: { ...c.key, on: e.target.checked } }))} />
                </label>
                <Row>
                  <Pill on={selClip.key.mode !== "person"} onClick={() => patchClip(selClip.id, (c) => ({ ...c, key: { ...c.key, mode: "color" } }))}>By color</Pill>
                  <Pill on={selClip.key.mode === "person"} onClick={() => {
                    patchClip(selClip.id, (c) => ({ ...c, key: { ...c.key, on: true, mode: "person", tolerance: 40, feather: 15 } }));
                    setSegMsg("Getting the cutout tool ready…");
                    loadSegmenter().then(() => { setSegMsg(""); eng.current?.draw(); }).catch(() => setSegMsg("The cutout tool couldn't download. Check your connection and try again."));
                  }}>Person (AI)</Pill>
                </Row>
                {segMsg && <p className="py-1 text-xs text-primary">{segMsg}</p>}
                {selClip.key.mode !== "person" && <Row>
                  <Pill on={picking} onClick={() => setPicking((v) => !v)}>Pick from video</Pill>
                  {["#00ff00", "#0000ff", "#ffffff", "#000000"].map((col) => (
                    <button key={col} aria-label={col} onClick={() => patchClip(selClip.id, (c) => ({ ...c, key: { ...c.key, on: true, color: col } }))}
                      className={`h-9 w-9 rounded-full border-2 ${selClip.key.color === col ? "border-primary" : "border-border"}`} style={{ background: col }} />
                  ))}
                  <input type="color" aria-label="Key color" value={selClip.key.color} onChange={(e) => patchClip(selClip.id, (c) => ({ ...c, key: { ...c.key, on: true, color: e.target.value } }), "kc")} className="h-9 w-9 rounded-full bg-transparent" />
                </Row>}
                <Slider label="Strength" value={selClip.key.tolerance} min={1} max={80} onChange={(v) => patchClip(selClip.id, (c) => ({ ...c, key: { ...c.key, tolerance: v } }), "kt")} />
                <Slider label="Soft edge" value={selClip.key.feather} min={0} max={60} onChange={(v) => patchClip(selClip.id, (c) => ({ ...c, key: { ...c.key, feather: v } }), "kf")} />
                <p className="mt-1 text-xs text-muted-foreground">{selClip.key.mode === "person" ? "Keeps the person, removes everything behind them. Runs on your phone; the tool downloads once." : "Works best on plain backgrounds (green screen, a wall, white paper). The removed area shows your background color from Format."}</p>
              </>
            )}
            {selClip && panel === "volume" && (
              <Slider label="Clip volume" value={selClip.volume} min={0} max={2} step={0.01} fmt={(v) => Math.round(v * 100) + "%"} onChange={(v) => patchClip(selClip.id, (c) => ({ ...c, volume: v }), "cv")} />
            )}
            {selText && panel === "edit" && (
              <textarea autoFocus value={selText.text} onChange={(e) => patchText(selText.id, (x) => ({ ...x, text: e.target.value }), "txt")} rows={2}
                className="w-full rounded-xl border border-input bg-card p-3 text-base outline-none focus:border-primary" />
            )}
            {selText && panel === "font" && (
              <>
                <div className="grid grid-cols-3 gap-2">
                  {FONTS.map((f) => (
                    <button key={f} onClick={() => { void document.fonts?.load(`40px "${f}"`).then(() => eng.current?.draw()); patchText(selText.id, (x) => ({ ...x, font: f })); }}
                      className={`min-h-11 truncate rounded-lg border px-2 text-sm ${selText.font === f ? "border-primary" : "border-border"}`} style={{ fontFamily: `"${f}"` }}>{f}</button>
                  ))}
                </div>
                <Row>
                  <Pill on={selText.bold} onClick={() => patchText(selText.id, (x) => ({ ...x, bold: !x.bold }))}>Bold</Pill>
                  <Pill on={selText.italic} onClick={() => patchText(selText.id, (x) => ({ ...x, italic: !x.italic }))}>Italic</Pill>
                  <Pill on={selText.uppercase} onClick={() => patchText(selText.id, (x) => ({ ...x, uppercase: !x.uppercase }))}>ABC</Pill>
                  {(["left", "center", "right"] as const).map((a) => <Pill key={a} on={selText.align === a} onClick={() => patchText(selText.id, (x) => ({ ...x, align: a }))}>{a}</Pill>)}
                </Row>
                <Slider label="Size" value={selText.size} min={24} max={260} onChange={(v) => patchText(selText.id, (x) => ({ ...x, size: v }), "ts")} />
                <Slider label="Spacing" value={selText.letterSpacing} min={-5} max={30} onChange={(v) => patchText(selText.id, (x) => ({ ...x, letterSpacing: v }), "tls")} />
              </>
            )}
            {selText && panel === "style" && (
              <>
                <ColorRow label="Color" value={selText.color} onChange={(v) => patchText(selText.id, (x) => ({ ...x, color: v }), "tc")} />
                <Slider label="Outline" value={selText.stroke} min={0} max={20} onChange={(v) => patchText(selText.id, (x) => ({ ...x, stroke: v }), "tst")} />
                {selText.stroke > 0 && <ColorRow label="Outline color" value={selText.strokeColor} onChange={(v) => patchText(selText.id, (x) => ({ ...x, strokeColor: v }), "tsc")} />}
                <Slider label="Shadow / glow" value={selText.shadow} min={0} max={60} onChange={(v) => patchText(selText.id, (x) => ({ ...x, shadow: v }), "tsh")} />
                {selText.shadow > 0 && <ColorRow label="Shadow color" value={selText.shadowColor} onChange={(v) => patchText(selText.id, (x) => ({ ...x, shadowColor: v }), "tshc")} />}
                <label className="flex min-h-11 items-center justify-between text-sm">
                  Background label
                  <input type="checkbox" className="h-5 w-5" checked={selText.bg} onChange={(e) => patchText(selText.id, (x) => ({ ...x, bg: e.target.checked }))} />
                </label>
                {selText.bg && <ColorRow label="Label color" value={selText.bgColor} onChange={(v) => patchText(selText.id, (x) => ({ ...x, bgColor: v }), "tbg")} />}
              </>
            )}
            {selText && panel === "animate" && (
              <>
                <p className="mb-1 text-xs font-semibold text-muted-foreground">In</p>
                <Row>{TEXT_ANIMS.map((a) => <Pill key={a} on={selText.animIn === a} onClick={() => patchText(selText.id, (x) => ({ ...x, animIn: a }))}>{a}</Pill>)}</Row>
                <p className="mb-1 mt-2 text-xs font-semibold text-muted-foreground">Out</p>
                <Row>{TEXT_ANIMS.map((a) => <Pill key={a} on={selText.animOut === a} onClick={() => patchText(selText.id, (x) => ({ ...x, animOut: a }))}>{a}</Pill>)}</Row>
                <Slider label="Speed" value={selText.animDur} min={0.1} max={2} step={0.1} fmt={(v) => v.toFixed(1) + "s"} onChange={(v) => patchText(selText.id, (x) => ({ ...x, animDur: v }), "tad")} />
                <Row>
                  <Pill on={false} onClick={() => patchText(selText.id, (x) => ({ ...x, start: Math.min(t, x.end - 0.3) }))}>Start here</Pill>
                  <Pill on={false} onClick={() => patchText(selText.id, (x) => ({ ...x, end: Math.max(t, x.start + 0.3) }))}>End here</Pill>
                </Row>
              </>
            )}
            {p.music && sel?.type === "music" && panel === "music" && (
              <>
                <Slider label="Volume" value={p.music.volume} min={0} max={1.5} step={0.01} fmt={(v) => Math.round(v * 100) + "%"} onChange={(v) => update((q) => ({ ...q, music: q.music && { ...q.music, volume: v } }), "mv")} />
                <Slider label="Start song at" value={p.music.offset} min={0} max={Math.max(0, (p.music.srcDur || 60) - 1)} step={0.1} fmt={fmtTime} onChange={(v) => update((q) => ({ ...q, music: q.music && { ...q.music, offset: v } }), "mo")} />
                <label className="flex min-h-11 items-center justify-between text-sm">
                  Fade out at the end
                  <input type="checkbox" className="h-5 w-5" checked={p.music.fadeOut} onChange={(e) => update((q) => ({ ...q, music: q.music && { ...q.music, fadeOut: e.target.checked } }))} />
                </label>
                <p className="text-xs text-muted-foreground">The song is cut to your video's length ({fmtTime(total)}).</p>
              </>
            )}
          </div>
        ) : (
          <div className="no-scrollbar flex gap-1 overflow-x-auto px-2 py-2">
            {!sel && (
              <>
                <Tool icon={Plus} label="Media" onClick={() => fileRef.current?.click()} />
                <Tool icon={Search} label="Search" onClick={() => setSheet("search")} />
                <Tool icon={Type} label="Text" onClick={addText} disabled={!p.clips.length} />
                <Tool icon={Music2} label={p.music ? "Sound" : "Music"} onClick={() => (p.music ? select({ type: "music", id: "music" }) : musicRef.current?.click())} />
                {!p.music && <Tool icon={Link2} label="Music link" onClick={() => setLinkOpen(true)} />}
                <Tool icon={RectangleVertical} label="Format" onClick={() => setSheet("format")} />
                <Tool icon={Download} label="Export" onClick={() => setSheet("export")} disabled={!p.clips.length} />
              </>
            )}
            {selClip && (
              <>
                <Tool icon={ChevronLeft} label="Back" onClick={() => select(null)} />
                <Tool icon={Scissors} label="Split" onClick={split} />
                {selClip.kind === "video" && <Tool icon={Gauge} label="Speed" onClick={() => setPanel("speed")} />}
                <Tool icon={Blend} label="Transition" onClick={() => setPanel("transition")} />
                <Tool icon={Palette} label="Looks" onClick={() => setPanel("looks")} />
                <Tool icon={SlidersHorizontal} label="Adjust" onClick={() => setPanel("adjust")} />
                <Tool icon={Move} label="Transform" onClick={() => setPanel("transform")} />
                <Tool icon={Eraser} label="Cutout" onClick={() => setPanel("cutout")} />
                {selClip.kind === "video" && <Tool icon={Volume2} label="Volume" onClick={() => setPanel("volume")} />}
                <Tool icon={FlipHorizontal} label="Mirror" onClick={() => patchClip(selClip.id, (c) => ({ ...c, mirror: !c.mirror }))} />
                <Tool icon={ChevronLeft} label="Move left" onClick={() => nudge(-1)} />
                <Tool icon={ChevronRight} label="Move right" onClick={() => nudge(1)} />
                <Tool icon={Copy} label="Duplicate" onClick={dup} />
                <Tool icon={Trash2} label="Delete" onClick={del} />
              </>
            )}
            {selText && (
              <>
                <Tool icon={ChevronLeft} label="Back" onClick={() => select(null)} />
                <Tool icon={Pencil} label="Edit" onClick={() => setPanel("edit")} />
                <Tool icon={CaseSensitive} label="Font" onClick={() => setPanel("font")} />
                <Tool icon={Palette} label="Style" onClick={() => setPanel("style")} />
                <Tool icon={Sparkles} label="Animate" onClick={() => setPanel("animate")} />
                <Tool icon={Move} label="Transform" onClick={() => setPanel("transform")} />
                <Tool icon={Copy} label="Duplicate" onClick={dup} />
                <Tool icon={Trash2} label="Delete" onClick={del} />
              </>
            )}
            {sel?.type === "music" && (
              <>
                <Tool icon={ChevronLeft} label="Back" onClick={() => select(null)} />
                <Tool icon={Volume2} label="Volume & trim" onClick={() => setPanel("music")} />
                <Tool icon={Music2} label="Replace" onClick={() => musicRef.current?.click()} />
                <Tool icon={Link2} label="From link" onClick={() => setLinkOpen(true)} />
                <Tool icon={Trash2} label="Remove" onClick={del} />
              </>
            )}
          </div>
        )}
      </div>

      <TabBar inline />

      <input ref={fileRef} type="file" accept="image/*,video/*,.mov,.mp4,.m4v,.heic" multiple hidden onChange={(e) => { void addFiles(e.target.files); e.target.value = ""; }} />
      <input ref={musicRef} type="file" accept="audio/*" hidden onChange={(e) => { void addMusic(e.target.files); e.target.value = ""; }} />

      {linkOpen && <ImportLinkModal onClose={() => setLinkOpen(false)} onDone={onImported} />}
      {/* format / export sheet */}
      {sheet && (
        <div className="fixed inset-0 z-50 flex items-end bg-background/70" onClick={() => setSheet(null)}>
          <div className="mx-auto w-full max-w-lg rounded-t-3xl border-t border-border bg-card p-4 pb-[calc(1rem+env(safe-area-inset-bottom))]" onClick={(e) => e.stopPropagation()}>
            <p className="mb-3 text-lg font-bold">{sheet === "export" ? "Export video" : sheet === "search" ? "Find a shot" : "Format"}</p>
            <div className="grid grid-cols-3 gap-2">
              {FORMATS.map((f) => (
                <button key={f.id} onClick={() => update((q) => ({ ...q, format: f.id, width: f.w, height: f.h }))}
                  className={`flex min-h-16 flex-col items-center justify-center gap-1 rounded-xl border p-2 text-xs ${p.format === f.id ? "border-primary bg-primary/10" : "border-border"}`}>
                  <span className="rounded-sm border-2 border-current" style={{ width: (f.w / Math.max(f.w, f.h)) * 22, height: (f.h / Math.max(f.w, f.h)) * 22 }} />
                  <span className="font-semibold">{f.name}</span>
                </button>
              ))}
            </div>
            <div className="mt-3 flex items-center gap-2 text-sm">
              <span className="text-muted-foreground">Custom</span>
              <NumIn value={p.width} onChange={(v) => update((q) => ({ ...q, format: "custom", width: v }), "cw")} />
              ×
              <NumIn value={p.height} onChange={(v) => update((q) => ({ ...q, format: "custom", height: v }), "ch")} />
            </div>
            {sheet === "search" && <ShotSearch onAdd={addFiles} onClose={() => setSheet(null)} />}
            {sheet === "format" && (
              <div className="mt-3 flex items-center gap-2">
                <span className="text-sm text-muted-foreground">Background</span>
                {["#000000", "#ffffff", "#c6ff3d", "#ff3d6e", "#3dd6ff"].map((c) => (
                  <button key={c} aria-label={c} onClick={() => update((q) => ({ ...q, bg: c }))} className={`h-8 w-8 rounded-full border-2 ${p.bg === c ? "border-primary" : "border-border"}`} style={{ background: c }} />
                ))}
              </div>
            )}
            {sheet === "export" && (
              <>
                <p className="mt-3 text-xs text-muted-foreground">Made on your phone — {p.width}×{p.height}, {fmtTime(total)}. Keep this screen open while it records.</p>
                <button onClick={doExport} className="mt-3 flex min-h-14 w-full items-center justify-center rounded-2xl bg-primary text-lg font-bold text-primary-foreground shadow-glow">Export</button>
              </>
            )}
          </div>
        </div>
      )}

      {exp && (
        <div className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-5 bg-background/95 px-8 text-center">
          <p className="text-2xl font-bold">Exporting… {Math.round(exp.prog * 100)}%</p>
          <div className="h-2 w-full max-w-xs overflow-hidden rounded-full bg-secondary"><div className="h-full bg-primary" style={{ width: `${exp.prog * 100}%` }} /></div>
          <p className="text-sm text-muted-foreground">Keep this screen open.</p>
          <button onClick={() => eng.current?.cancelExport()} className="min-h-11 rounded-full bg-secondary px-6 font-semibold">Cancel</button>
        </div>
      )}

      {(result || expErr) && (
        <div className="fixed inset-0 z-50 flex flex-col bg-background p-4 pb-[calc(1rem+env(safe-area-inset-bottom))]">
          <div className="flex items-center justify-between">
            <p className="text-lg font-bold">{result ? "Your video is ready" : "Export failed"}</p>
            <button aria-label="Close" onClick={() => { setResult(null); setExpErr(""); }} className="grid h-10 w-10 place-items-center rounded-full bg-secondary"><X className="h-5 w-5" /></button>
          </div>
          {expErr && <p className="mt-4 text-muted-foreground">{expErr}</p>}
          {result && (
            <>
              <video src={result.url} controls playsInline className="my-4 min-h-0 flex-1 rounded-2xl bg-card object-contain" />
              {result.ext !== "mp4" && <p className="mb-2 text-xs text-muted-foreground">This browser saves as WebM. TikTok, Instagram and YouTube accept it; for MP4 use Safari or a recent Chrome.</p>}
              <div className="grid grid-cols-2 gap-2">
                <button onClick={() => download(result)} className="flex min-h-12 items-center justify-center gap-2 rounded-2xl border border-border bg-secondary font-semibold"><Download className="h-5 w-5" /> Download {result.ext.toUpperCase()}</button>
                <button onClick={() => void shareMp4(result.blob, fileName(result.ext))} className="flex min-h-12 items-center justify-center gap-2 rounded-2xl border border-border bg-secondary font-semibold"><Share2 className="h-5 w-5" /> Share</button>
              </div>
              <div className="mt-2"><SaveCreation key={result.url} blob={result.blob} name={fileName(result.ext)} kind="video" auto /></div>
              <button onClick={() => { exportStore.blob = result.blob; exportStore.ext = result.ext; exportStore.format = p.format; navigate({ to: "/post" }); }}
                className="mt-2 flex min-h-14 items-center justify-center gap-2 rounded-2xl bg-primary text-lg font-bold text-primary-foreground shadow-glow"><Send className="h-5 w-5" /> Use for post</button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

function IconBtn({ label, children, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return <button aria-label={label} {...p} className="grid h-10 w-10 place-items-center rounded-full text-foreground disabled:opacity-30">{children}</button>;
}
function Tool({ icon: I, label, onClick, disabled }: { icon: React.ComponentType<{ className?: string }>; label: string; onClick: () => void; disabled?: boolean }) {
  return (
    <button onClick={onClick} disabled={disabled} className="flex min-w-16 shrink-0 flex-col items-center gap-1 rounded-xl px-2 py-1.5 text-[11px] text-muted-foreground active:bg-secondary disabled:opacity-30">
      <I className="h-6 w-6 text-foreground" />
      <span className="whitespace-nowrap">{label}</span>
    </button>
  );
}
function Row({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-center gap-2 py-1">{children}</div>;
}
function Pill({ on, children, onClick }: { on: boolean; children: ReactNode; onClick: () => void }) {
  return <button onClick={onClick} className={`min-h-10 rounded-full border px-4 text-sm capitalize ${on ? "border-primary bg-primary text-primary-foreground" : "border-border bg-secondary"}`}>{children}</button>;
}
function Slider({ label, value, min, max, step = 1, fmt, onChange }: { label: string; value: number; min: number; max: number; step?: number; fmt?: (v: number) => string; onChange: (v: number) => void }) {
  return (
    <label className="block py-1.5">
      <span className="flex justify-between text-xs text-muted-foreground"><span>{label}</span><span>{fmt ? fmt(value) : Math.round(value)}</span></span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="h-8 w-full accent-[var(--primary)]" />
    </label>
  );
}
function ColorRow({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <div className="py-1.5">
      <p className="mb-1 text-xs text-muted-foreground">{label}</p>
      <div className="flex flex-wrap items-center gap-2">
        {COLORS.map((c) => <button key={c} aria-label={c} onClick={() => onChange(c)} className={`h-8 w-8 rounded-full border-2 ${value === c ? "border-primary" : "border-border"}`} style={{ background: c }} />)}
        <input type="color" aria-label={`${label} picker`} value={value} onChange={(e) => onChange(e.target.value)} className="h-8 w-8 bg-transparent" />
      </div>
    </div>
  );
}
function NumIn({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const [v, setV] = useState(String(value));
  useEffect(() => setV(String(value)), [value]);
  return (
    <input inputMode="numeric" value={v} onChange={(e) => setV(e.target.value.replace(/\D/g, ""))}
      onBlur={() => { const n = Math.max(240, Math.min(3840, Number(v) || value)); onChange(n - (n % 2)); }}
      className="h-10 w-20 rounded-lg border border-input bg-background px-2 text-center" />
  );
}
