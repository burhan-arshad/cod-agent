"""Courier interface. Only a mock for now: the real PostEx client needs the official guide."""
import os


class BookingRejected(Exception):
    """The courier said no: nothing was booked."""


class CourierTimeout(Exception):
    """No answer: the parcel may or may not be booked."""


class MockCourier:
    """Books nothing real. City 'FailCity' is rejected, 'SlowCity' books but times out."""

    def __init__(self):
        self.bookings: dict[str, str] = {}
        self.statuses: dict[str, str] = {}

    def book(self, reference: str, *, name: str, phone: str, address: str, city: str, cod_amount: int, **_) -> str:
        if city == "FailCity":
            raise BookingRejected("City is not served")
        tracking = self.bookings[reference] = f"MOCK-{len(self.bookings) + 1:05d}"
        if city == "SlowCity":
            raise CourierTimeout("Courier did not answer")
        return tracking

    def find(self, reference: str) -> str | None:
        return self.bookings.get(reference)

    def track(self, tracking: str) -> str | None:
        return self.statuses.get(tracking)


mock_courier = MockCourier()


def get_courier(store=None):
    """PostEx if the store saved a token, else the mock (dev only)."""
    if store is not None and store.postex_token:
        from app.services.postex import PostExCourier
        return PostExCourier(store.postex_token, store.postex_pickup_code,
                             os.getenv("POSTEX_ALLOW_BOOKING") == "1")
    return mock_courier if os.getenv("APP_ENV") == "dev" else None