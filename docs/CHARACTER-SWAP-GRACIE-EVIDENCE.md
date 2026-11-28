# Character Swap — Gracie evidence (2026-11-14)

## What Matt spotted
Instagram reel https://www.instagram.com/reel/DfuQpPuPIgv/ — @gracie.bestie_ (1.53M followers, verified, 49 posts).
Caption: "Wyd if your home girl says this?"
20s clip: woman in a light blue sports bra/shorts walks into a dim bedroom, tells the man filming she's "a little horny," he jokes back offering oral sex for his "best bro," she realizes she's being recorded, laughs, leaves.

## What the comments prove
Multiple commenters identified it as a stolen, reskinned old clip:
- "Fake ass ai. This video is like 6yrs old and thats not even the same girl."
- "They just stole that video and put an AI skin over it. 'Gracie Bestie' is not a real person. This entire page is just stolen videos with an AI skin of a hot women over it"
- "The original girl had glasses on." / "she even sounds like the original video!"
- "Why ai-ify this" / "AI copycat" / "Wack that you altered the original"

So: not text-to-video. Real old viral footage + AI face/skin swap of a consistent synthetic persona (Gracie) over the original woman. Original audio kept.

## Why it goes undetected
1. **No generation guardrail to trip.** Sora / Veo / Seedance would block a prompt like this (sexual innuendo + real person). A face-swap has no prompt — it just maps a face onto existing pixels.
2. **Real motion + real audio = no AI tells.** Lip-sync, lighting, camera shake, timing are all from the real clip. Nothing uncanny to spot.
3. **Synthetic face, not a real celebrity.** No likeness match to flag. Same face reused across the whole page, so it reads as a real influencer.
4. **No generator watermark to detect.** Instagram / Meta detection looks for C2PA / SynthID and other generation markers. A swap output has none, and re-encoding strips metadata. No AI label is applied because the poster doesn't self-label.

## What this means for Klipr
This validates the Character Swap already in the spec (Klipr-Product-Spec.md:290):
> replace a person in a photo or video with one of the user's own avatars, or with a fictional or generated character. Swapping in any real person requires that person's consent record, same rule as avatars.

The gold for Klipr is the *technique*, not Gracie's *source material*:
- User's own footage (or licensed / stock) + user's own consented avatar = same realism advantage, same undetectability, without theft.
- Real motion/audio does the heavy lifting; generation only has to do the face. Cheaper, faster, and more believable than full text-to-video.
- This is the Alina Noire / brand-avatar lane done right: one locked face, applied to real clips.

## What Klipr must NOT copy
- Do NOT steal other creators' viral clips and reskin them. That's copyright infringement + deception, and the original creator / platform can kill the account.
- Do NOT swap a real person without their consent record. Spec hard rule stands: self-clone only with live consent, no cloning from uploaded photos/videos of anyone else incl. celebrities.
- Do NOT ship it unlabeled in Klipr. Spec requires invisible watermark + "AI-generated" metadata label on generated videos, even if Instagram doesn't catch it.

## Scope
Post-MVP. NOT for the Sun Nov 15 MVP (postable end-to-end). Log as a Phase 2 / post-MVP feature: Character Swap using the user's locked avatar onto their own video.
