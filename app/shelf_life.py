"""Default shelf-life data and item-name normalisation."""
import re
from datetime import date, timedelta
from typing import Optional, Tuple

DEFAULT_DAYS = 7

# canonical name -> (days from purchase, category). Values are rough estimates.
SHELF_LIFE = {
    "milk": (5, "dairy"), "yogurt": (10, "dairy"), "butter": (60, "dairy"),
    "cheese": (30, "dairy"), "paneer": (7, "dairy"), "cream": (7, "dairy"),
    "egg": (28, "dairy"), "ghee": (180, "dairy"),
    "bread": (5, "bakery"), "cake": (4, "bakery"),
    "tomato": (7, "produce"), "onion": (30, "produce"), "potato": (30, "produce"),
    "carrot": (14, "produce"), "spinach": (4, "produce"), "lettuce": (5, "produce"),
    "cucumber": (7, "produce"), "bell pepper": (10, "produce"), "cabbage": (14, "produce"),
    "cauliflower": (7, "produce"), "coriander": (5, "produce"), "chili": (10, "produce"),
    "garlic": (60, "produce"), "ginger": (21, "produce"), "mushroom": (5, "produce"),
    "banana": (5, "fruit"), "apple": (21, "fruit"), "orange": (14, "fruit"),
    "grapes": (7, "fruit"), "mango": (5, "fruit"), "lemon": (21, "fruit"),
    "strawberry": (4, "fruit"), "papaya": (4, "fruit"),
    "chicken": (2, "meat"), "fish": (2, "meat"), "mutton": (3, "meat"), "prawn": (2, "meat"),
    "juice": (7, "beverage"),
    "rice": (365, "pantry"), "atta": (180, "pantry"), "dal": (365, "pantry"),
    "sugar": (365, "pantry"), "salt": (730, "pantry"), "oil": (365, "pantry"),
    "pasta": (365, "pantry"), "noodles": (270, "pantry"),
}

ALIASES = {
    "curd": "yogurt", "dahi": "yogurt", "yoghurt": "yogurt", "curds": "yogurt",
    "eggs": "egg", "chilli": "chili", "capsicum": "bell pepper",
    "bun": "bread", "buns": "bread", "tomatoes": "tomato", "potatoes": "potato",
    "coriander leaves": "coriander", "dhania": "coriander", "wheat flour": "atta",
}

_KEYS = sorted(set(SHELF_LIFE) | set(ALIASES), key=len, reverse=True)
_PATTERNS = [(k, re.compile(r"\b" + re.escape(k) + r"(?:s|es)?\b")) for k in _KEYS]


def find_canonical(text: str) -> Optional[str]:
    """Return the canonical food name found in text, or None."""
    low = text.lower()
    for key, pattern in _PATTERNS:
        if pattern.search(low):
            return ALIASES.get(key, key)
    return None


def lookup(name: str) -> Optional[Tuple[str, int, str]]:
    canonical = find_canonical(name)
    if canonical is None:
        return None
    days, category = SHELF_LIFE[canonical]
    return canonical, days, category


def estimate_expiry(name: str, purchase: date) -> Tuple[date, bool]:
    """Return (estimated expiry date, whether the item was recognised)."""
    info = lookup(name)
    if info is None:
        return purchase + timedelta(days=DEFAULT_DAYS), False
    return purchase + timedelta(days=info[1]), True
