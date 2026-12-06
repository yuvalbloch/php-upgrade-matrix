"""Gate 1: compare classified results with the known answers in cases.json; write report.md.

A case passes when the expected status is the classified status (layer 0/1) or is among the
flags (layer 2, where one app can be both 'break' and 'declared-blocker'). Cases with expect=null
are exploratory: reported, not graded.

    python calibration/check.py results/
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "matrix"))
from common import load_json  # noqa: E402


def find(rows, case):
    for r in rows:
        if case["layers"][0] == "layer2":
            if r["layer"] == "layer2" and r.get("case") == case["id"]:
                return r
            continue
        if r["layer"] == case["layers"][0] and r.get("package") == case.get("package") \
                and r.get("version", "").lstrip("v") == case.get("version", "").lstrip("v"):
            return r
    return None


def main(folder):
    folder = Path(folder)
    cases = load_json(HERE / "cases.json")
    lines = ["# Calibration report (gate 1)", "",
             "Each case has a known answer from the 2026-12-06 coding-agent test. "
             "A case passes when the harness reaches that answer by itself.", ""]
    total = passed = 0
    for env in ("linux", "windows"):
        rows = load_json(folder / f"classified-{env}.json", [])
        if not rows:
            lines += [f"## {env}: no results", ""]; continue
        builds = {}
        for name in ("layer1", "layer2", "layer0"):
            raw = load_json(folder / f"{name}-{env}.json") or {}
            builds = raw.get("builds") or {k: v.get("build") for k, v in raw.get("runs", {}).items()} or builds
            if builds:
                break
        lines += [f"## {env}", "", f"PHP builds: {builds}", "",
                  "| Case | Expected | Got | Result | Evidence |", "|---|---|---|---|---|"]
        for c in cases:
            exp = c["expect"].get(env)
            r = find(rows, c)
            got = r["status"] if r else "missing"
            flags = r.get("flags", [got]) if r else []
            if exp is None:
                verdict = "exploratory"
            else:
                total += 1
                ok = exp in flags or got == exp
                passed += ok
                verdict = "PASS" if ok else "FAIL"
            ev = str(r.get("evidence", ""))[:220].replace("|", "/").replace("\n", " ") if r else ""
            lines.append(f"| {c['id']} | {exp} | {got} {'(' + ', '.join(flags) + ')' if len(flags) > 1 else ''} | {verdict} | {ev} |")
        lines.append("")
    lines.insert(4, f"**Graded cases passed: {passed} / {total}**\n")
    (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return passed == total


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1] if len(sys.argv) > 1 else ".") else 1)
