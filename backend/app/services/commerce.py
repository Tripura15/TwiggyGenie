from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.db.models import (
    ORDER_LIFECYCLE,
    Cart,
    CartItem,
    Dish,
    Order,
    OrderItem,
    OrderPreview,
    OrderStatus,
    OrderStatusEvent,
    Restaurant,
    User,
    utcnow,
)
from backend.app.services.constraints import (
    compute_delivery_fee,
    validate_dish_for_user,
    validate_restaurant_open,
)
from backend.app.services.eta import default_coords_for_city, estimate_delivery_eta


class CommerceError(Exception):
    """Domain error with an explicit HTTP status code."""

    def __init__(self, message: str, status_code: int = 400, code: str = "commerce_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_user_coords(
    user: User,
    user_lat: float | None = None,
    user_lng: float | None = None,
    restaurant_city: str | None = None,
) -> tuple[float, float]:
    if user_lat is not None and user_lng is not None:
        return user_lat, user_lng
    # For cross-city demo orders (e.g. browsing "All Cities"), estimate delivery
    # inside the restaurant's city instead of calculating inter-city scooter travel.
    if restaurant_city and user.city and restaurant_city.strip().lower() != user.city.strip().lower():
        return default_coords_for_city(restaurant_city)
    if user.lat is not None and user.lng is not None:
        return user.lat, user.lng
    return default_coords_for_city(restaurant_city or user.city)


def get_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if cart is None:
        cart = Cart(user_id=user.id, restaurant_id=None)
        db.add(cart)
        db.flush()
    return cart


def serialize_cart(db: Session, user: User, cart: Cart | None = None) -> dict[str, Any]:
    active_cart = cart or get_or_create_cart(db, user)
    restaurant = (
        db.get(Restaurant, active_cart.restaurant_id) if active_cart.restaurant_id else None
    )

    items_out: list[dict[str, Any]] = []
    subtotal = 0
    max_prep = 0

    for item in active_cart.items:
        dish = item.dish or db.get(Dish, item.dish_id)
        if dish is None:
            continue
        line_total = dish.price * item.quantity
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items_out.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": list(dish.allergens or []),
                "quantity": item.quantity,
                "unit_price": dish.price,
                "line_total": line_total,
                "prep_minutes": dish.prep_minutes,
            }
        )

    delivery_fee = compute_delivery_fee(subtotal)
    total = subtotal + delivery_fee
    estimated_eta: int | None = None
    if restaurant is not None and items_out:
        u_lat, u_lng = _resolve_user_coords(user, restaurant_city=restaurant.city)
        eta_info = estimate_delivery_eta(
            restaurant.lat,
            restaurant.lng,
            u_lat,
            u_lng,
            max_prep,
        )
        estimated_eta = int(eta_info["eta_minutes"])

    warnings: list[str] = []
    settings = get_settings()
    if total > settings.high_value_order_threshold:
        warnings.append(
            f"Order total (₹{total}) exceeds ₹{settings.high_value_order_threshold}; explicit high-value confirmation is required before placing the order."
        )
    if user.budget is not None and total > user.budget:
        warnings.append(f"Order total (₹{total}) exceeds your profile budget (₹{user.budget}).")

    return {
        "cart_id": active_cart.id,
        "user_id": user.id,
        "restaurant_id": restaurant.id if restaurant else None,
        "restaurant_name": restaurant.name if restaurant else None,
        "restaurant_is_open": restaurant.is_open if restaurant else None,
        "items": items_out,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": total,
        "estimated_eta_minutes": estimated_eta,
        "warnings": warnings,
    }


def _enforce_max_total(subtotal: int, max_total: int | None) -> None:
    """Strictly enforce max_total against final payable amount (subtotal + delivery_fee)."""
    if max_total is None:
        return
    delivery_fee = compute_delivery_fee(subtotal)
    total = subtotal + delivery_fee
    if total > max_total:
        raise CommerceError(
            f"Final payable total ₹{total} (subtotal ₹{subtotal} + delivery fee ₹{delivery_fee}) "
            f"exceeds max_total ₹{max_total}. Choose a cheaper option.",
            status_code=400,
            code="budget_exceeded",
        )


