import json

import httpx
import pytest

from app.services.courier import BookingRejected, CourierTimeout
from app.services.postex import PostExCourier

DETAILS = dict(name="Ali", phone="+923001234567", address="House 5", city="Lahore", cod_amount=2700)


def courier(handler, allow=True):
    return PostExCourier("t", None, allow, httpx.Client(transport=httpx.MockTransport(handler)))


def test_booking_is_off_by_default():
    with pytest.raises(BookingRejected):
        courier(lambda request: pytest.fail("must not call PostEx"), allow=False).book("R1", **DETAILS)


def test_booking_sends_local_phone_and_returns_tracking():
    def handler(request):
        assert json.loads(request.content)["customerPhone"] == "03001234567"
        return httpx.Response(200, json={"statusCode": "200", "dist": {"trackingNumber": "TN1"}})
    assert courier(handler).book("R1", **DETAILS) == "TN1"


@pytest.mark.parametrize("response, error", [
    (httpx.Response(400), BookingRejected), (httpx.Response(500, text="oops"), CourierTimeout),
])
def test_errors(response, error):
    with pytest.raises(error):
        courier(lambda request: response).book("R1", **DETAILS)


def test_unclear_status_is_ignored():
    reply = {"dist": {"transactionStatus": "Delivery Under Review"}}
    assert courier(lambda request: httpx.Response(200, json=reply)).track("TN1") is None