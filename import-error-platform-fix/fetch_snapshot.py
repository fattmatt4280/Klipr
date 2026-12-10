#!/usr/bin/env python3
"""Fetch a full repo tree snapshot via the GitHub git-data API (blobs)."""
import base64
import json
import pathlib
import sys
import urllib.request

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request

BASE = "https://api.github.com/repos/fattmatt4280/screenshot-to-spark-0408"
TREE_SHA = "6eafc10c4d617a548c50d021ec5d0fd8fe718ce9"
OUT = pathlib.Path("/home/hatch/workspace/klipr/import-error-platform-fix/harness/repo")


def api(path):
    req = urllib.request.Request(BASE + path, method="GET")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "muse-github-skill")
    add_surrogate_to_request(req, "custom.github", allowed_hosts=("api.github.com",))
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    tree = api(f"/git/trees/{TREE_SHA}?recursive=1")
    entries = [e for e in tree["tree"] if e["type"] == "blob"]
    print(f"truncated={tree.get('truncated')} blobs={len(entries)}", flush=True)
    failed = []
    for i, e in enumerate(entries):
        dest = OUT / e["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            blob = api(f"/git/blobs/{e['sha']}")
            dest.write_bytes(base64.b64decode(blob["content"]))
        except Exception as ex:
            failed.append((e["path"], str(ex)[:120]))
        if (i + 1) % 50 == 0:
            print(f"...{i + 1}/{len(entries)}", flush=True)
    print(f"done ok={len(entries) - len(failed)} failed={len(failed)}", flush=True)
    for p, err in failed:
        print(f"FAILED {p}: {err}", flush=True)


if __name__ == "__main__":
    main()
