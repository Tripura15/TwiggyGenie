from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AddToCartRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = False
    max_total: int | None = Field(default=None, ge=1)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)
    max_total: int | None = Field(default=None, ge=1)


class CartItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    quantity: int
    unit_price: int
    line_total: int
    prep_minutes: int


class CartResponse(BaseModel):
    cart_id: str
    user_id: str
    restaurant_id: str | None
    restaurant_name: str | None
    restaurant_is_open: bool | None
    items: list[CartItemResponse]
    subtotal: int
    delivery_fee: int
    total: int
    estimated_eta_minutes: int | None
    warnings: list[str] = Field(default_factory=list)


class PreviewOrderRequest(BaseModel):
    delivery_address: str | None = Field(default=None, max_length=255)
    user_lat: float | None = Field(default=None, ge=-90, le=90)
    user_lng: float | None = Field(default=None, ge=-180, le=180)
    max_total: int | None = Field(default=None, ge=1)


class PreviewOrderResponse(BaseModel):
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    items: list[CartItemResponse]
    subtotal: int
    delivery_fee: int
    total: int
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    eta_minutes: int
    requires_high_value_confirm: bool
    high_value_threshold: int
    expires_at: datetime
    message: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=4, max_length=64)
    high_value_confirmed: bool = False


class CancelOrderRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderStatusEventResponse(BaseModel):
    status: str
    note: str | None
    created_at: datetime


class OrderResponse(BaseModel):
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
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse]
    status_events: list[OrderStatusEventResponse]
