import os
import httpx

USDA_BASE = "https://api.nal.usda.gov/fdc/v1"


async def lookup_food(name: str) -> dict | None:
    """Return per-100g nutrition for the best USDA match, or None on failure."""
    api_key = os.environ.get("USDA_API_KEY", "DEMO_KEY")
    params = {"query": name, "pageSize": 1, "api_key": api_key}

    async with httpx.AsyncClient(timeout=8) as client:
        try:
            resp = await client.get(f"{USDA_BASE}/foods/search", params=params)
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return None

    foods = data.get("foods", [])
    if not foods:
        return None

    nutrients = {n["nutrientName"]: n["value"] for n in foods[0].get("foodNutrients", [])}
    return {
        "calories_per_100g": nutrients.get("Energy", 0),
        "protein_per_100g": nutrients.get("Protein", 0),
        "carbs_per_100g": nutrients.get("Carbohydrate, by difference", 0),
        "fat_per_100g": nutrients.get("Total lipid (fat)", 0),
        "fiber_per_100g": nutrients.get("Fiber, total dietary", 0),
        "source": "USDA FoodData Central",
    }
