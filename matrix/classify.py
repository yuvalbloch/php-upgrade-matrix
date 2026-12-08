"""The ONLY place a result status is set. Fixed rules over raw rows; no judgement.

Statuses (most serious first):
  break             something that works on 8.5 fails on 8.6 (tests, HTTP, CLI boot, framework log)
  declared-blocker  Composer would refuse to install on 8.6 (php/ext-* requirement)
  new-warnings      same results, but more warnings/deprecations/notices on 8.6
  clean             no difference found
  accepts           (layer 0) requirements accept 8.6
  already-blocked   (layer 0) requirements already fail on 8.5, so not an 8.6 change
  not-run:<why>     the harness could not produce a comparison (never counted as a result)

    python matrix/classify.py results/   # reads layer*-<env>.json, writes classified-<env>.json
"""
import re
import sys
from pathlib import Path

from common import OLD, NEW, load_json, save_json

ORDER = ["break", "declared-blocker", "new-warnings", "clean"]
# A run that couldn't start because the environment lacks something is a harness problem, never a result.
ENV_PROBLEM = re.compile(r"extension is not available|Unknown option|requires the .* extension|Class \"PHPUnit|"
                         r"Could not open input file|is not recognized as an internal", re.I)


def norm(msg):
    """Compare log messages without numbers (ports, line numbers, ids differ between runs)."""
    return re.sub(r"\d+", "N", msg)


def ok_http(s):
    """A real response that is not a server error (an empty skeleton may answer 404 by design)."""
    parts = s.split()
    return s.startswith("HTTP/") and len(parts) > 1 and parts[1].isdigit() and int(parts[1]) < 500


def layer0(raw):
    a = {(r["name"], r["version"]): r for r in raw["runs"][OLD]["results"]}
    b = {(r["name"], r["version"]): r for r in raw["runs"][NEW]["results"]}
    out = []
    for key, ra in a.items():
        rb = b.get(key, {"checks": []})
        cb = {c["req"]: c for c in rb["checks"]}
        new_block, old_block = [], []
        for c in ra["checks"]:
            d = cb.get(c["req"])
            if c["ok"] is False:
                old_block.append(c)
            elif c["ok"] is True and d and d["ok"] is False:
                new_block.append({"req": c["req"], "constraint": c["constraint"], "have85": c["have"], "have86": d["have"]})
        status = "declared-blocker" if new_block else "already-blocked" if old_block else "accepts"
        out.append({"layer": "layer0", "unit": f"{key[0]}@{key[1]}", "package": key[0], "version": key[1],
                    "status": status, "evidence": new_block or old_block,
                    **raw.get("meta", {}).get(f"{key[0]}@{key[1]}", {})})
    return out


def layer1(raw):
    out = []
    for r in raw["rows"]:
        unit = f"{r['package']}@{r['version']}"
        base = {"layer": "layer1", "unit": unit, "package": r["package"], "version": r["version"]}
        if r.get("status_raw") != "ran":
            out.append({**base, "status": f"not-run:{r.get('status_raw')}"}); continue
        ta, tb = r[OLD]["tests"], r[NEW]["tests"]
        if ta is None:
            out.append({**base, "status": "not-run:no-baseline-results"}); continue
        if tb is None:
            if ENV_PROBLEM.search(r[NEW]["tail"]) or r[NEW]["rc"] == "timeout":
                out.append({**base, "status": "not-run:target-env-or-timeout", "evidence": r[NEW]["tail"][-400:]}); continue
            out.append({**base, "status": "break", "evidence": {"crash": True, "tail86": r[NEW]["tail"][-800:]}}); continue
        reg = sorted(t for t, s in ta.items() if s == "pass" and tb.get(t) == "fail")
        ca, cb = r[OLD]["counts"], r[NEW]["counts"]
        more = {k: [ca[k], cb[k]] for k in ca if cb[k] > ca[k]}
        partial = {v: r[v].get("hung") for v in (OLD, NEW) if r[v]["rc"] == "timeout"}
        reg = [t for t in reg if t not in set(partial.values())]  # a test that hung never counts
        if partial:  # timed out: compare finished tests only; warning counts are unknown
            more = {}
        if reg:
            out.append({**base, "status": "break", "evidence": {"regressions": reg[:50], "n": len(reg),
                                                                  **({"partial_hung": partial} if partial else {})}})
        elif partial:  # stopped early with no regression among finished tests: we don't know enough to say clean
            out.append({**base, "status": "not-run:timeout-partial", "evidence": {"partial_hung": partial}})
        elif more:
            out.append({**base, "status": "new-warnings", "evidence": more})
        else:
            out.append({**base, "status": "clean", "evidence": {"passing": sum(s == "pass" for s in ta.values()),
                                                                 **({"partial_hung": partial} if partial else {})}})
    return out


def layer2(raw):
    out = []
    for r in raw["rows"]:
        base = {"layer": "layer2", "unit": r.get("app", r["case"]), "case": r["case"]}
        if r.get("status_raw") != "ran":
            out.append({**base, "status": f"not-run:{r.get('status_raw')}", "evidence": r.get("log", "")[-800:]}); continue
        a, b = r[OLD], r[NEW]
        if not ok_http(a["http_status"]) or a["cli_rc"] != 0:
            out.append({**base, "status": "not-run:baseline-broken", "evidence": {"85": a["http_status"]}}); continue
        flags, ev = [], {"http": [a["http_status"], b["http_status"]], "locked": r.get("locked")}
        seen85 = {norm(e) for e in a["log_errors"]}
        new_errors = [e for e in b["log_errors"] if norm(e) not in seen85]
        if not ok_http(b["http_status"]) or b["cli_rc"] != 0 or new_errors:
            flags.append("break"); ev["new_log_errors"] = new_errors[:10]; ev["cli_rc"] = [a["cli_rc"], b["cli_rc"]]
        if r["platform_check_86"]["failed"]:
            flags.append("declared-blocker"); ev["platform_failed"] = r["platform_check_86"]["failed"]
        status = next((s for s in ORDER if s in flags), "clean")
        out.append({**base, "status": status, "flags": flags or ["clean"], "evidence": ev})
    return out


def main(folder):
    folder = Path(folder)
    for env in ("linux", "windows"):
        rows = []
        for name, fn in (("layer0", layer0), ("layer1", layer1), ("layer2", layer2)):
            raw = load_json(folder / f"{name}-{env}.json")
            if raw:
                rows += [{**x, "env": env} for x in fn(raw)]
        if rows:
            save_json(folder / f"classified-{env}.json", rows)
            print(env, len(rows), "rows")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
