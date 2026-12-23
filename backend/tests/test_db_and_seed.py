from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.config import DEFAULT_DATASET_DIR
from backend.app.db.database import Base
from backend.app.db.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderPreview,
    OrderStatus,
    Restaurant,
    User,
)
from backend.app.db.seed import seed_database


@pytest.fixture()
def db_session(tmp_path: Path):
    db_file = tmp_path / "test_twiggy.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _record):  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_seed_imports_exact_counts_and_is_idempotent(db_session):
    first = seed_database(db_session, DEFAULT_DATASET_DIR)
    assert first.restaurants_inserted == 120
    assert first.restaurants_updated == 0
    assert first.dishes_inserted == 3000
    assert first.dishes_updated == 0
    assert first.total_restaurants == 120
    assert first.total_dishes == 3000

    # Running a second time must not duplicate or needlessly update rows.
    second = seed_database(db_session, DEFAULT_DATASET_DIR)
    assert second.restaurants_inserted == 0
    assert second.restaurants_updated == 0
    assert second.dishes_inserted == 0
    assert second.dishes_updated == 0
    assert second.total_restaurants == 120
    assert second.total_dishes == 3000


def test_exact_ids_and_relationships_preserved(db_session):
    seed_database(db_session, DEFAULT_DATASET_DIR)

    r_ids = {r.id for r in db_session.query(Restaurant).all()}
    d_ids = {d.id for d in db_session.query(Dish).all()}

    expected_r_ids = {f"R{i:03d}" for i in range(1, 121)}
    expected_d_ids = {f"D{i:04d}" for i in range(1, 3001)}

    assert r_ids == expected_r_ids
    assert d_ids == expected_d_ids

    r001 = db_session.get(Restaurant, "R001")
    assert r001 is not None
    assert r001.name == "Chaat Hub 1"
    assert len(r001.dishes) == 25

    d0001 = db_session.get(Dish, "D0001")
    assert d0001 is not None
    assert d0001.restaurant_id == "R001"
    assert d0001.name == "Mysore Masala Dosa"
    assert d0001.veg_type == "veg"
    assert d0001.price == 343

    # Verify closed restaurants count matches dataset analysis (9 closed).
    closed_ids = {
        r.id for r in db_session.query(Restaurant).filter(Restaurant.is_open.is_(False)).all()
    }
    assert closed_ids == {
        "R013",
        "R026",
        "R039",
        "R052",
        "R065",
        "R078",
        "R091",
        "R104",
        "R117",
    }

    # Verify Spice House 7 does not exist and R007 preserves raw description.
    r007 = db_session.get(Restaurant, "R007")
    assert r007 is not None
    assert r007.name == "Dosa Junction 7"
    assert "IMPORTANT:" in r007.description


def test_allergens_and_spice_level_preserved(db_session):
    seed_database(db_session, DEFAULT_DATASET_DIR)

    d0003 = db_session.get(Dish, "D0003")
    assert d0003 is not None
    assert d0003.jain_friendly is True
    assert d0003.allergens == ["gluten", "tree_nut"]

    spice_zero_count = db_session.query(Dish).filter(Dish.spice_level == 0).count()
    assert spice_zero_count == 430

    jain_count = db_session.query(Dish).filter(Dish.jain_friendly.is_(True)).count()
    assert jain_count == 768


def test_per_user_cart_and_order_confirmation_constraints(db_session):
    seed_database(db_session, DEFAULT_DATASET_DIR)

    u1 = User(email="a@example.com", name="Alice", diet="veg", allergens=["peanut"], city="Bengaluru")
    u2 = User(email="b@example.com", name="Bob", diet="nonveg", allergens=[], city="Mumbai")
    db_session.add_all([u1, u2])
    db_session.flush()

    c1 = Cart(user_id=u1.id, restaurant_id="R001")
    c2 = Cart(user_id=u2.id, restaurant_id="R002")
    db_session.add_all([c1, c2])
    db_session.flush()

    db_session.add(CartItem(cart_id=c1.id, dish_id="D0001", quantity=1, unit_price=343))
    db_session.commit()

    # Duplicate dish in same cart should violate unique constraint.
    db_session.add(CartItem(cart_id=c1.id, dish_id="D0001", quantity=2, unit_price=343))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Preview and Order linkage check.
    now = datetime.now(timezone.utc)
    preview = OrderPreview(
        confirmation_id="conf-test-001",
        user_id=u1.id,
        restaurant_id="R001",
        items_snapshot=[{"dish_id": "D0001", "quantity": 1, "unit_price": 343}],
        delivery_address="Indiranagar, Bengaluru",
        subtotal=343,
        delivery_fee=30,
        total=373,
        eta_minutes=25,
        expires_at=now + timedelta(minutes=5),
    )
    db_session.add(preview)
    db_session.flush()

    order = Order(
        user_id=u1.id,
        restaurant_id="R001",
        confirmation_id="conf-test-001",
        status=OrderStatus.PLACED.value,
        delivery_address="Indiranagar, Bengaluru",
        subtotal=343,
        delivery_fee=30,
        total=373,
        eta_minutes=25,
    )
    db_session.add(order)
    db_session.commit()

    assert db_session.query(Order).filter(Order.user_id == u1.id).count() == 1
    assert db_session.query(Order).filter(Order.user_id == u2.id).count() == 0
