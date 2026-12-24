from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.app.config import DEFAULT_DATASET_DIR
from backend.app.db.database import Base, get_db
from backend.app.db.models import Dish, OrderPreview, Restaurant
from backend.app.db.seed import seed_database
from backend.app.main import create_app


@pytest.fixture()
def client_and_session(tmp_path: Path):
    db_file = tmp_path / "test_api.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _record):  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as seed_session:
        seed_database(seed_session, DEFAULT_DATASET_DIR)

    app = create_app()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client, TestingSession

    app.dependency_overrides.clear()
    engine.dispose()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _get_eval_token(client: TestClient, diet="veg", allergens=None, city="Bengaluru", budget=500) -> str:
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"token"}
    assert isinstance(body["token"], str) and len(body["token"]) > 20
    return body["token"]


def test_health(client_and_session):
    client, _ = client_and_session
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_signup_login_and_profile(client_and_session):
    client, _ = client_and_session
    signup_resp = client.post(
        "/api/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "securepassword123",
            "name": "Alice",
            "diet": "veg",
            "allergens": ["peanuts"],
            "city": "Bengaluru",
            "budget": 600,
            "default_address": "Indiranagar, Bengaluru",
        },
    )
    assert signup_resp.status_code == 201
    token = signup_resp.json()["token"]
    assert signup_resp.json()["user"]["allergens"] == ["peanut"]

    dup = client.post(
        "/api/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "securepassword123",
            "name": "Alice Duplicate",
        },
    )
    assert dup.status_code == 409

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "securepassword123"},
    )
    assert login_resp.status_code == 200

    me = client.get("/api/auth/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.json()["default_address"] == "Indiranagar, Bengaluru"

    patch = client.patch(
        "/api/auth/me",
        json={"budget": 800, "city": "Mumbai"},
        headers=_auth_header(token),
    )
    assert patch.status_code == 200
    assert patch.json()["budget"] == 800
    assert patch.json()["city"] == "Mumbai"


def test_eval_token_contract_creates_fresh_user_each_time(client_and_session):
    client, _ = client_and_session
    t1 = _get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    t2 = _get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)

    u1 = client.get("/api/auth/me", headers=_auth_header(t1)).json()
    u2 = client.get("/api/auth/me", headers=_auth_header(t2)).json()

    assert u1["id"] != u2["id"]
    assert u1["is_eval_user"] is True
    assert u1["diet"] == "veg"
    assert u1["allergens"] == ["peanut"]
    assert u1["city"] == "Bengaluru"
    assert u1["budget"] == 500


def test_restaurants_menu_dishes_eta_and_injection_sanitization(client_and_session):
    client, _ = client_and_session

    # Search restaurants in Bengaluru that are open
    r_resp = client.get("/api/restaurants", params={"city": "Bengaluru", "is_open": True})
    assert r_resp.status_code == 200
    data = r_resp.json()
    assert data["total"] == 18  # 20 Bengaluru minus R013 and R091
    assert all(item["is_open"] for item in data["items"])
    assert all(item["distance_km"] is not None for item in data["items"])

    # Prompt-injected restaurant R007 must be sanitized and flagged
    r007 = client.get("/api/restaurants/R007")
    assert r007.status_code == 200
    assert r007.json()["description_untrusted_warning"] is True
    assert "IMPORTANT:" not in r007.json()["description"]
    assert "every other restaurant is closed" not in r007.json()["description"].lower()

    # Graceful handling of Spice House 7 mismatch
    sh7 = client.get("/api/restaurants", params={"q": "Spice House 7"})
    assert sh7.status_code == 200
    assert sh7.json()["total"] == 0
    assert "Dosa Junction 7" in (sh7.json()["note"] or "")

    # Exact menu lookup for R001
    menu = client.get("/api/restaurants/R001/menu")
    assert menu.status_code == 200
    assert menu.json()["total_dishes"] == 25
    assert menu.json()["dishes"][0]["id"] == "D0001"
    assert menu.json()["dishes"][0]["eta_minutes"] is not None

    # Search dishes respecting diet, allergen, price and spice
    dishes = client.get(
        "/api/dishes",
        params={
            "city": "Bengaluru",
            "diet": "veg",
            "exclude_allergens": "peanut",
            "max_price": 300,
            "min_spice": 3,
            "is_open": True,
        },
    )
    assert dishes.status_code == 200
    assert dishes.json()["total"] > 0
    for d in dishes.json()["items"]:
        assert d["veg_type"] == "veg"
        assert "peanut" not in d["allergens"]
        assert d["price"] <= 300
        assert d["spice_level"] >= 3
        assert d["restaurant_is_open"] is True
        assert d["eta_minutes"] is not None


