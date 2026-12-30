from app.services.insights import bulk_alerts, city_report, return_risk
from app.services.intake import intake_shopify_order
from tests.conftest import shopify_payload


def test_returned_history_raises_risk_and_city_rate(session, store):
    first, _ = intake_shopify_order(session, store, shopify_payload(1))
    first.status = "Returned"
    session.commit()
    second, _ = intake_shopify_order(session, store, shopify_payload(2))
    session.commit()
    assert return_risk(session, first)["level"] == "low"
    assert return_risk(session, second)["score"] >= 40
    assert city_report(session, store.id) == [{"city": "Lahore", "delivered": 0, "returned": 1, "return_rate": 100}]


def test_three_orders_from_one_phone_raise_alert(session, store):
    for number in (1, 2, 3):
        intake_shopify_order(session, store, shopify_payload(number))
    session.commit()
    [alert] = bulk_alerts(session, store.id)
    assert len(alert["order_ids"]) == 3