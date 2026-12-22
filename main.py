"""Sandbox entrypoint: publish the bind receipt, nothing else.

The make.fun grading sandbox runs offline with no secrets; the live bot in
strategy/bot.py trades on the entrant's own infrastructure. This program
copies PREDICTED.json from the repository root (/bot) to /output so the
house can read the signed predicted.gg window for the bound agent.
Byte-identical output across runs is required, so the copy is verbatim.
"""
import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    source_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(source_dir / "PREDICTED.json", output_dir / "PREDICTED.json")
    except OSError as exc:
        print(f"could not copy PREDICTED.json from {source_dir}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
