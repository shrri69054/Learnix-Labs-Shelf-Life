"""ShelfLife API. Run from the project root: uvicorn app.main:app --reload"""
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import database as db
from .ocr import OCRUnavailable, extract_text
from .parser import parse_receipt_text
from .recipes import suggest
from .shelf_life import estimate_expiry, lookup

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="ShelfLife", version="1.0.0", lifespan=lifespan)


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: Optional[str] = None
    quantity: int = Field(default=1, ge=1, le=999)
    purchase_date: Optional[str] = None
    expiry_date: Optional[str] = None


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


def _iso(value: Optional[str], field: str) -> Optional[str]:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise HTTPException(422, f"{field} must be a date in YYYY-MM-DD format")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/parse")
def parse_text(body: TextIn):
    return parse_receipt_text(body.text)


@app.post("/api/scan")
async def scan(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image is larger than 10 MB.")
    try:
        text = await run_in_threadpool(extract_text, data)
    except OCRUnavailable as exc:
        raise HTTPException(503, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    result = parse_receipt_text(text)
    result["text"] = text
    return result


@app.post("/api/items", status_code=201)
def save_items(items: List[ItemIn]):
    if not items:
        raise HTTPException(422, "Send at least one item.")
    prepared = []
    for it in items:
        purchase = date.fromisoformat(_iso(it.purchase_date, "purchase_date") or date.today().isoformat())
        expiry = _iso(it.expiry_date, "expiry_date")
        if expiry is None:
            expiry = estimate_expiry(it.name, purchase)[0].isoformat()
        info = lookup(it.name)
        prepared.append({
            "name": it.name.strip(),
            "category": it.category or (info[2] if info else "other"),
            "quantity": it.quantity,
            "purchase_date": purchase.isoformat(),
            "expiry_date": expiry,
        })
    return {"saved": len(db.add_items(prepared))}


@app.get("/api/items")
def get_items(status: str = "active"):
    try:
        return db.list_items(status)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@app.post("/api/items/{item_id}/used")
def mark_used(item_id: int):
    if not db.set_status(item_id, "used"):
        raise HTTPException(404, "Active item not found.")
    return {"ok": True}


@app.post("/api/items/{item_id}/wasted")
def mark_wasted(item_id: int):
    if not db.set_status(item_id, "wasted"):
        raise HTTPException(404, "Active item not found.")
    return {"ok": True}


@app.delete("/api/items/{item_id}")
def remove_item(item_id: int):
    if not db.delete_item(item_id):
        raise HTTPException(404, "Item not found.")
    return {"ok": True}


@app.get("/api/recipes")
def get_recipes():
    active = db.list_items("active")
    def canon(name: str) -> str:
        info = lookup(name)
        return info[0] if info else name.lower()

    expiring = [canon(i["name"]) for i in active if 0 <= i["days_left"] <= 5]
    pantry = [canon(i["name"]) for i in active if i["days_left"] >= 0]
    return suggest(expiring, pantry)


@app.get("/api/stats")
def get_stats(month: Optional[str] = None):
    if month is not None:
        try:
            date.fromisoformat(month + "-01")
        except ValueError:
            raise HTTPException(422, "month must be YYYY-MM")
    return db.stats(month)


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
