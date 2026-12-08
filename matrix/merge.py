"""Combine the per-job outputs of a sharded run (layer1-<env>-s<k>.json, layer2-<env>-<group>.json)
into one layerN-<env>.json per layer and environment, which classify.py reads.

    python matrix/merge.py results/
"""
import sys
from pathlib import Path

from common import load_json, save_json

folder = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
for layer in ("layer1", "layer2"):
    for env in ("linux", "windows"):
        parts = sorted(folder.glob(f"{layer}-{env}-*.json"))
        if not parts:
            continue
        rows, builds = [], {}
        for p in parts:
            d = load_json(p)
            rows += d["rows"]
            builds = d.get("builds") or builds
        save_json(folder / f"{layer}-{env}.json", {"env": env, "builds": builds, "rows": rows, "parts": [p.name for p in parts]})
        print(layer, env, len(parts), "parts,", len(rows), "rows")
