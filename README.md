Offline PDF → SKU database (shared SQLite seed)

Goal:
- Build a shared SQLite database (`data/seed.db`) during development/updates.
- Ship only the seed DB to users so the app can search offline (no PDF extraction at runtime).

Development steps (on your PC):
1. Ingest PDFs into a local dev DB:
   - `pip install -r requirements.txt`
   - `python -m app ingest --folder "C:\\path\\to\\pdfs" --db "data/app.db"`
2. (Optional) If PDFs are scanned and you want OCR during ingest:
   - `pip install -r requirements-ocr.txt`
   - run ingest again without `--no-ocr`
3. Create distributable seed DB:
   - `python -m app.make_seed --src "data/app.db" --dst "data/seed.db"`
   - This clears `documents.extracted_text` to reduce size.
4. Verify search locally:
   - `python -m app search --term "123456" --db "data/seed.db"`

Notes:
- `data/app.db` is development-only and is ignored by Git.
- `data/seed.db` should be committed and shipped with the app.

