"""Layer 1: a released package version's OWN test suite on PHP 8.5 and 8.6.

Same checkout, same vendor folder (installed once with the baseline PHP), tests run twice.
Raw rows only; classify.py applies the noise rule (pass on 8.5 AND fail on 8.6).
Also records PHPUnit's warning/deprecation/notice counts per version.

    python matrix/layer1.py --cases calibration/cases.json
    python matrix/layer1.py --list targets.json      # [{"package":..,"version":..}, ...]
"""
import argparse
import re
import os
import shutil
import stat
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from common import (WORK, ENV, OLD, VERSIONS, composer_argv, php_argv, run, junit, events, summary_counts,
                    save_json, load_json, log, ROOT, php_version, prepare_composer)
from layer0 import releases, exact

OVERRIDES = load_json(ROOT / "matrix" / "overrides.json", {})
TEST_TIMEOUT = int(os.environ.get("MATRIX_TEST_TIMEOUT", "900"))
CONFIGS = ("phpunit.xml.dist", "phpunit.xml", "phpunit.dist.xml")
RUNNERS = ("vendor/bin/simple-phpunit", "vendor/bin/pest", "vendor/bin/phpunit", "vendor/phpunit/phpunit/phpunit")


def rmtree(p):
    def onerr(f, path, _):
        os.chmod(path, stat.S_IWRITE)
        f(path)
    if p.exists():
        shutil.rmtree(p, onerror=onerr)


def one(package, version):
    row = {"package": package, "version": version, "env": ENV, "layer": "layer1"}
    ov = OVERRIDES.get(package, {})
    rel = exact(package, releases(package), version)
    if not rel:
        row["status_raw"] = "version-not-found"; return row
    src = rel.get("source") or {}
    if src.get("type") != "git":
        row["status_raw"] = "no-git-source"; return row
    d = WORK / "l1" / package.replace("/", "__") / version
    rmtree(d); d.mkdir(parents=True)
    env = {"COMPOSER_ROOT_VERSION": version.lstrip("v"), **ov.get("env", {})}
    for argv in (["git", "init", "-q"], ["git", "fetch", "-q", "--depth", "1", src["url"], src["reference"]],
                 ["git", "checkout", "-q", "FETCH_HEAD"]):
        r = run(argv, d, 600)
        if r["rc"] != 0:
            row.update(status_raw="fetch-failed", log=r["out"][-1500:]); return row
    row["source"] = {"url": src["url"], "reference": src["reference"]}
    config = ov.get("config") or next((c for c in CONFIGS if (d / c).exists()), None)
    if not config:
        row["status_raw"] = "no-test-config"; return row
    install = ["install", "--no-progress", "--prefer-dist", "--ignore-platform-req=php+",
               "--ignore-platform-req=ext-*"]
    r = run(composer_argv(OLD, d, install, env), d, 1800, env)
    row["install"] = {"rc": r["rc"], "secs": r["secs"]}
    if r["rc"] != 0:
        row.update(status_raw="install-failed", log=r["out"][-2500:]); return row
    runner = ov.get("runner") or next((x for x in RUNNERS if (d / x).exists()), None)
    if not runner:
        row["status_raw"] = "no-test-runner"; return row
    row["runner"] = runner
    # PHPUnit 10+ can write a live per-test log; then a timed-out run still gives partial results
    vr = run(php_argv(OLD, d, [runner, "--version"], env), d, 300, env)
    m = re.search(r"PHPUnit (\d+)\.", vr["out"])
    live = bool(m and int(m.group(1)) >= 10) and "simple-phpunit" not in runner
    row["phpunit"] = m.group(0).strip() if m else None
    for v in VERSIONS:
        jp, ep = d / f"junit{v}.xml", d / f"events{v}.txt"
        args = [runner, "-c", config, "--log-junit", str(jp), *(["--log-events-text", str(ep)] if live else []),
                *ov.get("args", []), *ov.get(ENV, {}).get("args", [])]
        r = run(php_argv(v, d, args, env), d, TEST_TIMEOUT, env)
        tests, hung = events(ep) if live else (None, None)
        source = "events" if tests is not None else "junit"
        if tests is None:
            tests = junit(jp)
        row[v] = {"rc": r["rc"], "secs": r["secs"], "tail": r["out"][-3000:], "counts": summary_counts(r["out"]),
                  "tests": tests, "source": source, "hung": hung if r["rc"] == "timeout" else None,
                  "cmd": " ".join(["php", *args])}
    row["status_raw"] = "ran"
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases")
    ap.add_argument("--list")
    ap.add_argument("--shard", help="k/n: run only every n-th target starting at k (1-based)")
    ap.add_argument("--workers", type=int, default=int(os.environ.get("MATRIX_WORKERS", "3")))
    ap.add_argument("--out", default=str(WORK / f"layer1-{ENV}.json"))
    a = ap.parse_args()
    targets = []
    if a.cases:
        targets += [(c["package"], c["version"]) for c in load_json(a.cases) if "layer1" in c["layers"]]
    if a.list:
        targets += [(t["package"], t["version"]) for t in load_json(a.list)]
    if a.shard:
        k, n = (int(x) for x in a.shard.split("/"))
        targets = targets[k - 1::n]
    done = {(r["package"], r["version"]): r for r in load_json(a.out, {"rows": []})["rows"]}
    todo = [t for t in targets if t not in done]
    log(f"layer1: {len(targets)} targets, {len(todo)} to run")
    prepare_composer()
    builds = {v: php_version(v) for v in VERSIONS}
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(one, *t): t for t in todo}
        for f in as_completed(futs):
            try:
                r = f.result()
            except Exception as e:  # one broken package never stops the run
                p, v = futs[f]
                r = {"package": p, "version": v, "env": ENV, "layer": "layer1", "status_raw": "harness-error",
                     "log": repr(e)}
            done[(r["package"], r["version"])] = r
            log("layer1", r["package"], r["version"], r["status_raw"])
            save_json(a.out, {"env": ENV, "builds": builds, "rows": list(done.values())})


if __name__ == "__main__":
    main()
