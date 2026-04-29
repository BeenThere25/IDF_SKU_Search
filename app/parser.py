from __future__ import annotations

import re
from typing import Iterable


SKU_PATTERNS = [
    # Examples (varies by OCR):
    # "מק\"ט: 12345-ABC"
    # We intentionally keep the delimiter handling simple (":" or "-").
    re.compile(r'(?:מק["׳]?ט|מקט|IDF)\s*[:\-]?\s*([A-Z0-9\-]{3,})', re.IGNORECASE),
    re.compile(r'(?:IDF)\s*[:\-]?\s*([A-Z0-9\-]{3,})', re.IGNORECASE),
]

DIGIT_SKU_PATTERN = re.compile(r"\b(\d{7,12})\b")


EXCLUDE_LINE_SUBSTRINGS = [
    "camscanner",
    "CamScanner",
    "עמוד",
    "page",
    "תמונה",
    "מספר",
    "סה\"כ",
    'סה"כ',
    "כמות",
    "מחיר",
]


def looks_like_hebrewish(s: str) -> bool:
    # Heuristic: require at least 2 Hebrew letters OR mix with digits.
    hebrew_letters = re.findall(r"[\u0590-\u05FF]", s)
    if len(hebrew_letters) >= 2:
        return True
    if any(ch.isdigit() for ch in s) and len(hebrew_letters) >= 1:
        return True
    return False


def normalize_name_for_search(name: str) -> str:
    # Keep original in DB; normalization improves matching.
    n = name.strip()
    n = re.sub(r"\s+", " ", n)
    return n.casefold()


def extract_sku_from_line(line: str) -> str | None:
    for pat in SKU_PATTERNS:
        m = pat.search(line)
        if m:
            sku = m.group(1).strip()
            # Avoid cases where OCR captured trailing punctuation
            sku = sku.strip(" .,:;|/\\()[]{}<>")
            if sku:
                return sku

    # Fallback: OCR tables often lose the header ("מקט/מק\"ט") but keep the SKU as digits.
    # We only accept digit-only candidates if the line also looks Hebrew-ish.
    if looks_like_hebrewish(line):
        candidates = DIGIT_SKU_PATTERN.findall(line)
        # Prefer numbers that start with 0 (common in some IDF formats).
        candidates0 = [c for c in candidates if c.startswith("0")]
        if candidates0:
            return candidates0[0]
        if candidates:
            return candidates[0]
    return None


def is_name_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    lower = s.lower()
    for bad in EXCLUDE_LINE_SUBSTRINGS:
        if bad.lower() in lower:
            return False
    if len(s) < 2:
        return False

    # Avoid obvious headers
    if re.search(r"(?:מק\"ט|מקט|idf)\b", lower):
        return False

    # Avoid too-long lines (usually paragraphs/tables)
    if len(s) > 200:
        return False

    return looks_like_hebrewish(s)


def parse_parts_from_text_by_page(text_by_page: list[tuple[int, str]]) -> list[dict]:
    """
    Heuristic parser:
    - Finds SKU from lines containing 'מקט/מק\"ט/IDF'
    - Collects subsequent name-ish lines until next SKU appears.

    Returns:
      [{"idf_sku": "...", "aliases":[{"name_raw": "...", "source_line": i}, ...]}, ...]
    """
    parts: dict[str, list[dict]] = {}

    current_sku: str | None = None
    # Used to store approximate line index within the page.
    for (page_num, page_text) in text_by_page:
        lines = page_text.splitlines()
        for i, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            sku = extract_sku_from_line(line)
            if sku:
                current_sku = sku
                parts.setdefault(current_sku, [])
                # Try to also extract aliases from the same line where the SKU appears.
                # This helps when OCR renders one table row into a single line.
                if looks_like_hebrewish(line):
                    # Remove the SKU digits and then keep only Hebrew-ish tokens.
                    rest = line.replace(sku, " ")
                    # Keep letters/numbers needed for aliases; turn other chars into spaces.
                    rest = re.sub(r"[^0-9A-Za-z\u0590-\u05FF]+", " ", rest).strip()
                    if rest and is_name_line(rest):
                        parts[current_sku].append(
                            {"name_raw": rest, "source_line": i, "source_page": page_num}
                        )
                continue

            if not current_sku:
                continue

            if is_name_line(line):
                parts[current_sku].append(
                    {"name_raw": line, "source_line": i, "source_page": page_num}
                )

    out: list[dict] = []
    for sku, aliases in parts.items():
        cleaned: list[dict] = []
        for a in aliases:
            nr = (a.get("name_raw") or "").strip()
            if not nr:
                continue
            cleaned.append(a)
        if cleaned:
            out.append({"idf_sku": sku, "aliases": cleaned})

    return out

