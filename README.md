# ShelfLife: Smart Food Expiry & Waste Tracker

Scan a grocery receipt or product label (or paste its text). ShelfLife extracts items and expiry dates,
tracks them in SQLite, shows what to eat first, suggests recipes from items about to expire, and
tracks how much food you saved vs. wasted.

## Run
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# OCR engine (pick one):
#   Ubuntu/Debian: sudo apt install tesseract-ocr
#   macOS:         brew install tesseract
#   Windows:       install from https://github.com/UB-Mannheim/tesseract/wiki and add it to PATH
#   or:            pip install easyocr
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000. API docs: http://127.0.0.1:8000/docs

Without an OCR engine the app still works: paste receipt text instead of uploading a photo.

## Test
```bash
pytest
```

## Layout
- `app/parser.py`: receipt text to items, dates, quantities
- `app/shelf_life.py`: default shelf-life table and name normalisation
- `app/ocr.py`: OpenCV preprocessing + Tesseract/EasyOCR
- `app/recipes.py`: ingredient-matching recipe suggestions
- `app/database.py`: SQLite layer
- `app/main.py`: FastAPI routes
- `static/index.html`: web UI

Shelf-life values are rough estimates. Always check the printed date on the pack.
