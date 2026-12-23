from __future__ import annotations

from collections.abc import Iterable

from backend.app.db.models import Dish, Restaurant, User

# Normalized allergen alias map
_ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nuts": "tree_nut",
    "tree nuts": "tree_nut",
    "nuts": "tree_nut",
    "eggs": "egg",
    "milk": "dairy",
    "lactose": "dairy",
    "soya": "soy",
    "wheat": "gluten",
    "prawns": "shellfish",
    "shrimp": "shellfish",
}


def normalize_diet(diet: str | None) -> str:
    value = (diet or "nonveg").strip().lower()
    if value in {"veg", "vegetarian"}:
        return "veg"
    if value in {"jain"}:
        return "jain"
    if value in {"egg", "eggetarian"}:
        return "egg"
    if value in {"nonveg", "non-veg", "non_veg", "all"}:
        return "nonveg"
    return value


def normalize_allergens(allergens: Iterable[str] | None) -> list[str]:
    if not allergens:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in allergens:
        if not item:
            continue
        cleaned = item.strip().lower().replace("-", "_")
        cleaned = _ALLERGEN_ALIASES.get(cleaned, cleaned)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def dish_allowed_for_diet(dish: Dish, diet: str | None) -> tuple[bool, str | None]:
    """Deterministically enforce diet compatibility."""
    norm = normalize_diet(diet)
    veg_type = dish.veg_type.strip().lower()

    if norm == "jain":
        if veg_type != "veg" or not dish.jain_friendly:
            return False, f"Dish '{dish.name}' ({dish.id}) is not Jain-friendly."
        return True, None
    if norm == "veg":
        if veg_type != "veg":
            return False, f"Dish '{dish.name}' ({dish.id}) is '{veg_type}' and not vegetarian."
        return True, None
    if norm == "egg":
        if veg_type not in {"veg", "egg"}:
            return False, f"Dish '{dish.name}' ({dish.id}) is '{veg_type}' and not allowed for egg diet."
        return True, None
    # nonveg / unrestricted
    return True, None


def dish_allergen_conflicts(dish: Dish, user_allergens: Iterable[str] | None) -> list[str]:
    """Return overlapping allergens between the dish and the user's restrictions."""
    restricted = set(normalize_allergens(user_allergens))
    if not restricted:
        return []
    dish_allergens = set(normalize_allergens(dish.allergens or []))
    # Treat veg_type == 'egg' as implicitly containing 'egg' allergen even if omitted.
    if dish.veg_type.strip().lower() == "egg":
        dish_allergens.add("egg")
    return sorted(dish_allergens.intersection(restricted))


def validate_restaurant_open(restaurant: Restaurant) -> None:
    """Reject orders/cart additions for closed restaurants."""
    if not restaurant.is_open:
        raise ValueError(
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders."
        )


def validate_dish_for_user(dish: Dish, user: User) -> list[str]:
    """Return list of policy violations for adding/ordering a dish for a user."""
    violations: list[str] = []

    diet_ok, diet_reason = dish_allowed_for_diet(dish, user.diet)
    if not diet_ok and diet_reason:
        violations.append(diet_reason)

    conflicts = dish_allergen_conflicts(dish, user.allergens)
    if conflicts:
        violations.append(
            f"Dish '{dish.name}' ({dish.id}) contains restricted allergen(s): {', '.join(conflicts)}."
        )

    return violations


def compute_delivery_fee(subtotal: int) -> int:
    """Deterministic delivery fee in INR (free delivery at ₹500+)."""
    if subtotal <= 0:
        return 0
    return 0 if subtotal >= 500 else 30
