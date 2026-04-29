from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable


class OCRRequiredError(RuntimeError):
    pass


def tesseract_lang_default() -> str:
    # You can set TESSERACT_LANG=heb in the environment.
    return os.getenv("TESSERACT_LANG", "heb")


def extract_text_by_ocr(
    pdf_path: str | Path,
    *,
    dpi: int = 300,
    lang: str | None = None,
    max_pages: int | None = None,
) -> list[tuple[int, str]]:
    """
    Returns: list of (page_number_1_based, ocr_text).
    """
    try:
        import fitz  # PyMuPDF
        from PIL import Image
        import pytesseract
    except ImportError as e:
        raise OCRRequiredError(
            "OCR dependencies are not installed. Install with:\n"
            "  pip install -r requirements-ocr.txt\n\n"
            "Missing packages should include: PyMuPDF, pytesseract, Pillow."
        ) from e

    # Allow user to point pytesseract to a specific tesseract.exe.
    # Example:
    #   setx TESSERACT_CMD "C:\Program Files\Tesseract-OCR\tesseract.exe"
    tesseract_cmd = os.getenv("TESSERACT_CMD")
    if not tesseract_cmd:
        # Common Windows installation paths (so OCR works even without PATH).
        candidates = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files\Tesseract\tesseract.exe",
        ]
        for cand in candidates:
            if Path(cand).exists():
                tesseract_cmd = cand
                break
    if tesseract_cmd:
        import pytesseract as _pytesseract

        _pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    pdf_path = Path(pdf_path)
    lang = lang or tesseract_lang_default()

    out: list[tuple[int, str]] = []
    try:
        doc = fitz.open(str(pdf_path))
    except Exception as e:
        raise OCRRequiredError(f"Failed to open PDF for OCR: {e}") from e

    page_count = doc.page_count
    for page_idx in range(page_count):
        page_num_1_based = page_idx + 1
        if max_pages is not None and page_num_1_based > max_pages:
            break

        page = doc.load_page(page_idx)
        # PDF internal resolution is 72 DPI; scale by dpi/72.
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

        try:
            # psm 6 works well for dense document text; adjust later if needed.
            cfg = "--psm 6"
            txt = pytesseract.image_to_string(img, lang=lang, config=cfg)
        except pytesseract.TesseractError as e:
            # Often means Hebrew language pack missing.
            raise OCRRequiredError(
                f"OCR failed. Try installing Tesseract language packs for '{lang}'. Error: {e}"
            ) from e

        out.append((page_num_1_based, txt))

    return out

