from __future__ import annotations

import argparse

from .ingest import main as ingest_main
from .search import main as search_main


def main():
    ap = argparse.ArgumentParser(prog="python -m app")
    sub = ap.add_subparsers(dest="cmd", required=True)

    # We keep argument parsing in the submodules to avoid duplicating logic.
    # This top-level parser exists only for a clean UX.
    sub.add_parser("ingest", help="Ingest a folder of PDFs into SQLite")
    sub.add_parser("search", help="Search the SQLite DB")

    args, rest = ap.parse_known_args()
    if args.cmd == "ingest":
        # Re-run submodule parser with the remaining args.
        import sys

        sys.argv = ["python -m app ingest", *rest]
        ingest_main()
        return

    if args.cmd == "search":
        import sys

        sys.argv = ["python -m app search", *rest]
        search_main()
        return

    raise SystemExit("Unknown command")


if __name__ == "__main__":
    main()

