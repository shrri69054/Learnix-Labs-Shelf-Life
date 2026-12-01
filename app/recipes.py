"""Ingredient-matching recipe suggestions (no external APIs)."""
from typing import Dict, List

RECIPES = [
    {"name": "Veg omelette", "ingredients": ["egg", "onion", "tomato", "cheese"],
     "steps": "Whisk eggs, fold in chopped onion and tomato, cook in a pan, top with cheese."},
    {"name": "French toast", "ingredients": ["bread", "egg", "milk", "butter"],
     "steps": "Dip bread in whisked egg and milk, fry in butter until golden."},
    {"name": "Paneer bhurji", "ingredients": ["paneer", "onion", "tomato"],
     "steps": "Saute onion and tomato, crumble in paneer, season and cook for 5 minutes."},
    {"name": "Banana smoothie", "ingredients": ["banana", "milk", "yogurt"],
     "steps": "Blend banana, milk and yogurt until smooth."},
    {"name": "Aloo paratha", "ingredients": ["potato", "atta", "butter", "onion"],
     "steps": "Stuff atta dough with spiced mashed potato and onion, roast with butter."},
    {"name": "Tomato soup", "ingredients": ["tomato", "onion", "butter", "bread"],
     "steps": "Simmer tomato and onion, blend, finish with butter and serve with toast."},
    {"name": "Chicken stir fry", "ingredients": ["chicken", "onion", "carrot", "bell pepper"],
     "steps": "Sear chicken, add sliced vegetables, stir fry on high heat for 6 minutes."},
    {"name": "Spinach dal", "ingredients": ["spinach", "dal", "onion", "tomato"],
     "steps": "Pressure cook dal, add sauteed onion, tomato and spinach, simmer."},
    {"name": "Curd rice", "ingredients": ["rice", "yogurt", "carrot"],
     "steps": "Mix cooked rice with yogurt, add grated carrot and a tempering."},
    {"name": "Fruit salad", "ingredients": ["apple", "banana", "orange", "yogurt"],
     "steps": "Chop the fruit, fold in yogurt, chill before serving."},
    {"name": "Grilled cheese sandwich", "ingredients": ["bread", "cheese", "tomato", "butter"],
     "steps": "Layer cheese and tomato between buttered bread, grill until crisp."},
    {"name": "Egg fried rice", "ingredients": ["rice", "egg", "carrot", "onion"],
     "steps": "Scramble eggs, stir fry vegetables, toss in cooked rice."},
    {"name": "Fish curry", "ingredients": ["fish", "onion", "tomato"],
     "steps": "Make an onion-tomato masala, add fish, simmer for 10 minutes."},
    {"name": "Mashed potatoes", "ingredients": ["potato", "butter", "milk"],
     "steps": "Boil potatoes, mash with warm milk and butter."},
]


def suggest(expiring: List[str], pantry: List[str], limit: int = 8) -> List[Dict]:
    """Rank recipes: expiring ingredients count triple, other owned ones count once."""
    expiring_set = {n.lower() for n in expiring}
    pantry_set = {n.lower() for n in pantry} | expiring_set
    results = []
    for recipe in RECIPES:
        ings = recipe["ingredients"]
        uses = [i for i in ings if i in expiring_set]
        if not uses:
            continue
        have = [i for i in ings if i in pantry_set]
        results.append({
            "name": recipe["name"],
            "steps": recipe["steps"],
            "uses_expiring": uses,
            "have": have,
            "missing": [i for i in ings if i not in pantry_set],
            "score": 3 * len(uses) + (len(have) - len(uses)),
        })
    results.sort(key=lambda r: (-r["score"], len(r["missing"]), r["name"]))
    return results[:limit]
