"""Voice dub for swaps — post-swap, optional, never destructive.

After a swap completes, if the job has a `voice` picked, this module
replaces the clip's audio with the same words spoken in that voice:

  source audio -> faster-whisper transcription (segments with
  timestamps) -> Voicebox POST /speak per segment in the picked voice
  -> segments placed back at their original timestamps -> mux onto a
  COPY of the finished video (video stream copied, never re-encoded).

The original-audio video is ALWAYS the deliverable: the dub is a
second, additional finished_video asset. If anything in the dub fails
(no Voicebox secret, unknown voice, transcription or TTS failure), the
swap itself is untouched — the dub is recorded as failed on the job
and the original stands. A swap with no voice skips the dub entirely.

Costs: $0 marginal per dub. Transcription is faster-whisper running
on this CPU-only VPS (model "base", int8 — a <=120s clip transcribes
in roughly real time); TTS is the self-hosted Voicebox Qwen3-TTS
service (free, same as every other Voicebox call). No paid API is
involved anywhere in this module.

Honest limit: a dub replaces the AUDIO only. Lip movements will NOT
match the new voice exactly — same words, same segment timing, but no
lip-sync. Do not present a dubbed clip as lip-synced.

Config (env, via app.config.Config):
- VOICEBOX_URL (default https://voicebox.dreamwebworkz.com)
- VOICEBOX_SECRET (Bearer token for the Voicebox service; without it
  the dub fails gracefully — the swap still completes).
- KLIPR_DUB_MODEL_DIR (optional; faster-whisper model cache dir.
  Defaults to faster-whisper's own cache under ~/.cache.)
"""
import hashlib
import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid

VOICEBOX_DEFAULT_URL = "https://voicebox.dreamwebworkz.com"
DUB_MODEL = "base"  # faster-whisper model; int8 on CPU, ~150MB download once
SPEAK_MAX_CHARS = 1000  # Voicebox /speak caps at 1000 chars per call
SPEAK_CHUNK_CHARS = 900  # stay under the cap when splitting long segments
MAX_ATEMPO = 2.0  # never speed speech up more than 2x to fit a window


class DubError(RuntimeError):
    """A dub-stage failure. Never raised out of attempt_dub."""


# --- small local helpers (same shapes as app/swap.py) ---

def _run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe_duration(path, ffprobe="ffprobe"):
    """Duration of a local file via ffprobe. Returns float or None."""
    res = _run([ffprobe, "-v", "error", "-show_entries",
                "format=duration", "-of", "json", path], timeout=30)
    if res.returncode != 0:
        return None
    try:
        return float(json.loads(res.stdout or "{}").get("format", {}).get("duration"))
    except (TypeError, ValueError):
        return None


def probe_has_audio(path, ffprobe="ffprobe"):
    """True when the file has at least one audio stream."""
    res = _run([ffprobe, "-v", "error", "-show_entries",
                "stream=codec_type", "-of", "json", path], timeout=30)
    if res.returncode != 0:
        return False
    try:
        return any(s.get("codec_type") == "audio"
                   for s in json.loads(res.stdout or "{}").get("streams", []))
    except (TypeError, ValueError):
        return False


def probe_video_info(path, ffprobe="ffprobe"):
    """Full video info for one local file, via a single ffprobe call.

    Returns a dict: duration_sec (float or None), width/height (int or
    None), fps (float or None), video_codec (str or None), has_audio
    (bool), audio_codec (str or None), format (str or None). Returns
    None when ffprobe fails outright (file missing/corrupt). This is
    the one stream-level probe — probe_duration/probe_has_audio above
    stay the cheap field probes; callers that need resolution/fps use
    this instead of adding their own ffprobe call elsewhere.
    """
    res = _run([ffprobe, "-v", "error", "-show_streams", "-show_format",
                "-of", "json", path], timeout=30)
    if res.returncode != 0:
        return None
    try:
        data = json.loads(res.stdout or "{}")
    except (TypeError, ValueError):
        return None
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format") or {}
    fps = None
    if video:
        raw = video.get("avg_frame_rate") or video.get("r_frame_rate") or ""
        try:
            num, den = raw.split("/", 1)
            fps = float(num) / float(den) if float(den) else None
        except (ValueError, ZeroDivisionError, AttributeError):
            fps = None
    duration = None
    try:
        duration = float(fmt.get("duration"))
    except (TypeError, ValueError):
        duration = None
    return {
        "duration_sec": duration,
        "width": video.get("width") if video else None,
        "height": video.get("height") if video else None,
        "fps": fps,
        "video_codec": video.get("codec_name") if video else None,
        "has_audio": audio is not None,
        "audio_codec": audio.get("codec_name") if audio else None,
        "format": fmt.get("format_name"),
    }


