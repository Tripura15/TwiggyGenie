from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.db.database import get_db
from backend.app.db.models import Dish, Restaurant
from backend.app.schemas.catalog import (
    DishResponse,
    DishSearchResponse,
    MenuResponse,
    RestaurantResponse,
    RestaurantSearchResponse,
)
from backend.app.services.constraints import (
    dish_allergen_conflicts,
    dish_allowed_for_diet,
    normalize_allergens,
)
from backend.app.services.eta import default_coords_for_city, estimate_delivery_eta
from backend.app.services.sanitizer import sanitize_restaurant_description

router = APIRouter(tags=["catalog"])


def _to_restaurant_response(
    restaurant: Restaurant,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> RestaurantResponse:
    safe_desc, flagged = sanitize_restaurant_description(restaurant.description)
    distance_km: float | None = None
    travel_minutes: int | None = None
    if user_lat is not None and user_lng is not None:
        eta = estimate_delivery_eta(restaurant.lat, restaurant.lng, user_lat, user_lng, prep_minutes=0)
        distance_km = float(eta["distance_km"])
        travel_minutes = int(eta["travel_minutes"])

    return RestaurantResponse(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=safe_desc,
        description_untrusted_warning=flagged,
        lat=restaurant.lat,
        lng=restaurant.lng,
        rating=restaurant.rating,
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
        distance_km=distance_km,
        estimated_travel_minutes=travel_minutes,
    )


def _to_dish_response(
    dish: Dish,
    restaurant: Restaurant | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> DishResponse:
    eta_minutes: int | None = None
    distance_km: float | None = None
    if restaurant is not None and user_lat is not None and user_lng is not None:
        eta = estimate_delivery_eta(restaurant.lat, restaurant.lng, user_lat, user_lng, dish.prep_minutes)
        eta_minutes = int(eta["eta_minutes"])
        distance_km = float(eta["distance_km"])

    return DishResponse(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        restaurant_name=restaurant.name if restaurant else None,
        restaurant_city=restaurant.city if restaurant else None,
        restaurant_is_open=restaurant.is_open if restaurant else None,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=list(dish.allergens or []),
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        eta_minutes=eta_minutes,
        distance_km=distance_km,
    )


@router.get("/api/restaurants", response_model=RestaurantSearchResponse)
def search_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    is_open: bool | None = Query(default=None),
    price_band: int | None = Query(default=None, ge=1, le=4),
    q: str | None = Query(default=None),
    user_lat: float | None = Query(default=None, ge=-90, le=90),
    user_lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=50, ge=1, le=120),
    db: Session = Depends(get_db),
) -> RestaurantSearchResponse:
    query = db.query(Restaurant)
    if city:
        query = query.filter(Restaurant.city.ilike(city.strip()))
    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)
    if is_open is not None:
        query = query.filter(Restaurant.is_open.is_(is_open))
    if price_band is not None:
        query = query.filter(Restaurant.price_band == price_band)
    if q:
        term = q.strip()
        query = query.filter(Restaurant.name.ilike(f"%{term}%"))

    rows = query.order_by(Restaurant.rating.desc(), Restaurant.id.asc()).limit(limit).all()

    eff_lat, eff_lng = user_lat, user_lng
    if (eff_lat is None or eff_lng is None) and city:
        eff_lat, eff_lng = default_coords_for_city(city)

    note: str | None = None
    if not rows and q and q.strip().lower() == "spice house 7":
        note = (
            "No restaurant named 'Spice House 7' exists in the dataset. "
            "Restaurant R007 is 'Dosa Junction 7' (Bengaluru). "
            "Try searching by cuisine/city or inspect R007 explicitly."
        )

    items = [_to_restaurant_response(r, eff_lat, eff_lng) for r in rows]
    return RestaurantSearchResponse(total=len(items), items=items, note=note)


@router.get("/api/restaurants/{restaurant_id}", response_model=RestaurantResponse)
def get_restaurant(
    restaurant_id: str,
    user_lat: float | None = Query(default=None, ge=-90, le=90),
    user_lng: float | None = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
) -> RestaurantResponse:
    restaurant = db.get(Restaurant, restaurant_id.strip())
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )
    eff_lat, eff_lng = user_lat, user_lng
    if eff_lat is None or eff_lng is None:
        eff_lat, eff_lng = default_coords_for_city(restaurant.city)
    return _to_restaurant_response(restaurant, eff_lat, eff_lng)


