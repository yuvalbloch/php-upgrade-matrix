"""Layer 0: platform check for many package versions (cheap: no installs).

For each package: the newest stable release of each recent major line (old lines matter: people
upgrade PHP before they upgrade frameworks). Runs matrix/php/layer0.php under BOTH PHP versions;
classify.py later keeps only requirements that pass on 8.5 and fail on 8.6.

    python matrix/layer0.py --top 2000            # most popular Packagist packages
    python matrix/layer0.py --cases calibration/cases.json
"""
import argparse
import datetime as dt
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from common import (WORK, VERSIONS, ENV, composer_argv, php_argv, run, save_json, load_json, log, ROOT,
                    php_version, prepare_composer)

UA = {"User-Agent": "php-upgrade-matrix (research harness)"}
STABLE = re.compile(r"^v?\d+(\.\d+){0,3}$")


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def popular(n):
    names, page = [], 1
    while len(names) < n:
        data = fetch(f"https://packagist.org/explore/popular.json?per_page=100&page={page}")
        if not data.get("packages"):
            break
        names += [p["name"] for p in data["packages"]]
        page += 1
    return names[:n]


def expand(versions):
    """Undo Packagist's p2 minification: each entry only lists fields that changed."""
    out, cur = [], {}
    for v in versions:
        cur = dict(cur)
        for k, val in v.items():
            if val == "__unset":
                cur.pop(k, None)
            else:
                cur[k] = val
        out.append(cur)
    return out


def releases(name):
    try:
        data = fetch(f"https://repo.packagist.org/p2/{name}.json")
    except Exception as e:  # noqa: BLE001
        log("metadata failed", name, e)
        return []
    return expand(data.get("packages", {}).get(name, []))


def line_of(version):
    parts = version.lstrip("v").split(".")
    return parts[0] if parts[0] != "0" else "0." + (parts[1] if len(parts) > 1 else "0")


def pick(name, rels, max_lines=4, years=3):
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=365 * years)).isoformat()
    newest = {}
    for r in rels:  # p2 lists newest first
        v = r.get("version", "")
        if not STABLE.match(v) or r.get("time", "") < cutoff:
            continue
        newest.setdefault(line_of(v), r)
    chosen = list(newest.values())[:max_lines]
    return [{"name": name, "version": r["version"], "time": r.get("time"),
             "require": r.get("require", {}), "newest": i == 0} for i, r in enumerate(chosen)]


def exact(name, rels, version):
    for r in rels:
        if r.get("version", "").lstrip("v") == version.lstrip("v"):
            return {**r, "name": name, "require": r.get("require", {}), "newest": False}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int)
    ap.add_argument("--cases")
    ap.add_argument("--out", default=str(WORK / f"layer0-{ENV}.json"))
    a = ap.parse_args()

    targets = []  # (name, exact version or None)
    if a.cases:
        for c in load_json(a.cases):
            if "layer0" in c["layers"]:
                targets.append((c["package"], c["version"]))
    if a.top:
        targets += [(n, None) for n in popular(a.top)]

    log(f"layer0: {len(targets)} packages")
    with ThreadPoolExecutor(8) as ex:
        rels = dict(zip([t[0] for t in targets], ex.map(releases, [t[0] for t in targets])))
    items, rank = [], {}
    for i, (name, ver) in enumerate(targets):
        rank.setdefault(name, i + 1)
        if ver:
            it = exact(name, rels[name], ver)
            items += [{k: it[k] for k in ("name", "version", "time", "require", "newest")}] if it else []
        else:
            items += pick(name, rels[name])
    WORK.mkdir(parents=True, exist_ok=True)
    inp = WORK / "layer0-in.json"
    save_json(inp, items)

    prepare_composer()
    helper = ROOT / "matrix" / "php"
    hwork = WORK / "layer0-helper"  # copy, so the helper's vendor/ never lands in the repo or OneDrive
    hwork.mkdir(parents=True, exist_ok=True)
    for f in ("layer0.php", "composer.json"):
        (hwork / f).write_bytes((helper / f).read_bytes())
    r = run(composer_argv(VERSIONS[0], hwork, ["install", "--no-progress", "--no-dev"]), hwork, 600)
    if r["rc"] != 0:
        raise SystemExit("could not install layer0 helper:\n" + r["out"])

    raw = {"env": ENV, "date": dt.date.today().isoformat(), "items": len(items), "runs": {},
           "meta": {f"{it['name']}@{it['version']}": {"rank": rank.get(it["name"]), "newest": it["newest"],
                                                     "time": it.get("time")} for it in items}}
    for v in VERSIONS:
        outp = WORK / f"layer0-raw-{v}.json"
        r = run(php_argv(v, hwork, ["layer0.php", str(inp), str(outp)]), hwork, 600)
        if r["rc"] != 0:
            raise SystemExit(f"layer0.php failed on {v}:\n" + r["out"])
        raw["runs"][v] = load_json(outp)
        raw["runs"][v]["build"] = php_version(v)
    save_json(a.out, raw)
    log("layer0 written:", a.out)


if __name__ == "__main__":
    main()