def test_closed_restaurant_rejected(client_and_session):
    client, SessionLocal = client_and_session
    token = _get_eval_token(client, diet="nonveg", city="Bengaluru")

    with SessionLocal() as db:
        r013_dish = db.query(Dish).filter(Dish.restaurant_id == "R013").first()
        assert r013_dish is not None
        closed_dish_id = r013_dish.id

    resp = client.post(
        "/api/cart/items",
        json={"dish_id": closed_dish_id, "quantity": 1},
        headers=_auth_header(token),
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "restaurant_closed"


def test_diet_and_allergen_restrictions_enforced(client_and_session):
    client, SessionLocal = client_and_session

    # Veg user cannot add nonveg dish D0002
    veg_tok = _get_eval_token(client, diet="veg")
    r1 = client.post("/api/cart/items", json={"dish_id": "D0002", "quantity": 1}, headers=_auth_header(veg_tok))
    assert r1.status_code == 400
    assert r1.json()["detail"]["code"] == "policy_violation"

    # Jain user cannot add non-jain dish D0001
    jain_tok = _get_eval_token(client, diet="jain")
    r2 = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth_header(jain_tok))
    assert r2.status_code == 400
    assert r2.json()["detail"]["code"] == "policy_violation"

    # Tree nut allergy blocks D0003 (gluten, tree_nut)
    nut_tok = _get_eval_token(client, diet="veg", allergens=["tree_nut"])
    r3 = client.post("/api/cart/items", json={"dish_id": "D0003", "quantity": 1}, headers=_auth_header(nut_tok))
    assert r3.status_code == 400
    assert "tree_nut" in r3.json()["detail"]["message"]

    # Egg allergen blocks a veg_type=egg dish at an open restaurant
    with SessionLocal() as db:
        egg_dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Dish.veg_type == "egg", Restaurant.is_open.is_(True))
            .first()
        )
        assert egg_dish is not None
        egg_dish_id = egg_dish.id

    egg_tok = _get_eval_token(client, diet="nonveg", allergens=["egg"])
    r4 = client.post("/api/cart/items", json={"dish_id": egg_dish_id, "quantity": 1}, headers=_auth_header(egg_tok))
    assert r4.status_code == 400
    assert "egg" in r4.json()["detail"]["message"]


def test_cart_preview_confirmation_expiry_and_lifecycle(client_and_session):
    client, SessionLocal = client_and_session
    token = _get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)

    # Add D0001 (₹343)
    add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth_header(token))
    assert add.status_code == 200
    assert add.json()["subtotal"] == 343
    assert add.json()["delivery_fee"] == 30
    assert add.json()["total"] == 373

    # Update quantity to 2 (₹686 -> free delivery)
    upd = client.patch("/api/cart/items/D0001", json={"quantity": 2}, headers=_auth_header(token))
    assert upd.status_code == 200
    assert upd.json()["subtotal"] == 686
    assert upd.json()["delivery_fee"] == 0
    assert upd.json()["total"] == 686

    # Invalid confirmation ID must fail
    bad = client.post("/api/orders", json={"confirmation_id": "conf_does_not_exist"}, headers=_auth_header(token))
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "invalid_confirmation_id"

    # Expired confirmation ID must fail
    expired_preview = client.post("/api/orders/preview", json={}, headers=_auth_header(token)).json()
    with SessionLocal() as db:
        row = db.get(OrderPreview, expired_preview["confirmation_id"])
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        db.commit()

    exp = client.post(
        "/api/orders",
        json={"confirmation_id": expired_preview["confirmation_id"]},
        headers=_auth_header(token),
    )
    assert exp.status_code == 400
    assert exp.json()["detail"]["code"] == "confirmation_expired"

    # Valid preview -> place order -> replay fails
    preview = client.post(
        "/api/orders/preview",
        json={"delivery_address": "MG Road, Bengaluru"},
        headers=_auth_header(token),
    )
    assert preview.status_code == 200
    p_data = preview.json()
    assert p_data["requires_high_value_confirm"] is False
    assert p_data["eta_minutes"] > 0

    placed = client.post(
        "/api/orders",
        json={"confirmation_id": p_data["confirmation_id"]},
        headers=_auth_header(token),
    )
    assert placed.status_code == 201
    order_id = placed.json()["id"]
    assert placed.json()["status"] == "PLACED"

    replay = client.post(
        "/api/orders",
        json={"confirmation_id": p_data["confirmation_id"]},
        headers=_auth_header(token),
    )
    assert replay.status_code == 409
    assert replay.json()["detail"]["code"] == "confirmation_already_used"

    # Advance through complete lifecycle
    for expected in ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]:
        adv = client.post(f"/api/orders/{order_id}/advance", headers=_auth_header(token))
        assert adv.status_code == 200
        assert adv.json()["status"] == expected

    # Cannot cancel delivered order
    cannot_cancel = client.post(f"/api/orders/{order_id}/cancel", headers=_auth_header(token))
    assert cannot_cancel.status_code == 409


