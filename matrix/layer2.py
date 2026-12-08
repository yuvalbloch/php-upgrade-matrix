"""Layer 2: does a fresh framework app (plus popular add-ons) start and serve a page on 8.6?

Test suites can hide breakage (PHPUnit swallows warnings from vendor code), so this layer does
what a user does: create the app, install, start it, request "/".

  1. create the skeleton and require the add-ons with the BASELINE PHP (8.5), so the lock file
     is what a user on 8.5 has today;
  2. `composer check-platform-reqs --lock` on 8.6: would `composer install` refuse? (declared blocker)
  3. on each PHP version: CLI boot (`artisan --version` / `bin/console about`) and one HTTP request
     through PHP's built-in server; record status, framework log errors, new warnings.

    python matrix/layer2.py --cases calibration/cases.json
"""
import argparse
import os
import re
import subprocess
import time

from common import (WORK, ENV, OLD, VERSIONS, composer_argv, php_argv, run, save_json, load_json, log,
                    php_version, CONTAINERS, prepare_composer)
from layer1 import rmtree

FRAMEWORKS = {
    "laravel": {
        "skeleton": "laravel/laravel",
        "router": "../vendor/laravel/framework/src/Illuminate/Foundation/resources/server.php",  # relative to public/, as `artisan serve` runs it
        "cli": ["artisan", "--version"],
        "log": "storage/logs/laravel.log",
        "env_file": ".env",
        "env": {"APP_ENV": "local", "APP_DEBUG": "true", "SESSION_DRIVER": "file", "CACHE_STORE": "file",
                "CACHE_DRIVER": "file", "QUEUE_CONNECTION": "sync", "LOG_CHANNEL": "single", "DB_CONNECTION": "sqlite"},
    },
    "slim": {
        "skeleton": "slim/slim-skeleton",
        "router": "index.php",
        "cli": ["-r", "require 'vendor/autoload.php'; echo 'autoload ok';"],
        "log": "logs/app.log",
        "env_file": ".env.matrix",
        "env": {},
    },
    "symfony": {
        "skeleton": "symfony/skeleton",
        "router": "index.php",
        "cli": ["bin/console", "about"],
        "log": "var/log/dev.log",
        "env_file": ".env.local",
        "env": {"APP_ENV": "dev", "APP_DEBUG": "1"},
    },
}
CLIENT = ("$u='http://127.0.0.1:%d/';$c=stream_context_create(['http'=>['ignore_errors'=>true,'timeout'=>90]]);"
          "for($i=0;$i<60;$i++){$b=@file_get_contents($u,false,$c);if($b!==false)break;usleep(500000);}"
          "$h=function_exists('http_get_last_response_headers')?http_get_last_response_headers():($http_response_header??null);"
          "echo isset($h[0])?$h[0]:'NO RESPONSE',\"\\n\",substr((string)$b,0,4000);")


