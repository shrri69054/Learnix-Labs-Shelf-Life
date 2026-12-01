"""Turns raw receipt / label text into structured grocery items."""
import calendar
import re
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from .shelf_life import estimate_expiry, find_canonical, lookup

MONTH_NAMES = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_RE = "|".join(sorted(MONTH_NAMES, key=len, reverse=True))

_NUMERIC_DATE = re.compile(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})(?!\d)")
_DAY_MONTH_NAME = re.compile(
    r"(?<!\d)(\d{1,2})\s*[-/ ,]?\s*(" + _MONTH_RE + r")\b\.?\s*[-/ ,]?\s*(\d{4}|\d{2})(?!\d)", re.I)
_MONTH_NAME_YEAR = re.compile(r"\b(" + _MONTH_RE + r")\b\.?[\s\-/,]*(\d{4})(?!\d)", re.I)
_MONTH_YEAR_NUM = re.compile(r"(?<!\d)(\d{1,2})[/\-](\d{4})(?!\d)")

EXP_KEYWORD = re.compile(r"\b(exp(?:iry|iration)?|use\s*by|best\s*before|bbe?)\b", re.I)
PURCHASE_KEYWORD = re.compile(r"\b(date|dt|dated)\b", re.I)

SKIP_WORDS = {
    "total", "subtotal", "sub", "gst", "cgst", "sgst", "igst", "tax", "cash", "change",
    "invoice", "bill", "thank", "thanks", "visit", "phone", "tel", "mob", "card", "upi",
    "amount", "qty", "rate", "mrp", "discount", "savings", "balance", "round", "date",
    "time", "store", "supermarket", "mart", "cashier", "tin", "fssai", "address", "www",
    "customer", "items", "item", "description", "price", "receipt", "paid", "payment",
    "hypermarket", "retail", "pvt", "ltd", "gstin", "no",
}

ABBREVIATIONS = {
    "btr": "butter", "mlk": "milk", "brd": "bread", "chkn": "chicken", "tom": "tomato",
    "pot": "potato", "onn": "onion", "yog": "yogurt", "chs": "cheese", "pnr": "paneer",
    "ban": "banana", "crt": "carrot", "spn": "spinach", "ctg": "cottage",
}

_PRICE = re.compile(r"(?<![\w.])(?:rs\.?|inr|\u20b9|\$)?\s*\d+[.,]\d{2}(?![\w])", re.I)
_SIZE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:kg|g|gm|gms|ml|l|ltr|ltrs|lt|pcs|pc|pk|pack|dz)\b", re.I)
_QTY_A = re.compile(r"\b(\d{1,3})\s*[x\u00d7]\b", re.I)
_QTY_B = re.compile(r"\b[x\u00d7]\s*(\d{1,3})\b", re.I)


def _year(y: int) -> int:
    return 2000 + y if y < 100 else y


def _safe_date(y: int, m: int, d: int) -> Optional[date]:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def find_date(text: str) -> Optional[Tuple[date, Tuple[int, int]]]:
    """Find the first date in text. Returns (date, (start, end)) or None."""
    m = _NUMERIC_DATE.search(text)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), _year(int(m.group(3)))
        found = _safe_date(y, b, a) or _safe_date(y, a, b)  # day-first, then month-first
        if found:
            return found, m.span()
    m = _DAY_MONTH_NAME.search(text)
    if m:
        found = _safe_date(_year(int(m.group(3))), MONTH_NAMES[m.group(2).lower()], int(m.group(1)))
        if found:
            return found, m.span()
    m = _MONTH_NAME_YEAR.search(text)
    if m:
        y, mo = int(m.group(2)), MONTH_NAMES[m.group(1).lower()]
        return date(y, mo, calendar.monthrange(y, mo)[1]), m.span()
    m = _MONTH_YEAR_NUM.search(text)
    if m:
        mo, y = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            return date(y, mo, calendar.monthrange(y, mo)[1]), m.span()
    return None


def _strip_span(text: str, span: Tuple[int, int]) -> str:
    return text[:span[0]] + " " + text[span[1]:]


def clean_name(text: str) -> str:
    """Remove prices, sizes, quantities and noise from a receipt line."""
    s = text.lower()
    s = _PRICE.sub(" ", s)
    s = _SIZE.sub(" ", s)
    s = _QTY_A.sub(" ", s)
    s = _QTY_B.sub(" ", s)
    s = re.sub(r"[^a-z\s]", " ", s)
    tokens = [ABBREVIATIONS.get(t, t) for t in s.split()]
    return " ".join(tokens).strip()


def _quantity(text: str) -> int:
    for pattern in (_QTY_A, _QTY_B):
        m = pattern.search(text.lower())
        if m:
            return max(1, int(m.group(1)))
    return 1


def parse_receipt_text(text: str, today: Optional[date] = None) -> Dict:
    """Parse OCR text into {'purchase_date': iso, 'items': [...]}."""
    today = today or date.today()
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]

    # Pass 1: find purchase date on a "Date:" style line.
    purchase = None
    for ln in lines:
        if PURCHASE_KEYWORD.search(ln) and not EXP_KEYWORD.search(ln):
            found = find_date(ln)
            if found:
                purchase = found[0]
                break
    purchase = purchase or today

    items: List[Dict] = []
    for ln in lines:
        working = ln
        printed_expiry = None
        has_exp_keyword = bool(EXP_KEYWORD.search(ln))
        found = find_date(working)
        if found:
            if has_exp_keyword or not PURCHASE_KEYWORD.search(ln):
                printed_expiry = found[0] if has_exp_keyword else None
            working = _strip_span(working, found[1])
        working = EXP_KEYWORD.sub(" ", working)

        name_text = clean_name(working)
        tokens = name_text.split()

        # A line that only carries an expiry date belongs to the previous item.
        if not tokens:
            if printed_expiry and items and items[-1]["expiry_source"] != "printed":
                items[-1]["expiry_date"] = printed_expiry.isoformat()
                items[-1]["expiry_source"] = "printed"
            continue

        canonical = find_canonical(name_text)
        if canonical is None:
            if any(t in SKIP_WORDS for t in tokens):
                continue
            if not any(len(t) >= 3 for t in tokens):
                continue

        if canonical:
            info = lookup(canonical)
            display, category = canonical.title(), info[2]
        else:
            display, category = name_text.title()[:60], "other"

        if printed_expiry:
            expiry, source = printed_expiry, "printed"
        else:
            expiry, _ = estimate_expiry(display, purchase)
            source = "estimated"

        items.append({
            "raw": ln,
            "name": display,
            "category": category,
            "quantity": _quantity(ln),
            "purchase_date": purchase.isoformat(),
            "expiry_date": expiry.isoformat(),
            "expiry_source": source,
            "known": canonical is not None,
        })
    return {"purchase_date": purchase.isoformat(), "items": items}