def add_item_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    max_total: int | None = None,
) -> dict[str, Any]:
    if quantity < 1:
        raise CommerceError("Quantity must be at least 1.", status_code=400, code="invalid_quantity")

    dish = db.get(Dish, dish_id.strip())
    if dish is None:
        raise CommerceError(f"Dish '{dish_id}' not found.", status_code=404, code="dish_not_found")

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise CommerceError(
            f"Restaurant '{dish.restaurant_id}' not found.",
            status_code=404,
            code="restaurant_not_found",
        )

    try:
        validate_restaurant_open(restaurant)
    except ValueError as exc:
        raise CommerceError(str(exc), status_code=409, code="restaurant_closed") from exc

    violations = validate_dish_for_user(dish, user)
    if violations:
        raise CommerceError(
            "Cannot add dish due to user profile restrictions: " + " ".join(violations),
            status_code=400,
            code="policy_violation",
        )

    cart = get_or_create_cart(db, user)
    switching_restaurant = bool(cart.restaurant_id and cart.restaurant_id != restaurant.id)
    if switching_restaurant and not replace_cart:
        raise CommerceError(
            f"Your cart already contains items from restaurant {cart.restaurant_id}. "
            "Clear your cart or set replace_cart=true to switch restaurants.",
            status_code=409,
            code="restaurant_mismatch",
        )

    # Pre-calculate prospective subtotal + delivery_fee BEFORE mutating the cart.
    if max_total is not None:
        existing_subtotal = 0
        if not switching_restaurant:
            for existing_item in cart.items:
                ex_dish = existing_item.dish or db.get(Dish, existing_item.dish_id)
                if ex_dish is not None:
                    existing_subtotal += ex_dish.price * existing_item.quantity
        prospective_subtotal = existing_subtotal + (dish.price * quantity)
        _enforce_max_total(prospective_subtotal, max_total)

    if switching_restaurant and replace_cart:
        for existing_item in list(cart.items):
            db.delete(existing_item)
        db.flush()

    cart.restaurant_id = restaurant.id
    cart.updated_at = utcnow()

    item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
        .first()
    )
    if item is None:
        item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=quantity,
            unit_price=dish.price,
        )
        db.add(item)
    else:
        item.quantity += quantity
        item.unit_price = dish.price

    db.commit()
    db.refresh(cart)
    return serialize_cart(db, user, cart)


def update_cart_item(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int,
    max_total: int | None = None,
) -> dict[str, Any]:
    cart = get_or_create_cart(db, user)
    item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id.strip())
        .first()
    )
    if item is None:
        raise CommerceError(
            f"Dish '{dish_id}' is not in your cart.",
            status_code=404,
            code="cart_item_not_found",
        )

    if quantity <= 0:
        db.delete(item)
        db.flush()
        remaining = db.query(CartItem).filter(CartItem.cart_id == cart.id).count()
        if remaining == 0:
            cart.restaurant_id = None
    else:
        dish = db.get(Dish, item.dish_id)
        if dish is not None:
            violations = validate_dish_for_user(dish, user)
            if violations:
                raise CommerceError(
                    "Cannot update cart item due to user profile restrictions: "
                    + " ".join(violations),
                    status_code=400,
                    code="policy_violation",
                )
            if max_total is not None:
                prospective_subtotal = dish.price * quantity
                for other in cart.items:
                    if other.dish_id == dish.id:
                        continue
                    other_dish = other.dish or db.get(Dish, other.dish_id)
                    if other_dish is not None:
                        prospective_subtotal += other_dish.price * other.quantity
                _enforce_max_total(prospective_subtotal, max_total)
            item.unit_price = dish.price
        item.quantity = quantity

    cart.updated_at = utcnow()
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, user, cart)


def remove_cart_item(db: Session, user: User, dish_id: str) -> dict[str, Any]:
    return update_cart_item(db, user, dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> dict[str, Any]:
    cart = get_or_create_cart(db, user)
    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    cart.updated_at = utcnow()
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, user, cart)


