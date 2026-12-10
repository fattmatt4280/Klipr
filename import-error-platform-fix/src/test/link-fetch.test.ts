import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => ({
  api: vi.fn(),
  apiBlob: vi.fn(),
  asList: (data: { jobs?: unknown[]; assets?: unknown[] }) => data.jobs ?? data.assets ?? [],
  ApiError: class ApiError extends Error {
    constructor(
      public method: string,
      public path: string,
      public status: number,
      public apiMessage: string,
    ) {
      super(apiMessage);
    }
  },
}));

import { fetchLinkAsset } from "@/lib/link-fetch";

const INSTAGRAM_MESSAGE =
  "Instagram blocked the download because the Klipr server isn't signed in to Instagram. Your Contabo server needs Instagram cookies added to yt-dlp. TikTok and YouTube links should still work.";

/** A start that fails immediately with the server's error, so the catch in fetchLinkAsset decides the message. */
const failingStart = (message: string) =>
  vi.fn().mockResolvedValue({ ok: false, status: 500, message }) as unknown as Parameters<typeof fetchLinkAsset>[0];

async function errorMessage(url: string, message: string) {
  try {
    await fetchLinkAsset(failingStart(message), "brand-1", url, "video", () => {});
  } catch (e) {
    return (e as Error).message;
  }
  throw new Error("expected fetchLinkAsset to throw");
}

describe("fetchLinkAsset import errors are platform-scoped", () => {
  it("YouTube cookies error shows the server error, never the Instagram message", async () => {
    const msg = "Sign in to confirm you're not a bot. This video requires cookies.";
    expect(await errorMessage("https://youtu.be/sKGYS8T-y5g", msg)).toBe(msg);
  });

  it("YouTube logged-in error shows the server error, never the Instagram message", async () => {
    const msg = "Please log in or sign up — you must be logged-in to view this video.";
    expect(await errorMessage("https://www.youtube.com/watch?v=sKGYS8T-y5g", msg)).toBe(msg);
  });

  it("YouTube empty-media-response error shows the server error, never the Instagram message", async () => {
    const msg = "empty media response from yt-dlp";
    expect(await errorMessage("https://youtu.be/sKGYS8T-y5g", msg)).toBe(msg);
  });

  it("TikTok cookies error shows the server error, never the Instagram message", async () => {
    const msg = "Download failed: cookies required.";
    expect(await errorMessage("https://www.tiktok.com/@someone/video/123", msg)).toBe(msg);
  });

  it("Instagram cookies error still shows the Instagram message", async () => {
    expect(await errorMessage("https://www.instagram.com/reel/Dd61iQoh4SN/", "Download failed: cookies required.")).toBe(INSTAGRAM_MESSAGE);
  });

  it("Instagram logged-in error still shows the Instagram message", async () => {
    expect(await errorMessage("https://www.instagram.com/reel/Dd61iQoh4SN/", "Login required — you must be logged-in.")).toBe(INSTAGRAM_MESSAGE);
  });
});
