import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models.tables import Customer, Order, OrderItem, Variant
from tests.conftest import make_store


def first_variant(session, store):
    return session.scalars(select(Variant).order_by(Variant.id)).first()


def new_customer_order(session, store, phone="+923001234567"):
    customer = Customer(store_id=store.id, name="Ali", phone=phone)
    session.add(customer)
    session.flush()
    order = Order(store_id=store.id, customer_id=customer.id, source="shopify", shipping_address="Lahore")
    session.add(order)
    session.flush()
    return order


def test_order_total_is_sum_of_quantity_times_price(session, store):
    order = new_customer_order(session, store)
    variants = session.scalars(select(Variant)).all()
    session.add_all([
        OrderItem(order_id=order.id, variant_id=variants[0].id, quantity=2, unit_price=2500),
        OrderItem(order_id=order.id, variant_id=variants[1].id, quantity=1, unit_price=2500),
    ])
    session.flush()
    total = session.scalar(
        select(func.sum(OrderItem.quantity * OrderItem.unit_price)).where(OrderItem.order_id == order.id)
    )
    assert total == 7500


def test_same_variant_twice_in_one_order_is_rejected(session, store):
    order = new_customer_order(session, store)
    variant = first_variant(session, store)
    session.add(OrderItem(order_id=order.id, variant_id=variant.id, unit_price=2500))
    session.flush()
    session.add(OrderItem(order_id=order.id, variant_id=variant.id, unit_price=2500))
    with pytest.raises(IntegrityError):
        session.flush()


def test_same_phone_in_two_stores_is_two_customers(session, store):
    other = make_store(session, name="Other", domain="other.myshopify.com", variant_ids=(333, 444))
    new_customer_order(session, store)
    new_customer_order(session, other)
    assert session.scalar(select(func.count(Customer.id))) == 2


def test_same_phone_twice_in_one_store_is_rejected(session, store):
    session.add(Customer(store_id=store.id, name="A", phone="+923001234567"))
    session.flush()
    session.add(Customer(store_id=store.id, name="B", phone="+923001234567"))
    with pytest.raises(IntegrityError):
        session.flush()