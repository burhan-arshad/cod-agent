from sqlalchemy import create_engine, inspect, text

import app.models.tables  # noqa: F401
from app.models.tables import Variant
from app.services.intake import import_agent_order, intake_shopify_order
from app.services.migrate import add_missing_columns
from tests.conftest import shopify_payload


def test_shopify_cod_amount_includes_delivery(session, store):
    order, _ = intake_shopify_order(session, store, shopify_payload() | {"total_price": "7700.00"})
    assert (order.cod_amount, order.city) == (7700, "Lahore")


def test_missing_city_waits_for_a_call(session, store):
    payload = shopify_payload()
    payload["shipping_address"] = {"name": "Ali", "address1": "House 5, Model Town"}
    order, _ = intake_shopify_order(session, store, payload)
    assert (order.status, order.needs_attention) == ("Pending", True)


def test_whatsapp_order_adds_store_delivery_charge(session, store):
    store.delivery_charge = 200
    variant = session.query(Variant).first()
    variant.price = 1000
    order, _ = import_agent_order(session, store, external_id="w1", customer_name="Sara",
                                  phone="03211234567", address="House 9, Gulberg", items=[(variant.id, 2)])
    assert order.cod_amount == 2200


def test_old_database_gets_new_columns():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY)"))
    assert "orders.city" in add_missing_columns(engine)
    assert "cod_amount" in {c["name"] for c in inspect(engine).get_columns("orders")}