def create_order_preview(
    db: Session,
    user: User,
    delivery_address: str | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    max_total: int | None = None,
) -> dict[str, Any]:
    cart = get_or_create_cart(db, user)
    if not cart.items or not cart.restaurant_id:
        raise CommerceError("Your cart is empty.", status_code=400, code="empty_cart")

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found.", status_code=404, code="restaurant_not_found")

    try:
        validate_restaurant_open(restaurant)
    except ValueError as exc:
        raise CommerceError(str(exc), status_code=409, code="restaurant_closed") from exc

    # Re-validate all items against current user profile (diet & allergens).
    items_snapshot: list[dict[str, Any]] = []
    subtotal = 0
    max_prep = 0
    for item in cart.items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            raise CommerceError(
                f"Dish '{item.dish_id}' no longer exists.",
                status_code=404,
                code="dish_not_found",
            )
        violations = validate_dish_for_user(dish, user)
        if violations:
            raise CommerceError(
                "Order preview blocked by user profile restrictions: " + " ".join(violations),
                status_code=400,
                code="policy_violation",
            )
        line_total = dish.price * item.quantity
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items_snapshot.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": list(dish.allergens or []),
                "quantity": item.quantity,
                "unit_price": dish.price,
                "line_total": line_total,
                "prep_minutes": dish.prep_minutes,
            }
        )

    _enforce_max_total(subtotal, max_total)
    delivery_fee = compute_delivery_fee(subtotal)
    total = subtotal + delivery_fee
    resolved_address = (
        (delivery_address or "").strip()
        or (user.default_address or "").strip()
        or f"{user.city} Central Delivery Point"
    )
    u_lat, u_lng = _resolve_user_coords(
        user,
        user_lat=user_lat,
        user_lng=user_lng,
        restaurant_city=restaurant.city,
    )
    eta_info = estimate_delivery_eta(restaurant.lat, restaurant.lng, u_lat, u_lng, max_prep)

    settings = get_settings()
    requires_high_value = total > settings.high_value_order_threshold
    now = utcnow()
    expires_at = now + timedelta(seconds=settings.order_preview_ttl_seconds)
    confirmation_id = f"conf_{secrets.token_urlsafe(18)}"

    preview = OrderPreview(
        confirmation_id=confirmation_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        items_snapshot=items_snapshot,
        delivery_address=resolved_address,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
        eta_minutes=int(eta_info["eta_minutes"]),
        requires_high_value_confirm=requires_high_value,
        high_value_confirmed=False,
        used=False,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(preview)
    db.commit()

    if requires_high_value:
        message = (
            f"Order total is ₹{total}, which exceeds ₹{settings.high_value_order_threshold}. "
            "Please explicitly confirm this high-value order with high_value_confirmed=true."
        )
    else:
        message = "Please confirm this order using confirmation_id before it expires."

    return {
        "confirmation_id": confirmation_id,
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "delivery_address": resolved_address,
        "items": items_snapshot,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": total,
        "distance_km": float(eta_info["distance_km"]),
        "prep_minutes": int(eta_info["prep_minutes"]),
        "travel_minutes": int(eta_info["travel_minutes"]),
        "eta_minutes": int(eta_info["eta_minutes"]),
        "requires_high_value_confirm": requires_high_value,
        "high_value_threshold": settings.high_value_order_threshold,
        "expires_at": expires_at,
        "message": message,
    }


def serialize_order(db: Session, order: Order) -> dict[str, Any]:
    restaurant = order.restaurant or db.get(Restaurant, order.restaurant_id)
    return {
        "id": order.id,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else order.restaurant_id,
        "confirmation_id": order.confirmation_id,
        "status": order.status,
        "delivery_address": order.delivery_address,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "cancelled_reason": order.cancelled_reason,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            }
            for item in order.items
        ],
        "status_events": [
            {
                "status": evt.status,
                "note": evt.note,
                "created_at": evt.created_at,
            }
            for evt in order.status_events
        ],
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> dict[str, Any]:
    preview = db.get(OrderPreview, confirmation_id.strip())
    if preview is None or preview.user_id != user.id:
        raise CommerceError(
            "Invalid confirmation_id.",
            status_code=400,
            code="invalid_confirmation_id",
        )

    if preview.used:
        raise CommerceError(
            "This confirmation_id has already been used.",
            status_code=409,
            code="confirmation_already_used",
        )

    now = utcnow()
    if _as_utc(preview.expires_at) <= now:
        raise CommerceError(
            "This confirmation_id has expired. Please run preview_order again.",
            status_code=400,
            code="confirmation_expired",
        )

    if preview.requires_high_value_confirm and not high_value_confirmed:
        settings = get_settings()
        raise CommerceError(
            f"Order total ₹{preview.total} exceeds ₹{settings.high_value_order_threshold}. "
            "Explicit confirmation (high_value_confirmed=true) is required.",
            status_code=400,
            code="high_value_confirmation_required",
        )

    restaurant = db.get(Restaurant, preview.restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found.", status_code=404, code="restaurant_not_found")

    try:
        validate_restaurant_open(restaurant)
    except ValueError as exc:
        raise CommerceError(str(exc), status_code=409, code="restaurant_closed") from exc

    # Final server-side validation of diet and allergens on every item in the snapshot.
    for snap in preview.items_snapshot:
        dish = db.get(Dish, snap["dish_id"])
        if dish is None:
            raise CommerceError(
                f"Dish '{snap['dish_id']}' not found.",
                status_code=404,
                code="dish_not_found",
            )
        violations = validate_dish_for_user(dish, user)
        if violations:
            raise CommerceError(
                "Order blocked by user profile restrictions: " + " ".join(violations),
                status_code=400,
                code="policy_violation",
            )

    preview.used = True
    preview.high_value_confirmed = bool(high_value_confirmed)

    order = Order(
        user_id=user.id,
        restaurant_id=preview.restaurant_id,
        confirmation_id=preview.confirmation_id,
        status=OrderStatus.PLACED.value,
        delivery_address=preview.delivery_address,
        subtotal=preview.subtotal,
        delivery_fee=preview.delivery_fee,
        total=preview.total,
        eta_minutes=preview.eta_minutes,
        created_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for snap in preview.items_snapshot:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=snap["dish_id"],
                dish_name=snap["dish_name"],
                quantity=int(snap["quantity"]),
                unit_price=int(snap["unit_price"]),
                line_total=int(snap["line_total"]),
            )
        )

    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status=OrderStatus.PLACED.value,
            note="Order confirmed and placed.",
            created_at=now,
        )
    )

    # Clear the user's cart upon order placement.
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if cart is not None:
        for item in list(cart.items):
            db.delete(item)
        cart.restaurant_id = None
        cart.updated_at = now

    db.commit()
    db.refresh(order)
    return serialize_order(db, order)


