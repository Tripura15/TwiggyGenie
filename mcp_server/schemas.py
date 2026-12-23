from __future__ import annotations

from pydantic import BaseModel, Field


class RestaurantItem(BaseModel):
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


class SearchRestaurantsOutput(BaseModel):
    total: int
    items: list[RestaurantItem]
    note: str | None = None


class DishItem(BaseModel):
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


class GetMenuOutput(BaseModel):
    restaurant: RestaurantItem
    dishes: list[DishItem]
    total_dishes: int


class CartItemOutput(BaseModel):
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    quantity: int
    unit_price: int
    line_total: int
    prep_minutes: int


class CartOutput(BaseModel):
    cart_id: str
    user_id: str
    restaurant_id: str | None
    restaurant_name: str | None
    restaurant_is_open: bool | None
    items: list[CartItemOutput]
    subtotal: int
    delivery_fee: int
    total: int
    estimated_eta_minutes: int | None
    warnings: list[str] = Field(default_factory=list)


class PreviewOrderOutput(BaseModel):
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    items: list[CartItemOutput]
    subtotal: int
    delivery_fee: int
    total: int
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    eta_minutes: int
    requires_high_value_confirm: bool
    high_value_threshold: int
    expires_at: str
    message: str


class OrderItemOutput(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderStatusEventOutput(BaseModel):
    status: str
    note: str | None
    created_at: str


class OrderOutput(BaseModel):
    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str
    confirmation_id: str
    status: str
    delivery_address: str
    subtotal: int
    delivery_fee: int
    total: int
    eta_minutes: int
    cancelled_reason: str | None
    created_at: str
    updated_at: str
    items: list[OrderItemOutput]
    status_events: list[OrderStatusEventOutput]
