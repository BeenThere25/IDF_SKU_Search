from __future__ import annotations

import argparse
from pathlib import Path

import pdfplumber
from tqdm import tqdm

from .db import connect, sha256_file, upsert_document, upsert_part, insert_aliases
from .parser import parse_parts_from_text_by_page


def extract_text_by_page_digital(pdf_path: str | Path) -> list[tuple[int, str]]:
    """
    Returns: list of (page_number_1_based, extracted_text).
    """
    pdf_path = Path(pdf_path)
    out: list[tuple[int, str]] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            txt = page.extract_text() or ""
            out.append((i, txt))
    return out


def ingest_folder(
    folder: str | Path,
    *,
    db_path: str | Path,
    min_text_len: int = 50,
    allow_ocr: bool = True,
) -> dict:
    folder = Path(folder)
    conn = connect(db_path)

    pdfs = sorted([p for p in folder.iterdir() if p.suffix.lower() == ".pdf"])
    if not pdfs:
        raise SystemExit(f"No PDFs found in folder: {folder}")

    stats = {
        "pdfs_seen": 0,
        "pdfs_imported": 0,
        "parts_found": 0,
        "aliases_inserted": 0,
        "ocr_used": 0,
    }

    for pdf_path in tqdm(pdfs, desc="Ingesting PDFs"):
        stats["pdfs_seen"] += 1

        sha = sha256_file(pdf_path)
        filename = pdf_path.name

        digital = extract_text_by_page_digital(pdf_path)
        extracted_text = "\n".join([t for _, t in digital]).strip()
        source_text_by_page = digital
        used_ocr_for_parsing = False

        # First attempt: if text is clearly empty, run OCR.
        if allow_ocr and len(extracted_text) < min_text_len:
            from .ocr import extract_text_by_ocr

            source_text_by_page = extract_text_by_ocr(pdf_path)
            extracted_text = "\n".join([t for _, t in source_text_by_page]).strip()
            used_ocr_for_parsing = True
            stats["ocr_used"] += 1

        document_id = upsert_document(
            conn,
            filename=filename,
            sha256=sha,
            extracted_text=extracted_text[:2_000_000],  # keep DB size manageable
        )

        parsed = parse_parts_from_text_by_page(source_text_by_page)

        # Second attempt: even if there is some text, it can be garbage (CamScanner headers).
        # If we found no SKU aliases, retry with OCR if allowed.
        if allow_ocr and not parsed:
            from .ocr import extract_text_by_ocr

            source_text_by_page = extract_text_by_ocr(pdf_path)
            extracted_text = "\n".join([t for _, t in source_text_by_page]).strip()
            used_ocr_for_parsing = True
            stats["ocr_used"] += 1

            document_id = upsert_document(
                conn,
                filename=filename,
                sha256=sha,
                extracted_text=extracted_text[:2_000_000],
            )

            parsed = parse_parts_from_text_by_page(source_text_by_page)

        parts_in_doc = 0
        aliases_in_doc = 0
        for part in parsed:
            parts_in_doc += 1
            part_id = upsert_part(conn, part["idf_sku"])

            aliases_in_doc += insert_aliases(
                conn,
                part_id=part_id,
                aliases=part["aliases"],
                source_document_id=document_id,
                source_page=None,
            )

        conn.commit()
        stats["pdfs_imported"] += 1
        stats["parts_found"] += parts_in_doc
        stats["aliases_inserted"] += aliases_in_doc

    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", required=True, help="Folder with PDF files")
    ap.add_argument("--db", required=True, help="Path to SQLite DB (e.g. data/app.db)")
    ap.add_argument("--min-text-len", type=int, default=50, help="Threshold to switch to OCR")
    ap.add_argument(
        "--no-ocr",
        action="store_true",
        help="Do not run OCR even if extracted text is too short.",
    )
    args = ap.parse_args()

    stats = ingest_folder(
        args.folder,
        db_path=args.db,
        min_text_len=args.min_text_len,
        allow_ocr=not args.no_ocr,
    )
    print("Ingest complete:")
    for k, v in stats.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()

