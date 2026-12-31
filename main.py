"""Grader entrypoint: salin PREDICTED.json ke folder output."""
import os
import shutil
from pathlib import Path


def main() -> int:
    here = Path(__file__).resolve().parent
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", here))
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    src = bot_dir / "PREDICTED.json"
    if not src.is_file():
        src = here / "PREDICTED.json"
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / "PREDICTED.json"
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o644)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
