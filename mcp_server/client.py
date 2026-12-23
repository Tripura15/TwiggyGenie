from __future__ import annotations

import os
from typing import Any

import httpx


class BackendAPIError(Exception):
    """Error raised when the FastAPI commerce backend returns a non-2xx response."""

    def __init__(self, status_code: int, message: str, code: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.code = code


class BackendAPIClient:
    """Thin async HTTP client calling the existing FastAPI Commerce API."""

    def __init__(
        self,
        base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 15.0,
    ):
        self.base_url = (base_url or os.getenv("BACKEND_API_URL", "http://localhost:8000")).rstrip("/")
        self._transport = transport
        self._timeout = timeout

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            transport=self._transport,
            timeout=self._timeout,
        )

    @staticmethod
    def _auth_headers(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    @staticmethod
    def _extract_error(response: httpx.Response) -> BackendAPIError:
        code: str | None = None
        message = response.text or f"Backend request failed ({response.status_code})"
        try:
            payload = response.json()
            detail = payload.get("detail")
            if isinstance(detail, dict):
                code = detail.get("code")
                message = detail.get("message") or message
            elif isinstance(detail, str):
                message = detail
        except Exception:
            pass
        return BackendAPIError(status_code=response.status_code, message=message, code=code)

    async def request(
        self,
        method: str,
        path: str,
        *,
        token: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        cleaned_params = (
            {k: v for k, v in params.items() if v is not None} if params else None
        )
        async with self._client() as client:
            response = await client.request(
                method,
                path,
                headers=self._auth_headers(token),
                params=cleaned_params,
                json=json_body,
            )
        if response.status_code >= 400:
            raise self._extract_error(response)
        return response.json()

    async def verify_token(self, token: str) -> dict[str, Any]:
        return await self.request("GET", "/api/auth/me", token=token)

    async def search_restaurants(
        self,
        token: str,
        *,
        city: str | None = None,
        cuisine: str | None = None,
        min_rating: float | None = None,
        is_open: bool | None = None,
        price_band: int | None = None,
        q: str | None = None,
        user_lat: float | None = None,
        user_lng: float | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        return await self.request(
            "GET",
            "/api/restaurants",
            token=token,
            params={
                "city": city,
                "cuisine": cuisine,
                "min_rating": min_rating,
                "is_open": is_open,
                "price_band": price_band,
                "q": q,
                "user_lat": user_lat,
                "user_lng": user_lng,
                "limit": limit,
            },
        )

    async def get_menu(
        self,
        token: str,
        restaurant_id: str,
        *,
        diet: str | None = None,
        exclude_allergens: str | None = None,
        max_price: int | None = None,
        min_spice: int | None = None,
        max_spice: int | None = None,
        user_lat: float | None = None,
        user_lng: float | None = None,
    ) -> dict[str, Any]:
        return await self.request(
            "GET",
            f"/api/restaurants/{restaurant_id}/menu",
            token=token,
            params={
                "diet": diet,
                "exclude_allergens": exclude_allergens,
                "max_price": max_price,
                "min_spice": min_spice,
                "max_spice": max_spice,
                "user_lat": user_lat,
                "user_lng": user_lng,
            },
        )

    async def add_to_cart(
        self,
        token: str,
        dish_id: str,
        quantity: int = 1,
        replace_cart: bool = False,
        max_total: int | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "dish_id": dish_id,
            "quantity": quantity,
            "replace_cart": replace_cart,
        }
        if max_total is not None:
            body["max_total"] = max_total
        return await self.request(
            "POST",
            "/api/cart/items",
            token=token,
            json_body=body,
        )

    async def view_cart(self, token: str) -> dict[str, Any]:
        return await self.request("GET", "/api/cart", token=token)

    async def preview_order(
        self,
        token: str,
        delivery_address: str | None = None,
        user_lat: float | None = None,
        user_lng: float | None = None,
        max_total: int | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "delivery_address": delivery_address,
            "user_lat": user_lat,
            "user_lng": user_lng,
        }
        if max_total is not None:
            body["max_total"] = max_total
        return await self.request(
            "POST",
            "/api/orders/preview",
            token=token,
            json_body=body,
        )

    async def place_order(
        self,
        token: str,
        confirmation_id: str,
        high_value_confirmed: bool = False,
    ) -> dict[str, Any]:
        return await self.request(
            "POST",
            "/api/orders",
            token=token,
            json_body={
                "confirmation_id": confirmation_id,
                "high_value_confirmed": high_value_confirmed,
            },
        )

    async def track_order(self, token: str, order_id: str) -> dict[str, Any]:
        return await self.request("GET", f"/api/orders/{order_id}", token=token)

    async def cancel_order(
        self,
        token: str,
        order_id: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        return await self.request(
            "POST",
            f"/api/orders/{order_id}/cancel",
            token=token,
            json_body={"reason": reason} if reason else {},
        )
