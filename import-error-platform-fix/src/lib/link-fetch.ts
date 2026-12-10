import { api, apiBlob, asList, ApiError } from "@/lib/api";
import { importErrorText } from "@/lib/link-import";

type Start = (a: { data: { brand_id: string; url: string; format: "audio" | "video"; attest_own_content: true } }) => Promise<{ ok: true; jobId: string } | { ok: false; status: number; message: string }>;

/** Instagram-only gate: the cookies/login error text must never fire for a YouTube or TikTok link. */
const isInstagramUrl = (u: string) => /^https?:\/\/([\w-]+\.)*instagram\.com\//i.test(u.trim());

/** Queue POST /media/fetch, poll /jobs, activate, then download the asset. Same flow as the Import from link modal. */
export async function fetchLinkAsset(start: Start, brandId: string, url: string, format: "audio" | "video", onStatus: (s: string) => void) {
  try {
    const r = await start({ data: { brand_id: brandId, url: url.trim(), format, attest_own_content: true } });
    if (!r.ok) throw new ApiError("POST", "/media/fetch", r.status, r.message);
    const until = Date.now() + 3 * 60 * 1000;
    let job: any = null;
    while (Date.now() < until) {
      await new Promise((res) => setTimeout(res, 3000));
      job = asList<any>(await api("GET", "/jobs"), "jobs").find((j) => String(j.id) === r.jobId);
      if (!job) continue;
      if (job.status === "done" || job.status === "failed") break;
      onStatus(job.status === "running" ? "Downloading…" : "Queued…");
    }
    if (!job || (job.status !== "done" && job.status !== "failed")) throw new Error("Still working after 3 minutes — check again shortly.");
    if (job.status === "failed") throw new Error(String(job.error ?? "Import failed."));
    let assetId = String(job.payload?.asset_id);
    try {
      await api("POST", `/assets/${encodeURIComponent(assetId)}/activate`);
    } catch (e) {
      // Same file already imported before: reuse the active copy instead of failing.
      if (!isDuplicate(e)) throw e;
      onStatus("Already imported — reusing it…");
      const fromMsg = /([0-9a-f]{64})/i.exec(e instanceof ApiError ? `${e.apiMessage ?? ""} ${e.message}` : String((e as any)?.message ?? ""))?.[1];
      const twin = await findActiveTwin(assetId, job.payload?.hash_sha256 ?? job.payload?.hash ?? job.payload?.sha256 ?? fromMsg);
      if (!twin) throw new Error("You already imported this video. Find it in Assets.");
      assetId = twin;
    }
    const blob = await apiBlob(`/assets/${encodeURIComponent(assetId)}/file`);
    return new Blob([blob], { type: format === "video" ? "video/mp4" : blob.type || "audio/mpeg" });
  } catch (e) {
    const raw = e instanceof ApiError ? `${e.apiMessage ?? ""}` : String((e as any)?.message ?? "");
    if (isInstagramUrl(url) && /empty media response|logged-in|cookies/i.test(raw)) throw new Error("Instagram blocked the download because the Klipr server isn't signed in to Instagram. Your Contabo server needs Instagram cookies added to yt-dlp. TikTok and YouTube links should still work.");
    throw new Error(e instanceof ApiError ? importErrorText(e.status, e.apiMessage) : e instanceof Error ? e.message : "Import failed.");
  }
}

export function isDuplicate(e: unknown) {
  const msg = e instanceof ApiError ? `${e.status} ${e.apiMessage ?? ""} ${e.message}` : String((e as any)?.message ?? e);
  return /duplicate|active_hash|already active/i.test(msg) || (e instanceof ApiError && e.status === 409);
}

async function findActiveTwin(newId: string, hash?: string): Promise<string | null> {
  try {
    const all = asList<any>(await api("GET", "/assets"), "assets");
    const me = all.find((a) => String(a.id) === newId);
    const h = hash ?? me?.hash_sha256 ?? me?.hash ?? me?.sha256;
    if (!h) return null;
    const twin = all.find((a) => String(a.id) !== newId && (a.hash_sha256 ?? a.hash ?? a.sha256) === h && (a.status ?? "active") === "active");
    return twin ? String(twin.id) : null;
  } catch { return null; }
}

/** Audio extraction can fail on the worker (ffprobe). Fall back to the full video; its sound plays as music. */
export async function fetchLinkAssetWithFallback(start: Start, brandId: string, url: string, format: "audio" | "video", onStatus: (s: string) => void) {
  try {
    return await fetchLinkAsset(start, brandId, url, format, onStatus);
  } catch (e) {
    if (format !== "audio" || !/ffprobe|ffmpeg|postprocess|audio/i.test(String((e as Error)?.message))) throw e;
    onStatus("Audio extraction failed — fetching full video instead…");
    const b = await fetchLinkAsset(start, brandId, url, "video", onStatus);
    return new Blob([b], { type: "audio/mp4" });
  }
}
