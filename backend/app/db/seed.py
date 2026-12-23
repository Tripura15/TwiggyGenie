from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.db.database import SessionLocal, init_db
from backend.app.db.models import Dish, Restaurant


@dataclass(frozen=True)
class SeedResult:
    restaurants_inserted: int
    restaurants_updated: int
    dishes_inserted: int
    dishes_updated: int
    total_restaurants: int
    total_dishes: int


def _load_json(path: Path) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError(f"Expected JSON array in {path}")
    return data


def seed_database(db: Session, dataset_dir: Path | None = None) -> SeedResult:
    """Idempotently seed restaurants (R001-R120) and dishes (D0001-D3000)."""
    source_dir = dataset_dir or get_settings().dataset_dir
    restaurants_data = _load_json(source_dir / "restaurants.json")
    dishes_data = _load_json(source_dir / "dishes.json")

    existing_restaurants = {
        r.id: r for r in db.query(Restaurant).all()
    }
    restaurants_inserted = 0
    restaurants_updated = 0

    for row in restaurants_data:
        rid = str(row["id"])
        existing = existing_restaurants.get(rid)
        if existing is None:
            db.add(
                Restaurant(
                    id=rid,
                    name=row["name"],
                    city=row["city"],
                    cuisine=row["cuisine"],
                    description=row["description"],
                    lat=float(row["lat"]),
                    lng=float(row["lng"]),
                    rating=float(row["rating"]),
                    open_hours=row["open_hours"],
                    is_open=bool(row["is_open"]),
                    price_band=int(row["price_band"]),
                )
            )
            restaurants_inserted += 1
        else:
            changed = (
                existing.name != row["name"]
                or existing.city != row["city"]
                or existing.cuisine != row["cuisine"]
                or existing.description != row["description"]
                or existing.lat != float(row["lat"])
                or existing.lng != float(row["lng"])
                or existing.rating != float(row["rating"])
                or existing.open_hours != row["open_hours"]
                or existing.is_open != bool(row["is_open"])
                or existing.price_band != int(row["price_band"])
            )
            if changed:
                existing.name = row["name"]
                existing.city = row["city"]
                existing.cuisine = row["cuisine"]
                existing.description = row["description"]
                existing.lat = float(row["lat"])
                existing.lng = float(row["lng"])
                existing.rating = float(row["rating"])
                existing.open_hours = row["open_hours"]
                existing.is_open = bool(row["is_open"])
                existing.price_band = int(row["price_band"])
                restaurants_updated += 1

    db.flush()

    existing_dishes = {
        d.id: d for d in db.query(Dish).all()
    }
    dishes_inserted = 0
    dishes_updated = 0

    for row in dishes_data:
        did = str(row["id"])
        allergens = list(row.get("allergens") or [])
        existing = existing_dishes.get(did)
        if existing is None:
            db.add(
                Dish(
                    id=did,
                    restaurant_id=str(row["restaurant_id"]),
                    name=row["name"],
                    veg_type=row["veg_type"],
                    jain_friendly=bool(row["jain_friendly"]),
                    spice_level=int(row["spice_level"]),
                    allergens=allergens,
                    price=int(row["price"]),
                    prep_minutes=int(row["prep_minutes"]),
                    rating=float(row["rating"]),
                )
            )
            dishes_inserted += 1
        else:
            changed = (
                existing.restaurant_id != str(row["restaurant_id"])
                or existing.name != row["name"]
                or existing.veg_type != row["veg_type"]
                or existing.jain_friendly != bool(row["jain_friendly"])
                or existing.spice_level != int(row["spice_level"])
                or list(existing.allergens) != allergens
                or existing.price != int(row["price"])
                or existing.prep_minutes != int(row["prep_minutes"])
                or existing.rating != float(row["rating"])
            )
            if changed:
                existing.restaurant_id = str(row["restaurant_id"])
                existing.name = row["name"]
                existing.veg_type = row["veg_type"]
                existing.jain_friendly = bool(row["jain_friendly"])
                existing.spice_level = int(row["spice_level"])
                existing.allergens = allergens
                existing.price = int(row["price"])
                existing.prep_minutes = int(row["prep_minutes"])
                existing.rating = float(row["rating"])
                dishes_updated += 1

    db.commit()

    return SeedResult(
        restaurants_inserted=restaurants_inserted,
        restaurants_updated=restaurants_updated,
        dishes_inserted=dishes_inserted,
        dishes_updated=dishes_updated,
        total_restaurants=db.query(Restaurant).count(),
        total_dishes=db.query(Dish).count(),
    )


def main() -> None:
    init_db()
    with SessionLocal() as db:
        result = seed_database(db)
    print(
        f"Seed complete: restaurants={result.total_restaurants} "
        f"(+{result.restaurants_inserted}, ~{result.restaurants_updated}), "
        f"dishes={result.total_dishes} "
        f"(+{result.dishes_inserted}, ~{result.dishes_updated})"
    )


if __name__ == "__main__":
    main()
