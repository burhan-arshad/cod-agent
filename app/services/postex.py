"""PostEx client built from UNOFFICIAL sources (pk-courier). Verify against the official guide."""
import httpx

from app.services.courier import BookingRejected, CourierTimeout

BASE = "https://api.postex.pk/services/integration/api/order"
# Only exact, clear statuses move an order. Anything else is ignored, not guessed.
STATUSES = {"delivered": "delivered", "returned": "returned", "out for delivery": "out_for_delivery",
            "attempted": "delivery_failed", "delivery under review": "delivery_failed"}


class PostExCourier:
    def __init__(self, token: str, pickup_code: str | None, allow_booking: bool, client: httpx.Client | None = None):
        self.pickup_code, self.allow_booking = pickup_code, allow_booking
        self.client = client or httpx.Client(timeout=30)
        self.headers = {"token": token}

    def book(self, reference: str, *, name: str, phone: str, address: str, city: str, cod_amount: int,
             description: str = "", items: int = 1) -> str:
        if not self.allow_booking:
            raise BookingRejected("Real booking is off (POSTEX_ALLOW_BOOKING)")
        body = {
            "orderRefNumber": reference, "invoicePayment": cod_amount, "orderDetail": description,
            "customerName": name, "customerPhone": "0" + phone[3:] if phone.startswith("+92") else phone,
            "deliveryAddress": address, "cityName": city, "invoiceDivision": 1, "items": items,
            "orderType": "Normal", "transactionNotes": "",
        }
        if self.pickup_code:
            body["pickupAddressCode"] = self.pickup_code
        try:
            response = self.client.post(f"{BASE}/v3/create-order", json=body, headers=self.headers)
            if 400 <= response.status_code < 500:
                raise BookingRejected(f"PostEx refused: HTTP {response.status_code}")
            data = response.json()
            code = str(data.get("statusCode", response.status_code))
            if code.startswith("4"):
                raise BookingRejected(str(data.get("statusMessage") or code))
            dist = data.get("dist") or data
            tracking = dist.get("trackingNumber")
        except httpx.ConnectError:
            raise BookingRejected("Could not connect to PostEx")  # nothing was sent
        except (httpx.HTTPError, ValueError, AttributeError):
            raise CourierTimeout("No clear answer: check the PostEx portal")
        if code != "200" or not tracking:
            raise CourierTimeout("No clear answer: check the PostEx portal")
        return str(tracking)

    def find(self, reference: str) -> str | None:
        # No known lookup by reference, so never say "not found" (that would allow a second booking).
        raise CourierTimeout("Check the PostEx portal before retrying")

    def track(self, tracking: str) -> str | None:
        try:
            response = self.client.get(f"{BASE}/v1/track-order/{tracking}", headers=self.headers)
            response.raise_for_status()
            raw = response.json()["dist"]["transactionStatus"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None
        return STATUSES.get(str(raw).strip().lower())


    def airway_bill(self, trackings: list[str]) -> bytes | None:
        """PostEx's PDF label. The least certain endpoint of the unofficial sources."""
        try:
            response = self.client.get(f"{BASE}/v1/get-invoice", headers=self.headers,
                                       params={"trackingNumbers": ",".join(trackings)})
            response.raise_for_status()
        except httpx.HTTPError:
            return None
        return response.content if response.content.startswith(b"%PDF") else None