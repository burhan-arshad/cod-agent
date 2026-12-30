from app.services.confirmation import build_summary
from app.services.intake import intake_shopify_order
from tests.conftest import shopify_payload


def test_customer_is_told_the_real_cod_amount(session, store):
    order, _ = intake_shopify_order(session, store, shopify_payload() | {"total_price": "5250.00"})
    assert "5250" in build_summary(session, store, order)