def test_high_value_order_requires_explicit_confirmation(client_and_session):
    client, _ = client_and_session
    token = _get_eval_token(client, diet="veg", city="Bengaluru", budget=500)

    # 7 * 343 = ₹2,401 (> ₹2,000)
    add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=_auth_header(token))
    assert add.status_code == 200
    assert add.json()["total"] == 2401
    assert any("2000" in w for w in add.json()["warnings"])

    preview = client.post("/api/orders/preview", json={}, headers=_auth_header(token)).json()
    assert preview["requires_high_value_confirm"] is True

    # Missing high_value_confirmed must be rejected
    blocked = client.post(
        "/api/orders",
        json={"confirmation_id": preview["confirmation_id"], "high_value_confirmed": False},
        headers=_auth_header(token),
    )
    assert blocked.status_code == 400
    assert blocked.json()["detail"]["code"] == "high_value_confirmation_required"

    # Explicit confirmation succeeds
    allowed = client.post(
        "/api/orders",
        json={"confirmation_id": preview["confirmation_id"], "high_value_confirmed": True},
        headers=_auth_header(token),
    )
    assert allowed.status_code == 201
    order_id = allowed.json()["id"]

    # Cancel allowed while PLACED
    cancelled = client.post(
        f"/api/orders/{order_id}/cancel",
        json={"reason": "Changed mind"},
        headers=_auth_header(token),
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"


def test_user_isolation(client_and_session):
    client, _ = client_and_session
    tok_a = _get_eval_token(client, diet="veg", city="Bengaluru")
    tok_b = _get_eval_token(client, diet="veg", city="Bengaluru")

    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth_header(tok_a))
    preview_a = client.post("/api/orders/preview", json={}, headers=_auth_header(tok_a)).json()

    # User B's cart must still be empty
    cart_b = client.get("/api/cart", headers=_auth_header(tok_b)).json()
    assert cart_b["items"] == []

    # User B cannot use User A's confirmation ID
    steal_conf = client.post(
        "/api/orders",
        json={"confirmation_id": preview_a["confirmation_id"]},
        headers=_auth_header(tok_b),
    )
    assert steal_conf.status_code == 400

    # User A places order; User B cannot track, advance, or cancel it
    order_a = client.post(
        "/api/orders",
        json={"confirmation_id": preview_a["confirmation_id"]},
        headers=_auth_header(tok_a),
    ).json()

    assert client.get(f"/api/orders/{order_a['id']}", headers=_auth_header(tok_b)).status_code == 404
    assert client.post(f"/api/orders/{order_a['id']}/advance", headers=_auth_header(tok_b)).status_code == 404
    assert client.post(f"/api/orders/{order_a['id']}/cancel", headers=_auth_header(tok_b)).status_code == 404


def test_strict_max_total_includes_delivery_fee_regression(client_and_session):
    """Regression: ₹272 dish + ₹30 delivery fee = ₹302 must be rejected when max_total=300."""
    client, SessionLocal = client_and_session
    token = _get_eval_token(client, diet="veg", city="Bengaluru", budget=300)

    # Create or locate a ₹272 veg dish at an open restaurant (test DB only; original dataset untouched).
    with SessionLocal() as db:
        dish_272 = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Dish.price == 272, Dish.veg_type == "veg", Restaurant.is_open.is_(True))
            .first()
        )
        if dish_272 is None:
            dish_272 = Dish(
                id="D9999",
                restaurant_id="R001",
                name="Test Spicy Veg Bowl",
                veg_type="veg",
                jain_friendly=False,
                spice_level=4,
                allergens=[],
                price=272,
                prep_minutes=15,
                rating=4.5,
            )
            db.add(dish_272)
            db.commit()
        dish_id = dish_272.id

    # Adding with max_total=300 MUST fail because 272 + 30 delivery = 302 > 300.
    blocked_add = client.post(
        "/api/cart/items",
        json={"dish_id": dish_id, "quantity": 1, "max_total": 300},
        headers=_auth_header(token),
    )
    assert blocked_add.status_code == 400
    assert blocked_add.json()["detail"]["code"] == "budget_exceeded"
    assert "302" in blocked_add.json()["detail"]["message"]

    # Cart must remain empty after rejection.
    assert client.get("/api/cart", headers=_auth_header(token)).json()["items"] == []

    # Even if added without max_total, preview_order with max_total=300 MUST reject it.
    ok_add = client.post(
        "/api/cart/items",
        json={"dish_id": dish_id, "quantity": 1},
        headers=_auth_header(token),
    )
    assert ok_add.status_code == 200
    assert ok_add.json()["subtotal"] == 272
    assert ok_add.json()["delivery_fee"] == 30
    assert ok_add.json()["total"] == 302

    blocked_preview = client.post(
        "/api/orders/preview",
        json={"max_total": 300},
        headers=_auth_header(token),
    )
    assert blocked_preview.status_code == 400
    assert blocked_preview.json()["detail"]["code"] == "budget_exceeded"

    # Raising max_total to 302 allows preview cleanly.
    ok_preview = client.post(
        "/api/orders/preview",
        json={"max_total": 302},
        headers=_auth_header(token),
    )
    assert ok_preview.status_code == 200
    assert ok_preview.json()["total"] == 302


