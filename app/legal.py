"""Public legal pages for Dajavue (GET /terms and GET /privacy).

Plain, readable HTML served by the API server with no login and no
JavaScript. The wording is written from what the app actually does:

- Dajavue (formerly Klipr) is a video editor: it recreates proven
  clips with AI character swaps (UGC swap, Product Swap, viral
  recreations, clipping), edits them, and can send a finished video
  to the creator's own TikTok account as a private draft via Login
  Kit + the Content Posting API (video.upload scope). Nothing is
  published automatically and Direct Post is not used.
- What the server stores (see db/schema.sql): user accounts
  (oauth identity, plan, credit balance), uploaded photo/video/
  audio assets and finished renders, and TikTok connections
  (open_id, display name, access/refresh tokens, scope, expiry).
- Billing is OFF (KLIPR_BILLING_ENABLED is false until Phase 7),
  so there is no billing section.
- Assets can be archived (deleted) in the app via
  POST /assets/<id>/archive; there is no support email on record,
  so deletion/account requests go through the app.

Keep both pages short and honest. No lorem ipsum, no placeholder
brackets, no invented addresses, registration numbers or emails.
"""

_PAGE_CSS = """body{font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;line-height:1.6;color:#1a1a1a;max-width:680px;margin:0 auto;padding:24px 16px 48px}h1{font-size:1.6em;margin-bottom:.2em}h2{font-size:1.2em;margin-top:1.6em}p,li{font-size:1em}ul{padding-left:1.4em}.meta{color:#666;font-size:.9em}nav{margin-top:2em;padding-top:1em;border-top:1px solid #ddd;font-size:.95em}a{color:#0b5fff}"""

_TERMS_BODY = """<h1>Dajavue Terms of Service</h1>
<p class="meta">Last updated: December 9, 2026. Operated by Dream Holdings LLC.</p>
<h2>What Dajavue is</h2>
<p>Dajavue is a video editor for creators. You can recreate proven clips with AI character swaps, edit videos (trim, zoom, text, captions, music, voiceover), and send a finished video to your own TikTok account as a private draft for you to review and post yourself.</p>
<h2>Your account</h2>
<p>You sign in with your own account. You are responsible for keeping your sign-in details safe and for everything done with your account.</p>
<h2>TikTok connection</h2>
<p>You can connect your own TikTok account through TikTok Login Kit. When you send a draft, the video goes to your TikTok inbox as a private draft. Dajavue never publishes a video for you, and it never posts to an account that is not yours. You review each draft inside TikTok and decide whether to post it.</p>
<h2>What you upload</h2>
<p>You must own, or have the rights to use, anything you upload or swap into a video. Do not upload content that infringes someone else's rights, misleads people, or breaks the law. You are responsible for what you create with the service.</p>
<h2>AI-generated content</h2>
<p>Videos made with Dajavue use AI editing and are labeled as AI-generated. Do not remove or hide that label.</p>
<h2>Acceptable use</h2>
<p>Do not use Dajavue to deceive, impersonate someone, harass anyone, or break the rules of any platform you post to. We may suspend or close an account that misuses the service.</p>
<h2>The service as it is</h2>
<p>Dajavue is provided as it is, without guarantees that it will always be available or error-free. We may change or stop parts of the service at any time. To the extent allowed by law, Dream Holdings LLC is not liable for losses from using the service, including videos that do not turn out as expected.</p>
<h2>Changes to these terms</h2>
<p>We may update these terms. If we do, we will update the date above. Continuing to use Dajavue after a change means you accept the updated terms.</p>
<nav><a href="/privacy">Privacy Policy</a></nav>"""

_PRIVACY_BODY = """<h1>Dajavue Privacy Policy</h1>
<p class="meta">Last updated: December 9, 2026. Operated by Dream Holdings LLC.</p>
<h2>What we collect</h2>
<p>We collect only what is needed to run the service:</p>
<ul>
<li><strong>Your account:</strong> your sign-in identity, your plan, and your credit balance.</li>
<li><strong>Your media:</strong> the photos, videos, and audio you upload, and the finished videos (renders) you create.</li>
<li><strong>Your TikTok connection:</strong> if you connect TikTok, we store your TikTok user ID, display name, and the access and refresh tokens TikTok gives us, plus which permissions you granted and when the tokens expire.</li>
<li><strong>Your posts:</strong> a record of drafts you send, so we can show you their status.</li>
</ul>
<h2>How we use it</h2>
<p>We use this information to provide the service: to edit your videos, to send drafts to your TikTok inbox when you ask, and to show you your creations and their status. Videos you edit are processed by the AI services that perform the editing you request.</p>
<h2>What we share</h2>
<p>We share your video with TikTok only when you choose to send a draft, and only to your own connected TikTok account. We do not sell your personal information, and we do not share it with advertisers.</p>
<h2>How long we keep it</h2>
<p>We keep your media and creations while your account is active. You can archive (delete) a video or asset in the app at any time, and archived items are no longer served. TikTok tokens are stored only while your TikTok account is connected; they are removed when the connection ends or the tokens expire.</p>
<h2>Deleting your data</h2>
<p>To delete your account and its data, contact us through the app. We will remove your account, media, and stored tokens.</p>
<h2>Cookies</h2>
<p>These pages do not set cookies and do not run trackers.</p>
<h2>Children</h2>
<p>Dajavue is made for adult creators and is not directed at children under 13. We do not knowingly collect information from children under 13.</p>
<h2>Changes to this policy</h2>
<p>We may update this policy. If we do, we will update the date above.</p>
<nav><a href="/terms">Terms of Service</a></nav>"""


def _page(title, body):
    return ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{title} — Dajavue</title>"
            f"<style>{_PAGE_CSS}</style></head><body>{body}</body></html>")


def terms_html():
    """Full HTML for GET /terms."""
    return _page("Terms of Service", _TERMS_BODY)


def privacy_html():
    """Full HTML for GET /privacy."""
    return _page("Privacy Policy", _PRIVACY_BODY)
