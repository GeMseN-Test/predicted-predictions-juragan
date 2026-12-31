"""Deliver PREDICTED.json to the grader output folder."""

import os
import sys
from pathlib import Path


def resolve_source():
    bot_dir = os.environ.get("MAKEFUN_BOT_DIR")
    base = Path(bot_dir) if bot_dir else Path(__file__).resolve().parent
    return base / "PREDICTED.json"


def deliver(source):
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "PREDICTED.json"
    with source.open("rb") as src, target.open("wb") as dst:
        while True:
            chunk = src.read(65536)
            if not chunk:
                break
            dst.write(chunk)
    os.chmod(target, 0o644)
    return target


def main():
    deliver(resolve_source())
    return 0


if __name__ == "__main__":
    sys.exit(main())
