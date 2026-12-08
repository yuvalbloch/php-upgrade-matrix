"""Pick the 30 pilot packages (plan v2) and write pilot/targets.json + pilot/selection.md.

  A. 10 of the most popular packages that php-src's nightly CI does NOT test
  B. 10 popular packages that declare PHP 8.6 support but whose GitHub Actions never mention 8.6
     (nor "nightly"/"latest"/a shared workflow that might test it without naming it)
  C. 10 random packages from popularity ranks 300-2000 (fixed seed, so anyone can redo the draw)

Versions: the newest stable release, plus the newest release of the previous major line if it was
released in the last 3 years (people upgrade PHP before they upgrade libraries).
No filtering on "has tests": the pilot must measure the harness's real yield.

    python pilot/choose.py      (needs `gh` logged in, for reading workflow files)
"""
import json
import random
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "matrix"))
from layer0 import popular, releases, pick  # noqa: E402

PHPSRC_TESTED = ("symfony/", "amphp/", "react/", "revolt/", "phpunit/", "illuminate/")
NOT_CODE = ("psr/", "sebastian/", "theseer/", "phar-io/")
ALREADY = {"monolog/monolog", "firebase/php-jwt", "tijsverkoyen/css-to-inline-styles", "meilisearch/meilisearch-php"}
SEED = 20261208


def gh_repo(rel):
    url = (rel.get("source") or {}).get("url", "")
    m = re.match(r"https://github\.com/([^/]+/[^/.]+)", url)
    return m.group(1) if m else None


def workflows_text(repo):
    try:
        names = subprocess.run(["gh", "api", f"repos/{repo}/contents/.github/workflows", "--jq", ".[].path"],
                               capture_output=True, text=True, timeout=60).stdout.split()
    except subprocess.TimeoutExpired:
        return None
    if not names:
        return None
    text = ""
    for n in names:
        r = subprocess.run(["gh", "api", f"repos/{repo}/contents/{n}", "--jq", ".content"],
                           capture_output=True, text=True, timeout=60)
        try:
            import base64
            text += base64.b64decode(r.stdout.strip()).decode("utf-8", "replace") + "\n"
        except Exception:  # noqa: BLE001
            pass
    return text


def versions(name, rels):
    picked = pick(name, rels, max_lines=2)
    if not picked:  # nothing released in 3 years: still installed widely, so test its newest stable release
        picked = pick(name, rels, max_lines=1, years=50)
    return [{"package": name, "version": p["version"], "newest": p["newest"]} for p in picked]


def main():
    names = popular(2000)
    rels = {}

    def r(n):
        if n not in rels:
            rels[n] = releases(n)
        return rels[n]

    real = [n for n in names[:300] if not n.startswith(PHPSRC_TESTED + NOT_CODE) and n != "laravel/framework" and n not in ALREADY]
    a = []
    for n in real:
        if len(a) == 10:
            break
        if r(n) and gh_repo(r(n)[0]):
            a.append(n)

    b, checked = [], []
    for n in real:
        if len(b) == 10:
            break
        if n in a or not r(n):
            continue
        newest = r(n)[0]
        php = newest.get("require", {}).get("php", "")
        repo = gh_repo(newest)
        if not repo or not php:
            continue
        wf = workflows_text(repo)
        if wf is None:
            continue
        mentions = bool(re.search(r"8\.6|nightly|latest|uses:\s*[\w.-]+/[\w.-]+/\.github/workflows", wf))
        checked.append((n, repo, mentions))
        if not mentions:
            b.append(n)

    rng = random.Random(SEED)
    pool = [n for n in names[300:2000] if n not in a + b and not n.startswith(PHPSRC_TESTED + NOT_CODE) and n not in ALREADY]
    c = []
    for n in rng.sample(pool, len(pool)):
        if len(c) == 10:
            break
        if r(n):
            c.append(n)

    targets = []
    for group, ns in (("A", a), ("B", b), ("C", c)):
        for n in ns:
            for v in versions(n, r(n)):
                targets.append({**v, "group": group, "rank": names.index(n) + 1})
    (HERE / "targets.json").write_text(json.dumps(targets, indent=1), encoding="utf-8")
    md = ["# Pilot selection", "", f"Seed for group C: {SEED}. {len(targets)} package versions.", ""]
    for group, title, ns in (("A", "Popular, not tested by php-src", a), ("B", "Declares 8.6, CI never mentions it", b),
                             ("C", "Random from ranks 300-2000", c)):
        md += [f"## {group}: {title}", ""] + [
            f"- {n} (rank {names.index(n) + 1}): " + ", ".join(t["version"] for t in targets if t["package"] == n) for n in ns] + [""]
    md += ["## Group B screening (workflow files read)", ""] + [f"- {n} ({repo}): {'mentions 8.6/nightly/latest/shared' if m else 'no 8.6'}" for n, repo, m in checked]
    (HERE / "selection.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:40]))


if __name__ == "__main__":
    main()