def get_user_order(db: Session, user: User, order_id: str) -> Order:
    order = db.query(Order).filter(Order.id == order_id.strip(), Order.user_id == user.id).first()
    if order is None:
        raise CommerceError(f"Order '{order_id}' not found.", status_code=404, code="order_not_found")
    return order


def advance_order_status(db: Session, user: User, order_id: str, note: str | None = None) -> dict[str, Any]:
    """Advance an order to the next state in the lifecycle simulator."""
    order = get_user_order(db, user, order_id)
    if order.status == OrderStatus.CANCELLED.value:
        raise CommerceError(
            "Cannot advance a cancelled order.",
            status_code=409,
            code="order_cancelled",
        )

    current = OrderStatus(order.status)
    idx = ORDER_LIFECYCLE.index(current)
    if idx >= len(ORDER_LIFECYCLE) - 1:
        raise CommerceError(
            "Order is already DELIVERED.",
            status_code=409,
            code="order_already_delivered",
        )

    next_status = ORDER_LIFECYCLE[idx + 1]
    now = utcnow()
    order.status = next_status.value
    order.updated_at = now
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status=next_status.value,
            note=note or f"Status transitioned to {next_status.value}.",
            created_at=now,
        )
    )
    db.commit()
    db.refresh(order)
    return serialize_order(db, order)


def cancel_order(
    db: Session,
    user: User,
    order_id: str,
    reason: str | None = None,
) -> dict[str, Any]:
    order = get_user_order(db, user, order_id)
    if order.status == OrderStatus.CANCELLED.value:
        raise CommerceError("Order is already cancelled.", status_code=409, code="already_cancelled")

    if order.status not in {OrderStatus.PLACED.value, OrderStatus.ACCEPTED.value}:
        raise CommerceError(
            f"Order cannot be cancelled once status is {order.status}.",
            status_code=409,
            code="cancellation_not_allowed",
        )

    now = utcnow()
    order.status = OrderStatus.CANCELLED.value
    order.cancelled_reason = (reason or "Cancelled by user").strip()[:255]
    order.updated_at = now
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status=OrderStatus.CANCELLED.value,
            note=order.cancelled_reason,
            created_at=now,
        )
    )
    db.commit()
    db.refresh(order)
    return serialize_order(db, order)
