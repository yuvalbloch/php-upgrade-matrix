"""Stop before measuring if the two PHP builds differ in anything except PHP itself that the
harness controls: both must load the same extensions. (The 2026-12-06 calibration run lost all
Linux 8.6 test results because mbstring was missing from one image.)

    python matrix/preflight.py
"""
import json
import sys

from common import WORK, VERSIONS, ENV, php_argv, run

WORK.mkdir(parents=True, exist_ok=True)
info = {}
for v in VERSIONS:
    r = run(php_argv(v, WORK, ["-r", "echo json_encode(['v'=>PHP_VERSION,'ext'=>array_map('strtolower',get_loaded_extensions()),"
                                     "'ssl'=>OPENSSL_VERSION_TEXT,'xml'=>LIBXML_DOTTED_VERSION,'display'=>ini_get('display_errors')]);"]), WORK, 120)
    try:
        info[v] = json.loads(r["out"].strip().splitlines()[-1])
    except (ValueError, IndexError):
        sys.exit(f"PHP {v} did not start:\n{r['out']}")
    print(ENV, v, info[v]["v"], info[v]["ssl"], "libxml", info[v]["xml"], "display_errors=", info[v]["display"],
          len(info[v]["ext"]), "extensions")
a, b = (set(info[v]["ext"]) for v in VERSIONS)
if a != b:
    sys.exit(f"extension sets differ: only in {VERSIONS[0]}: {sorted(a - b)}; only in {VERSIONS[1]}: {sorted(b - a)}")
print("preflight ok")