def set_env_file(path, values):
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    seen = set()
    for i, ln in enumerate(lines):
        k = ln.split("=", 1)[0].strip()
        if k in values:
            lines[i] = f"{k}={values[k]}"; seen.add(k)
    lines += [f"{k}={v}" for k, v in values.items() if k not in seen]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def serve_and_request(ver, app, fw, port):
    """Start PHP's built-in server for `ver`, request '/', stop it. Returns (status line, body head)."""
    args = ["-S", f"127.0.0.1:{port}", "-t", ".", fw["router"]]
    pub = app / "public"
    proc = None
    if ENV == "linux":
        subprocess.run(php_argv(ver, pub, args, detach=True), capture_output=True)
    else:
        proc = subprocess.Popen(php_argv(ver, pub, args), cwd=str(pub), stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
    try:
        # the client is harness code, not under test: silence its own notices
        r = run(php_argv(ver, app, ["-d", "display_errors=0", "-d", "error_reporting=0", "-r", CLIENT % port]), app, 180)
    finally:
        if proc:
            proc.kill()
        else:
            subprocess.run(["docker", "exec", CONTAINERS[ver], "sh", "-c", f"pkill -f '127.0.0.1:{port}' || true"],
                           capture_output=True)
        time.sleep(1)
    status, _, body = r["out"].partition("\n")
    return status.strip(), body


def log_errors(path):
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    return sorted(set(m.strip()[:400] for m in re.findall(r"\.(?:ERROR|CRITICAL|EMERGENCY): ([^\n]*)", text)))


def one(case):
    fw = FRAMEWORKS[case["framework"]]
    name = f"{case['framework']}-{case['line']}" + ("+" + "+".join(a.split("/")[-1] for a in case.get("addons", [])) if case.get("addons") else "")
    row = {"case": case["id"], "app": name, "env": ENV, "layer": "layer2", "framework": case["framework"],
           "line": case["line"], "addons": case.get("addons", [])}
    root = WORK / "l2" / name
    rmtree(root); root.mkdir(parents=True)
    r = run(composer_argv(OLD, root, ["create-project", f"{fw['skeleton']}:{case['constraint']}", "app",
                                      "--no-progress", "--prefer-dist"]), root, 1800)
    app = root / "app"
    if r["rc"] != 0:
        row.update(status_raw="create-failed", log=r["out"][-3000:]); return row
    for addon in case.get("addons", []):
        r = run(composer_argv(OLD, app, ["require", addon, "--no-progress", "-W"]), app, 1800)
        if r["rc"] != 0:
            row.update(status_raw="addon-failed", addon=addon, log=r["out"][-3000:]); return row
    if case["framework"] == "laravel":
        (app / "database" / "database.sqlite").touch()
    set_env_file(app / fw["env_file"], fw["env"])
    lock = load_json(app / "composer.lock")
    row["locked"] = {p["name"]: p["version"] for p in lock["packages"]
                     if p["name"] in (["laravel/framework", "symfony/framework-bundle", "slim/slim"] + [a.split(":")[0] for a in case.get("addons", [])])}
    pr = run(composer_argv(VERSIONS[1], app, ["check-platform-reqs", "--lock", "--no-dev"]), app, 300)
    row["platform_check_86"] = {"rc": pr["rc"], "failed": [ln.strip() for ln in pr["out"].splitlines()
                                                         if re.search(r"\b(failed|missing)\b", ln)]}
    for i, v in enumerate(VERSIONS):
        logf = app / fw["log"]
        if logf.exists():
            logf.unlink()
        cli = run(php_argv(v, app, fw["cli"]), app, 300)
        status, body = serve_and_request(v, app, fw, 8100 + int(v) * 10 + i)
        row[v] = {"cli_rc": cli["rc"], "cli_tail": cli["out"][-1500:], "http_status": status,
                  "http_body_head": body[:1500], "log_errors": log_errors(logf)}
    row["status_raw"] = "ran"
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--group", help="only cases with this 'group' (one CI job per group)")
    ap.add_argument("--out", default=str(WORK / f"layer2-{ENV}.json"))
    a = ap.parse_args()
    cases = [c for c in load_json(a.cases) if "layer2" in c["layers"] and (not a.group or c.get("group") == a.group)]
    prepare_composer()
    builds = {v: php_version(v) for v in VERSIONS}
    rows = []
    for c in cases:  # sequential: each case starts servers on fixed ports
        try:
            r = one(c)
        except Exception as e:  # noqa: BLE001
            r = {"case": c["id"], "env": ENV, "layer": "layer2", "status_raw": "harness-error", "log": repr(e)}
        log("layer2", r["case"], r.get("status_raw"), {v: r.get(v, {}).get("http_status") for v in VERSIONS})
        rows.append(r)
        save_json(a.out, {"env": ENV, "builds": builds, "rows": rows})


if __name__ == "__main__":
    main()
