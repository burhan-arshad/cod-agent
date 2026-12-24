import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base
from app.models.tables import Customer, Order, OrderItem, Product, Variant


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def make_data(s):
    customer = Customer(name="Ali", phone="+923001234567")
    product = Product(name="Sandal X")
    s.add_all([customer, product])
    s.flush()
    v38 = Variant(product_id=product.id, size=38, colour="black", stock=5)
    v39 = Variant(product_id=product.id, size=39, colour="black", stock=3)
    s.add_all([v38, v39])
    s.flush()
    return customer, v38, v39


def new_order(s, customer):
    order = Order(customer_id=customer.id, source="shopify", shipping_address="Gujranwala")
    s.add(order)
    s.flush()
    return order


def test_order_total_is_sum_of_quantity_times_price(session):
    customer, v38, v39 = make_data(session)
    order = new_order(session, customer)
    session.add_all([
        OrderItem(order_id=order.id, variant_id=v38.id, quantity=2, unit_price=2500),
        OrderItem(order_id=order.id, variant_id=v39.id, quantity=1, unit_price=2500),
    ])
    session.flush()
    total = session.scalar(
        select(func.sum(OrderItem.quantity * OrderItem.unit_price)).where(
            OrderItem.order_id == order.id
        )
    )
    assert total == 7500


def test_same_variant_twice_in_one_order_is_rejected(session):
    customer, v38, _ = make_data(session)
    order = new_order(session, customer)
    session.add(OrderItem(order_id=order.id, variant_id=v38.id, unit_price=2500))
    session.flush()
    session.add(OrderItem(order_id=order.id, variant_id=v38.id, unit_price=2500))
    with pytest.raises(IntegrityError):
        session.flush()


def test_same_variant_in_different_orders_is_allowed(session):
    customer, v38, _ = make_data(session)
    order1 = new_order(session, customer)
    order2 = new_order(session, customer)
    session.add_all([
        OrderItem(order_id=order1.id, variant_id=v38.id, unit_price=2500),
        OrderItem(order_id=order2.id, variant_id=v38.id, unit_price=2800),
    ])
    session.flush()