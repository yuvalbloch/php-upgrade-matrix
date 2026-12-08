"""Pilot summary from classified rows: status counts, harness yield, and every item that needs
triage (break / declared-blocker), per environment. Writes results/summary.md and prints it.

    python pilot/summary.py results/
"""
import collections
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "matrix"))
from common import load_json  # noqa: E402


def main(folder):
    folder = Path(folder)
    out = ["# Pilot summary", ""]
    for env in ("linux", "windows"):
        rows = load_json(folder / f"classified-{env}.json", [])
        if not rows:
            continue
        out += [f"## {env}", ""]
        by_layer = collections.defaultdict(list)
        for r in rows:
            by_layer[r["layer"]].append(r)
        for layer in sorted(by_layer):
            rs = by_layer[layer]
            c = collections.Counter(r["status"] for r in rs)
            usable = sum(n for s, n in c.items() if not s.startswith("not-run"))
            out += [f"### {layer}: {len(rs)} units, usable {usable} ({100 * usable // max(len(rs), 1)}%)", "",
                    "| status | units |", "|---|---|"] + [f"| {s} | {n} |" for s, n in c.most_common()] + [""]
            if layer == "layer0":
                blk = [r for r in rs if r["status"] == "declared-blocker"]
                pk = sorted({r["package"] for r in blk})
                newest = sorted({r["package"] for r in blk if r.get("newest")})
                reqs = collections.Counter(e["req"] for r in blk for e in r["evidence"])
                out += [f"Declared blockers: {len(blk)} versions of {len(pk)} packages; "
                        f"**{len(newest)} packages are blocked even in their newest release**. By requirement: {dict(reqs)}", "",
                        "| rank | package | version | newest? | requirement | 8.5 has | 8.6 has |", "|---|---|---|---|---|---|---|"]
                for r in sorted(blk, key=lambda r: (r.get("rank") or 99999, r["version"])):
                    for e in r["evidence"]:
                        out.append(f"| {r.get('rank')} | {r['package']} | {r['version']} | {'yes' if r.get('newest') else ''} | "
                                   f"`{e['req']} {e['constraint']}` | {e['have85']} | {e['have86']} |")
                out.append("")
            else:
                flagged = [r for r in rs if r["status"] in ("break", "declared-blocker", "new-warnings")]
                if flagged:
                    out += ["| unit | status | evidence |", "|---|---|---|"]
                    for r in flagged:
                        ev = str(r.get("evidence", ""))[:300].replace("|", "/").replace("\n", " ")
                        out.append(f"| {r['unit']} | {r['status']} {r.get('flags', '')} | {ev} |")
                    out.append("")
                nr = collections.Counter(r["status"] for r in rs if r["status"].startswith("not-run"))
                if nr:
                    out += ["Not run (harness yield): " + ", ".join(f"{k} {v}" for k, v in nr.most_common()), ""]
    text = "\n".join(out) + "\n"
    (folder / "summary.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