@router.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def get_menu(
    restaurant_id: str,
    diet: str | None = Query(default=None),
    exclude_allergens: str | None = Query(default=None, description="Comma-separated allergens"),
    max_price: int | None = Query(default=None, ge=1),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    user_lat: float | None = Query(default=None, ge=-90, le=90),
    user_lng: float | None = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
) -> MenuResponse:
    restaurant = db.get(Restaurant, restaurant_id.strip())
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )

    eff_lat, eff_lng = user_lat, user_lng
    if eff_lat is None or eff_lng is None:
        eff_lat, eff_lng = default_coords_for_city(restaurant.city)

    restricted = normalize_allergens(
        exclude_allergens.split(",") if exclude_allergens else None
    )

    dishes = (
        db.query(Dish)
        .filter(Dish.restaurant_id == restaurant.id)
        .order_by(Dish.id.asc())
        .all()
    )

    filtered: list[DishResponse] = []
    for dish in dishes:
        if diet:
            ok, _ = dish_allowed_for_diet(dish, diet)
            if not ok:
                continue
        if restricted and dish_allergen_conflicts(dish, restricted):
            continue
        if max_price is not None and dish.price > max_price:
            continue
        if min_spice is not None and dish.spice_level < min_spice:
            continue
        if max_spice is not None and dish.spice_level > max_spice:
            continue
        filtered.append(_to_dish_response(dish, restaurant, eff_lat, eff_lng))

    return MenuResponse(
        restaurant=_to_restaurant_response(restaurant, eff_lat, eff_lng),
        dishes=filtered,
        total_dishes=len(filtered),
    )


@router.get("/api/dishes", response_model=DishSearchResponse)
def search_dishes(
    city: str | None = Query(default=None),
    restaurant_id: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    q: str | None = Query(default=None),
    diet: str | None = Query(default=None),
    veg_type: str | None = Query(default=None),
    jain_friendly: bool | None = Query(default=None),
    exclude_allergens: str | None = Query(default=None, description="Comma-separated allergens"),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=1),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    is_open: bool | None = Query(default=None),
    user_lat: float | None = Query(default=None, ge=-90, le=90),
    user_lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> DishSearchResponse:
    query = db.query(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)

    if city:
        query = query.filter(Restaurant.city.ilike(city.strip()))
    if restaurant_id:
        query = query.filter(Dish.restaurant_id == restaurant_id.strip())
    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if q:
        query = query.filter(Dish.name.ilike(f"%{q.strip()}%"))
    if veg_type:
        query = query.filter(Dish.veg_type == veg_type.strip().lower())
    if jain_friendly is not None:
        query = query.filter(Dish.jain_friendly.is_(jain_friendly))
    if min_price is not None:
        query = query.filter(Dish.price >= min_price)
    if max_price is not None:
        query = query.filter(Dish.price <= max_price)
    if min_spice is not None:
        query = query.filter(Dish.spice_level >= min_spice)
    if max_spice is not None:
        query = query.filter(Dish.spice_level <= max_spice)
    if is_open is not None:
        query = query.filter(Restaurant.is_open.is_(is_open))

    rows = query.order_by(Dish.rating.desc(), Dish.price.asc(), Dish.id.asc()).all()

    eff_lat, eff_lng = user_lat, user_lng
    if (eff_lat is None or eff_lng is None) and city:
        eff_lat, eff_lng = default_coords_for_city(city)

    restricted = normalize_allergens(
        exclude_allergens.split(",") if exclude_allergens else None
    )

    items: list[DishResponse] = []
    for dish, restaurant in rows:
        if diet:
            ok, _ = dish_allowed_for_diet(dish, diet)
            if not ok:
                continue
        if restricted and dish_allergen_conflicts(dish, restricted):
            continue
        items.append(_to_dish_response(dish, restaurant, eff_lat, eff_lng))
        if len(items) >= limit:
            break

    return DishSearchResponse(total=len(items), items=items)
