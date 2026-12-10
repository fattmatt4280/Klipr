#!/usr/bin/env python3
"""Swap Klipr text model gemini-2.5-flash -> gemini-2.5-flash-lite on a new branch.

Uses the GitHub Git Data API via gh.py (blob -> tree -> commit -> ref), because
the local checkout is dirty on feature/shop-flow-v1 and plain git push does not
work for this repo. Main head is fetched live; nothing local is touched.
"""
import base64
import json
import subprocess
import sys

GH = "/home/hatch/workspace/custom-connectors/custom.legacy-github/bin/gh.py"
REPO = "fattmatt4280/screenshot-to-spark-0408"
BRANCH = "feature/text-model-flash-lite"

FILES = {
    "src/lib/ai/openrouter.server.ts": [
        ('"google/gemini-2.5-flash"', '"google/gemini-2.5-flash-lite"'),
    ],
    "src/lib/build-analysis.functions.ts": [
        ("google/gemini-2.5-flash, multimodal", "google/gemini-2.5-flash-lite, multimodal"),
    ],
}


def gh(method, path, data=None):
    cmd = [GH, method, path]
    if data is not None:
        cmd += ["--data", json.dumps(data)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"gh {method} {path} FAILED rc={r.returncode}", file=sys.stderr)
        print(r.stdout[-2000:], file=sys.stderr)
        print(r.stderr[-2000:], file=sys.stderr)
        sys.exit(1)
    return json.loads(r.stdout)


def main():
    main_branch = gh("GET", f"/repos/{REPO}/branches/main")
    main_sha = main_branch["commit"]["sha"]
    print("main:", main_sha)
    main_commit = gh("GET", f"/repos/{REPO}/git/commits/{main_sha}")
    base_tree = main_commit["tree"]["sha"]
    print("base tree:", base_tree)

    tree_entries = []
    for path, repls in FILES.items():
        got = gh("GET", f"/repos/{REPO}/contents/{path}?ref=main")
        old = base64.b64decode(got["content"]).decode()
        new = old
        for a, b in repls:
            assert a in new, f"pattern not found in {path}: {a}"
            new = new.replace(a, b)
        assert new != old, f"no change for {path}"
        blob = gh("POST", f"/repos/{REPO}/git/blobs",
                  {"content": base64.b64encode(new.encode()).decode(), "encoding": "base64"})
        print(f"blob {path}: {blob['sha']}")
        tree_entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})

    tree = gh("POST", f"/repos/{REPO}/git/trees",
              {"base_tree": base_tree, "tree": tree_entries})
    print("tree:", tree["sha"])

    commit = gh("POST", f"/repos/{REPO}/git/commits", {
        "message": "Swap text model to gemini-2.5-flash-lite (2.5-flash retired on OpenRouter)\n\nOpenRouter no longer serves google/gemini-2.5-flash (404: no provider\nserves this model anymore), which broke every Klipr text lane\n(Director, breakdowns, asset analysis, chat-edit AI fallback) and the\nFridgeSpy recipe seeder. flash-lite is served, supports structured\noutputs, and costs less ($0.10/$0.40 per 1M vs $0.30/$2.50).\nImage (flash-image) and video (omni-1.1-flash) models are still served\nand untouched.",
        "tree": tree["sha"],
        "parents": [main_sha],
    })
    print("commit:", commit["sha"])

    ref = gh("POST", f"/repos/{REPO}/git/refs",
             {"ref": f"refs/heads/{BRANCH}", "sha": commit["sha"]})
    print("ref:", ref["ref"])
    print(f"https://github.com/{REPO}/compare/main...{BRANCH}")


if __name__ == "__main__":
    main()
