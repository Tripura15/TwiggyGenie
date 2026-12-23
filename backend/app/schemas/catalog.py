from __future__ import annotations

from pydantic import BaseModel, Field


class RestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    description_untrusted_warning: bool = False
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float | None = None
    estimated_travel_minutes: int | None = None


class RestaurantSearchResponse(BaseModel):
    total: int
    items: list[RestaurantResponse]
    note: str | None = None


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str | None = None
    restaurant_city: str | None = None
    restaurant_is_open: bool | None = None
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int | None = None
    distance_km: float | None = None


class DishSearchResponse(BaseModel):
    total: int
    items: list[DishResponse]


class MenuResponse(BaseModel):
    restaurant: RestaurantResponse
    dishes: list[DishResponse] = Field(default_factory=list)
    total_dishes: int
