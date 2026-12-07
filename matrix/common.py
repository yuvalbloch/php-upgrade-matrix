"""Shared settings and the one way every layer runs PHP.

Two environments, chosen with env var MATRIX_ENV:
  linux    official Docker images php:<ver>-cli-trixie, one long-running container per PHP
           version (env/linux-up.sh starts them). The work folder is mounted at the SAME path
           inside and outside, so paths need no translation.
  windows  official windows.php.net builds unpacked by env/windows-setup.ps1 into
           $MATRIX_PHP_ROOT/php85 and php86, each with its own php.ini.

Every result row records env, the exact PHP version string and the command, so it can be
reproduced. The harness never decides a result: classify.py applies fixed rules to raw rows.
"""
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = os.environ.get("MATRIX_ENV", "windows" if os.name == "nt" else "linux")
WORK = Path(os.environ.get("MATRIX_WORK", r"C:\phptest\matrix" if os.name == "nt" else "/tmp/matrix"))
OLD, NEW = "85", "86"  # baseline and target; a result counts only as OLD-ok and NEW-bad
VERSIONS = (OLD, NEW)
CONTAINERS = {"85": "php85", "86": "php86"}
WIN_ROOT = Path(os.environ.get("MATRIX_PHP_ROOT", r"C:\phptest"))
COMPOSER_LINUX = "/usr/local/bin/composer"
COMPOSER_WIN = str(WIN_ROOT / "composer.phar")
CA = os.environ.get("MATRIX_CAFILE")  # Windows only: a proper CA bundle (never disable TLS checks)

BASE_ENV = {"COMPOSER_NO_INTERACTION": "1", "COMPOSER_PROCESS_TIMEOUT": "1200",
            "COMPOSER_NO_AUDIT": "1", "NO_COLOR": "1", "TERM": "dumb",
            "COMPOSER_HOME": str(WORK / ".composer")}  # the harness's own Composer settings, never the user's


def php_argv(ver, cwd, args, env=None, detach=False):
    """argv that runs `php <args>` for PHP version `ver` with working folder `cwd`."""
    env = {**BASE_ENV, **(env or {})}
    if ENV == "linux":
        # run as the runner's own user, so the harness can edit files PHP creates
        env = {"HOME": str(WORK / ".home"), "COMPOSER_HOME": str(WORK / ".composer"), **env}
        argv = ["docker", "exec", *(["-d"] if detach else []), "-u", f"{os.getuid()}:{os.getgid()}", "-w", str(cwd)]
        for k, v in env.items():
            argv += ["-e", f"{k}={v}"]
        return argv + [CONTAINERS[ver], "php", "-d", "memory_limit=4G", *args]
    exe = str(WIN_ROOT / f"php{ver}" / "php.exe")
    d = ["-d", "memory_limit=4G"]
    if CA:
        d += ["-d", f"openssl.cafile={CA}", "-d", f"curl.cainfo={CA}"]
    return [exe, *d, *args]


def composer_argv(ver, cwd, args, env=None):
    return php_argv(ver, cwd, [COMPOSER_LINUX if ENV == "linux" else COMPOSER_WIN, *args], env)


def prepare_composer():
    """Measure what users really have installed: Composer 2.9+ refuses versions with security
    advisories (every Laravel 11 release has some) and very new releases ("cooldown"). Both are
    switched off in the harness's OWN Composer home only. This is not a recommendation."""
    (WORK / ".composer").mkdir(parents=True, exist_ok=True)
    for v in VERSIONS:
        for key in ("policy.advisories.block", "policy.cooldown.block"):
            run(composer_argv(v, WORK, ["config", "--global", key, "false"]), WORK, 120)


def run(argv, cwd, timeout, env=None):
    """Run a command; returns dict(rc, out (tail), secs). rc is 'timeout' on timeout."""
    t = time.time()
    full_env = {**os.environ, **BASE_ENV, **(env or {})}
    try:
        p = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=full_env)
        out = strip_ansi(p.stdout + p.stderr)
        return {"rc": p.returncode, "out": out[-8000:], "secs": round(time.time() - t, 1)}
    except subprocess.TimeoutExpired:
        if ENV == "linux":  # kill what is left inside the containers
            for c in CONTAINERS.values():
                subprocess.run(["docker", "exec", c, "sh", "-c", "pkill -f phpunit || true"], capture_output=True)
        return {"rc": "timeout", "out": "", "secs": round(time.time() - t, 1)}


def strip_ansi(s):
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)


def php_version(ver):
    r = run(php_argv(ver, WORK, ["-r", "echo PHP_VERSION, ' ', OPENSSL_VERSION_TEXT, ' libxml ', LIBXML_DOTTED_VERSION;"]), WORK, 60)
    return r["out"].strip()


def junit(path):
    """test id -> 'pass' | 'fail' | 'skip', or None when there is no readable report."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return None
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return None
    res = {}
    for tc in tree.iter("testcase"):
        tid = f"{tc.get('class') or tc.get('classname')}::{tc.get('name')}"
        tags = {c.tag for c in tc}
        res[tid] = "fail" if tags & {"failure", "error"} else "skip" if "skipped" in tags else "pass"
    return res


EVENT = re.compile(r"^Test (Prepared|Passed|Failed|Errored|Skipped|Marked Incomplete|Finished) \((.+)\)\s*$")


def events(path):
    """Per-test results from PHPUnit 10+'s --log-events-text, written live, so a run that times out
    still gives the tests it finished. Returns (tests, hung) where hung is the test that started
    but never finished (or None); tests is None when there is no readable log."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return None, None
    res, open_ = {}, None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = EVENT.match(line.strip())
        if not m:
            continue
        kind, tid = m.groups()
        if kind == "Prepared":
            open_ = tid
        elif kind == "Finished":
            open_ = None
        elif kind == "Passed":
            res.setdefault(tid, "pass")
        elif kind in ("Failed", "Errored"):
            res[tid] = "fail"
        else:
            res[tid] = "skip"
    return (res or None), open_


def summary_counts(out):
    """Counts from PHPUnit's summary line: Warnings, Deprecations, Notices (not PHPUnit's own)."""
    c = {}
    for key in ("Warnings", "Deprecations", "Notices"):
        m = re.search(rf"(?<!PHPUnit ){key}: (\d+)", out)
        c[key.lower()] = int(m.group(1)) if m else 0
    return c


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_json(path, default=None):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def log(*a):
    print(*a, flush=True, file=sys.stderr)
