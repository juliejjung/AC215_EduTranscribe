"""Verify the recorded release sources remain ancestors of this checkout."""

import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    records = []
    for item in json.loads((ROOT / "docs/ms5/evidence/branch-heads.json").read_text()):
        records.append((f"branch {item['branch']}", item['sha']))
    for item in json.loads((ROOT / "docs/ms5/evidence/pr-heads.json").read_text()):
        records.append((f"PR #{item['number']}", item['head_sha']))
    failed = []
    for label, sha in records:
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError(f"Invalid recorded SHA for {label}")
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=ROOT,
            capture_output=True,
        )
        if result.returncode:
            failed.append(label)
        else:
            print(f"Included: {label} ({sha[:7]})")
    if failed:
        print("Missing ancestry: " + ", ".join(failed), file=sys.stderr)
        print("Use full Git history and preserve source merge commits.", file=sys.stderr)
        return 1
    print(f"All {len(records)} recorded PR/branch sources included.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
