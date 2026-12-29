import httpx

from app.routes.dispatch import loadsheet
from app.services.courier import MockCourier
from app.services.dispatch import dispatch_confirmed
from app.services.postex import PostExCourier
from tests.test_dispatch import confirmed


def test_loadsheet_lists_dispatched_orders(session, store, order):
    confirmed(session, order, "Lahore")
    dispatch_confirmed(session, store.id, MockCourier())
    [row] = loadsheet(store.id, session)
    assert (row["tracking"], row["city"], row["cod"]) == ("MOCK-00001", "Lahore", 5000)


def test_airway_bill_returns_only_a_real_pdf():
    def courier(content):
        transport = httpx.MockTransport(lambda request: httpx.Response(200, content=content))
        return PostExCourier("t", None, False, httpx.Client(transport=transport))
    assert courier(b"%PDF-1.4").airway_bill(["A"]) == b"%PDF-1.4"
    assert courier(b"<html>").airway_bill(["A"]) is None