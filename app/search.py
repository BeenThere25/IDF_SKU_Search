from __future__ import annotations

import argparse
import re

from .db import connect, normalize_name


def search(db_path: str, term: str, limit: int = 20) -> list[dict]:
    conn = connect(db_path)
    term = term.strip()
    term_norm = normalize_name(term)

    # Heuristic: if user likely entered an SKU-like token, try exact match first.
    sku_like = bool(re.search(r"[0-9]", term_norm)) and len(term_norm) >= 3

    rows: list[dict] = []
    if sku_like:
        res = conn.execute(
            """
            SELECT p.idf_sku, pa.name_raw, pa.source_page, pa.source_line, d.filename
            FROM idf_parts p
            JOIN part_aliases pa ON pa.part_id = p.id
            JOIN documents d ON d.id = pa.source_document_id
            WHERE p.idf_sku = ?
            LIMIT ?
            """,
            (term.strip(), limit),
        ).fetchall()
        rows = [dict(r) for r in res]
        if rows:
            return rows

    res = conn.execute(
        """
        SELECT p.idf_sku, pa.name_raw, pa.source_page, pa.source_line, d.filename
        FROM part_aliases pa
        JOIN idf_parts p ON p.id = pa.part_id
        JOIN documents d ON d.id = pa.source_document_id
        WHERE pa.name_norm LIKE '%' || ? || '%'
        ORDER BY pa.name_norm
        LIMIT ?
        """,
        (term_norm, limit),
    ).fetchall()
    return [dict(r) for r in res]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--term", required=True, help="SKU or part name substring")
    ap.add_argument("--db", required=True, help="Path to SQLite DB")
    ap.add_argument("--limit", type=int, default=20)

    args = ap.parse_args()

    rows = search(args.db, args.term, limit=args.limit)
    if not rows:
        print("No results.")
        return
    for r in rows:
        # Windows console encoding can fail on Hebrew; keep output ASCII-safe.
        name_raw = str(r.get("name_raw") or "").encode("ascii", "backslashreplace").decode("ascii")
        filename = str(r.get("filename") or "").encode("ascii", "backslashreplace").decode("ascii")
        idf_sku = str(r.get("idf_sku") or "")
        source_page = r.get("source_page")
        print(f"{idf_sku} | {name_raw} | {filename} | page={source_page}")


if __name__ == "__main__":
    main()