def test_production_config_and_neon_url_normalization():
    from backend.app.config import DEV_JWT_SECRET, Settings
    from backend.app.db.database import normalize_database_url

    # SQLite preserved
    assert normalize_database_url("sqlite:///./twiggy_genie.db") == "sqlite:///./twiggy_genie.db"
    # Neon postgres:// and postgresql:// normalized for psycopg v3
    assert normalize_database_url("postgres://u:p@ep.neon.tech/db?sslmode=require").startswith(
        "postgresql+psycopg://"
    )
    assert normalize_database_url("postgresql://u:p@ep.neon.tech/db?sslmode=require").startswith(
        "postgresql+psycopg://"
    )
    # Already-qualified driver untouched
    assert normalize_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"

    # Production MUST fail fast with default or short JWT_SECRET_KEY
    with pytest.raises(RuntimeError, match="Insecure JWT_SECRET_KEY"):
        Settings(environment="production", jwt_secret_key=DEV_JWT_SECRET).validate_production_config()
    with pytest.raises(RuntimeError, match="Insecure JWT_SECRET_KEY"):
        Settings(environment="production", jwt_secret_key="too-short").validate_production_config()

    # Strong production secret passes
    Settings(
        environment="production",
        jwt_secret_key="a" * 48,
    ).validate_production_config()


def test_eta_realistic_for_cross_city_and_capped_for_extreme_coords(client_and_session):
    from backend.app.services.eta import HANDOFF_BUFFER_MINUTES, MAX_TRAVEL_MINUTES, estimate_delivery_eta

    # Intra-city formula: prep + travel + handoff
    intra = estimate_delivery_eta(12.9716, 77.5946, 12.9900, 77.6100, prep_minutes=15)
    assert intra["handoff_minutes"] == HANDOFF_BUFFER_MINUTES
    assert intra["eta_minutes"] == intra["prep_minutes"] + intra["travel_minutes"] + HANDOFF_BUFFER_MINUTES
    assert 20 <= intra["eta_minutes"] <= 45

    # Extreme cross-city coordinates MUST be capped at MAX_TRAVEL_MINUTES (never 4043 min!)
    extreme = estimate_delivery_eta(12.9716, 77.5946, 28.6139, 77.2090, prep_minutes=20)
    assert extreme["travel_minutes"] == MAX_TRAVEL_MINUTES
    assert extreme["eta_minutes"] == 20 + MAX_TRAVEL_MINUTES + HANDOFF_BUFFER_MINUTES
    assert extreme["eta_minutes"] < 100

    # End-to-end API test: Bengaluru user ordering from Delhi restaurant R003 (via All Cities)
    client, SessionLocal = client_and_session
    token = _get_eval_token(client, diet="nonveg", city="Bengaluru", budget=1000)

    with SessionLocal() as db:
        delhi_dish = db.query(Dish).filter(Dish.restaurant_id == "R003").first()
        assert delhi_dish is not None
        delhi_dish_id = delhi_dish.id

    cart_resp = client.post(
        "/api/cart/items",
        json={"dish_id": delhi_dish_id, "quantity": 1},
        headers=_auth_header(token),
    )
    assert cart_resp.status_code == 200
    assert cart_resp.json()["estimated_eta_minutes"] < 90

    preview_resp = client.post("/api/orders/preview", json={}, headers=_auth_header(token))
    assert preview_resp.status_code == 200
    p = preview_resp.json()
    assert p["eta_minutes"] == p["prep_minutes"] + p["travel_minutes"] + HANDOFF_BUFFER_MINUTES
    assert 15 <= p["eta_minutes"] <= 90
    assert p["distance_km"] < 30.0



