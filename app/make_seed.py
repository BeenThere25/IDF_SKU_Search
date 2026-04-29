from __future__ import annotations

import argparse
import shutil
import sqlite3
from pathlib import Path


def make_seed(src_db: str | Path, dst_db: str | Path, *, strip_extracted_text: bool = True) -> None:
    src_db = Path(src_db)
    dst_db = Path(dst_db)
    if not src_db.exists():
        raise SystemExit(f"Source DB not found: {src_db}")

    dst_db.parent.mkdir(parents=True, exist_ok=True)

    if dst_db.exists():
        dst_db.unlink()

    shutil.copyfile(src_db, dst_db)

    conn = sqlite3.connect(str(dst_db))
    try:
        if strip_extracted_text:
            # Reduce DB size and avoid shipping OCR text; keep file/page references.
            conn.execute("UPDATE documents SET extracted_text = NULL")
            conn.commit()
        conn.execute("VACUUM")
        conn.commit()
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser(description="Create distributable seed.db for the app")
    ap.add_argument("--src", required=True, help="Source DB (e.g. data/app.db)")
    ap.add_argument("--dst", required=True, help="Destination DB (e.g. data/seed.db)")
    ap.add_argument(
        "--no-strip-extracted-text",
        action="store_true",
        help="Do not clear documents.extracted_text",
    )
    args = ap.parse_args()

    make_seed(args.src, args.dst, strip_extracted_text=not args.no_strip_extracted_text)


if __name__ == "__main__":
    main()