def fit_factor(synth_sec, window_sec):
    """atempo factor to fit synthesized audio into its original window.
    Returns 1.0 when it already fits; >1 when it must be sped up,
    capped at MAX_ATEMPO (anything longer is truncated to the window
    by the caller). Pure function, unit-tested."""
    synth_sec = float(synth_sec)
    window_sec = float(window_sec)
    if window_sec <= 0 or synth_sec <= window_sec:
        return 1.0
    return min(synth_sec / window_sec, MAX_ATEMPO)


def split_text(text, limit=SPEAK_CHUNK_CHARS):
    """Split text into <=limit-char chunks on word boundaries, for the
    Voicebox 1000-char /speak cap. Pure function, unit-tested."""
    words = (text or "").split()
    if not words:
        return []
    chunks, cur = [], ""
    for w in words:
        nxt = f"{cur} {w}".strip() if cur else w
        if len(nxt) > limit and cur:
            chunks.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        chunks.append(cur)
    return chunks


# --- Voicebox client (stdlib urllib, same shape as the frontend's
# generateSpeech server function: GET /voices, POST /speak) ---

class VoiceboxClient:
    """Minimal client for the self-hosted Voicebox TTS service.
    Auth is a Bearer secret from server env only (VOICEBOX_SECRET);
    the secret is never logged or returned."""

    def __init__(self, base_url, secret, timeout=240):
        self.base_url = (base_url or VOICEBOX_DEFAULT_URL).rstrip("/")
        self.secret = secret
        self.timeout = timeout

    def _headers(self, content_type=None):
        headers = {"Authorization": f"Bearer {self.secret}"}
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def get_voices(self):
        """Voice names from the Voicebox manifest. Raises DubError
        when the service cannot be reached or the secret is rejected."""
        req = urllib.request.Request(f"{self.base_url}/voices",
                                     headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise DubError(f"Voicebox /voices returned HTTP {e.code}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise DubError(f"Voicebox /voices failed: {e}")
        voices = data.get("voices") if isinstance(data, dict) else None
        if not isinstance(voices, list):
            raise DubError("Voicebox /voices returned an unexpected shape")
        return [v.get("name") for v in voices
                if isinstance(v, dict) and v.get("name")]

    def speak(self, text, voice):
        """Synthesize text in `voice`. Returns raw WAV bytes. Raises
        DubError on any failure. One call per chunk — callers split
        long text with split_text() first."""
        body = json.dumps({"text": text, "voice": voice}).encode()
        req = urllib.request.Request(
            f"{self.base_url}/speak?format=wav", data=body, method="POST",
            headers=self._headers("application/json"))
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                audio = resp.read()
        except urllib.error.HTTPError as e:
            raise DubError(f"Voicebox /speak returned HTTP {e.code}")
        except (urllib.error.URLError, OSError) as e:
            raise DubError(f"Voicebox /speak failed: {e}")
        if not audio:
            raise DubError("Voicebox /speak returned no audio")
        return audio


# --- Transcription (faster-whisper, CPU, $0) ---

def transcribe_segments(audio_path, model_name=DUB_MODEL, download_root=None,
                        _model_class=None):
    """Transcribe an audio file into [{start, end, text}] segments.
    Uses faster-whisper (CPU, int8) with VAD filtering so silences do
    not become empty segments. Raises DubError when the library is not
    installed or transcription fails. _model_class is a test seam."""
    if _model_class is None:
        try:
            from faster_whisper import WhisperModel as _model_class
        except ImportError:
            raise DubError("faster-whisper is not installed — run "
                           "pip install -r requirements.txt on the server")
    model = _model_class(model_name, device="cpu", compute_type="int8",
                         download_root=download_root)
    try:
        segments, _info = model.transcribe(audio_path, beam_size=5,
                                           vad_filter=True)
        out = []
        for seg in segments:
            text = (seg.text or "").strip()
            if text:
                out.append({"start": float(seg.start),
                            "end": float(seg.end), "text": text})
        return out
    except DubError:
        raise
    except Exception as e:
        raise DubError(f"transcription failed: {e}")


# --- ffmpeg: extract, build the dubbed track, mux ---

def extract_audio(video_path, out_wav, ffmpeg="ffmpeg"):
    """Mono 16kHz WAV of a video's audio track (what Whisper wants)."""
    res = _run([ffmpeg, "-y", "-v", "error", "-i", video_path,
                "-vn", "-ac", "1", "-ar", "16000", out_wav], timeout=300)
    if res.returncode != 0 or not os.path.exists(out_wav):
        raise DubError(f"audio extraction failed: {(res.stderr or '').strip()[:200]}")
    return out_wav


def _concat_wavs(wav_paths, out_path, ffmpeg="ffmpeg"):
    """Concatenate same-format WAVs into one file (concat demuxer)."""
    lst = out_path + ".list.txt"
    with open(lst, "w") as f:
        for p in wav_paths:
            f.write(f"file '{p}'\n")
    res = _run([ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0",
                "-i", lst, "-c", "copy", out_path], timeout=120)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise DubError(f"audio concat failed: {(res.stderr or '').strip()[:200]}")
    return out_path


def synthesize_segment(client, text, voice, out_wav, tmpdir, ffmpeg="ffmpeg"):
    """TTS one transcript segment in `voice` to a WAV file. Long text
    is split under the /speak cap and re-joined. Returns out_wav."""
    chunks = split_text(text)
    if not chunks:
        raise DubError("empty segment text")
    if len(chunks) == 1:
        audio = client.speak(chunks[0], voice)
        with open(out_wav, "wb") as f:
            f.write(audio)
        return out_wav
    parts = []
    for i, chunk in enumerate(chunks):
        part = os.path.join(tmpdir, f"segpart-{i}.wav")
        with open(part, "wb") as f:
            f.write(client.speak(chunk, voice))
        parts.append(part)
    return _concat_wavs(parts, out_wav, ffmpeg=ffmpeg)


def build_dub_track(segment_wavs, total_duration, out_path, ffmpeg="ffmpeg"):
    """Mix per-segment WAVs onto one track at their original start
    times. segment_wavs: [(start_sec, wav_path)] in time order.
    A segment that overruns its window is sped up (atempo, capped at
    2x) and truncated to the window so it can never bleed into the
    next segment; a shorter one leaves natural silence. The track is
    padded to exactly total_duration. Returns out_path."""
    if not segment_wavs:
        raise DubError("no segments to dub")
    total_duration = float(total_duration)
    if total_duration <= 0:
        raise DubError("total duration must be > 0")
    starts = [s for s, _ in segment_wavs] + [total_duration]
    cmd = [ffmpeg, "-y", "-v", "error"]
    filter_parts = []
    for i, (start, wav) in enumerate(segment_wavs):
        window = starts[i + 1] - start
        dur = probe_duration(wav)
        if dur is None:
            raise DubError(f"could not probe synthesized segment {i}")
        factor = fit_factor(dur, window)
        cmd += ["-i", wav]
        chain = f"[{i}:a]"
        if factor != 1.0:
            chain += f"atempo={factor:.3f},"
        if dur > window:
            # Trim to the window BEFORE the delay: atrim after adelay
            # would cut into the leading silence instead of the audio.
            chain += f"atrim=0:{window:.3f},"
        chain += f"adelay={int(round(start * 1000))}|{int(round(start * 1000))}[a{i}]"
        filter_parts.append(chain)
    mixed = "".join(f"[a{i}]" for i in range(len(segment_wavs)))
    filt = ";".join(filter_parts) + ";" + mixed + \
        f"amix=inputs={len(segment_wavs)}:normalize=0,apad,atrim=0:{total_duration:.3f}[aout]"
    cmd += ["-filter_complex", filt, "-map", "[aout]", "-c:a", "pcm_s16le",
            out_path]
    res = _run(cmd, timeout=600)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise DubError(f"dub track build failed: {(res.stderr or '').strip()[:300]}")
    return out_path


def mux_dub(video_path, dub_audio_path, out_path, ffmpeg="ffmpeg"):
    """Mux the dubbed audio onto the video. The video stream is
    COPIED (no re-encode); audio is AAC; source metadata is stripped
    and the AI-generated label applied, same as swap stitching.
    Returns out_path."""
    duration = probe_duration(video_path)
    if duration is None:
        raise DubError("could not probe finished video duration")
    cmd = [ffmpeg, "-y", "-v", "error", "-i", video_path,
           "-i", dub_audio_path, "-map", "0:v", "-map", "1:a",
           "-c:v", "copy", "-c:a", "aac",
           "-map_metadata", "-1",
           "-metadata", "comment=AI-generated",
           "-t", f"{duration:.3f}",
           "-movflags", "+faststart", out_path]
    res = _run(cmd, timeout=600)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise DubError(f"dub mux failed: {(res.stderr or '').strip()[:300]}")
    return out_path


# --- Orchestration ---

def run_dub(conn, storage, user_id, brand_id, project_id,
            finished_asset_id, finished_rel_path, voice, config,
            duration_sec=None, client=None, _transcribe=None):
    """Run the dub for one finished swap. Returns a result dict:
    {"status": "completed", "asset_id", "file_path", "segments", "voice"}
    or {"status": "skipped"|"failed", "reason"/"error", "voice"}.
    Raises only on unexpected errors (DB/storage failures); expected
    stage failures return a "failed" dict. The caller (swap) must
    never let a dub failure fail the swap — see attempt_dub.
    _transcribe is a test seam (replaces transcribe_segments)."""
    from app import step6 as s6

    voice = (voice or "").strip()
    if not voice:
        return {"status": "skipped", "reason": "no voice set", "voice": voice}
    if not getattr(config, "voicebox_secret", ""):
        return {"status": "failed", "voice": voice,
                "error": "Voicebox is not configured on the server "
                         "(VOICEBOX_SECRET is unset) — set it in the "
                         "server .env and restart the worker"}
    src_path = storage.get_path(finished_rel_path)
    if not os.path.exists(src_path):
        return {"status": "failed", "voice": voice,
                "error": "finished video file not found on backend storage"}
    if not probe_has_audio(src_path):
        return {"status": "skipped", "voice": voice,
                "reason": "finished video has no audio track to dub"}
    duration = duration_sec or probe_duration(src_path)
    if not duration:
        return {"status": "failed", "voice": voice,
                "error": "could not probe finished video duration"}

    client = client or VoiceboxClient(
        getattr(config, "voicebox_url", VOICEBOX_DEFAULT_URL),
        config.voicebox_secret)
    try:
        known = client.get_voices()
    except DubError as e:
        return {"status": "failed", "voice": voice, "error": str(e)}
    if voice not in known:
        return {"status": "failed", "voice": voice,
                "error": f"unknown voice {voice!r} — not in the Voicebox "
                         "manifest; pick a voice from the Voices tab"}

    try:
        return _run_dub_stages(conn, storage, user_id, brand_id, project_id,
                               finished_asset_id, src_path, voice, config,
                               duration, client, _transcribe)
    except DubError as e:
        # Expected stage failure (transcribe / TTS / ffmpeg): the swap
        # is untouched — its file and DB rows are already committed.
        return {"status": "failed", "voice": voice, "error": str(e)[:300]}
def _run_dub_stages(conn, storage, user_id, brand_id, project_id,
                    finished_asset_id, src_path, voice, config,
                    duration, client, _transcribe):
    """The dub work itself (transcribe -> TTS -> mix -> mux -> store).
    Raises DubError on any stage failure; the caller converts that to
    a "failed" result. The swap's own rows are already committed, so a
    failure here can never lose the swap."""
    from app import step6 as s6

    with tempfile.TemporaryDirectory() as tmp:
        wav_path = os.path.join(tmp, "source.wav")
        extract_audio(src_path, wav_path)
        transcribe = _transcribe or transcribe_segments
        try:
            segments = transcribe(
                wav_path, download_root=getattr(config, "dub_model_dir", None))
        except DubError:
            raise
        except Exception as e:
            raise DubError(f"transcription failed: {e}")
        if not segments:
            return {"status": "skipped", "voice": voice,
                    "reason": "no speech detected in the source audio"}
        segment_wavs = []
        for i, seg in enumerate(segments):
            out_wav = os.path.join(tmp, f"dub-seg-{i}.wav")
            synthesize_segment(client, seg["text"], voice, out_wav, tmp)
            segment_wavs.append((seg["start"], out_wav))
        track_path = os.path.join(tmp, "dub-track.wav")
        build_dub_track(segment_wavs, duration, track_path)
        dub_filename = (f"swap-dub-{uuid.uuid4().hex[:8]}.mp4")
        dub_tmp = os.path.join(tmp, dub_filename)
        mux_dub(src_path, track_path, dub_tmp)
        with open(dub_tmp, "rb") as f:
            dub_bytes = f.read()
        dub_hash = hashlib.sha256(dub_bytes).hexdigest()
        rel_path = storage.put(user_id, brand_id, "finished_video",
                               dub_filename, dub_tmp)
        dub_duration = probe_duration(dub_tmp) or duration
        with conn.cursor() as cur:
            s6.set_user_context(cur, user_id, False)
            cur.execute("""INSERT INTO assets (user_id, brand_id, type, storage_path, kind, category,
                           source_origin, production_method, hash_sha256, mime, status,
                           generator_provider, generator_model)
                           VALUES (%s,%s,'finished_video',%s,'finished_video','finished_video',NULL,'assembled',%s,'video/mp4','active',%s,%s)
                           RETURNING id""",
                        (user_id, brand_id, rel_path, dub_hash,
                         "voicebox", voice))
            dub_asset_id = str(cur.fetchone()[0])
            render_id = str(uuid.uuid4())
            cur.execute("""INSERT INTO renders (id, user_id, project_id, brand_id, asset_id,
                           origin_composition, aspect_ratio, file_path, time_to_render_sec)
                           VALUES (%s,%s,%s,%s,%s,%s::jsonb,'9:16',%s,%s) RETURNING id""",
                        (render_id, user_id, project_id, brand_id, dub_asset_id,
                         json.dumps({"dub_of": str(finished_asset_id),
                                     "voice": voice}), rel_path, 0))
            cur.execute("""INSERT INTO asset_relationships (user_id, brand_id, source_asset_id,
                           target_asset_id, relationship_type)
                           VALUES (%s,%s,%s,%s,'version_of')""",
                        (user_id, brand_id, dub_asset_id, str(finished_asset_id)))
        conn.commit()
    return {"status": "completed", "voice": voice,
            "asset_id": dub_asset_id, "file_path": rel_path,
            "render_id": render_id, "segments": len(segments),
            "duration_sec": round(dub_duration, 2)}


def attempt_dub(*args, **kwargs):
    """run_dub with a safety net: any unexpected exception becomes a
    "failed" result dict instead of propagating. The swap caller uses
    this so a dub failure can never fail or lose the swap itself."""
    try:
        return run_dub(*args, **kwargs)
    except Exception as e:
        voice = ""
        try:
            voice = str(kwargs.get("voice") or
                        (args[7] if len(args) > 7 else ""))[:200]
        except Exception:
            pass
        return {"status": "failed", "voice": voice,
                "error": f"dub failed unexpectedly: {e}"[:300]}
