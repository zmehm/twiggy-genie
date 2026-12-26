"""Run with python -m twiggy.seed. Re-running updates catalogue, never user data."""
import json
from pathlib import Path

from .config import DATASET, CITIES
from .db import Database


def seed(db: Database, directory: Path = DATASET) -> dict:
    restaurants = json.loads((directory / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((directory / "dishes.json").read_text(encoding="utf-8"))
    assert len(restaurants) == 120 and len(dishes) == 3000, "Unexpected dataset size"
    ids = {r["id"] for r in restaurants}
    assert len(ids) == len(restaurants)
    assert len({d["id"] for d in dishes}) == len(dishes)
    assert all(d["restaurant_id"] in ids for d in dishes)
    assert all(r["city"] in CITIES for r in restaurants)
    with db.connect(write=True) as conn:
        with db.bulk(conn):
            for r in restaurants:
                values = tuple(int(r[k]) if k == "is_open" else r[k] for k in ("id", "name", "city", "cuisine", "description", "lat", "lng", "rating", "open_hours", "is_open", "price_band"))
                conn.execute("""INSERT INTO restaurants VALUES(?,?,?,?,?,?,?,?,?,?,?)
                  ON CONFLICT(id) DO UPDATE SET name=excluded.name, city=excluded.city,
                  cuisine=excluded.cuisine,description=excluded.description,lat=excluded.lat,lng=excluded.lng,
                  rating=excluded.rating,open_hours=excluded.open_hours,is_open=excluded.is_open,price_band=excluded.price_band""", values)
            for d in dishes:
                conn.execute("""INSERT INTO dishes VALUES(?,?,?,?,?,?,?,?,?,?)
                  ON CONFLICT(id) DO UPDATE SET restaurant_id=excluded.restaurant_id,name=excluded.name,
                  veg_type=excluded.veg_type,jain_friendly=excluded.jain_friendly,spice_level=excluded.spice_level,
                  allergens_json=excluded.allergens_json,price_paise=excluded.price_paise,
                  prep_minutes=excluded.prep_minutes,rating=excluded.rating""",
                  (d["id"],d["restaurant_id"],d["name"],d["veg_type"],int(d["jain_friendly"]),d["spice_level"],json.dumps(d["allergens"]),round(d["price"]*100),d["prep_minutes"],d["rating"]))
    return {"restaurants": len(restaurants), "dishes": len(dishes)}


if __name__ == "__main__":
    print(json.dumps(seed(Database())))
