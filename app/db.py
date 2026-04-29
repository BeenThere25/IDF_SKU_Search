import hashlib
import sqlite3
from pathlib import Path


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  filename TEXT NOT NULL,
  sha256 TEXT NOT NULL UNIQUE,
  imported_at TEXT NOT NULL DEFAULT (datetime('now')),
  extracted_text TEXT
);

CREATE TABLE IF NOT EXISTS idf_parts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  idf_sku TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS part_aliases (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  part_id INTEGER NOT NULL,
  name_raw TEXT NOT NULL,
  name_norm TEXT NOT NULL,
  source_document_id INTEGER NOT NULL,
  source_page INTEGER NOT NULL DEFAULT -1,
  source_line INTEGER NOT NULL DEFAULT -1,
  UNIQUE(
    part_id,
    name_norm,
    source_document_id,
    source_page,
    source_line
  ),
  FOREIGN KEY(part_id) REFERENCES idf_parts(id) ON DELETE CASCADE,
  FOREIGN KEY(source_document_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_part_aliases_name_norm
  ON part_aliases(name_norm);
CREATE INDEX IF NOT EXISTS idx_part_aliases_part_id
  ON part_aliases(part_id);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    return conn


def sha256_file(path: str | Path) -> str:
    path = Path(path)
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def upsert_document(conn: sqlite3.Connection, *, filename: str, sha256: str, extracted_text: str | None) -> int:
    cur = conn.execute(
        """
        INSERT INTO documents (filename, sha256, extracted_text)
        VALUES (?, ?, ?)
        ON CONFLICT(sha256) DO UPDATE SET
          filename = excluded.filename,
          extracted_text = COALESCE(excluded.extracted_text, documents.extracted_text)
        """,
        (filename, sha256, extracted_text),
    )
    # If it existed, lastrowid might not be stable across sqlite versions; re-select.
    row = conn.execute("SELECT id FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
    assert row is not None
    return int(row["id"])


def upsert_part(conn: sqlite3.Connection, idf_sku: str) -> int:
    idf_sku = idf_sku.strip()
    row = conn.execute("SELECT id FROM idf_parts WHERE idf_sku = ?", (idf_sku,)).fetchone()
    if row:
        return int(row["id"])
    cur = conn.execute("INSERT INTO idf_parts (idf_sku) VALUES (?)", (idf_sku,))
    return int(cur.lastrowid)


def normalize_name(name: str) -> str:
    # Minimal normalization for matching; we keep raw text too.
    n = name.strip()
    n = " ".join(n.split())
    return n.casefold()


def insert_aliases(
    conn: sqlite3.Connection,
    *,
    part_id: int,
    aliases: list[dict],
    source_document_id: int,
    source_page: int | None,
) -> int:
    inserted = 0
    for a in aliases:
        name_raw = str(a.get("name_raw", "")).strip()
        if not name_raw:
            continue
        name_norm = normalize_name(name_raw)
        source_line = a.get("source_line")
        alias_source_page = a.get("source_page", source_page)
        if alias_source_page is None:
            alias_source_page = -1
        if source_line is None:
            source_line = -1
        try:
            conn.execute(
                """
                INSERT INTO part_aliases
                  (part_id, name_raw, name_norm, source_document_id, source_page, source_line)
                VALUES
                  (?, ?, ?, ?, ?, ?)
                ON CONFLICT(
                  part_id, name_norm, source_document_id,
                  source_page, source_line
                ) DO NOTHING
                """,
                (part_id, name_raw, name_norm, source_document_id, alias_source_page, source_line),
            )
            inserted += 1
        except sqlite3.Error:
            # Keep ingestion resilient; duplicates are fine.
            pass
    return inserted

