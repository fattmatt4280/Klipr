# DEPLOY RUNBOOK — public legal pages (GET /terms + GET /privacy)

## What this is

Two public pages for the Dajavue TikTok developer app, which needs a
Terms of Service URL and a Privacy Policy URL before it can save its
configuration. The pages live on the actual website at
https://klipr.dreamwebworkz.com/terms and
https://klipr.dreamwebworkz.com/privacy.

## Serving mechanism

Caddy is a pure reverse proxy to the Python server on 127.0.0.1:8890
(see deploy/Caddyfile.template) — it serves no static files. So the
pages are served by the Python server itself, like the existing
public TikTok OAuth callback pages: new public GET routes in
app/server.py `do_GET` (before any auth check) that return HTML via
the existing `_send_html` helper. No login, no JavaScript.

## Contents

- app/legal.py — NEW. `terms_html()` / `privacy_html()` return the
  full pages. Wording is written from what the app actually does
  (see the module docstring for the sources):
  - Terms: what Dajavue is, your account, TikTok connection (drafts
    go to your own inbox, never auto-published), rights in what you
    upload, AI label, acceptable use, as-is / liability, changes.
    No billing section — billing is OFF until Phase 7
    (KLIPR_BILLING_ENABLED is false). No governing-law state —
    none is on record; operator is Dream Holdings LLC.
  - Privacy: what is collected (account, media/renders, TikTok
    tokens, post records), how it is used, shared with TikTok only
    when you send a draft, no sale of personal data, retention /
    archive (delete) in the app, deletion requests through the app
    (no support email exists in the repo — none was invented),
    no cookies on these pages, not directed at children under 13.
- app/server.py — two public GET routes (`/terms`, `/privacy`) +
  docstring endpoint list.
- tests/test_legal.py — 9 tests: content checks (key phrases, no
  billing section, no placeholders/lorem, pages link to each
  other) + route tests driving the real handler with a bare
  instance (no socket, no auth header) proving both routes return
  200 in public.

## Deploy (Termius, paste one line at a time)

Download the bundle first (or SFTP it to /root):

```
curl -L -o /root/klipr-legal-pages-deploy.tar.gz 'DOWNLOAD_URL'
ls -la /root/klipr-legal-pages-deploy.tar.gz
cp /root/klipr/app/server.py /root/server.py.legal-pages-v1.bak
ls -la /root/*.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-legal-pages-deploy.tar.gz
ls app/legal.py tests/test_legal.py DEPLOY-RUNBOOK-legal-pages.md
grep -n '"/terms"' app/server.py
grep -n '"/privacy"' app/server.py
/root/klipr/.venv/bin/python -m py_compile app/legal.py app/server.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_legal -v
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health
curl -s -o /dev/null -w "%{http_code}\n" https://klipr.dreamwebworkz.com/terms
curl -s -o /dev/null -w "%{http_code}\n" https://klipr.dreamwebworkz.com/privacy
curl -s https://klipr.dreamwebworkz.com/terms | head -c 300
```

Expected: COMPILE-OK; 9 legal tests OK; both services active;
health ok; /terms and /privacy both return **200** (a 404 means the
code didn't land — check the tarball actually extracted with the
`ls` step above); the last curl shows the Terms of Service HTML.

## Live check

Open in a browser (no login needed):
- https://klipr.dreamwebworkz.com/terms
- https://klipr.dreamwebworkz.com/privacy

Then paste into the TikTok developer portal (Dajavue app → Basic
information):
- Terms of Service URL: https://klipr.dreamwebworkz.com/terms
- Privacy Policy URL: https://klipr.dreamwebworkz.com/privacy

## Rollback

Only app/server.py is modified; app/legal.py and tests/test_legal.py
are new files. To roll back:

```
cp /root/server.py.legal-pages-v1.bak /root/klipr/app/server.py
rm /root/klipr/app/legal.py /root/klipr/tests/test_legal.py
systemctl restart klipr-api klipr-worker
```

## Not verified live

No VPS test was possible from here (no SSH; deploy is Termius-only).
Proven only locally: 9 legal tests + the full suite (see the build
report).
