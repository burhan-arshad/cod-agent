from app.models.tables import Shipment
from app.services.courier import MockCourier
from app.services.dispatch import dispatch_confirmed
from app.services.orders import transition


def confirmed(session, order, city):
    order.city = city
    transition(session, order, "Confirming", "t")
    transition(session, order, "Confirmed", "t")
    session.commit()


def test_second_click_does_not_book_again(session, store, order):
    confirmed(session, order, "Lahore")
    courier = MockCourier()
    assert dispatch_confirmed(session, store.id, courier)["booked"] == 1
    assert dispatch_confirmed(session, store.id, courier)["booked"] == 0
    assert (order.status, order.tracking_number, len(courier.bookings)) == ("Dispatched", "MOCK-00001", 1)


def test_timeout_is_checked_before_any_retry(session, store, order):
    confirmed(session, order, "SlowCity")
    courier = MockCourier()
    assert dispatch_confirmed(session, store.id, courier)["unknown"] == 1
    assert order.status == "Confirmed"
    assert dispatch_confirmed(session, store.id, courier)["booked"] == 1
    assert len(courier.bookings) == 1  # found, not booked twice


def test_rejected_booking_is_listed_with_reason(session, store, order):
    confirmed(session, order, "FailCity")
    assert dispatch_confirmed(session, store.id, MockCourier())["failed"] == 1
    assert session.query(Shipment).one().error == "City is not served"